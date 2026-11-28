# -*- coding: utf-8 -*-
"""
Bridge do PDV (#/t/vender — Marco 3 Parte 2).

Regras:
- Operador e loja_id vêm exclusivamente da ``BridgeSession``.
- Dinheiro e quantidades trafegam como texto decimal / ``Decimal``, nunca ``float`` do JS.
- Operações lentas (TEF Point e balança serial) executam no ``JobRunner`` com ``job_progress``.
- ``pdv_iniciar_checkout()`` emite ``checkout_id`` de uso único/idempotente com TTL de 15 min.
- Grants de desconto são amarrados a ``{hash_carrinho, subtotal, desconto}`` calculados no Python.
"""
from __future__ import annotations

import base64
import decimal
import hashlib
import io
import json
import logging
import math
import os
import re
import secrets
import threading
import uuid
import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING, Any, Optional

from bridge import BridgeError
from bridge.caixa_bridge import _fmt_dec, _parse_decimal

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.pdv")

_Q2 = decimal.Decimal("0.01")
_Q3 = decimal.Decimal("0.001")
CHECKOUT_TTL_SEGUNDOS = 900.0  # 15 minutos
MAX_FRAME_BARCODE_BYTES = 204_800  # ~200 KB
FORMAS_PAGAMENTO_PDV = ("Dinheiro", "PIX", "Cartão Débito", "Cartão Crédito", "Fiado")
TEF_ACTIVE_MSG = "Há um pagamento em andamento na maquininha. Cancele ou aguarde."

_RE_VIEWBOX = re.compile(r"^[\d.\s]+$")
_RE_PATH_D = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9.,\s-]+$")


def _parse_qtd_decimal(val: Any) -> decimal.Decimal:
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


def _qtd_para_db(qtd_d: decimal.Decimal) -> int | float:
    if qtd_d == qtd_d.to_integral_value():
        return int(qtd_d)
    return float(qtd_d)


def _gerar_qr_svg_sanitizado(payload_pix: str) -> str:
    """Gera QR Code em SVG puro em Python contendo apenas viewBox e <path> validados."""
    import qrcode
    import qrcode.image.svg

    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(payload_pix)
    qr.make(fit=True)
    img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)

    root = ET.fromstring(buf.getvalue().decode("utf-8"))
    viewbox = str(root.attrib.get("viewBox") or "0 0 100 100").strip()
    if not _RE_VIEWBOX.match(viewbox):
        viewbox = "0 0 100 100"

    paths: list[str] = []
    for elem in root.iter():
        if elem.tag.split("}")[-1] == "path":
            d_attr = str(elem.attrib.get("d") or "").strip()
            if d_attr and _RE_PATH_D.match(d_attr):
                paths.append(f'<path d="{d_attr}" fill="currentColor"/>')
    if not paths:
        raise ValueError("Não foi possível gerar o QR Code SVG.")
    return f'<svg viewBox="{viewbox}" role="img" aria-label="QR Code PIX">{"".join(paths)}</svg>'


class PdvBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root
        self._lock = threading.RLock()
        self._checkouts: dict[str, dict[str, Any]] = {}
        self._tef_ativos: dict[str, dict[str, Any]] = {}
        self._tef_iniciando: set[int] = set()
        self._ultimo_cupom: Optional[dict[str, Any]] = None

    # ------------------------------------------------------------------
    # Resolução preguiçosa (ou injetada nos testes) dos serviços auxiliares
    # ------------------------------------------------------------------
    def _mp_service(self):
        if getattr(self._root, "_mp_service_custom", None) is not None:
            return self._root._mp_service_custom
        from services.mercadopago_service import get_mercadopago_service

        return get_mercadopago_service()

    def _outbox_service(self):
        if getattr(self._root, "_outbox_service_custom", None) is not None:
            ob = self._root._outbox_service_custom
            if getattr(ob, "_mp_service_getter", None) is None:
                ob._mp_service_getter = self._mp_service
            return ob
        from services.outbox_service import OutboxService

        return OutboxService(self._root._db, mp_service_getter=self._mp_service)

    def _fiscal_service(self):
        if getattr(self._root, "_fiscal_service_custom", None) is not None:
            return self._root._fiscal_service_custom
        from services.fiscal_service import FiscalService

        return FiscalService(self._root._db, outbox_service=self._outbox_service())

    def _hardware_service(self):
        if getattr(self._root, "_hardware_service_custom", None) is not None:
            return self._root._hardware_service_custom
        from services.hardware_service import HardwareService

        return HardwareService()

    def _impressao_service(self, user: dict):
        from services.impressao_service import ImpressaoService

        if getattr(self._root, "_printer_factory_custom", None) is not None:
            pf = self._root._printer_factory_custom
        else:
            from printer import get_printer

            pf = get_printer
        return ImpressaoService(self._root._db, printer_factory=pf, operador=user)

    def _printer(self):
        if getattr(self._root, "_printer_factory_custom", None) is not None:
            return self._root._printer_factory_custom()
        from printer import get_printer

        return get_printer()

    # ------------------------------------------------------------------
    # Controle de sessão / caixa / TEF ativo / checkout
    # ------------------------------------------------------------------
    def tem_tef_ativo(self) -> bool:
        with self._lock:
            if self._tef_iniciando:
                return True
            return any(not bool(t.get("done")) for t in self._tef_ativos.values())

    def limpar_estado_sessao(self) -> None:
        """Limpa checkouts efêmeros e último cupom da memória ao sair ou trocar de loja."""
        with self._lock:
            self._checkouts.clear()
            self._ultimo_cupom = None

    def _caixa_aberto_da_loja(self, user: dict, loja_id: int) -> dict | None:
        uid = int(user.get("id") or 1)
        db = self._root._db
        cx = db.caixa_aberto(usuario_id=uid, loja_id=loja_id)
        if not cx:
            cx = db.caixa_aberto(loja_id=loja_id)
        if not cx:
            return None
        return {
            "id": int(cx["id"]),
            "data_abertura": str(cx.get("data_abertura") or ""),
            "valor_abertura": _fmt_dec(cx.get("valor_abertura")),
            "loja_id": int(cx.get("loja_id") or loja_id),
        }

    def _limpar_checkouts_expirados(self, agora: float) -> None:
        expirados = [
            cid
            for cid, ch in self._checkouts.items()
            if not ch.get("processando") and agora > float(ch.get("expira_em") or 0.0)
        ]
        for cid in expirados:
            self._checkouts.pop(cid, None)

    def _obter_checkout_valido(self, checkout_id: Any, user: dict, loja_id: int) -> dict[str, Any]:
        cid = str(checkout_id or "").strip()
        if not cid:
            raise ValueError("Checkout inválido. Inicie um novo checkout.")
        agora = float(self._root._session._clock())
        with self._lock:
            self._limpar_checkouts_expirados(agora)
            ch = self._checkouts.get(cid)
            if ch is None:
                raise ValueError("Checkout inválido ou expirado.")
            if int(ch["usuario_id"]) != int(user.get("id") or 1) or int(ch["loja_id"]) != int(loja_id):
                raise PermissionError("Checkout pertence a outra sessão ou loja.")
            if not ch.get("processando") and agora > float(ch.get("expira_em") or 0.0):
                self._checkouts.pop(cid, None)
                raise ValueError("Checkout expirado. Inicie um novo checkout.")
            return ch

    @staticmethod
    def _normalizar_itens(itens: Any) -> list[dict[str, Any]]:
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
            qtd_d = _parse_qtd_decimal(raw.get("qtd", raw.get("quantidade")))
            preco_d = _parse_decimal(raw.get("preco", raw.get("preco_unitario")), f"preco({nome})", permitir_zero=False)
            p_orig_raw = raw.get("preco_original")
            preco_orig_d = (
                _parse_decimal(p_orig_raw, f"preco_original({nome})", permitir_zero=False)
                if p_orig_raw is not None and str(p_orig_raw).strip() != ""
                else preco_d
            )
            custo_raw = raw.get("preco_compra", raw.get("preco_custo", "0.00"))
            custo_d = (
                _parse_decimal(custo_raw, f"preco_compra({nome})", permitir_zero=True)
                if custo_raw is not None and str(custo_raw).strip() != ""
                else decimal.Decimal("0.00")
            )
            norm.append(
                {
                    "id": id_int,
                    "type": tipo,
                    "nome": nome,
                    "qtd_d": qtd_d,
                    "qtd": _qtd_para_db(qtd_d),
                    "preco_d": preco_d,
                    "preco": float(preco_d),
                    "preco_orig_d": max(preco_orig_d, preco_d),
                    "preco_original": float(max(preco_orig_d, preco_d)),
                    "desconto_item": float(max(decimal.Decimal("0.00"), preco_orig_d - preco_d)),
                    "preco_compra": float(custo_d),
                }
            )
        return norm

    @staticmethod
    def _calcular_resumo_itens(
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
        desc_in_d = _parse_decimal(desc_in_raw, "desconto", permitir_zero=True)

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

    def _limite_desconto_pct(self) -> decimal.Decimal:
        cfg = self._root._db.get_config_nota() or {}
        raw = cfg.get("desconto_max_sem_senha")
        if raw is None or str(raw).strip() == "":
            return decimal.Decimal("10.00")
        try:
            d = decimal.Decimal(str(raw)).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
            return d if d.is_finite() and d >= decimal.Decimal("0.00") else decimal.Decimal("10.00")
        except (decimal.InvalidOperation, ValueError):
            return decimal.Decimal("10.00")

    def _isento_supervisor(self, user: dict) -> bool:
        from bridge import PERFIS_MULTI_LOJA

        return str(user.get("perfil") or "") in PERFIS_MULTI_LOJA

    # ------------------------------------------------------------------
    # Auxiliares e catálogo
    # ------------------------------------------------------------------
    def pdv_carregar_auxiliares(self) -> dict:
        from services.auth_service import AuthService

        session = self._root._session
        user = session.require_user()
        uid = int(user.get("id") or 1)
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        db = self._root._db

        caixa = self._caixa_aberto_da_loja(user, loja_id)
        pode_abrir_caixa = AuthService(db, self._root._config).tem_permissao(user, "caixa")

        clientes = [{"id": None, "nome": "Consumidor Final", "contato": ""}]
        try:
            df_c = db.listar_clientes()
            if df_c is not None and not df_c.empty:
                for _, r in df_c.iterrows():
                    nome = str(r.get("nome") or "").strip()
                    if nome and nome != "Consumidor Final":
                        clientes.append(
                            {
                                "id": int(r["id"]) if r.get("id") is not None else None,
                                "nome": nome,
                                "contato": str(r.get("contato") or "").strip(),
                            }
                        )
        except Exception:
            logger.debug("Falha ao listar clientes no PDV.", exc_info=True)

        vendedores = [""]
        try:
            df_v = db.listar_vendedores(loja_id=loja_id)
            if df_v is not None and not df_v.empty:
                vendedores.extend(str(x) for x in df_v["nome"].tolist() if str(x or "").strip())
        except Exception:
            logger.debug("Falha ao listar vendedores no PDV.", exc_info=True)

        try:
            turno = str(db.vendedor_no_turno(loja_id=loja_id) or "")
        except Exception:
            turno = ""

        cfg_nota = db.get_config_nota() or {}
        mp = self._mp_service()
        device_id = str(cfg_nota.get("mp_point_device_id") or "").strip()
        chave_pix = str(cfg_nota.get("chave_pix") or cfg_nota.get("pix_key") or "").strip()
        nfce_ok = bool(cfg_nota.get("token_api") or getattr(self._root, "_fiscal_service_custom", None) is not None)

        rascunho = None
        try:
            rasc = db.obter_rascunho_pdv(uid)
            if isinstance(rasc, dict) and rasc.get("itens"):
                rascunho = rasc
        except Exception:
            logger.debug("Falha ao ler rascunho PDV.", exc_info=True)

        suspensas_count = 0
        try:
            df_s = db.listar_vendas_suspensas(status="Ativa")
            if df_s is not None and not df_s.empty:
                if "loja_id" in df_s.columns:
                    df_s = df_s[df_s["loja_id"].isna() | (df_s["loja_id"] == loja_id)]
                suspensas_count = int(len(df_s))
        except Exception:
            logger.debug("Falha ao contar vendas suspensas.", exc_info=True)

        return {
            "caixa_aberto": caixa is not None,
            "caixa": caixa,
            "pode_abrir_caixa": pode_abrir_caixa,
            "clientes": clientes,
            "vendedores": vendedores,
            "vendedor_turno": turno,
            "formas_pagamento": list(FORMAS_PAGAMENTO_PDV),
            "config_pdv": {
                "desconto_max_sem_senha": _fmt_dec(cfg_nota.get("desconto_max_sem_senha", 10.0) or 10.0),
                "emitir_nfce_automatico": bool(cfg_nota.get("emitir_nfce_automatico", 0)),
                "nfce_configurada": nfce_ok,
                "tef_configurado": bool(device_id and mp.esta_configurado()),
                "tef_timeout_seconds": str(self._timeout_tef_config()),
                "mp_point_device_id": device_id,
                "pix_estatico_configurado": bool(chave_pix),
                "imprimir_direto": bool(cfg_nota.get("imprimir_direto", 0)),
            },
            "rascunho": rascunho,
            "suspensas_count": suspensas_count,
            "ultimo_cupom_disponivel": self._ultimo_cupom is not None,
            "isento_supervisor": self._isento_supervisor(user),
            "loja_id": loja_id,
        }

    def pdv_buscar_produtos(self, termo: str = "", limite: Any = 50) -> dict:
        from services.venda_service import parse_scan_input

        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)

        try:
            lim = max(1, min(50, int(limite or 50)))
        except (TypeError, ValueError):
            lim = 50

        bruto = str(termo or "").strip()
        qtd_detectada = "1"
        mult_exp = False
        busca_limpa = bruto

        if bruto and "*" in bruto:
            qtd_parsed, cod_limpo, mult_exp = parse_scan_input(bruto)
            qtd_detectada = str(qtd_parsed)
            busca_limpa = cod_limpo

        busca_low = busca_limpa.lower()
        db = self._root._db
        itens: list[dict[str, Any]] = []

        df_p = db.listar_produtos(loja_id=loja_id)
        if df_p is not None and not df_p.empty:
            # Match exato de código de barras sobe primeiro
            exatos: list[dict[str, Any]] = []
            parciais: list[dict[str, Any]] = []
            for _, r in df_p.iterrows():
                nome = str(r.get("nome") or "").strip()
                cod = str(r.get("codigo_barras") or "").strip()
                cat = str(r.get("categoria") or "").strip()
                unid = str(r.get("unidade_medida") or "un").strip() or "un"
                est = r.get("quantidade", 0)
                reg = {
                    "id": int(r["id"]),
                    "type": "produto",
                    "nome": nome,
                    "codigo_barras": cod,
                    "categoria": cat,
                    "unidade_medida": unid,
                    "preco": _fmt_dec(r.get("preco_venda", 0)),
                    "preco_compra": _fmt_dec(r.get("preco_compra", 0)),
                    "estoque": str(est if est is not None else 0),
                    "preco_por_peso": bool(r.get("preco_por_peso", 0)),
                }
                if not busca_low:
                    parciais.append(reg)
                elif cod and cod.lower() == busca_low:
                    exatos.append(reg)
                elif busca_low in f"{nome} {cod} {cat}".lower():
                    parciais.append(reg)
            itens.extend(exatos + parciais)

        if len(itens) < lim:
            try:
                df_k = db.listar_kits(loja_id=loja_id)
                if df_k is not None and not df_k.empty:
                    for _, r in df_k.iterrows():
                        nome = str(r.get("nome") or "").strip()
                        if busca_low and busca_low not in f"{nome} kit".lower():
                            continue
                        itens.append(
                            {
                                "id": int(r["id"]),
                                "type": "kit",
                                "nome": nome,
                                "codigo_barras": "",
                                "categoria": "Kit",
                                "unidade_medida": "kit",
                                "preco": _fmt_dec(r.get("preco_venda", 0)),
                                "preco_compra": "0.00",
                                "estoque": str(db.verificar_disponibilidade_kit(int(r["id"]))),
                                "preco_por_peso": False,
                            }
                        )
            except Exception:
                logger.debug("Falha ao listar kits no PDV.", exc_info=True)

        return {
            "itens": itens[:lim],
            "quantidade_detectada": qtd_detectada,
            "multiplicador_explicito": mult_exp,
            "termo_busca": busca_limpa,
            "loja_id": loja_id,
        }

    def pdv_calcular_totais(
        self,
        itens: Any,
        desconto: Any = "0.00",
        tipo_desconto: str = "R$",
        pagamentos: Any = None,
    ) -> dict:
        session = self._root._session
        session.require_user()
        itens_norm = self._normalizar_itens(itens)
        res = self._calcular_resumo_itens(
            itens_norm, desconto_raw=desconto, tipo_desconto=tipo_desconto, limite_desc_pct=self._limite_desconto_pct()
        )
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
                soma_d += _parse_decimal(v_raw, f"pagamento({p.get('forma') or idx + 1})", permitir_zero=True)
            falta_d = max(decimal.Decimal("0.00"), res["total_d"] - soma_d).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)
            out["soma_pagamentos"] = str(soma_d.quantize(_Q2, rounding=decimal.ROUND_HALF_UP))
            out["falta_pagar"] = str(falta_d)
            out["pagamentos_suficientes"] = soma_d >= res["total_d"] and soma_d > decimal.Decimal("0.00")
        return out

    def pdv_remover_item(
        self,
        itens: Any,
        indice: Any,
        grant_id: Any = None,
        checkout_id: Any = None,
    ) -> dict:
        """Remove item do carrinho exigindo autorização de supervisor (salvo gerente/admin)."""
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        itens_norm = self._normalizar_itens(itens)

        if isinstance(indice, bool):
            raise ValueError("Índice do item inválido.")
        try:
            idx = int(indice)
        except (TypeError, ValueError):
            raise ValueError("Índice do item inválido.") from None
        if idx < 0 or idx >= len(itens_norm):
            raise ValueError("Índice do item fora do carrinho.")

        alvo = itens_norm[idx]
        resumo_antes = self._calcular_resumo_itens(
            itens_norm,
            desconto_raw="0.00",
            tipo_desconto="R$",
            limite_desc_pct=self._limite_desconto_pct(),
        )
        checkout_ou_hash = str(checkout_id or "").strip() or resumo_antes["hash_carrinho"]

        auth_info = session.consumir_grant(
            "remover_item",
            grant_id=grant_id,
            contexto={
                "checkout_ou_hash": checkout_ou_hash,
                "item_id": int(alvo["id"]),
                "qtd": str(alvo["qtd_d"]),
            },
        )
        try:
            self._root._db.registrar_alteracao(
                "PDV Remover Item",
                f"Operador {user.get('nome') or user.get('id')} removeu '{alvo['nome']}' x{alvo['qtd_d']}",
                usuario_id=int(user.get("id") or 1),
                entidade="pdv",
                depois={
                    "item_id": int(alvo["id"]),
                    "nome": alvo["nome"],
                    "qtd": str(alvo["qtd_d"]),
                    "checkout_ou_hash": checkout_ou_hash,
                    "supervisor": auth_info.get("supervisor_nome"),
                },
                loja_id=loja_id,
            )
        except Exception:
            logger.debug("Falha ao registrar auditoria de remoção de item.", exc_info=True)

        nova_lista = [it for i, it in enumerate(itens) if i != idx]
        return {
            "itens": nova_lista,
            "removido": {
                "id": int(alvo["id"]),
                "nome": alvo["nome"],
                "qtd": str(alvo["qtd_d"]),
            },
            "autorizado_por": auth_info,
        }

    # ------------------------------------------------------------------
    # Checkout idempotente, TEF Point em JobRunner e PIX SVG
    # ------------------------------------------------------------------
    def _timeout_tef_config(self) -> float:
        """Lê o timeout do TEF na configuração e limita estritamente entre 5s e 180s."""
        cfg = self._root._db.get_config_nota() or {}
        raw = cfg.get("tef_timeout_seconds", 120.0)
        if raw is None or isinstance(raw, bool):
            return 120.0
        try:
            val = float(raw)
        except (TypeError, ValueError):
            return 120.0
        if not math.isfinite(val):
            return 120.0
        return min(180.0, max(5.0, val))

    @staticmethod
    def _normalizar_poll_interval(poll_interval: Any) -> float:
        try:
            val = float(poll_interval if poll_interval is not None else 1.0)
        except (TypeError, ValueError):
            return 1.0
        if not math.isfinite(val):
            return 1.0
        return min(5.0, max(0.02, val))

    def _preparar_e_validar_venda(
        self,
        ch: dict[str, Any],
        payload: dict[str, Any],
        user: dict[str, Any],
        loja_id: int,
        *,
        exigir_pagamentos: bool,
        vincular_grant_ao_checkout: bool,
    ) -> dict[str, Any]:
        """Valida caixa, itens, estoque, pagamentos, Fiado e grant de desconto."""
        session = self._root._session
        uid = int(user.get("id") or 1)
        db = self._root._db

        if not self._caixa_aberto_da_loja(user, loja_id):
            raise ValueError("Abra o caixa para vender.")

        itens_norm = self._normalizar_itens(payload.get("itens"))
        resumo = self._calcular_resumo_itens(
            itens_norm,
            desconto_raw=payload.get("desconto", "0.00"),
            tipo_desconto=payload.get("tipo_desconto", "R$"),
            limite_desc_pct=self._limite_desconto_pct(),
        )
        total_d = resumo["total_d"]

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
                    v_d = _parse_decimal(v_raw, f"pagamento({forma})", permitir_zero=False)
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
            recebido_d = _parse_decimal(vr_raw, "valor_recebido_dinheiro", permitir_zero=True)
            if recebido_d < esperado_din_d:
                raise ValueError("Valor recebido em dinheiro menor que o total a pagar em dinheiro.")
            troco_d = (recebido_d - esperado_din_d).quantize(_Q2, rounding=decimal.ROUND_HALF_UP)

        cliente_nome = str(payload.get("cliente") or "Consumidor Final").strip() or "Consumidor Final"
        if any(f["forma"] == "Fiado" for f in formas_usadas) and cliente_nome == "Consumidor Final":
            raise ValueError("Cliente obrigatório para venda fiado.")

        # Desconto acima do limite -> grant amarrado ao hash + subtotal + desconto (e persistido no checkout durante TEF)
        if resumo["exige_supervisor_desconto"]:
            with self._lock:
                grant_vinculado = dict(ch.get("grant_desconto") or {}) if ch.get("grant_desconto") else None
            if grant_vinculado:
                if (
                    grant_vinculado.get("hash_carrinho") != resumo["hash_carrinho"]
                    or grant_vinculado.get("subtotal") != resumo["subtotal"]
                    or resumo["desconto_total_d"] > grant_vinculado.get("desconto_d", decimal.Decimal("0.00"))
                ):
                    raise PermissionError("Carrinho ou desconto alterado após autorização de supervisor.")
            else:
                auth_info = session.consumir_grant(
                    "desconto",
                    grant_id=payload.get("grant_desconto_id"),
                    contexto={
                        "hash_carrinho": resumo["hash_carrinho"],
                        "subtotal": resumo["subtotal"],
                        "desconto": resumo["desconto_total"],
                    },
                )
                if vincular_grant_ao_checkout:
                    with self._lock:
                        ch["grant_desconto"] = {
                            "hash_carrinho": resumo["hash_carrinho"],
                            "subtotal": resumo["subtotal"],
                            "desconto_d": resumo["desconto_total_d"],
                            "auth_info": auth_info,
                        }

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

        # Pré-validação antes de cobrar/gravar (bloqueia falta de estoque)
        ok_pre, pre_res = db.validar_pre_venda(
            itens_venda,
            desconto=float(resumo["desconto_geral_d"]),
            usuario_id=uid,
            loja_id=loja_id,
            cliente=cliente_nome,
            formas_usadas=formas_db or [{"forma": "Cartão Crédito", "valor": float(total_d)}],
        )
        if not ok_pre:
            raise ValueError(str(pre_res))

        fiado_info = None
        if any(f["forma"] == "Fiado" for f in formas_db):
            with db._lock:
                row_c = db.conn.execute("SELECT id FROM clientes WHERE nome = ? LIMIT 1", (cliente_nome,)).fetchone()
            if not row_c:
                raise ValueError(f"Cliente '{cliente_nome}' não encontrado para venda fiado.")
            valor_fiado_d = sum((f["valor_d"] for f in formas_usadas if f["forma"] == "Fiado"), decimal.Decimal("0.00"))
            fiado_info = {
                "cliente_id": int(row_c[0]),
                "valor": float(valor_fiado_d),
                "descricao": str(payload.get("observacao") or "").strip() or f"Venda PDV ({len(itens_venda)} itens)",
            }

        return {
            "itens_norm": itens_norm,
            "resumo": resumo,
            "total_d": total_d,
            "troco_d": troco_d,
            "formas_usadas": formas_usadas,
            "formas_db": formas_db,
            "forma_pgto_str": forma_pgto_str,
            "itens_venda": itens_venda,
            "itens_nota": itens_nota,
            "cliente_nome": cliente_nome,
            "fiado_info": fiado_info,
        }

    def pdv_iniciar_checkout(self) -> dict:
        session = self._root._session
        user = session.require_user()
        uid = int(user.get("id") or 1)
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        agora = float(session._clock())
        cid = secrets.token_urlsafe(16)
        tx_id = uuid.uuid4().hex[:12]

        with self._lock:
            self._limpar_checkouts_expirados(agora)
            self._checkouts[cid] = {
                "checkout_id": cid,
                "transacao_id": tx_id,
                "usuario_id": uid,
                "loja_id": loja_id,
                "criado_em": agora,
                "expira_em": agora + CHECKOUT_TTL_SEGUNDOS,
                "finalizado": False,
                "invalidado": False,
                "processando": False,
                "resultado": None,
                "tef_aprovados": [],
                "grant_desconto": None,
            }
        return {"checkout_id": cid, "expira_em_segundos": int(CHECKOUT_TTL_SEGUNDOS)}

    def pdv_iniciar_tef_point(
        self,
        checkout_id: Any,
        valor: Any,
        tipo_cartao: str = "credit_card",
        parcelas: Any = 1,
        poll_interval: Any = 1.0,
        timeout_seconds: Any = None,
        dados_venda: Any = None,
    ) -> dict:
        del timeout_seconds  # Timeout vem exclusivamente da configuração do servidor (5..180s)
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        uid = int(user.get("id") or 1)
        ch = self._obter_checkout_valido(checkout_id, user, loja_id)
        if ch.get("invalidado"):
            raise ValueError("Checkout invalidado após estorno. Inicie um novo checkout.")
        if ch.get("finalizado"):
            raise ValueError("Este checkout já foi finalizado.")

        val_d = _parse_decimal(valor, "valor", permitir_zero=False)
        try:
            parc_i = max(1, min(12, int(parcelas or 1)))
        except (TypeError, ValueError):
            raise ValueError("Número de parcelas inválido.") from None

        if dados_venda is not None:
            if not isinstance(dados_venda, dict):
                raise ValueError("Dados da venda inválidos para cobrança TEF.")
            self._preparar_e_validar_venda(
                ch,
                dados_venda,
                user,
                loja_id,
                exigir_pagamentos=False,
                vincular_grant_ao_checkout=True,
            )
        elif not self._caixa_aberto_da_loja(user, loja_id):
            raise ValueError("Abra o caixa para vender.")

        cfg = self._root._db.get_config_nota() or {}
        device_id = str(cfg.get("mp_point_device_id") or "").strip()
        if not device_id:
            raise ValueError("Maquininha Point não configurada nesta loja.")
        mp_srv = self._mp_service()
        if not mp_srv.esta_configurado():
            raise ValueError("Mercado Pago não configurado nesta loja.")

        tipo_pt = "debit_card" if "deb" in str(tipo_cartao or "").lower() else "credit_card"
        tx_id = f"{ch['transacao_id']}-{len(ch['tef_aprovados']) + 1}"
        poll_s = self._normalizar_poll_interval(poll_interval)
        timeout_s = self._timeout_tef_config()

        cancel_evt = threading.Event()
        token_ini = id(cancel_evt)
        tef_state: dict[str, Any] = {
            "checkout_id": ch["checkout_id"],
            "device_id": device_id,
            "intent_id": "",
            "cancel_evt": cancel_evt,
            "done": False,
            "job_id": None,
        }

        def _reconciliar_apos_cancelamento(intent_id: str, motivo: str) -> dict:
            try:
                res_canc = mp_srv.cancelar_intencao_point(device_id, intent_id)
            except Exception as exc_c:
                logger.warning("Exceção ao cancelar intenção Point %s: %s", intent_id, exc_c)
                res_canc = {"sucesso": False, "cancelado": False, "erro": str(exc_c)}

            if not (isinstance(res_canc, dict) and res_canc.get("sucesso") and res_canc.get("cancelado")):
                try:
                    st_ult = mp_srv.consultar_intencao_point(intent_id)
                except Exception:
                    logger.warning("Falha na consulta final da intenção %s pós-cancelamento.", intent_id, exc_info=True)
                    st_ult = {}
                if isinstance(st_ult, dict) and st_ult.get("finalizado") and st_ult.get("aprovado"):
                    pid_ult = str(st_ult.get("payment_id") or "").strip()
                    nsu_ult = str(st_ult.get("nsu") or pid_ult or intent_id).strip()
                    pg_ult = {
                        "payment_id": pid_ult,
                        "nsu": nsu_ult,
                        "tipo": "point",
                        "external_reference": ch["transacao_id"],
                        "status": "approved",
                        "valor": float(st_ult.get("valor") or val_d),
                        "point_intent_id": intent_id,
                        "device_id": device_id,
                        "payload": st_ult,
                    }
                    with self._lock:
                        ch["invalidado"] = True
                        ch["tef_aprovados"] = []
                    msg_est = self._estornar_tef_aprovados(
                        [pg_ult], ch["transacao_id"], f"{motivo} (aprovada durante cancelamento)", uid, loja_id=loja_id
                    )
                    return {
                        "aprovado": False,
                        "cancelado": True,
                        "estornado_tardio": True,
                        "intent_id": intent_id,
                        "mensagem": msg_est,
                    }
            return {"aprovado": False, "cancelado": True, "intent_id": intent_id, "mensagem": motivo}

        def _worker(ctx) -> dict:
            try:
                if cancel_evt.is_set() or ctx.cancel_event.is_set():
                    ctx.emit_progress({"checkout_id": ch["checkout_id"], "estado": "cancelado", "mensagem": "Cobrança cancelada."})
                    return {"aprovado": False, "cancelado": True, "mensagem": "Cobrança cancelada."}

                ctx.emit_progress(
                    {
                        "checkout_id": ch["checkout_id"],
                        "estado": "aguardando",
                        "mensagem": f"Enviando R$ {val_d:.2f} para a maquininha...",
                        "valor": str(val_d),
                    }
                )
                criada = mp_srv.criar_intencao_point(
                    device_id=device_id,
                    valor=float(val_d),
                    tipo_cartao=tipo_pt,
                    parcelas=parc_i,
                    id_venda=tx_id,
                    descricao=f"PDV Estoke #{ch['transacao_id']}",
                )
                if not criada.get("sucesso") or not criada.get("intent_id"):
                    erro_msg = str(criada.get("erro") or "Falha ao enviar cobrança para a maquininha.")
                    ctx.emit_progress({"checkout_id": ch["checkout_id"], "estado": "recusado", "mensagem": erro_msg})
                    return {"aprovado": False, "recusado": True, "mensagem": erro_msg}

                intent_id = str(criada["intent_id"])
                tef_state["intent_id"] = intent_id
                ctx.emit_progress(
                    {
                        "checkout_id": ch["checkout_id"],
                        "estado": "processando",
                        "intent_id": intent_id,
                        "mensagem": "Aguardando cartão na maquininha...",
                        "valor": str(val_d),
                    }
                )

                clock = session._clock
                inicio = float(clock())
                while True:
                    if cancel_evt.is_set() or ctx.cancel_event.is_set():
                        out = _reconciliar_apos_cancelamento(intent_id, "Cobrança cancelada na maquininha.")
                        ctx.emit_progress({"checkout_id": ch["checkout_id"], "estado": "cancelado", "intent_id": intent_id, "mensagem": out["mensagem"]})
                        return out

                    if float(clock()) - inicio >= timeout_s:
                        msg_to = f"Tempo limite ({int(timeout_s)}s) excedido na maquininha."
                        out = _reconciliar_apos_cancelamento(intent_id, msg_to)
                        out["timeout"] = True
                        ctx.emit_progress({"checkout_id": ch["checkout_id"], "estado": "cancelado", "intent_id": intent_id, "mensagem": out["mensagem"]})
                        return out

                    st = mp_srv.consultar_intencao_point(intent_id)
                    if st.get("finalizado"):
                        if st.get("aprovado"):
                            pid = str(st.get("payment_id") or "").strip()
                            nsu = str(st.get("nsu") or pid or intent_id).strip()
                            with self._lock:
                                ch["tef_aprovados"].append(
                                    {
                                        "payment_id": pid,
                                        "nsu": nsu,
                                        "tipo": "point",
                                        "external_reference": ch["transacao_id"],
                                        "status": "approved",
                                        "valor": float(val_d),
                                        "point_intent_id": intent_id,
                                        "device_id": device_id,
                                        "payload": st,
                                    }
                                )
                            ctx.emit_progress(
                                {
                                    "checkout_id": ch["checkout_id"],
                                    "estado": "aprovado",
                                    "intent_id": intent_id,
                                    "payment_id": pid,
                                    "nsu": nsu,
                                    "valor": str(val_d),
                                    "mensagem": "Pagamento aprovado na maquininha.",
                                }
                            )
                            return {
                                "aprovado": True,
                                "intent_id": intent_id,
                                "payment_id": pid,
                                "nsu": nsu,
                                "valor": str(val_d),
                            }
                        canc = bool(st.get("cancelado"))
                        msg_falha = str(st.get("erro") or "Pagamento recusado na maquininha.")
                        ctx.emit_progress(
                            {
                                "checkout_id": ch["checkout_id"],
                                "estado": "cancelado" if canc else "recusado",
                                "intent_id": intent_id,
                                "mensagem": msg_falha,
                            }
                        )
                        return {
                            "aprovado": False,
                            "recusado": not canc,
                            "cancelado": canc,
                            "intent_id": intent_id,
                            "mensagem": msg_falha,
                        }

                    ctx.emit_progress(
                        {
                            "checkout_id": ch["checkout_id"],
                            "estado": "processando",
                            "intent_id": intent_id,
                            "mensagem": f"Maquininha: {st.get('state') or 'AGUARDANDO'}",
                        }
                    )
                    if cancel_evt.wait(timeout=poll_s) or ctx.cancel_event.is_set():
                        out = _reconciliar_apos_cancelamento(intent_id, "Cobrança cancelada na maquininha.")
                        ctx.emit_progress({"checkout_id": ch["checkout_id"], "estado": "cancelado", "intent_id": intent_id, "mensagem": out["mensagem"]})
                        return out
            finally:
                with self._lock:
                    tef_state["done"] = True
                    self._tef_iniciando.discard(token_ini)
                    if tef_state.get("job_id"):
                        self._tef_ativos.pop(tef_state["job_id"], None)

        with self._lock:
            self._tef_iniciando.add(token_ini)
        try:
            job_id = self._root._jobs.iniciar("pdv_tef_point", _worker, pass_context=True)
        except Exception:
            with self._lock:
                self._tef_iniciando.discard(token_ini)
            raise

        with self._lock:
            tef_state["job_id"] = job_id
            if not tef_state["done"]:
                self._tef_ativos[job_id] = tef_state
            self._tef_iniciando.discard(token_ini)

        return {"job_id": job_id, "checkout_id": ch["checkout_id"]}

    def pdv_cancelar_tef_point(self, job_id: Any) -> dict:
        self._root._session.require_user()
        jid = str(job_id or "").strip()
        if not jid:
            raise ValueError("Informe o identificador da cobrança na maquininha.")
        with self._lock:
            tef = self._tef_ativos.get(jid)
        if not tef or tef.get("done"):
            return {"job_id": jid, "cancelamento_solicitado": False}
        tef["cancel_evt"].set()
        intent_id = str(tef.get("intent_id") or "").strip()
        device_id = str(tef.get("device_id") or "").strip()
        if intent_id and device_id:
            try:
                self._mp_service().cancelar_intencao_point(device_id, intent_id)
            except Exception:
                logger.debug("Falha ao enviar DELETE imediato de cancelamento Point.", exc_info=True)
        return {"job_id": jid, "cancelamento_solicitado": True}

    def pdv_gerar_pix_pdv(self, checkout_id: Any, valor: Any, cliente_nome: str = "Consumidor Final") -> dict:
        from printer import gerar_payload_pix

        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        ch = self._obter_checkout_valido(checkout_id, user, loja_id)
        val_d = _parse_decimal(valor, "valor", permitir_zero=False)

        cfg = self._root._db.get_config_nota() or {}
        mp_srv = self._mp_service()

        if mp_srv.esta_configurado():
            res = mp_srv.criar_cobranca_pix(
                valor=float(val_d),
                descricao=f"Venda PDV #{ch['transacao_id']}",
                cliente_nome=str(cliente_nome or "Consumidor Final"),
                id_venda=ch["transacao_id"],
            )
            if res.get("sucesso") and res.get("qr_code"):
                copia = str(res["qr_code"])
                return {
                    "checkout_id": ch["checkout_id"],
                    "modo": "dinamico",
                    "copia_e_cola": copia,
                    "qr_svg": _gerar_qr_svg_sanitizado(copia),
                    "payment_id": str(res.get("payment_id") or ""),
                    "valor": str(val_d),
                    "aviso": "",
                }

        chave = str(cfg.get("chave_pix") or cfg.get("pix_key") or "").strip()
        if not chave:
            raise ValueError("Mercado Pago offline e nenhuma chave PIX estática configurada.")
        recebedor = str(cfg.get("pix_recebedor") or cfg.get("empresa_nome") or "ESTOKE AO CUBO").strip() or "ESTOKE AO CUBO"
        cidade = str(cfg.get("pix_cidade") or "BRASIL").strip() or "BRASIL"
        copia_est = gerar_payload_pix(
            chave=chave,
            valor=float(val_d),
            nome_recebedor=recebedor,
            cidade_recebedor=cidade,
            txid=ch["transacao_id"][:25],
        )
        return {
            "checkout_id": ch["checkout_id"],
            "modo": "estatico_fallback",
            "copia_e_cola": copia_est,
            "qr_svg": _gerar_qr_svg_sanitizado(copia_est),
            "payment_id": "",
            "valor": str(val_d),
            "aviso": "Mercado Pago offline — QR PIX estático com valor gerado.",
        }

    # ------------------------------------------------------------------
    # Finalização da venda (com idempotência, estorno TEF, NFC-e e cupom)
    # ------------------------------------------------------------------
    def _estornar_tef_aprovados(
        self,
        tef_aprovados: list[dict[str, Any]],
        tx_id: str,
        erro_banco: str,
        user_id: int,
        loja_id: Optional[int] = None,
    ) -> str:
        db = self._root._db
        mp_srv = self._mp_service()
        estornados = []
        pendencias = []
        pend_evento: list[dict[str, Any]] = []

        for idx, pg in enumerate(tef_aprovados):
            pid = str(pg.get("payment_id") or "").strip()
            intent_id = str(pg.get("point_intent_id") or pg.get("intent_id") or "").strip()
            nsu = str(pg.get("nsu") or pid or intent_id or "SEM_NSU").strip()
            valor_f = float(pg.get("valor") or 0.0)
            device_id = str(pg.get("device_id") or "").strip()
            mp_key = pid or intent_id or f"sem_id:{tx_id}:{idx}"

            res_est = {"sucesso": False, "erro": "payment_id ausente para estorno."}
            if pid and mp_srv is not None and hasattr(mp_srv, "estornar_pagamento"):
                try:
                    res_est = mp_srv.estornar_pagamento(
                        payment_id=pid,
                        valor=valor_f,
                        idempotency_key=f"estorno-{tx_id}-{pid}",
                    )
                except Exception as exc:
                    res_est = {"sucesso": False, "erro": str(exc)}

            if res_est.get("sucesso"):
                estornados.append(f"NSU {nsu} (R$ {valor_f:.2f})")
                if hasattr(db, "registrar_pagamento_mp"):
                    try:
                        db.registrar_pagamento_mp(
                            payment_id=mp_key,
                            tipo="point",
                            external_reference=tx_id,
                            status="refunded",
                            status_detail="auto_refund_db_error",
                            valor=valor_f,
                            point_intent_id=intent_id,
                            device_id=device_id,
                            payload={"refund": res_est, "erro_banco": erro_banco, "loja_id": loja_id, "nsu": nsu},
                        )
                    except Exception:
                        logger.warning("Falha ao atualizar pagamentos_mp após estorno %s.", mp_key, exc_info=True)
                try:
                    db.registrar_alteracao(
                        "Estorno TEF Automático",
                        f"Venda #{tx_id} não gravada ({erro_banco}). TEF estornado: NSU {nsu} | R$ {valor_f:.2f}",
                        usuario_id=user_id,
                        entidade="pagamentos_mp",
                        entidade_id=mp_key or tx_id,
                        depois={"nsu": nsu, "payment_id": pid, "intent_id": intent_id, "valor": valor_f, "estornado": True},
                    )
                except Exception:
                    logger.warning("Falha ao registrar auditoria de estorno TEF automático %s.", tx_id, exc_info=True)
            else:
                erro_est = str(res_est.get("erro") or "Falha no gateway")
                pendencias.append(f"NSU {nsu} (R$ {valor_f:.2f}): {erro_est}")
                pend_evento.append(
                    {"nsu": nsu, "valor": f"{valor_f:.2f}", "payment_id": pid, "intent_id": intent_id, "erro": erro_est}
                )
                logger.critical(
                    "PENDÊNCIA DE ESTORNO TEF MANUAL — venda=%s | payment_id=%s | intent_id=%s | NSU=%s | R$ %.2f | erro_banco=%s | erro_estorno=%s",
                    tx_id,
                    pid,
                    intent_id,
                    nsu,
                    valor_f,
                    erro_banco,
                    erro_est,
                )
                if hasattr(db, "registrar_pagamento_mp"):
                    try:
                        db.registrar_pagamento_mp(
                            payment_id=mp_key,
                            tipo="point",
                            external_reference=tx_id,
                            status="estorno_pendente",
                            status_detail=erro_est[:120],
                            valor=valor_f,
                            point_intent_id=intent_id,
                            device_id=device_id,
                            payload={
                                "erro_banco": erro_banco,
                                "erro_estorno": erro_est,
                                "loja_id": loja_id,
                                "nsu": nsu,
                                "payment_id": pid,
                                "intent_id": intent_id,
                            },
                        )
                    except Exception:
                        logger.error("Falha ao gravar estorno_pendente em pagamentos_mp (%s).", mp_key, exc_info=True)
                try:
                    outbox = self._outbox_service()
                    outbox.enfileirar(
                        "mp_estorno_pendente",
                        {
                            "transacao_id": tx_id,
                            "payment_id": pid,
                            "intent_id": intent_id,
                            "mp_key": mp_key,
                            "nsu": nsu,
                            "valor": valor_f,
                            "loja_id": loja_id,
                        },
                        chave_idempotencia=f"mp_estorno:{mp_key}",
                        max_tentativas=8,
                    )
                except Exception:
                    logger.error("Falha ao enfileirar mp_estorno_pendente na Outbox (%s).", mp_key, exc_info=True)
                try:
                    db.registrar_alteracao(
                        "Pendência Estorno TEF",
                        f"ESTORNO MANUAL OBRIGATÓRIO: Venda #{tx_id} falhou e estorno falhou. NSU {nsu} | R$ {valor_f:.2f}",
                        usuario_id=user_id,
                        entidade="pagamentos_mp",
                        entidade_id=mp_key or tx_id,
                        depois={"nsu": nsu, "payment_id": pid, "intent_id": intent_id, "valor": valor_f, "erro_estorno": erro_est},
                    )
                except Exception:
                    logger.error("Falha ao registrar auditoria de Pendência Estorno TEF %s.", tx_id, exc_info=True)

        if pendencias:
            self._root._events.emit(
                "tef_estorno_pendente",
                {
                    "transacao_id": tx_id,
                    "loja_id": loja_id,
                    "pendencias": pend_evento,
                    "mensagem": "Estorno pendente — não refaça a cobrança; acompanhe em Alertas",
                },
            )
            return f"Erro ao gravar venda e falha no estorno TEF (estorno manual necessário): {'; '.join(pendencias)}"
        return f"Erro ao gravar venda ({erro_banco}). Cobrança TEF estornada automaticamente: {', '.join(estornados)}"

    def pdv_finalizar_venda(self, payload: Any) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("Payload da venda inválido.")
        session = self._root._session
        user = session.require_user()
        uid = int(user.get("id") or 1)
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        db = self._root._db

        checkout_id = payload.get("checkout_id")
        ch = self._obter_checkout_valido(checkout_id, user, loja_id)

        with self._lock:
            if ch.get("invalidado"):
                raise ValueError("Checkout invalidado após estorno. Inicie um novo checkout.")
            if ch.get("finalizado") and ch.get("resultado") is not None:
                res_idem = dict(ch["resultado"])
                res_idem["idempotente"] = True
                return res_idem
            if ch.get("processando"):
                raise BridgeError("CHECKOUT_IN_PROGRESS", "Este checkout já está em processamento.")
            tef_no_checkout = any(
                not t.get("done") and t.get("checkout_id") == ch["checkout_id"]
                for t in self._tef_ativos.values()
            )
            if tef_no_checkout:
                raise BridgeError("TEF_ACTIVE", TEF_ACTIVE_MSG)
            ch["processando"] = True
            tx_id = ch["transacao_id"]
            tef_aprovados = list(ch.get("tef_aprovados") or [])

        try:
            try:
                prep = self._preparar_e_validar_venda(
                    ch,
                    payload,
                    user,
                    loja_id,
                    exigir_pagamentos=True,
                    vincular_grant_ao_checkout=False,
                )
                res_venda = db.registrar_venda_detalhada(
                    prep["itens_venda"],
                    float(prep["resumo"]["subtotal_d"]),
                    float(prep["resumo"]["desconto_geral_d"]),
                    prep["cliente_nome"],
                    prep["forma_pgto_str"],
                    vendedor=str(payload.get("vendedor") or "").strip(),
                    formas_usadas=prep["formas_db"],
                    usuario_id=uid,
                    loja_id=loja_id,
                    registrar_entrada=True,
                    transacao_id=tx_id,
                    fiado_info=prep["fiado_info"],
                    pagamentos_mp_registros=tef_aprovados or None,
                )
                if isinstance(res_venda, tuple) and not res_venda[0]:
                    raise ValueError(str(res_venda[1]))
            except Exception as exc_falha:
                if tef_aprovados:
                    with self._lock:
                        ch["tef_aprovados"] = []
                        ch["invalidado"] = True
                    err_msg = self._estornar_tef_aprovados(
                        tef_aprovados, tx_id, str(exc_falha), uid, loja_id=loja_id
                    )
                    raise ValueError(err_msg) from None
                raise

            with self._lock:
                ch["tef_aprovados"] = []

            resumo = prep["resumo"]
            total_d = prep["total_d"]
            troco_d = prep["troco_d"]
            cliente_nome = prep["cliente_nome"]
            itens_nota = prep["itens_nota"]
            forma_pgto_str = prep["forma_pgto_str"]

            venda_ids = res_venda[1] if isinstance(res_venda, tuple) else []
            venda_id = int(venda_ids[0]) if venda_ids else None
            token_recibo = getattr(res_venda, "token_recibo", "") or ""

            try:
                db.limpar_rascunho_pdv(uid)
            except Exception:
                logger.debug("Falha ao limpar rascunho pós-venda.", exc_info=True)

            # NFC-e (Decisão b: erro fiscal nunca desfaz venda)
            cfg_nota = db.get_config_nota() or {}
            emitir_nfce = bool(payload.get("emitir_nfce", False))
            nfce_dict = None
            if emitir_nfce and (cfg_nota.get("token_api") or getattr(self._root, "_fiscal_service_custom", None) is not None):
                fsrv = self._fiscal_service()
                nfce_dict = fsrv.emitir_pos_venda(
                    tx_id,
                    emitir_habilitado=True,
                    consumidor_cpf_cnpj=str(payload.get("cpf_cnpj_nota") or "").strip(),
                    tef_integrado=bool(tef_aprovados),
                    troco=float(troco_d),
                    outbox_service=self._outbox_service(),
                )

            # Recibo e impressão (Decisão c: erro na impressora nunca desfaz venda)
            import invoice_generator

            impressao_ok = True
            impressao_erro = ""
            reimpressao_disponivel = False
            cupom_texto = ""
            try:
                dados_cli = {"nome": cliente_nome, "contato": str(payload.get("contato_cliente") or "").strip()}
                file_path, text_content, _wpp = invoice_generator.gerar_nota_txt(
                    itens_nota,
                    dados_cli,
                    float(total_d),
                    desconto=float(resumo["desconto_geral_d"]),
                    abrir_arquivo=False,
                    config_nota=cfg_nota,
                )
                cupom_texto = text_content
                logo_path = None
                logo_file = cfg_nota.get("empresa_logo", "")
                if logo_file:
                    cand_logo = os.path.join(db.data_dir, "product_images", logo_file)
                    if os.path.isfile(cand_logo):
                        logo_path = cand_logo

                with self._lock:
                    self._ultimo_cupom = {
                        "text": text_content,
                        "logo_path": logo_path,
                        "venda_id": venda_id,
                        "transacao_id": tx_id,
                        "file_path": file_path,
                    }
                reimpressao_disponivel = True

                deve_imprimir = bool(payload.get("imprimir", False))
                if deve_imprimir:
                    try:
                        printer = self._printer()
                        if nfce_dict and nfce_dict.get("status") == "autorizado":
                            printer.imprimir_danfe_nfce(
                                nfce_dict,
                                itens_nota,
                                cfg_nota,
                                valor_total=float(total_d),
                                valor_desconto=float(resumo["desconto_geral_d"]),
                                valor_troco=float(troco_d),
                                logo_path=logo_path,
                                venda_id=venda_id,
                            )
                        elif nfce_dict and nfce_dict.get("status") in ("pendente_emissao", "processando"):
                            printer.imprimir_comprovante_pendente_nfce(
                                tx_id,
                                itens_nota,
                                cfg_nota,
                                valor_total=float(total_d),
                                valor_desconto=float(resumo["desconto_geral_d"]),
                                logo_path=logo_path,
                                venda_id=venda_id,
                            )
                        else:
                            printer.print_text(text_content, logo_path=logo_path, venda_id=venda_id)
                    except Exception as exc_imp:
                        impressao_ok = False
                        impressao_erro = str(exc_imp)
                        logger.warning("Erro ao imprimir cupom da venda %s (venda mantida): %s", tx_id, exc_imp)
            except Exception as exc_rec:
                impressao_ok = False
                impressao_erro = str(exc_rec)
                logger.warning("Erro ao gerar recibo (venda %s mantida): %s", tx_id, exc_rec)

            resultado = {
                "checkout_id": ch["checkout_id"],
                "venda_id": venda_id,
                "transacao_id": tx_id,
                "token_recibo": token_recibo,
                "subtotal": str(resumo["subtotal_d"]),
                "desconto": str(resumo["desconto_geral_d"]),
                "total": str(total_d),
                "troco": str(troco_d),
                "forma_pagamento": forma_pgto_str,
                "tef_integrado": bool(tef_aprovados),
                "nfce": nfce_dict,
                "impressao_ok": impressao_ok,
                "impressao_erro": impressao_erro,
                "reimpressao_disponivel": reimpressao_disponivel,
                "cupom_texto": cupom_texto,
                "loja_id": loja_id,
                "idempotente": False,
            }

            agora_fim = float(session._clock())
            with self._lock:
                ch["finalizado"] = True
                ch["expira_em"] = agora_fim + CHECKOUT_TTL_SEGUNDOS
                ch["resultado"] = dict(resultado)

            self._root._events.emit("venda_finalizada", {"transacao_id": tx_id, "total": str(total_d), "loja_id": loja_id})
            self._root._events.emit("caixa_changed", {"acao": "venda", "loja_id": loja_id})
            return resultado
        finally:
            with self._lock:
                ch["processando"] = False

    # ------------------------------------------------------------------
    # Rascunho e vendas suspensas
    # ------------------------------------------------------------------
    def pdv_salvar_rascunho(self, payload: Any) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("Dados de rascunho inválidos.")
        session = self._root._session
        user = session.require_user()
        uid = int(user.get("id") or 1)
        itens = payload.get("itens") or []
        if not isinstance(itens, list):
            raise ValueError("Itens inválidos.")
        ok = self._root._db.salvar_rascunho_pdv(
            uid,
            itens,
            cliente=str(payload.get("cliente") or "Consumidor Final"),
            desconto=str(payload.get("desconto") or "0"),
            tipo_desconto=str(payload.get("tipo_desconto") or "R$"),
            observacao=str(payload.get("observacao") or ""),
        )
        return {"salvo": bool(ok)}

    def pdv_limpar_rascunho(self) -> dict:
        session = self._root._session
        user = session.require_user()
        self._root._db.limpar_rascunho_pdv(int(user.get("id") or 1))
        return {"limpo": True}

    def pdv_suspender_venda(self, payload: Any) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("Dados da venda suspensa inválidos.")
        session = self._root._session
        user = session.require_user()
        uid = int(user.get("id") or 1)
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        itens_norm = self._normalizar_itens(payload.get("itens"))
        resumo = self._calcular_resumo_itens(
            itens_norm,
            desconto_raw=payload.get("desconto", "0.00"),
            tipo_desconto=payload.get("tipo_desconto", "R$"),
        )
        tipo = str(payload.get("tipo") or "suspensa").strip()
        if tipo not in ("suspensa", "orcamento"):
            raise ValueError("Tipo inválido para venda suspensa.")
        itens_db = [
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
        ok, res = self._root._db.suspender_venda(
            itens_db,
            float(resumo["subtotal_d"]),
            float(resumo["desconto_geral_d"]),
            float(resumo["total_d"]),
            cliente=str(payload.get("cliente") or "Consumidor Final"),
            contato_cliente=str(payload.get("contato_cliente") or ""),
            vendedor=str(payload.get("vendedor") or ""),
            observacao=str(payload.get("observacao") or ""),
            tipo=tipo,
            usuario_id=uid,
            loja_id=loja_id,
        )
        if not ok:
            raise ValueError(str(res))
        return {
            "id": int(res["id"]),
            "codigo": str(res["codigo"]),
            "tipo": str(res["tipo"]),
            "total": _fmt_dec(res["total"]),
        }

    def pdv_listar_suspensas(self) -> dict:
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        df = self._root._db.listar_vendas_suspensas(status="Ativa")
        itens = []
        if df is not None and not df.empty:
            for _, r in df.iterrows():
                row_loja = r.get("loja_id")
                if row_loja is not None and row_loja == row_loja and int(row_loja) != loja_id:
                    continue
                itens.append(
                    {
                        "id": int(r["id"]),
                        "codigo": str(r.get("codigo") or ""),
                        "tipo": str(r.get("tipo") or "suspensa"),
                        "cliente": str(r.get("cliente") or "Consumidor Final"),
                        "total": _fmt_dec(r.get("total")),
                        "criado_em": str(r.get("criado_em") or ""),
                    }
                )
        return {"suspensas": itens, "loja_id": loja_id}

    def pdv_retomar_suspensa(self, suspensa_id: Any) -> dict:
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        try:
            sid = int(suspensa_id)
        except (TypeError, ValueError):
            raise ValueError("ID inválido.") from None
        reg = self._root._db.obter_venda_suspensa(sid)
        if not reg or reg.get("status") != "Ativa":
            raise ValueError("Venda suspensa não encontrada ou já retomada.")
        row_loja = reg.get("loja_id")
        if row_loja is not None and int(row_loja) != loja_id:
            raise PermissionError("Venda suspensa pertence a outra loja.")
        self._root._db.marcar_venda_suspensa_retomada(sid, usuario_id=int(user.get("id") or 1))
        return {
            "id": int(reg["id"]),
            "codigo": str(reg.get("codigo") or ""),
            "cliente": str(reg.get("cliente") or "Consumidor Final"),
            "contato_cliente": str(reg.get("contato_cliente") or ""),
            "vendedor": str(reg.get("vendedor") or ""),
            "observacao": str(reg.get("observacao") or ""),
            "itens": [
                {
                    "id": it.get("id"),
                    "type": it.get("type", "produto"),
                    "nome": str(it.get("nome") or ""),
                    "qtd": str(it.get("qtd") or 1),
                    "preco": _fmt_dec(it.get("preco")),
                    "preco_original": _fmt_dec(it.get("preco_original", it.get("preco"))),
                }
                for it in (reg.get("itens") or [])
            ],
        }

    def pdv_excluir_suspensa(self, suspensa_id: Any, motivo: str = "") -> dict:
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        try:
            sid = int(suspensa_id)
        except (TypeError, ValueError):
            raise ValueError("ID inválido.") from None
        reg = self._root._db.obter_venda_suspensa(sid)
        if not reg:
            raise ValueError("Venda suspensa não encontrada.")
        row_loja = reg.get("loja_id")
        if row_loja is not None and int(row_loja) != loja_id:
            raise PermissionError("Venda suspensa pertence a outra loja.")
        self._root._db.excluir_venda_suspensa(sid, motivo=str(motivo or ""), usuario_id=int(user.get("id") or 1))
        return {"excluida": True, "id": sid}

    # ------------------------------------------------------------------
    # Periféricos, reimpressão e cancelamento com grant
    # ------------------------------------------------------------------
    def pdv_ler_peso_balanca(self, porta: Optional[str] = None, timeout: Any = 0.6) -> dict:
        self._root._session.require_user()
        hw = self._hardware_service()
        t_out = float(timeout or 0.6)

        def _ler(ctx) -> dict:
            ctx.emit_progress({"estado": "lendo", "mensagem": "Consultando balança serial..."})
            peso = hw.ler_peso_balanca(porta=porta, timeout=t_out)
            return {"peso_kg": str(decimal.Decimal(str(peso)).quantize(_Q3, rounding=decimal.ROUND_HALF_UP))}

        job_id = self._root._jobs.iniciar("pdv_balanca", _ler, pass_context=True)
        return {"job_id": job_id}

    def pdv_decodificar_barcode_imagem(self, frame_b64: Any) -> dict:
        self._root._session.require_user()
        bruto = str(frame_b64 or "").strip()
        if not bruto:
            raise ValueError("Frame de imagem não informado.")
        if bruto.startswith("data:") and "," in bruto:
            bruto = bruto.split(",", 1)[1]
        if len(bruto) > (MAX_FRAME_BARCODE_BYTES * 4) // 3 + 64:
            raise ValueError("Frame de imagem excede o limite de 200 KB.")
        try:
            raw_bytes = base64.b64decode(bruto, validate=True)
        except Exception as exc:
            raise ValueError("Frame de imagem em base64 inválido.") from exc
        if len(raw_bytes) > MAX_FRAME_BARCODE_BYTES:
            raise ValueError("Frame de imagem excede o limite de 200 KB.")

        codigo, _ = self._hardware_service().decodificar_frame(raw_bytes)
        return {"codigo": str(codigo) if codigo else None}

    def pdv_reimprimir_ultimo_cupom(self) -> dict:
        user = self._root._session.require_user()
        with self._lock:
            ultimo = dict(self._ultimo_cupom) if self._ultimo_cupom else None
        if not ultimo or not ultimo.get("text"):
            raise ValueError("Nenhum cupom recente disponível nesta sessão para reimprimir.")
        try:
            res = self._impressao_service(user).reimprimir_ultimo_cupom(ultimo_cupom=ultimo)
            return {"ok": True, "origem": res.get("origem"), "venda_id": res.get("venda_id"), "mensagem": res.get("mensagem")}
        except LookupError as exc:
            raise ValueError(str(exc)) from None

    def pdv_cancelar_venda(self, transacao_id: Any, motivo: str, grant_id: Any = None) -> dict:
        session = self._root._session
        user = session.require_user()
        uid = int(user.get("id") or 1)
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        tx = str(transacao_id or "").strip()
        if not tx:
            raise ValueError("Informe o código da transação.")
        mot = str(motivo or "").strip()
        if not mot:
            raise ValueError("Informe o motivo do cancelamento.")

        venda = self._root._db.obter_venda_por_transacao(tx)
        if not venda:
            raise ValueError("Venda não encontrada.")
        v_loja = venda.get("loja_id")
        if v_loja is not None and int(v_loja) != loja_id:
            raise PermissionError("Venda pertence a outra loja.")

        session.consumir_grant("cancelar_venda", grant_id=grant_id, contexto={"transacao_id": tx})

        ok, msg = self._root._db.cancelar_venda(tx, motivo=mot, usuario_id=uid, cancelar_transacao=True)
        if not ok:
            raise ValueError(str(msg))

        nfce_cancel = None
        try:
            fsrv = self._fiscal_service()
            st_nfce, msg_nfce = fsrv.agendar_cancelamento_nfce(tx, mot, usuario_id=uid)
            if st_nfce != "sem_nfce":
                nfce_cancel = {"status": st_nfce, "mensagem": msg_nfce}
        except Exception as exc_nfce:
            logger.warning("Venda %s cancelada, mas falha ao agendar cancelamento NFC-e: %s", tx, exc_nfce)
            nfce_cancel = {"status": "erro", "mensagem": str(exc_nfce)}

        self._root._events.emit("caixa_changed", {"acao": "cancelamento", "loja_id": loja_id})
        return {"transacao_id": tx, "mensagem": str(msg), "nfce_cancelamento": nfce_cancel}
