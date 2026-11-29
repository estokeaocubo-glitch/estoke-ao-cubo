# -*- coding: utf-8 -*-
"""
Rascunho do carrinho e vendas suspensas/orçamentos do PDV.

Extraído de ``bridge/pdv_bridge.py`` (bloco r2, Commit 1) sem mudança de comportamento.
Operador e loja chegam por parâmetro (a ponte os resolve pela sessão).
"""
from __future__ import annotations

import logging
from typing import Any

from services.pdv_calculo import calcular_resumo_itens, fmt_dec, itens_suspensa_db, normalizar_itens

logger = logging.getLogger("EstokeAoCubo.bridge.pdv")


class PdvRascunhoService:
    def __init__(self, db: Any) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Rascunho
    # ------------------------------------------------------------------
    def salvar_rascunho(self, uid: int, payload: dict[str, Any]) -> dict:
        itens = payload.get("itens") or []
        if not isinstance(itens, list):
            raise ValueError("Itens inválidos.")
        ok = self.db.salvar_rascunho_pdv(
            uid,
            itens,
            cliente=str(payload.get("cliente") or "Consumidor Final"),
            desconto=str(payload.get("desconto") or "0"),
            tipo_desconto=str(payload.get("tipo_desconto") or "R$"),
            observacao=str(payload.get("observacao") or ""),
        )
        return {"salvo": bool(ok)}

    def limpar_rascunho(self, uid: int) -> None:
        self.db.limpar_rascunho_pdv(uid)

    def obter_rascunho_ativo(self, uid: int) -> dict | None:
        try:
            rasc = self.db.obter_rascunho_pdv(uid)
            if isinstance(rasc, dict) and rasc.get("itens"):
                return rasc
        except Exception:
            logger.debug("Falha ao ler rascunho PDV.", exc_info=True)
        return None

    # ------------------------------------------------------------------
    # Vendas suspensas
    # ------------------------------------------------------------------
    def contar_suspensas(self, loja_id: int) -> int:
        try:
            df_s = self.db.listar_vendas_suspensas(status="Ativa")
            if df_s is not None and not df_s.empty:
                if "loja_id" in df_s.columns:
                    df_s = df_s[df_s["loja_id"].isna() | (df_s["loja_id"] == loja_id)]
                return int(len(df_s))
        except Exception:
            logger.debug("Falha ao contar vendas suspensas.", exc_info=True)
        return 0

    def suspender(self, payload: dict[str, Any], uid: int, loja_id: int) -> dict:
        itens_norm = normalizar_itens(payload.get("itens"))
        resumo = calcular_resumo_itens(
            itens_norm,
            desconto_raw=payload.get("desconto", "0.00"),
            tipo_desconto=payload.get("tipo_desconto", "R$"),
        )
        tipo = str(payload.get("tipo") or "suspensa").strip()
        if tipo not in ("suspensa", "orcamento"):
            raise ValueError("Tipo inválido para venda suspensa.")
        ok, res = self.db.suspender_venda(
            itens_suspensa_db(itens_norm),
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
            "total": fmt_dec(res["total"]),
        }

    def listar_suspensas(self, loja_id: int) -> list[dict[str, Any]]:
        df = self.db.listar_vendas_suspensas(status="Ativa")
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
                        "total": fmt_dec(r.get("total")),
                        "criado_em": str(r.get("criado_em") or ""),
                    }
                )
        return itens

    @staticmethod
    def _parse_id(suspensa_id: Any) -> int:
        try:
            return int(suspensa_id)
        except (TypeError, ValueError):
            raise ValueError("ID inválido.") from None

    def retomar(self, suspensa_id: Any, uid: int, loja_id: int) -> dict:
        sid = self._parse_id(suspensa_id)
        reg = self.db.obter_venda_suspensa(sid)
        if not reg or reg.get("status") != "Ativa":
            raise ValueError("Venda suspensa não encontrada ou já retomada.")
        row_loja = reg.get("loja_id")
        if row_loja is not None and int(row_loja) != loja_id:
            raise PermissionError("Venda suspensa pertence a outra loja.")
        self.db.marcar_venda_suspensa_retomada(sid, usuario_id=uid)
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
                    "preco": fmt_dec(it.get("preco")),
                    "preco_original": fmt_dec(it.get("preco_original", it.get("preco"))),
                }
                for it in (reg.get("itens") or [])
            ],
        }

    def excluir(self, suspensa_id: Any, motivo: str, uid: int, loja_id: int) -> dict:
        sid = self._parse_id(suspensa_id)
        reg = self.db.obter_venda_suspensa(sid)
        if not reg:
            raise ValueError("Venda suspensa não encontrada.")
        row_loja = reg.get("loja_id")
        if row_loja is not None and int(row_loja) != loja_id:
            raise PermissionError("Venda suspensa pertence a outra loja.")
        self.db.excluir_venda_suspensa(sid, motivo=str(motivo or ""), usuario_id=uid)
        return {"excluida": True, "id": sid}
