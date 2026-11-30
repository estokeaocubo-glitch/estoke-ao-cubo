# -*- coding: utf-8 -*-
"""
Sub-ponte do restaurante da Frente C (Marco 4): mesas, comandas e cozinha.

Regras: sem SQL nem regra de negócio (tudo no ``RestauranteService``); operador e loja vêm sempre
de ``self._root._session``; dinheiro sai como texto decimal. Fechar comanda com pagamento NÃO mora
aqui: reaproveita o PDV e fica para o integrador (D5), ver ``comanda_fechar``.
"""
from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any

from bridge import BridgeError
from services.pdv_calculo import fmt_dec

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.restaurante")

AREAS_MESA = ("Salão", "Varanda", "Área Externa", "VIP", "Balcão")


def _limpo(valor: Any) -> Any:
    if isinstance(valor, float) and math.isnan(valor):
        return None
    return valor


def _txt(valor: Any) -> str:
    valor = _limpo(valor)
    return "" if valor is None else str(valor).strip()


def _inteiro(valor: Any, campo: str) -> int:
    if isinstance(valor, (bool, float)):
        raise ValueError(f"'{campo}' inválido.")
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        raise ValueError(f"'{campo}' inválido.") from None


def _dados(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Dados inválidos.")
    return payload


class RestauranteBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

    def _rest(self) -> Any:
        from services.restaurante_service import RestauranteService

        return RestauranteService(self._root._db)

    def _loja_id(self) -> int:
        session = self._root._session
        user = session.require_user()
        return int(session.loja_ativa_id or user.get("loja_id") or 1)

    def _emitir(self, dominio: str, acao: str) -> None:
        self._root._events.emit("restaurante_changed", {"dominio": dominio, "acao": acao, "loja_id": self._loja_id()})

    # -- mesas ---------------------------------------------------------------------
    def mesa_listar(self) -> dict:
        loja = self._loja_id()
        rest = self._rest()
        mesas = []
        for m in rest.listar_mesas(loja_id=loja):
            status = _txt(m.get("status")) or "livre"
            comanda = rest.get_comanda_por_mesa(int(m["id"])) if status == "ocupada" else None
            mesas.append(
                {
                    "id": int(m["id"]),
                    "numero": int(m.get("numero") or 0),
                    "capacidade": int(_limpo(m.get("capacidade")) or 0),
                    "status": status,
                    "area": _txt(m.get("area")) or "Salão",
                    "comanda_id": int(comanda["id"]) if comanda else None,
                }
            )
        return {"mesas": mesas, "areas": list(AREAS_MESA)}

    def mesa_criar(self, payload: Any) -> dict:
        d = _dados(payload)
        area = _txt(d.get("area")) or "Salão"
        if area not in AREAS_MESA:
            raise ValueError(f"Área inválida. Use: {', '.join(AREAS_MESA)}.")
        criadas = self._rest().criar_mesas(d.get("quantidade"), d.get("capacidade"), area, loja_id=self._loja_id())
        self._emitir("mesa", "criada")
        return {"criadas": criadas, "mensagem": f"{criadas} mesa(s) criada(s)."}

    def mesa_remover(self, mesa_id: Any) -> dict:
        mid = _inteiro(mesa_id, "mesa_id")
        self._rest().remover_mesa_da_loja(mid, self._loja_id())
        self._emitir("mesa", "removida")
        return {"id": mid, "mensagem": "Mesa removida."}

    def mesa_abrir_comanda(self, mesa_id: Any) -> dict:
        res = self._rest().abrir_comanda_da_mesa(_inteiro(mesa_id, "mesa_id"), self._loja_id())
        self._emitir("comanda", "aberta" if res["nova"] else "consultada")
        return res
