# -*- coding: utf-8 -*-
"""
DRE, fluxo de caixa projetado e comissões para a SPA (Marco 4, Frente B).

A regra mora em ``Database.gerar_dre`` / ``projetar_fluxo_caixa`` / ``calcular_comissoes`` (Decimal com
ROUND_HALF_UP) e este service só valida o período, aplica a loja da sessão e converte todo dinheiro em
texto decimal para a ponte. A view legada (views/financeiro_view.py) não foi alterada.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from services.financeiro_service import dinheiro

PERIODOS_DRE = ("mes", "trimestre", "ano")
PERIODOS_COMISSAO = ("semana", "mes", "ano")
HORIZONTES_FLUXO = (30, 60, 90)
ROTULOS_TIPO_FLUXO = {"saida": "Saída", "saida_fixa": "Saída fixa", "entrada": "Entrada", "projecao_vendas": "Projeção de vendas"}
_CAMPOS_DINHEIRO_DRE = (
    "receita_bruta", "receita_vendas", "receita_servicos", "deducoes", "receita_liquida", "cmv",
    "custo_servicos", "custo_total", "lucro_bruto", "despesas_fixas", "despesas_variaveis",
    "despesas_total", "resultado_operacional", "contas_pagas", "resultado_liquido",
)



def _taxa_texto(valor: Any) -> str:
    """Taxa de comissão como texto decimal com a precisão original (sem arredondar a 2 casas)."""
    try:
        dec = Decimal(str(valor if valor not in (None, "") else 0))
    except Exception:
        return "0"
    texto = format(dec.normalize(), "f")
    return texto

class DreService:
    def __init__(self, db: Any):
        self.db = db

    def dre(self, periodo: Any, loja_id: int) -> dict[str, Any]:
        per = str(periodo or "mes").strip()
        if per not in PERIODOS_DRE:
            raise ValueError("Período inválido (mes, trimestre ou ano).")
        with self.db._lock:
            bruto = self.db.gerar_dre(periodo=per, loja_id=int(loja_id))
        saida: dict[str, Any] = {k: dinheiro(bruto.get(k)) for k in _CAMPOS_DINHEIRO_DRE}
        saida.update(
            periodo=per,
            inicio=str(bruto.get("inicio") or ""),
            fim=str(bruto.get("fim") or ""),
            margem_bruta=dinheiro(bruto.get("margem_bruta")),
            margem_liquida=dinheiro(bruto.get("margem_liquida")),
        )
        return saida

    def fluxo(self, dias: Any, loja_id: int) -> dict[str, Any]:
        if isinstance(dias, (bool, float)):
            raise ValueError("Horizonte inválido (30, 60 ou 90 dias).")
        try:
            n = int(str(dias if dias is not None else 90).strip())
        except ValueError as exc:
            raise ValueError("Horizonte inválido (30, 60 ou 90 dias).") from exc
        if n not in HORIZONTES_FLUXO:
            raise ValueError("Horizonte inválido (30, 60 ou 90 dias).")
        with self.db._lock:
            bruto = self.db.projetar_fluxo_caixa(n, loja_id=int(loja_id))
        return {
            "dias": n,
            "saldo_atual": dinheiro(bruto.get("saldo_atual")),
            "media_diaria_vendas": dinheiro(bruto.get("media_diaria_vendas")),
            "projecao": [
                {
                    "data": str(i.get("data") or ""),
                    "tipo": str(i.get("tipo") or ""),
                    "tipo_rotulo": ROTULOS_TIPO_FLUXO.get(str(i.get("tipo")), str(i.get("tipo") or "")),
                    "descricao": str(i.get("descricao") or ""),
                    "valor": dinheiro(i.get("valor")),
                    "saldo_acumulado": dinheiro(i.get("saldo_acumulado")),
                }
                for i in bruto.get("projecao", [])
            ],
        }

    def comissoes(self, periodo: Any, loja_id: int) -> dict[str, Any]:
        per = str(periodo or "mes").strip()
        if per not in PERIODOS_COMISSAO:
            raise ValueError("Período inválido (semana, mes ou ano).")
        from services.financeiro_service import FinanceiroService

        with self.db._lock:
            bruto = FinanceiroService(self.db).calcular_comissoes(per, loja_id=int(loja_id))

        def _nome(r: dict[str, Any]) -> str:
            nome = str(r.get("vendedor") or "")
            return f"{nome} (vendedor removido)" if r.get("sem_cadastro") else nome

        return {
            "periodo": per,
            "periodo_inicio": str(bruto.get("periodo_inicio") or ""),
            "vendas": [
                {
                    "vendedor": _nome(r),
                    "taxa_comissao": _taxa_texto(r.get("taxa_comissao")),
                    "num_vendas": int(r.get("num_vendas") or 0),
                    "faturamento": dinheiro(r.get("faturamento")),
                    "lucro": dinheiro(r.get("lucro")),
                    "comissao": dinheiro(r.get("comissao_vendas")),
                }
                for r in bruto.get("vendas", [])
            ],
            "servicos": [
                {
                    "vendedor": _nome(r),
                    "taxa_comissao": _taxa_texto(r.get("taxa_comissao")),
                    "num_servicos": int(r.get("num_servicos") or 0),
                    "faturamento": dinheiro(r.get("faturamento_servicos")),
                    "comissao": dinheiro(r.get("comissao_servicos")),
                }
                for r in bruto.get("servicos", [])
            ],
            "total_vendas": dinheiro(bruto.get("total_comissoes_vendas")),
            "total_servicos": dinheiro(bruto.get("total_comissoes_servicos")),
            "total": dinheiro(bruto.get("total_comissoes")),
        }
