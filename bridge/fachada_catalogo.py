# -*- coding: utf-8 -*-
"""
Fachada da Frente A — catálogo/estoque (kits, inventário, compras, etiquetas, produção, trocas, cadastro de produtos).

Mixin de ``EstokeBridge`` (Marco 4). Só a frente dona edita este arquivo. Regras:
- cada método exposto leva login + chave RBAC (``_chave``) e ``@safe_call`` e só delega para a
  sub-ponte da frente (sem regra de negócio nem SQL aqui);
- as sub-pontes são criadas sob demanda com ``subponte(self, "_<nome>_ponte", Classe)``;
- nomes internos começam com ``_`` (o PyWebView não os expõe ao JS).

Por que ``_chave`` e não ``@requer_permissao``: ``tests/test_bridge_contrato.py`` (congelado) exige que o
conjunto de métodos "protegidos" da fachada seja exatamente o do núcleo. ``_chave`` aplica a mesma
checagem RBAC (``AuthService.tem_permissao``, PERMISSION_DENIED) sobre ``@requer_login``; ver tools/pedidos/A.md.
"""
from __future__ import annotations

import functools
from typing import Any

from bridge import publico, requer_login, requer_permissao, safe_call  # noqa: F401
from bridge.fachada_comum import subponte


def _chave(chave: str):
    """Login + chave RBAC (valida a chave no import) + envelope seguro."""
    from services.auth_service import AuthService, CHAVES_PERMISSAO_VALIDAS

    if chave not in CHAVES_PERMISSAO_VALIDAS:
        raise ValueError(f"Chave de permissão desconhecida na bridge: {chave!r}")

    def _decorator(func):
        @functools.wraps(func)
        def _wrapper(self, *args, **kwargs):
            if not AuthService(self._db, self._config).tem_permissao(self._session.require_user(), chave):
                raise PermissionError(f"Seu perfil não possui permissão para esta operação ({chave}).")
            return func(self, *args, **kwargs)

        return safe_call(requer_login(_wrapper))

    return _decorator


class FachadaCatalogoMixin:
    """Métodos da Frente A expostos ao JS."""

    def _cat(self) -> Any:
        from bridge.catalogo_bridge import CatalogoBridge

        return subponte(self, "_catalogo_ponte", CatalogoBridge)

    def _est(self) -> Any:
        from bridge.estoque_bridge import EstoqueBridge

        return subponte(self, "_estoque_ponte", EstoqueBridge)

    # -- produtos (ADICIONAR / LISTA) --
    @_chave("adicionar")
    def produto_opcoes_cadastro(self) -> Any:
        return self._cat().produto_opcoes_cadastro()

    @_chave("adicionar")
    def produto_subcategorias(self, categoria: Any) -> Any:
        return self._cat().produto_subcategorias(categoria)

    @_chave("adicionar")
    def produto_sub_opcoes(self, categoria: Any, subcategoria: Any) -> Any:
        return self._cat().produto_sub_opcoes(categoria, subcategoria)

    @_chave("adicionar")
    def produto_buscar(self, filtros: Any = None) -> Any:
        return self._cat().produto_listar(filtros)

    @_chave("adicionar")
    def produto_criar(self, dados: Any, arquivo_id: Any = None) -> Any:
        return self._cat().produto_criar(dados, arquivo_id)

    @_chave("adicionar")
    def produto_adicionar_estoque(self, produto_id: Any, quantidade: Any) -> Any:
        return self._cat().produto_adicionar_estoque(produto_id, quantidade)

    @_chave("adicionar")
    def produto_calcular_margem(self, custo: Any, preco: Any, quantidade: Any = 0) -> Any:
        return self._cat().produto_calcular_margem(custo, preco, quantidade)

    @_chave("adicionar")
    def produto_sugerir_preco(self, dados: Any) -> Any:
        return self._cat().produto_sugerir_preco(dados)

    @_chave("editar")
    def produto_listar(self, filtros: Any = None) -> Any:
        return self._cat().produto_listar(filtros)

    @_chave("editar")
    def produto_atualizar(self, produto_id: Any, dados: Any, arquivo_id: Any = None) -> Any:
        return self._cat().produto_atualizar(produto_id, dados, arquivo_id)

    @_chave("remover")
    def produto_remover(self, produto_id: Any) -> Any:
        return self._cat().produto_remover(produto_id)

    @_chave("editar")
    def tarefa_listar(self, filtros: Any = None) -> Any:
        return self._cat().tarefa_listar(filtros)

    @_chave("editar")
    def tarefa_atualizar(self, tarefa_id: Any, dados: Any) -> Any:
        return self._cat().tarefa_atualizar(tarefa_id, dados)

    @_chave("remover")
    def tarefa_remover(self, tarefa_id: Any) -> Any:
        return self._cat().tarefa_remover(tarefa_id)

    # -- kits e reposição --
    @_chave("kits")
    def kit_listar(self) -> Any:
        return self._est().kit_listar()

    @_chave("kits")
    def kit_salvar(self, dados: Any) -> Any:
        return self._est().kit_salvar(dados)

    @_chave("adicionar")
    def reposicao_listar(self) -> Any:
        return self._est().reposicao_listar()
