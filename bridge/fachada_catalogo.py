# -*- coding: utf-8 -*-
"""
Fachada da Frente A — catálogo/estoque (kits, inventário, compras, etiquetas, produção, trocas, cadastro de produtos).

Mixin de ``EstokeBridge`` (Marco 4). Só a frente dona edita este arquivo. Regras:
- cada método exposto leva ``@safe_call`` + ``@publico``/``@requer_login``/``@requer_permissao(chave)``
  e só delega para a sub-ponte da frente (sem regra de negócio nem SQL aqui);
- a sub-ponte é criada sob demanda com ``subponte(self, "_<nome>_ponte", Classe)``;
- nomes internos começam com ``_`` (o PyWebView não os expõe ao JS).
"""
from __future__ import annotations

from bridge import publico, requer_login, requer_permissao, safe_call  # noqa: F401
from bridge.fachada_comum import subponte  # noqa: F401


class FachadaCatalogoMixin:
    """Métodos da Frente expostos ao JS (vazio até o swarm)."""
