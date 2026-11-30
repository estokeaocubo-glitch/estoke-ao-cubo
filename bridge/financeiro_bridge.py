# -*- coding: utf-8 -*-
"""
Sub-ponte financeira (Marco 4, Frente B): saldo, gastos, contas a pagar e DRE/fluxo/comissões.

Regras:
- Operador e loja vêm exclusivamente da ``BridgeSession`` (o JS nunca os informa).
- Dinheiro trafega como texto decimal; datas em ISO. Sem SQL e sem regra de negócio aqui:
  a validação e a persistência moram nos services.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge


class FinanceiroBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

    # -- contexto da sessão --------------------------------------------------
    def _loja(self) -> int:
        session = self._root._session
        user = session.require_user()
        return int(session.loja_ativa_id or user.get("loja_id") or 1)

    def _financeiro(self):
        from services.financeiro_service import FinanceiroService

        return FinanceiroService(self._root._db)

    def _avisar(self, area: str, acao: str, loja_id: int) -> None:
        self._root._events.emit("financeiro_changed", {"area": area, "acao": acao, "loja_id": loja_id})

    # -- gastos ---------------------------------------------------------------
    def gasto_listar(self) -> dict:
        return self._financeiro().estado_gastos(self._loja())

    def gasto_adicionar(self, valor: Any, data: Any, categoria: Any = "", descricao: Any = "", tipo: Any = "Variável") -> dict:
        loja = self._loja()
        res = self._financeiro().registrar_gasto(valor, data, categoria, descricao, tipo, loja)
        self._avisar("gastos", "adicionado", loja)
        return {"mensagem": "Gasto registrado!", **res}

    def gasto_remover(self, gasto_id: Any) -> dict:
        loja = self._loja()
        self._financeiro().remover_gasto_da_loja(gasto_id, loja)
        self._avisar("gastos", "removido", loja)
        return {"mensagem": "Gasto removido."}

    # -- saldo ----------------------------------------------------------------
    def saldo_obter(self) -> dict:
        return self._financeiro().estado_saldo(self._loja())

    def saldo_adicionar_entrada(self, valor: Any, descricao: Any = "") -> dict:
        loja = self._loja()
        res = self._financeiro().registrar_entrada(valor, descricao, loja)
        self._avisar("saldo", "entrada", loja)
        return {"mensagem": "Saldo adicionado!", **res}
