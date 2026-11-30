# -*- coding: utf-8 -*-
"""
Tira os 6 screenshots (login, PDV e Dashboard; claro e escuro; 1366x768) do app empacotado.

Uso: python tools/screenshots_dist.py <caminho do EstokeAoCubo.exe> <pasta de saída>
Cria um ESTOKE_DATA_DIR temporário, faz primeiro acesso + login pela ponte e usa o CDP do WebView2.
Ferramenta de desenvolvimento (fora do build).
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tools"))
import harness_smoke as h  # noqa: E402
from prova_csp_boot import _porta_livre  # noqa: E402


def main(exe: str, saida: str) -> int:
    out = pathlib.Path(saida)
    out.mkdir(parents=True, exist_ok=True)
    dados = tempfile.mkdtemp(prefix="estoke_shot_")
    porta = _porta_livre()
    env = {**os.environ, "ESTOKE_DATA_DIR": dados, "ESTOKE_LOAD_DOTENV": "0",
           "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={porta}"}
    proc = subprocess.Popen([exe], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    c = None
    try:
        ws = None
        fim = time.monotonic() + 90
        while time.monotonic() < fim and not ws:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{porta}/json", timeout=1.0) as r:
                    for pg in json.loads(r.read().decode("utf-8")):
                        if pg.get("type") == "page" and "index.html" in pg.get("url", ""):
                            ws = pg["webSocketDebuggerUrl"]
            except Exception:
                time.sleep(0.5)
        if not ws:
            print("SHOTS_FALHOU sem CDP")
            return 1
        c = h.CDPClient(ws)
        c.call("Runtime.enable")
        c.call("Page.enable")
        c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})

        def esperar(expr: str, limite: float = 25.0) -> bool:
            fim_e = time.monotonic() + limite
            while time.monotonic() < fim_e:
                try:
                    if c.eval_js(expr):
                        return True
                except Exception:
                    pass
                time.sleep(0.3)
            return False

        def tema(t: str) -> None:
            c.eval_js(f"document.documentElement.setAttribute('data-theme', '{t}')")
            time.sleep(1.2)

        esperar("!!(window.pywebview && window.pywebview.api && window.pywebview.api.login)")
        c.eval_js("window.pywebview.api.complete_first_access('variados', true).then(r => window.__fa = r)")
        esperar("window.__fa !== undefined")
        c.eval_js("location.hash = '#/'; location.reload()")
        time.sleep(3)
        esperar("!!(window.pywebview && window.pywebview.api && window.pywebview.api.login)")
        time.sleep(1.5)
        for t in ("light", "dark"):
            tema(t)
            c.screenshot(str(out / f"login_{'claro' if t == 'light' else 'escuro'}.png"))
        c.eval_js("window.pywebview.api.login('admincentral', 'admin9438').then(r => window.__lg = r)")
        esperar("window.__lg !== undefined")
        print("login:", c.eval_js("JSON.stringify(window.__lg && window.__lg.ok)"))
        c.eval_js("location.hash = '#/inicio'; setTimeout(() => location.reload(), 50)")
        time.sleep(2)
        esperar("!!document.querySelector('.topbar')")
        for _ in range(40):
            if (c.eval_js("document.querySelectorAll('.chart-card, .card svg').length") or 0) >= 2:
                break
            time.sleep(0.5)
        time.sleep(1.5)
        for t in ("light", "dark"):
            tema(t)
            c.screenshot(str(out / f"dashboard_{'claro' if t == 'light' else 'escuro'}.png"))
        c.eval_js("location.hash = '#/t/vender'")
        esperar("!!document.querySelector('#pdv-busca')")
        time.sleep(2)
        for t in ("light", "dark"):
            tema(t)
            c.screenshot(str(out / f"pdv_{'claro' if t == 'light' else 'escuro'}.png"))
        print("SHOTS_OK", sorted(p.name for p in out.glob("*.png")))
        return 0
    finally:
        if c is not None:
            c.close()
        # encerra só a árvore que este script abriu (app + msedgewebview2 filhos)
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
