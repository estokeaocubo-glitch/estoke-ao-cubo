# -*- coding: utf-8 -*-
"""
Serviço de importação de produtos (CSV/PDF) e de NF-e XML — Frente A, Marco 4.

Contrato de serviço: sem UI, só ``db`` no construtor (nada de estado em ``self``). O arquivo chega como CAMINHO já
resolvido pela ponte (identificador opaco -> caminho); nada aqui aceita caminho do JS nem lê caminho de dentro do
arquivo importado. Toda gravação leva a loja da sessão e acontece numa transação sob ``db._lock``; a leitura/
validação do arquivo (parse de CSV/PDF/XML) fica fora do lock. As duas etapas (validar e confirmar) releem o arquivo,
então o servidor não guarda a prévia entre chamadas.
"""
from __future__ import annotations

import datetime
import logging
import math
import os
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from services.pdv_calculo import fmt_dec
from services.produto_service import LIMITE_TRIAL_PRODUTOS, MSG_TRIAL

logger = logging.getLogger("EstokeAoCubo.services.importacao")

LIMITE_BYTES = 10 * 1024 * 1024
LIMITE_BYTES_XML = 5 * 1024 * 1024
LIMITE_ERROS = 200
LIMITE_CATALOGO = 5000
MARGEM_PADRAO = 0.35
_DATA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ESCOPO_LOJA = "(loja_id = ? OR loja_id IS NULL)"


def _checar_arquivo(caminho: str, extensoes: tuple[str, ...], limite: int, rotulo: str) -> None:
    if not caminho or not os.path.isfile(caminho) or os.path.splitext(caminho)[1].lower() not in extensoes:
        raise ValueError(f"Arquivo inválido. Escolha um arquivo {rotulo}.")
    if os.path.getsize(caminho) > limite:
        raise ValueError(f"Arquivo muito grande (máximo {limite // (1024 * 1024)} MB).")


def _recusar_dtd(caminho: str) -> None:
    """NF-e legítima nunca traz DTD: recusa ``<!DOCTYPE`` e ``<!ENTITY`` antes de qualquer parse."""
    with open(caminho, "rb") as arq:
        bruto = arq.read(LIMITE_BYTES_XML + 1)
    texto = bruto.replace(b"\x00", b"").lower()  # sem NUL cobre também UTF-16
    if b"<!doctype" in texto or b"<!entity" in texto:
        raise ValueError("XML recusado: NF-e com DOCTYPE/ENTITY não é aceita por segurança. Use o XML original da SEFAZ.")


def _margem(valor: Any) -> float:
    """Margem em % -> fração. Vazia/inválida volta para 35%, como no legado."""
    try:
        pct = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError, AttributeError):
        return MARGEM_PADRAO
    if not pct.is_finite() or pct < 0 or pct > 1000:
        return MARGEM_PADRAO
    return float(pct / 100)


class ImportacaoService:
    def __init__(self, db: Any) -> None:
        self.db = db

    # ================================================================== produtos (CSV/PDF)
    def _ler_produtos(self, caminho: str) -> tuple[dict[str, Any], Any]:
        _checar_arquivo(caminho, (".csv", ".pdf"), LIMITE_BYTES, ".csv ou .pdf")
        ok, val, df = self.db.preparar_e_validar_importacao(caminho)  # só leitura: não toca no banco
        if not ok:
            raise ValueError(str(val.get("mensagem") or "Erro desconhecido."))
        return val, df

    @staticmethod
    def _texto(linha: Any, df: Any, coluna: str) -> str:
        if coluna not in df.columns:
            return ""
        v = str(linha.get(coluna, "")).strip()
        return "" if v.lower() == "nan" else v

    def _linhas_validas(self, val: dict[str, Any], df: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Linhas prontas para gravar + erros (os do banco e os de valor fora do limite)."""
        erros = list(val["erros"])
        invalidas = set(val["linhas_com_erro"])
        prontas: list[dict[str, Any]] = []
        for idx, linha in df.iterrows():
            if idx in invalidas:
                continue
            nome = self._texto(linha, df, "nome")
            if not nome:
                continue
            try:
                qtd = int(float(str(linha["quantidade"]).replace(",", ".").strip()))
                preco = float(str(linha["preco"]).replace(",", ".").strip())
                custo_txt = self._texto(linha, df, "preco_compra")
                custo = float(custo_txt.replace(",", ".")) if custo_txt else 0.0
            except (ValueError, TypeError, OverflowError):
                custo = 0.0
                qtd, preco = -1, -1.0
            if not (0 <= qtd <= 1_000_000_000 and math.isfinite(preco) and 0 <= preco <= 1_000_000_000 and math.isfinite(custo) and 0 <= custo <= 1_000_000_000):
                erros.append({"linha": int(idx) + 2, "produto": nome, "erro": "Quantidade ou preço fora do limite aceito."})
                continue
            prontas.append({
                "nome": nome, "quantidade": qtd, "preco": preco, "preco_compra": custo,
                "categoria": self._texto(linha, df, "categoria"), "subcategoria": self._texto(linha, df, "subcategoria"),
                "sub_subcategoria": self._texto(linha, df, "sub_subcategoria"), "tamanho": self._texto(linha, df, "tamanho"),
                "codigo_barras": self._texto(linha, df, "codigo_barras"), "data_validade": self._texto(linha, df, "data_validade"),
                "lote_serie": self._texto(linha, df, "lote_serie"),
            })
        return prontas, erros

    def validar_produtos(self, caminho: str) -> dict[str, Any]:
        val, df = self._ler_produtos(caminho)
        prontas, erros = self._linhas_validas(val, df)
        return {
            "total_linhas": int(val["total_linhas"]),
            "total_validos": len(prontas),
            "erros": [{"linha": e["linha"], "produto": str(e["produto"]), "erro": str(e["erro"])} for e in erros[:LIMITE_ERROS]],
            "erros_total": len(erros),
            "mapeamentos": {str(k): str(v) for k, v in dict(val.get("mapeamentos") or {}).items()},
            "preview": [{"nome": r["nome"], "preco": fmt_dec(r["preco"]), "quantidade": r["quantidade"]} for r in prontas[:5]],
            "pode_importar": bool(prontas),
        }

    def importar_produtos(self, caminho: str, loja_id: int, usuario_id: int) -> dict[str, Any]:
        val, df = self._ler_produtos(caminho)
        prontas, _ = self._linhas_validas(val, df)
        if not prontas:
            raise ValueError("Nenhum item válido para importar")
        if self.db.is_trial_mode() and self.db.contar_produtos() + len(prontas) > LIMITE_TRIAL_PRODUTOS:
            raise ValueError(MSG_TRIAL)
        with self.db._lock:
            cur = self.db.conn.cursor()
            try:
                for r in prontas:
                    # Sem a coluna "imagem": o legado copiava arquivos por caminho escrito dentro do CSV.
                    cur.execute(
                        "INSERT INTO produtos (nome, quantidade, preco, categoria, quantidade_inicial, preco_compra, codigo_barras,"
                        " data_validade, imagem, subcategoria, tamanho, sub_subcategoria, lote_serie, loja_id)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?, ?)",
                        (r["nome"], r["quantidade"], r["preco"], r["categoria"], r["quantidade"], r["preco_compra"], r["codigo_barras"],
                         r["data_validade"], r["subcategoria"], r["tamanho"], r["sub_subcategoria"], r["lote_serie"], int(loja_id)),
                    )
                self.db.conn.commit()
            except Exception as exc:
                self.db.conn.rollback()
                logger.error("Erro ao importar produtos: %s", exc)
                raise ValueError("Falha ao importar os produtos. Nada foi gravado.") from None
        n = len(prontas)
        self.db.registrar_alteracao("Importar Arquivo", f"{n} produtos importados de {os.path.basename(caminho)}", usuario_id=usuario_id, entidade="produto")
        return {"importados": n, "mensagem": f"{n} produtos importados com sucesso."}

    # ================================================================== NF-e XML
    def _catalogo(self, loja_id: int) -> list[dict[str, Any]]:
        with self.db._lock:
            linhas = self.db.conn.execute(
                f"SELECT id, nome, COALESCE(codigo_barras, '') FROM produtos WHERE {_ESCOPO_LOJA} ORDER BY nome COLLATE NOCASE LIMIT ?",
                (int(loja_id), LIMITE_CATALOGO),
            ).fetchall()
        return [{"id": int(r[0]), "nome": r[1] or "", "codigo_barras": r[2] or ""} for r in linhas]

    def _ler_nfe(self, caminho: str, loja_id: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Lê o XML e refaz o vínculo sugerido SÓ com produtos da loja (o parse do banco olha todas as lojas)."""
        _checar_arquivo(caminho, (".xml",), LIMITE_BYTES_XML, ".xml de NF-e")
        _recusar_dtd(caminho)  # antes do parse: bloqueia entidades externas/expansão (XXE, billion laughs)
        ok, dados = self.db.parse_nfe_xml(caminho, margem_padrao=MARGEM_PADRAO)
        if not ok:
            raise ValueError(str(dados))
        catalogo = self._catalogo(loja_id)
        por_ean = {c["codigo_barras"]: c for c in catalogo if c["codigo_barras"]}
        por_nome = {c["nome"].lower(): c for c in catalogo}
        for item in dados["itens"]:
            achado = por_ean.get(str(item.get("c_ean") or "")) if item.get("c_ean") else None
            tipo = "ean"
            if achado is None:
                achado, tipo = por_nome.get(str(item.get("x_prod") or "").lower()), "nome"
            item["matched_produto_id"] = achado["id"] if achado else None
            item["matched_produto_nome"] = achado["nome"] if achado else ""
            item["match_type"] = tipo if achado else "novo"
        return dados, catalogo

    def _ja_importada(self, chave: str) -> str:
        if not chave:
            return ""
        with self.db._lock:
            r = self.db.conn.execute("SELECT importado_em FROM nfe_importadas WHERE chave_acesso = ? LIMIT 1", (chave,)).fetchone()
        return str(r[0]) if r else ""

    def analisar_nfe(self, caminho: str, loja_id: int) -> dict[str, Any]:
        dados, catalogo = self._ler_nfe(caminho, loja_id)
        forn = dados.get("fornecedor") or {}
        return {
            "numero_nfe": str(dados.get("numero_nfe") or "S/N"),
            "fornecedor": {"nome": str(forn.get("nome") or ""), "cnpj": str(forn.get("cnpj") or "")},
            "valor_total": fmt_dec(dados.get("valor_total")),
            "ja_importada": self._ja_importada(str(dados.get("chave_acesso") or "")),
            "itens": [
                {"index": int(i["index"]), "descricao": str(i["x_prod"]), "codigo": str(i.get("c_ean") or ""), "quantidade": int(i["qtd_int"]),
                 "valor_unitario": fmt_dec(i["v_un"]), "match_type": i["match_type"], "produto_id": i["matched_produto_id"], "produto_nome": i["matched_produto_nome"]}
                for i in dados["itens"]
            ],
            "duplicatas": [{"numero": str(d.get("n_dup") or ""), "vencimento": str(d.get("d_venc") or ""), "valor": fmt_dec(d.get("v_dup"))} for d in dados.get("duplicatas") or []],
            "catalogo": catalogo,
        }

    @staticmethod
    def _mapeamentos(bruto: Any, validos: set[int]) -> dict[int, int | None]:
        if bruto is None:
            return {}
        if not isinstance(bruto, dict):
            raise ValueError("Vínculos da NF-e inválidos.")
        saida: dict[int, int | None] = {}
        for chave, valor in bruto.items():
            try:
                idx = int(chave)
            except (TypeError, ValueError):
                raise ValueError("Vínculos da NF-e inválidos.") from None
            if valor is None or valor == "":
                saida[idx] = None
                continue
            if isinstance(valor, bool) or not isinstance(valor, (int, str)):
                raise ValueError("Vínculos da NF-e inválidos.")
            try:
                pid = int(valor)
            except ValueError:
                raise ValueError("Vínculos da NF-e inválidos.") from None
            if pid not in validos:
                raise ValueError("Produto vinculado não encontrado.")
            saida[idx] = pid
        return saida

    def importar_nfe(self, caminho: str, dados_in: Any, loja_id: int, usuario_id: int) -> dict[str, Any]:
        opcoes = dados_in if isinstance(dados_in, dict) else {}
        dados, catalogo = self._ler_nfe(caminho, loja_id)
        chave = str(dados.get("chave_acesso") or "")
        anterior = self._ja_importada(chave)
        if anterior:
            raise ValueError(f"Esta NF-e já foi importada em {anterior}.")
        mapa = self._mapeamentos(opcoes.get("mapeamentos"), {c["id"] for c in catalogo})
        margem = _margem(opcoes.get("margem_pct", 35))
        lancar = opcoes.get("lancar_duplicatas", True)
        lancar = lancar if isinstance(lancar, bool) else True

        itens = dados["itens"]
        alvo_de = {int(i["index"]): (mapa[int(i["index"])] if int(i["index"]) in mapa else i["matched_produto_id"]) for i in itens}
        novos_previstos = sum(1 for v in alvo_de.values() if v is None)
        if novos_previstos and self.db.is_trial_mode() and self.db.contar_produtos() + novos_previstos > LIMITE_TRIAL_PRODUTOS:
            raise ValueError(MSG_TRIAL)

        forn = dados.get("fornecedor") or {}
        forn_nome = str(forn.get("nome") or "Fornecedor NF-e")
        num_nf = str(dados.get("numero_nfe") or "S/N")
        hoje = datetime.date.today().isoformat()
        criados = atualizados = contas = 0
        total = Decimal("0")
        with self.db._lock:
            cur = self.db.conn.cursor()
            try:
                f = cur.execute("SELECT id FROM fornecedores WHERE nome = ?", (forn_nome,)).fetchone()
                if f:
                    fornecedor_id = int(f[0])
                else:
                    cur.execute("INSERT INTO fornecedores (nome, contato, produto_fornecido) VALUES (?, ?, ?)", (forn_nome, str(forn.get("contato") or ""), f"NF-e #{num_nf}"))
                    fornecedor_id = int(cur.lastrowid)
                for item in itens:
                    q_com, v_un, qtd = float(item.get("q_com") or 0), float(item.get("v_un") or 0), int(item["qtd_int"])
                    total += (Decimal(str(q_com)) * Decimal(str(v_un))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    ex = None
                    if alvo_de[int(item["index"])] is not None:
                        ex = cur.execute(
                            f"SELECT id, quantidade, quantidade_inicial, preco, COALESCE(codigo_barras, '') FROM produtos WHERE id = ? AND {_ESCOPO_LOJA}",
                            (alvo_de[int(item["index"])], int(loja_id)),
                        ).fetchone()
                        if ex is None:
                            raise ValueError("Produto vinculado não encontrado.")
                    if ex:
                        pid, q_at, q_ini, p_at, ean_at = ex
                        nova = int(q_at or 0) + qtd
                        preco = p_at if (p_at and p_at > v_un) else round(v_un * (1.0 + margem), 2)
                        cur.execute(
                            "UPDATE produtos SET quantidade = ?, quantidade_inicial = ?, preco_compra = ?, preco = ?,"
                            " fornecedor_id = COALESCE(fornecedor_id, ?), codigo_barras = ? WHERE id = ?",
                            (nova, max(int(q_ini or 0), nova), round(v_un, 2), preco, fornecedor_id, ean_at or str(item.get("c_ean") or ""), pid),
                        )
                        atualizados += 1
                    else:
                        preco = round(v_un * (1.0 + margem), 2) if v_un > 0 else 1.0
                        cur.execute(
                            "INSERT INTO produtos (nome, quantidade, preco, categoria, quantidade_inicial, preco_compra, codigo_barras,"
                            " unidade_medida, fornecedor_id, loja_id) VALUES (?, ?, ?, 'Geral', ?, ?, ?, ?, ?, ?)",
                            (str(item["x_prod"]), qtd, preco, qtd, round(v_un, 2), str(item.get("c_ean") or ""), str(item.get("u_com") or "un"), fornecedor_id, int(loja_id)),
                        )
                        criados += 1
                duplicatas = dados.get("duplicatas") or []
                if lancar:
                    for n, d in enumerate(duplicatas, 1):
                        valor = float(d.get("v_dup") or 0)
                        venc = str(d.get("d_venc") or "")
                        if valor > 0:
                            cur.execute(
                                "INSERT INTO contas_pagar (fornecedor_id, descricao, valor, data_emissao, data_vencimento, categoria, parcela_atual,"
                                " total_parcelas, observacao, loja_id) VALUES (?, ?, ?, ?, ?, 'Material', ?, ?, ?, ?)",
                                (fornecedor_id, f"NF-e #{num_nf} - {forn_nome} (Dup {d.get('n_dup', n)})", round(valor, 2), hoje,
                                 venc if _DATA_ISO.match(venc) else hoje, n, len(duplicatas), f"Importado de XML NF-e #{num_nf}", int(loja_id)),
                            )
                            contas += 1
                cur.execute(
                    "INSERT INTO nfe_importadas (numero_nfe, chave_acesso, fornecedor, valor_total, xml_conteudo, arquivo_nome, usuario_id)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (num_nf, chave, forn_nome, float(total), str(dados.get("xml_conteudo") or ""), os.path.basename(caminho), int(usuario_id)),
                )
                self.db.conn.commit()
            except ValueError:
                self.db.conn.rollback()
                raise
            except Exception as exc:
                self.db.conn.rollback()
                logger.error("Erro ao importar NF-e: %s", exc)
                raise ValueError("Falha ao importar a NF-e. Nada foi gravado.") from None
        resumo = {
            "numero_nfe": num_nf, "fornecedor": forn_nome, "produtos_criados": criados, "produtos_atualizados": atualizados,
            "contas_lancadas": contas, "valor_total": fmt_dec(total),
        }
        self.db.registrar_alteracao(
            "Importar NF-e XML", f"NF-e #{num_nf} ({forn_nome}): {criados} novos, {atualizados} atualizados",
            usuario_id=usuario_id, entidade="nfe_importada", entidade_id=num_nf, depois=resumo,
        )
        return {**resumo, "mensagem": f"NF-e #{num_nf} importada com sucesso!"}
