# -*- coding: utf-8 -*-
"""
Prova em runtime real (PyWebView + WebView2) de que métodos herdados dos mixins da fachada
(``bridge/fachada_*.py``) aparecem em ``window.pywebview.api``.

Uso (com ESTOKE_DATA_DIR isolado):  python tools/prova_exposicao_api.py
Sai com 0 e imprime ``EXPOSICAO_OK`` quando todos os métodos públicos esperados estão no JS.
Ferramenta de desenvolvimento: fica fora do build (spec não empacota ``tools/``).
"""
from __future__ import annotations

import inspect
import json
import os
import sys
import threading

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)


def _metodos_publicos(obj) -> set[str]:
    # Mesmo critério do webview.util.get_functions: dir + sem "_" + método/função
    return {n for n in dir(obj) if not n.startswith("_") and (inspect.ismethod(getattr(obj, n)) or inspect.isfunction(getattr(obj, n)))}


def main() -> int:
    if not os.environ.get("ESTOKE_DATA_DIR"):
        print("Defina ESTOKE_DATA_DIR isolado antes de rodar.", file=sys.stderr)
        return 2
    import webview

    from bridge import EstokeBridge
    from bridge.fachada_comum import FachadaComumMixin

    api = EstokeBridge(update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")))
    esperados_mixin = _metodos_publicos(FachadaComumMixin)
    esperados = _metodos_publicos(api)
    resultado: dict = {}

    janela = webview.create_window("prova-exposicao", html="<html><body>ok</body></html>", js_api=api, hidden=True)

    def _coletar() -> None:
        import time

        try:
            # Espera o window.pywebview.api ser injetado (até ~10 s) e lê as chaves de forma síncrona
            for _ in range(100):
                bruto = janela.evaluate_js(
                    "(window.pywebview && window.pywebview.api) ? JSON.stringify(Object.keys(window.pywebview.api)) : ''"
                )
                if bruto:
                    resultado["js"] = sorted(json.loads(bruto))
                    break
                time.sleep(0.1)
        except Exception as exc:  # pragma: no cover - diagnóstico
            resultado["erro"] = repr(exc)
        finally:
            janela.destroy()

    webview.start(_coletar, private_mode=True)
    api._shutdown()

    js = set(resultado.get("js") or [])
    faltando_mixin = sorted(esperados_mixin - js)
    faltando = sorted(esperados - js)
    print(json.dumps({"no_js": len(js), "esperados": len(esperados), "mixin_comum": sorted(esperados_mixin),
                      "faltando_mixin": faltando_mixin, "faltando": faltando, "erro": resultado.get("erro")}, ensure_ascii=False))
    if js and not faltando and not faltando_mixin:
        print("EXPOSICAO_OK")
        return 0
    print("EXPOSICAO_FALHOU")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
