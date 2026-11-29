# -*- coding: utf-8 -*-
"""
Fachada comum do Marco 4 (commit de integração; nenhuma frente edita este arquivo).

Mixin de ``EstokeBridge``: o PyWebView expõe ao JS os métodos públicos herdados (``dir`` +
``inspect.ismethod``), então cada frente declara os seus num mixin próprio sem tocar em
``bridge/__init__.py``. Sub-pontes são criadas sob demanda e guardadas em atributos ``_``
(o PyWebView ignora nomes com ``_``).
"""
from __future__ import annotations

import threading
from typing import Any

from bridge import publico, requer_login, safe_call  # noqa: F401  (decoradores já definidos no pacote)

_LOCK_SUBPONTES = threading.Lock()


def subponte(root: Any, atributo: str, fabrica: Any) -> Any:
    """Cria (uma vez, com lock) e devolve a sub-ponte guardada em ``root.<atributo>``."""
    atual = getattr(root, atributo, None)
    if atual is not None:
        return atual
    with _LOCK_SUBPONTES:
        atual = getattr(root, atributo, None)
        if atual is None:
            atual = fabrica(root)
            setattr(root, atributo, atual)
        return atual


class FachadaComumMixin:
    """Métodos compartilhados pelas frentes (seleção de arquivo/pasta com identificador opaco)."""

    def _arquivos(self) -> Any:
        from bridge.arquivos_bridge import ArquivosBridge

        return subponte(self, "_arquivos_ponte", ArquivosBridge)

    @safe_call
    @requer_login
    def selecionar_arquivo(self, tipos: Any = None) -> Any:
        return self._arquivos().selecionar_arquivo(tipos)

    @safe_call
    @requer_login
    def selecionar_pasta(self) -> Any:
        return self._arquivos().selecionar_pasta()
