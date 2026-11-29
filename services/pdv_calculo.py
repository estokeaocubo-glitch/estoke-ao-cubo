# -*- coding: utf-8 -*-
"""
Cálculos puros do PDV (sem banco, sem rede, sem sessão).

Extraído de ``bridge/pdv_bridge.py`` (bloco r2, Commit 1) sem mudança de comportamento:
parse de quantidade/valores, normalização do carrinho, totais, desconto/limite,
validação de pagamentos (Misto, troco em Dinheiro e Fiado) e montagem das
estruturas enviadas ao ``Database``. Dinheiro sempre em ``Decimal``.
"""
from __future__ import annotations

import decimal
import hashlib
import json
from typing import Any

_Q2 = decimal.Decimal("0.01")
_Q3 = decimal.Decimal("0.001")
FORMAS_PAGAMENTO_PDV = ("Dinheiro", "PIX", "Cartão Débito", "Cartão Crédito", "Fiado")


def parse_decimal(val: Any, campo: str, *, permitir_zero: bool = True) -> decimal.Decimal:
    """Converte texto decimal (aceita pt-BR) em ``Decimal`` com 2 casas; nunca aceita float/bool."""
    if isinstance(val, bool) or isinstance(val, float):
        raise ValueError(f"'{campo}' deve ser enviado como texto decimal, nunca float/booleano.")
    bruto = str(val if val is not None else "").strip().replace("R$", "").strip()
    if "," in bruto:
        # Formato pt-BR: "1.234,56" -> "1234.56"
        bruto = bruto.replace(".", "").replace(",", ".")
    if not bruto:
        if permitir_zero:
            return decimal.Decimal("0.00")
        raise ValueError(f"Informe '{campo}'.")
    try:
        dec = decimal.Decimal(bruto)
    except decimal.InvalidOperation as exc:
        raise ValueError(f"Valor inválido para '{campo}'.") from exc
    if not dec.is_finite():
        raise ValueError(f"Valor inválido para '{campo}'.")
    if permitir_zero:
        if dec < decimal.Decimal("0"):
            raise ValueError(f"'{campo}' não pode ser negativo.")
    else:
        if dec <= decimal.Decimal("0"):
            raise ValueError(f"'{campo}' deve ser maior que zero.")
    return dec.quantize(_Q2, rounding=decimal.ROUND_HALF_UP)


def fmt_dec(val: Any) -> str:
    """Formata qualquer valor como texto decimal com 2 casas ("0.00" se inválido)."""
    try:
        dec = decimal.Decimal(str(val if val is not None else 0))
        if not dec.is_finite():
            return "0.00"
        return str(dec.quantize(_Q2, rounding=decimal.ROUND_HALF_UP))
    except (decimal.InvalidOperation, ValueError, TypeError):
        return "0.00"


def parse_qtd_decimal(val: Any) -> decimal.Decimal:
    if isinstance(val, bool) or isinstance(val, float):
        raise ValueError("'qtd' deve ser enviado como texto decimal ou inteiro, nunca float/booleano.")
    bruto = str(val if val is not None else "").strip().replace(",", ".")
    if not bruto:
        raise ValueError("Informe a quantidade do item.")
    try:
        dec = decimal.Decimal(bruto)
    except decimal.InvalidOperation as exc:
        raise ValueError("Quantidade inválida.") from exc
    if not dec.is_finite() or dec <= decimal.Decimal("0"):
        raise ValueError("A quantidade de cada item deve ser maior que zero.")
    return dec.quantize(_Q3, rounding=decimal.ROUND_HALF_UP)


def qtd_para_db(qtd_d: decimal.Decimal) -> int | float:
    if qtd_d == qtd_d.to_integral_value():
        return int(qtd_d)
    return float(qtd_d)


def quantizar_peso_kg(peso: Any) -> str:
    """Peso lido da balança como texto com 3 casas."""
    return str(decimal.Decimal(str(peso)).quantize(_Q3, rounding=decimal.ROUND_HALF_UP))


def normalizar_itens(itens: Any) -> list[dict[str, Any]]:
    if not isinstance(itens, list) or not itens:
        raise ValueError("Carrinho vazio.")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(itens):
        if not isinstance(raw, dict):
            raise ValueError(f"Item #{idx + 1} inválido.")
        nome = str(raw.get("nome") or "").strip()
        if not nome:
            raise ValueError(f"Item #{idx + 1} sem nome.")
        tipo = str(raw.get("type") or raw.get("tipo") or "produto").strip().lower()
        if tipo not in ("produto", "kit"):
            raise ValueError(f"Tipo de item inválido: {tipo}")
        item_id = raw.get("id") if raw.get("id") is not None else (raw.get("kit_id") or raw.get("produto_id"))
        if isinstance(item_id, bool) or item_id is None:
            raise ValueError(f"ID inválido no item '{nome}'.")
        try:
            id_int = int(item_id)
        except (TypeError, ValueError):
            raise ValueError(f"ID inválido no item '{nome}'.") from None
        if id_int <= 0:
            raise ValueError(f"ID inválido no item '{nome}'.")
        qtd_d = parse_qtd_decimal(raw.get("qtd", raw.get("quantidade")))
        preco_d = parse_decimal(raw.get("preco", raw.get("preco_unitario")), f"preco({nome})", permitir_zero=False)
        p_orig_raw = raw.get("preco_original")
        preco_orig_d = (
            parse_decimal(p_orig_raw, f"preco_original({nome})", permitir_zero=False)
            if p_orig_raw is not None and str(p_orig_raw).strip() != ""
            else preco_d
        )
        custo_raw = raw.get("preco_compra", raw.get("preco_custo", "0.00"))
        custo_d = (
            parse_decimal(custo_raw, f"preco_compra({nome})", permitir_zero=True)
            if custo_raw is not None and str(custo_raw).strip() != ""
            else decimal.Decimal("0.00")
        )
        norm.append(
            {
                "id": id_int,
                "type": tipo,
                "nome": nome,
                "qtd_d": qtd_d,
                "qtd": qtd_para_db(qtd_d),
                "preco_d": preco_d,
                "preco": float(preco_d),
                "preco_orig_d": max(preco_orig_d, preco_d),
                "preco_original": float(max(preco_orig_d, preco_d)),
                "desconto_item": float(max(decimal.Decimal("0.00"), preco_orig_d - preco_d)),
                "preco_compra": float(custo_d),
            }
        )
    return norm


def calcular_resumo_itens(
    itens_norm: list[dict[str, Any]],
    desconto_raw: Any = "0.00",
    tipo_desconto: str = "R$",
    limite_desc_pct: decimal.Decimal | float | str = decimal.Decimal("10.00"),
) -> dict[str, Any]:
    subtotal_d = decimal.Decimal("0.00")
    subtotal_orig_d = decimal.Decimal("0.00")
    desc_itens_d = decimal.Decimal("0.00")
    hash_payload = []

    for it in itens_norm:
        linha_sub = (it["preco_d"] * it["qtd_d"]).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
        linha_orig = (it["preco_orig_d"] * it["qtd_d"]).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
        subtotal_d += linha_sub
        subtotal_orig_d += linha_orig
        desc_itens_d += max(decimal.Decimal("0.00"), linha_orig - linha_sub)
        hash_payload.append(
            {
                "type": it["type"],
                "id": it["id"],
                "nome": it["nome"],
                "qtd": str(it["qtd_d"]),
                "preco": str(it["preco_d"]),
                "preco_original": str(it["preco_orig_d"]),
            }
        )

    tipo_d = str(tipo_desconto or "R$").strip()
    desc_in_raw = "0.00" if desconto_raw is None or str(desconto_raw).strip() == "" else desconto_raw
    desc_in_d = parse_decimal(desc_in_raw, "desconto", permitir_zero=True)

    if tipo_d == "%":
        if desc_in_d > decimal.Decimal("100.00"):
            raise ValueError("Percentual de desconto não pode ultrapassar 100%.")
        desc_geral_d = (subtotal_d * desc_in_d / decimal.Decimal("100")).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
    elif tipo_d == "R$":
        desc_geral_d = desc_in_d.quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
    else:
        raise ValueError("Tipo de desconto inválido. Use 'R$' ou '%'.")

    desc_geral_d = min(desc_geral_d, subtotal_d)
    total_d = (subtotal_d - desc_geral_d).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
    desc_total_d = (desc_itens_d + desc_geral_d).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)

    pct_efetivo_d = decimal.Decimal("0.00")
    if subtotal_orig_d > decimal.Decimal("0.00") and desc_total_d > decimal.Decimal("0.00"):
        pct_efetivo_d = ((desc_total_d / subtotal_orig_d) * decimal.Decimal("100")).quantize(
            _Q2, rounding=decimal.ROUND_HALF_UP
        )

    canonical = json.dumps(hash_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    hash_carrinho = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    limite_d = decimal.Decimal(str(limite_desc_pct)).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
    exige_sup = pct_efetivo_d > limite_d

    return {
        "subtotal_d": subtotal_d,
        "subtotal": str(subtotal_d),
        "desconto_itens": str(desc_itens_d.quantize(_Q2, rounding=decimal.ROUND_HALF_UP)),
        "desconto_geral_d": desc_geral_d,
        "desconto_geral": str(desc_geral_d),
        "desconto_total_d": desc_total_d,
        "desconto_total": str(desc_total_d),
        "desconto_pct": str(pct_efetivo_d),
        "total_d": total_d,
        "total": str(total_d),
        "limite_desc_pct": str(limite_d),
        "exige_supervisor_desconto": exige_sup,
        "hash_carrinho": hash_carrinho,
    }


def limite_desconto_pct(cfg: dict | None) -> decimal.Decimal:
    """Limite de desconto sem supervisor (config ``desconto_max_sem_senha``; padrão 10%)."""
    raw = (cfg or {}).get("desconto_max_sem_senha")
    if raw is None or str(raw).strip() == "":
        return decimal.Decimal("10.00")
    try:
        d = decimal.Decimal(str(raw)).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
        return d if d.is_finite() and d >= decimal.Decimal("0.00") else decimal.Decimal("10.00")
    except (decimal.InvalidOperation, ValueError):
        return decimal.Decimal("10.00")


def calcular_totais(res: dict[str, Any], pagamentos: Any = None) -> dict:
    """Monta o retorno de ``pdv_calcular_totais`` a partir do resumo e (opcional) dos pagamentos."""
    out = {
        "subtotal": res["subtotal"],
        "desconto_itens": res["desconto_itens"],
        "desconto_geral": res["desconto_geral"],
        "desconto_total": res["desconto_total"],
        "desconto_pct": res["desconto_pct"],
        "total": res["total"],
        "limite_desc_pct": res["limite_desc_pct"],
        "exige_supervisor_desconto": res["exige_supervisor_desconto"],
        "hash_carrinho": res["hash_carrinho"],
    }
    if pagamentos is not None:
        if not isinstance(pagamentos, list):
            raise ValueError("Lista de pagamentos inválida.")
        soma_d = decimal.Decimal("0.00")
        for idx, p in enumerate(pagamentos):
            if not isinstance(p, dict):
                raise ValueError(f"Pagamento #{idx + 1} inválido.")
            v_raw = p.get("valor")
            if v_raw is None or str(v_raw).strip() == "":
                continue
            soma_d += parse_decimal(v_raw, f"pagamento({p.get('forma') or idx + 1})", permitir_zero=True)
        falta_d = max(decimal.Decimal("0.00"), res["total_d"] - soma_d).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
        out["soma_pagamentos"] = str(soma_d.quantize(_Q2, rounding=decimal.ROUND_HALF_UP))
        out["falta_pagar"] = str(falta_d)
        out["pagamentos_suficientes"] = soma_d >= res["total_d"] and soma_d > decimal.Decimal("0.00")
    return out


def parse_indice_item(indice: Any, quantidade_itens: int) -> int:
    if isinstance(indice, bool):
        raise ValueError("Índice do item inválido.")
    try:
        idx = int(indice)
    except (TypeError, ValueError):
        raise ValueError("Índice do item inválido.") from None
    if idx < 0 or idx >= quantidade_itens:
        raise ValueError("Índice do item fora do carrinho.")
    return idx


def parse_parcelas(parcelas: Any) -> int:
    try:
        return max(1, min(12, int(parcelas or 1)))
    except (TypeError, ValueError):
        raise ValueError("Número de parcelas inválido.") from None


def validar_pagamentos(payload: dict[str, Any], total_d: decimal.Decimal, *, exigir_pagamentos: bool) -> dict[str, Any]:
    """Valida formas (Misto), soma suficiente, troco em Dinheiro e cliente obrigatório no Fiado."""
    formas_usadas: list[dict[str, Any]] = []
    soma_pgtos_d = decimal.Decimal("0.00")
    pagamentos_raw = payload.get("pagamentos")
    if pagamentos_raw is not None:
        if not isinstance(pagamentos_raw, list) or not pagamentos_raw:
            raise ValueError("Informe ao menos uma forma de pagamento.")
        for idx, p in enumerate(pagamentos_raw):
            if not isinstance(p, dict):
                raise ValueError(f"Pagamento #{idx + 1} inválido.")
            forma = str(p.get("forma") or "").strip()
            if forma not in FORMAS_PAGAMENTO_PDV:
                raise ValueError(f"Forma de pagamento inválida: {forma}")
            v_raw = p.get("valor")
            if (v_raw is None or str(v_raw).strip() == "") and len(pagamentos_raw) == 1:
                v_d = total_d
            else:
                v_d = parse_decimal(v_raw, f"pagamento({forma})", permitir_zero=False)
            formas_usadas.append({"forma": forma, "valor": float(v_d), "valor_d": v_d})
            soma_pgtos_d += v_d
        if soma_pgtos_d < total_d:
            falta_d = (total_d - soma_pgtos_d).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
            raise ValueError(
                f"O valor total pago (R$ {soma_pgtos_d:.2f}) é insuficiente para cobrir R$ {total_d:.2f}. Faltam R$ {falta_d:.2f}."
            )
    elif exigir_pagamentos:
        raise ValueError("Informe ao menos uma forma de pagamento.")

    has_din = any(f["forma"] == "Dinheiro" for f in formas_usadas)
    outros_d = sum((f["valor_d"] for f in formas_usadas if f["forma"] != "Dinheiro"), decimal.Decimal("0.00"))
    esperado_din_d = max(decimal.Decimal("0.00"), total_d - outros_d)
    troco_d = decimal.Decimal("0.00")
    vr_raw = payload.get("valor_recebido_dinheiro")
    if has_din and vr_raw is not None:
        if isinstance(vr_raw, str) and vr_raw.strip() == "":
            raise ValueError("Informe um valor recebido em dinheiro válido ou envie null.")
        recebido_d = parse_decimal(vr_raw, "valor_recebido_dinheiro", permitir_zero=True)
        if recebido_d < esperado_din_d:
            raise ValueError("Valor recebido em dinheiro menor que o total a pagar em dinheiro.")
        troco_d = (recebido_d - esperado_din_d).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)

    cliente_nome = str(payload.get("cliente") or "Consumidor Final").strip() or "Consumidor Final"
    if any(f["forma"] == "Fiado" for f in formas_usadas) and cliente_nome == "Consumidor Final":
        raise ValueError("Cliente obrigatório para venda fiado.")

    return {"formas_usadas": formas_usadas, "troco_d": troco_d, "cliente_nome": cliente_nome}


def grant_desconto_confere(grant_vinculado: dict[str, Any], resumo: dict[str, Any]) -> bool:
    """O grant já vinculado ao checkout cobre o carrinho/desconto atuais?"""
    return not (
        grant_vinculado.get("hash_carrinho") != resumo["hash_carrinho"]
        or grant_vinculado.get("subtotal") != resumo["subtotal"]
        or resumo["desconto_total_d"] > grant_vinculado.get("desconto_d", decimal.Decimal("0.00"))
    )


def montar_dados_venda(itens_norm: list[dict[str, Any]], formas_usadas: list[dict[str, Any]]) -> dict[str, Any]:
    """Estruturas de itens/pagamentos no formato esperado pelo ``Database`` e pelo cupom."""
    itens_venda = [
        {
            "id": it["id"],
            "nome": it["nome"],
            "qtd": it["qtd"],
            "preco": it["preco"],
            "preco_compra": it["preco_compra"],
            "type": it["type"],
        }
        for it in itens_norm
    ]
    itens_nota = [
        {
            "nome": it["nome"],
            "qtd": it["qtd"],
            "preco": it["preco"],
            "preco_original": it["preco_original"],
            "desconto_item": it["desconto_item"],
        }
        for it in itens_norm
    ]
    formas_db = [{"forma": f["forma"], "valor": f["valor"]} for f in formas_usadas]
    forma_pgto_str = (
        " + ".join(f"{f['forma']} R${f['valor']:.2f}" for f in formas_db)
        if len(formas_db) > 1
        else (formas_db[0]["forma"] if formas_db else "")
    )
    return {"itens_venda": itens_venda, "itens_nota": itens_nota, "formas_db": formas_db, "forma_pgto_str": forma_pgto_str}


def valor_fiado(formas_usadas: list[dict[str, Any]]) -> decimal.Decimal:
    return sum((f["valor_d"] for f in formas_usadas if f["forma"] == "Fiado"), decimal.Decimal("0.00"))


def itens_suspensa_db(itens_norm: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": it["id"],
            "nome": it["nome"],
            "qtd": it["qtd"],
            "preco": it["preco"],
            "preco_original": it["preco_original"],
            "desconto_item": it["desconto_item"],
            "type": it["type"],
        }
        for it in itens_norm
    ]


def decodificar_frame_base64(frame_b64: Any, max_bytes: int) -> bytes:
    """Valida e decodifica o frame (data URL ou base64 puro) da câmera para leitura de código de barras."""
    import base64

    bruto = str(frame_b64 or "").strip()
    if not bruto:
        raise ValueError("Frame de imagem não informado.")
    if bruto.startswith("data:") and "," in bruto:
        bruto = bruto.split(",", 1)[1]
    if len(bruto) > (max_bytes * 4) // 3 + 64:
        raise ValueError("Frame de imagem excede o limite de 200 KB.")
    try:
        raw_bytes = base64.b64decode(bruto, validate=True)
    except Exception as exc:
        raise ValueError("Frame de imagem em base64 inválido.") from exc
    if len(raw_bytes) > max_bytes:
        raise ValueError("Frame de imagem excede o limite de 200 KB.")
    return raw_bytes
