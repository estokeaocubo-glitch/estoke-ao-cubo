# -*- coding: utf-8 -*-
"""
Sub-ponte de cadastros da Frente C (Marco 4): clientes, vendedores, anotações (Anota Tudo),
tarefas do estabelecimento, lojas e usuários.

Regras:
- sem SQL nem regra de negócio (tudo nos services); aqui só entram os dados da sessão,
  a conversão para DTO e a emissão de eventos;
- operador e loja vêm sempre de ``self._root._session`` (nunca do JS);
- dinheiro sai como texto decimal; hash de senha nunca sai da ponte.
"""
from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any

from services.pdv_calculo import fmt_dec

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.cadastro")

REGRA_FIDELIDADE = "A cada R$ 10 em compras = 1 ponto. 100 pontos = R$ 10 de desconto."


def _limpo(valor: Any) -> Any:
    """Troca NaN/None vindos do pandas por None (JSON seguro)."""
    if isinstance(valor, float) and math.isnan(valor):
        return None
    return valor


def _txt(valor: Any) -> str:
    valor = _limpo(valor)
    return "" if valor is None else str(valor).strip()


def _inteiro(valor: Any, campo: str) -> int:
    """Identificador numérico vindo do JS; recusa bool, float e texto não numérico."""
    if isinstance(valor, bool) or isinstance(valor, float):
        raise ValueError(f"'{campo}' inválido.")
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        raise ValueError(f"'{campo}' inválido.") from None


def _dados(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Dados inválidos.")
    return payload


class CadastroBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

    # -- acesso a services/sessão ------------------------------------------------
    def _cad(self) -> Any:
        from services.cadastro_service import CadastroService

        return CadastroService(self._root._db)

    def _loja_id(self) -> int:
        session = self._root._session
        user = session.require_user()
        return int(session.loja_ativa_id or user.get("loja_id") or 1)

    def _emitir(self, dominio: str, acao: str) -> None:
        self._root._events.emit("cadastro_changed", {"dominio": dominio, "acao": acao})

    # -- clientes ------------------------------------------------------------------
    @staticmethod
    def _cliente_dto(r: dict) -> dict:
        return {
            "id": int(r.get("id") or 0),
            "nome": _txt(r.get("nome")),
            "contato": _txt(r.get("contato")),
            "observacoes": _txt(r.get("observacoes")),
            "cpf_cnpj": _txt(r.get("cpf_cnpj")),
            "compras": int(_limpo(r.get("compras_recorrentes")) or 0),
        }

    def cliente_listar(self) -> dict:
        self._root._session.require_user()
        return {"clientes": [self._cliente_dto(r) for r in self._cad().listar_clientes()]}

    def cliente_criar(self, payload: Any) -> dict:
        self._root._session.require_user()
        d = _dados(payload)
        novo_id = self._cad().adicionar_cliente(
            d.get("nome"), d.get("contato"), d.get("observacoes"), d.get("cpf_cnpj") or ""
        )
        self._emitir("cliente", "criado")
        return {"id": int(novo_id), "mensagem": "Cliente adicionado."}

    def cliente_atualizar(self, cliente_id: Any, payload: Any) -> dict:
        self._root._session.require_user()
        d = _dados(payload)
        cid = _inteiro(cliente_id, "cliente_id")
        svc = self._cad()
        svc.obter_cliente(cid)
        svc.atualizar_cliente(cid, d.get("nome"), d.get("contato"), d.get("observacoes"), d.get("cpf_cnpj") or "")
        self._emitir("cliente", "atualizado")
        return {"id": cid, "mensagem": "Cliente atualizado."}

    def cliente_remover(self, cliente_id: Any) -> dict:
        self._root._session.require_user()
        cid = _inteiro(cliente_id, "cliente_id")
        svc = self._cad()
        svc.obter_cliente(cid)
        svc.remover_cliente(cid)
        self._emitir("cliente", "removido")
        return {"id": cid, "mensagem": "Cliente removido."}

    def cliente_historico(self, cliente_id: Any) -> dict:
        self._root._session.require_user()
        res = self._cad().historico_cliente(_inteiro(cliente_id, "cliente_id"))
        itens = [
            {
                "data": _txt(v.get("data_venda")),
                "produto": _txt(v.get("produto_nome")) or "N/A",
                "quantidade": int(_limpo(v.get("quantidade")) or 0),
                "valor": fmt_dec(_limpo(v.get("valor_total"))),
                "lucro": fmt_dec(_limpo(v.get("lucro"))),
                "pagamento": _txt(v.get("forma_pagamento")) or "N/A",
            }
            for v in res["vendas"]
        ]
        return {
            "cliente": self._cliente_dto(res["cliente"]),
            "itens": itens,
            "total_gasto": fmt_dec(res["total_gasto"]),
            "num_compras": int(res["num_compras"]),
        }

    def cliente_fidelidade(self) -> dict:
        self._root._session.require_user()
        itens = [
            {
                "id": int(r.get("id") or 0),
                "nome": _txt(r.get("nome")),
                "pontos": int(_limpo(r.get("pontos")) or 0),
                "total_acumulado": fmt_dec(_limpo(r.get("total_acumulado"))),
                "compras": int(_limpo(r.get("compras_recorrentes")) or 0),
            }
            for r in self._cad().listar_fidelidade_clientes()
        ]
        return {"itens": itens, "regra": REGRA_FIDELIDADE}
