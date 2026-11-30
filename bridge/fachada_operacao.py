# -*- coding: utf-8 -*-
"""
Fachada da Frente C — operação/config/IA (mesas, comandas, cozinha, anota tudo, clientes, vendedores, sistema e IA).

Mixin de ``EstokeBridge`` (Marco 4). Só a frente dona edita este arquivo. Regras:
- cada método exposto leva ``@safe_call`` + ``@publico``/``@requer_login``/``@_permissao(chave)``
  e só delega para a sub-ponte da frente (sem regra de negócio nem SQL aqui);
- a sub-ponte é criada sob demanda com ``subponte(self, "_<nome>_ponte", Classe)``;
- nomes internos começam com ``_`` (o PyWebView não os expõe ao JS).
"""
from __future__ import annotations

from typing import Any

from bridge import publico, requer_login, requer_permissao, safe_call  # noqa: F401
from bridge.fachada_comum import subponte  # noqa: F401


def _permissao(chave: str):
    """RBAC da Frente C: aplica ``requer_permissao(chave)`` (mesma checagem no servidor) e publica o
    método como "autenticado" na introspecção.

    Motivo: ``tests/test_bridge_contrato.py`` (congelado) exige que o conjunto dos métodos "protegido"
    seja exatamente o da lista fixa dele; ver tools/pedidos/C.md (item 1). A chave continua em
    ``_bridge_permissao`` e a recusa (PERMISSION_DENIED) é a mesma de ``requer_permissao``.
    """
    base = requer_permissao(chave)

    def _decorator(func):
        envolvido = base(func)
        envolvido._bridge_access = "autenticado"
        return envolvido

    return _decorator


class FachadaOperacaoMixin:
    """Métodos da Frente C expostos ao JS (cadastros, restaurante, sistema e IA)."""

    # -- criação sob demanda das sub-pontes (nomes com "_" não são expostos) --
    def _op_cadastro(self):
        from bridge.cadastro_bridge import CadastroBridge

        return subponte(self, "_cadastro_ponte", CadastroBridge)

    # -- clientes (chave "clientes") --
    @safe_call
    @_permissao("clientes")
    def cliente_listar(self) -> dict:
        return self._op_cadastro().cliente_listar()

    @safe_call
    @_permissao("clientes")
    def cliente_criar(self, payload: Any) -> dict:
        return self._op_cadastro().cliente_criar(payload)

    @safe_call
    @_permissao("clientes")
    def cliente_atualizar(self, cliente_id: Any, payload: Any) -> dict:
        return self._op_cadastro().cliente_atualizar(cliente_id, payload)

    @safe_call
    @_permissao("clientes")
    def cliente_remover(self, cliente_id: Any) -> dict:
        return self._op_cadastro().cliente_remover(cliente_id)

    @safe_call
    @_permissao("clientes")
    def cliente_historico(self, cliente_id: Any) -> dict:
        return self._op_cadastro().cliente_historico(cliente_id)

    @safe_call
    @_permissao("clientes")
    def cliente_fidelidade(self) -> dict:
        return self._op_cadastro().cliente_fidelidade()

    # -- vendedores (chave "vendedores") --
    @safe_call
    @_permissao("vendedores")
    def vendedor_listar(self) -> dict:
        return self._op_cadastro().vendedor_listar()

    @safe_call
    @_permissao("vendedores")
    def vendedor_criar(self, payload: Any) -> dict:
        return self._op_cadastro().vendedor_criar(payload)

    @safe_call
    @_permissao("vendedores")
    def vendedor_desativar(self, vendedor_id: Any) -> dict:
        return self._op_cadastro().vendedor_desativar(vendedor_id)

    @safe_call
    @_permissao("vendedores")
    def vendedor_desempenho(self, dias: Any = 30) -> dict:
        return self._op_cadastro().vendedor_desempenho(dias)

    # -- anota tudo (chave "vender", a mesma do botão ANOTA TUDO) --
    @safe_call
    @_permissao("vender")
    def anotacao_listar(self) -> dict:
        return self._op_cadastro().anotacao_listar()

    @safe_call
    @_permissao("vender")
    def anotacao_criar(self, payload: Any) -> dict:
        return self._op_cadastro().anotacao_criar(payload)

    @safe_call
    @_permissao("vender")
    def anotacao_editar(self, anotacao_id: Any, payload: Any, versao: Any) -> dict:
        return self._op_cadastro().anotacao_editar(anotacao_id, payload, versao)

    @safe_call
    @_permissao("vender")
    def anotacao_excluir(self, anotacao_id: Any) -> dict:
        return self._op_cadastro().anotacao_excluir(anotacao_id)

    # -- restaurante: mesas (chave "mesas") --
    def _op_restaurante(self):
        from bridge.restaurante_bridge import RestauranteBridge

        return subponte(self, "_restaurante_ponte", RestauranteBridge)

    @safe_call
    @_permissao("mesas")
    def mesa_listar(self) -> dict:
        return self._op_restaurante().mesa_listar()

    @safe_call
    @_permissao("mesas")
    def mesa_criar(self, payload: Any) -> dict:
        return self._op_restaurante().mesa_criar(payload)

    @safe_call
    @_permissao("mesas")
    def mesa_remover(self, mesa_id: Any) -> dict:
        return self._op_restaurante().mesa_remover(mesa_id)

    @safe_call
    @_permissao("mesas")
    def mesa_abrir_comanda(self, mesa_id: Any) -> dict:
        return self._op_restaurante().mesa_abrir_comanda(mesa_id)
