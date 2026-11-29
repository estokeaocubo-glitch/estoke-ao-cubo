# -*- coding: utf-8 -*-
"""
Marco 4: a fachada EstokeBridge herda os mixins das frentes e o PyWebView expõe os métodos herdados.
O critério replicado é o de ``webview.util.get_functions`` (dir + sem "_" + método/função);
a prova em runtime real fica em ``tools/prova_exposicao_api.py``.
"""
from __future__ import annotations

import inspect

from bridge import EstokeBridge
from bridge.fachada_catalogo import FachadaCatalogoMixin
from bridge.fachada_comum import FachadaComumMixin
from bridge.fachada_financeiro import FachadaFinanceiroMixin
from bridge.fachada_operacao import FachadaOperacaoMixin

MIXINS = (FachadaComumMixin, FachadaCatalogoMixin, FachadaFinanceiroMixin, FachadaOperacaoMixin)


def _expostos_pelo_pywebview(obj) -> set[str]:
    return {n for n in dir(obj) if not n.startswith("_") and (inspect.ismethod(getattr(obj, n)) or inspect.isfunction(getattr(obj, n)))}


def test_fachada_herda_os_mixins():
    for m in MIXINS:
        assert issubclass(EstokeBridge, m)


def test_metodo_herdado_de_mixin_e_exposto():
    class _MixinTeste:
        def metodo_da_frente(self, x):
            return x

    class _Fachada(EstokeBridge, _MixinTeste):
        pass

    nomes = _expostos_pelo_pywebview(_Fachada.__new__(_Fachada))
    assert "metodo_da_frente" in nomes
    assert {"selecionar_arquivo", "selecionar_pasta"} <= nomes


def test_mixins_das_frentes_so_expoem_metodos_decorados():
    for m in MIXINS:
        for nome, val in vars(m).items():
            if nome.startswith("_") or not callable(val):
                continue
            assert getattr(val, "_bridge_access", None) in {"publico", "autenticado", "protegido"}, f"{m.__name__}.{nome} sem decorador de acesso"
            assert getattr(val, "__wrapped__", None) is not None, f"{m.__name__}.{nome} sem @safe_call"


def test_nenhum_metodo_duplicado_entre_mixins_e_fachada():
    vistos: dict[str, str] = {}
    for m in MIXINS:
        for nome in (n for n in vars(m) if not n.startswith("_")):
            assert nome not in vistos, f"{nome} em {m.__name__} e {vistos[nome]}"
            assert nome not in vars(EstokeBridge), f"{nome} do mixin {m.__name__} é sombreado pela fachada"
            vistos[nome] = m.__name__
