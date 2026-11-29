# -*- coding: utf-8 -*-
"""
Análise do EstokeAoCubo.spec sem PyInstaller instalado (Marco 4).

Executa o spec com um PyInstaller falso que só registra o que seria empacotado: ``datas``,
``hiddenimports`` e o script de entrada. ``collect_submodules`` usa ``pkgutil`` sobre o código do
repo; ``collect_all``/``collect_data_files`` de terceiros viram vazios (não interessam aqui).
Uso: python tools/analisar_spec.py  → imprime JSON e sai 0 quando os encaixes do Marco 4 entram
e ``tools/`` / ``web/dev`` ficam de fora.
"""
from __future__ import annotations

import importlib
import json
import os
import pkgutil
import sys
import types

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _collect_submodules(pacote: str) -> list[str]:
    try:
        mod = importlib.import_module(pacote)
    except Exception:
        return []
    caminho = getattr(mod, "__path__", None)
    if not caminho:
        return [pacote]
    return [pacote] + [f"{pacote}.{m.name}" for m in pkgutil.walk_packages(caminho)]


def analisar() -> dict:
    registro: dict = {}

    class _Analysis:
        def __init__(self, scripts, **kw):
            registro["scripts"] = scripts
            registro["datas"] = kw.get("datas", [])
            registro["hiddenimports"] = kw.get("hiddenimports", [])
            self.pure, self.scripts, self.binaries, self.datas, self.zipfiles, self.zipped_data = [], [], [], [], [], []

    def _nada(*_a, **_k):
        return types.SimpleNamespace()

    falso = types.ModuleType("PyInstaller")
    utils = types.ModuleType("PyInstaller.utils")
    hooks = types.ModuleType("PyInstaller.utils.hooks")
    hooks.collect_all = lambda _p: ([], [], [])
    hooks.collect_data_files = lambda *_a, **_k: []
    hooks.collect_submodules = _collect_submodules
    sys.modules.update({"PyInstaller": falso, "PyInstaller.utils": utils, "PyInstaller.utils.hooks": hooks})
    globais = {"__name__": "__spec__", "Analysis": _Analysis, "PYZ": _nada, "EXE": _nada, "COLLECT": _nada,
               "SPEC": os.path.join(RAIZ, "EstokeAoCubo.spec"), "SPECPATH": RAIZ}
    cwd = os.getcwd()
    os.chdir(RAIZ)
    sys.path.insert(0, RAIZ)
    try:
        with open("EstokeAoCubo.spec", encoding="utf-8") as fh:
            exec(compile(fh.read(), "EstokeAoCubo.spec", "exec"), globais)  # noqa: S102 (spec do próprio repo)
    finally:
        os.chdir(cwd)
    return registro


def main() -> int:
    reg = analisar()
    destinos = sorted({os.path.join(d, os.path.basename(o)).replace("\\", "/") for o, d in reg["datas"]})
    hidden = set(reg["hiddenimports"])
    esperado_bridge = {"bridge", "bridge.fachada_comum", "bridge.fachada_catalogo", "bridge.fachada_financeiro",
                       "bridge.fachada_operacao", "bridge.arquivos_bridge", "bridge.pdv_bridge"}
    esperado_web = {"web/index.html", "web/js/telas/registro.js", "web/js/pages/catalogo/index.js",
                    "web/js/pages/financeiro/index.js", "web/js/pages/operacao/index.js",
                    "web/styles/pages/catalogo.css", "web/styles/pages/financeiro.css", "web/styles/pages/operacao.css"}
    faltando = sorted((esperado_bridge - hidden) | (esperado_web - set(destinos)))
    vazando = sorted(d for d in destinos if d.startswith("web/dev/") or d.startswith("tools/"))
    print(json.dumps({"datas": len(destinos), "hiddenimports": len(hidden), "faltando": faltando, "vazando": vazando}, ensure_ascii=False))
    if faltando or vazando:
        print("SPEC_ANALISE_FALHOU")
        return 1
    print("SPEC_ANALISE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
