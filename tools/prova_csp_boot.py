# -*- coding: utf-8 -*-
"""
Prova da CSP estrita (D2) no app real: sobe ``main.py --ui=web`` com WebView2 em depuração remota,
faz primeiro acesso + login pela própria ponte, abre Início (gráficos) e PDV e falha se o console
tiver qualquer violação de CSP ou erro. Ferramenta de desenvolvimento (fora do build).

Uso: python tools/prova_csp_boot.py   (cria ESTOKE_DATA_DIR temporário sozinho)
"""
from __future__ import annotations

import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tools"))
import harness_smoke as h  # noqa: E402  (reaproveita o cliente CDP stdlib)


def _porta_livre() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def main() -> int:
    dados = tempfile.mkdtemp(prefix="estoke_csp_")
    porta = _porta_livre()
    env = {**os.environ, "ESTOKE_DATA_DIR": dados, "ESTOKE_LOAD_DOTENV": "0",
           "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={porta}"}
    proc = subprocess.Popen([sys.executable, "main.py", "--ui=web"], cwd=RAIZ, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    c = None
    try:
        ws = None
        fim = time.monotonic() + 60
        while time.monotonic() < fim and not ws:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{porta}/json", timeout=1.0) as r:  # CDP local
                    for pg in json.loads(r.read().decode("utf-8")):
                        if pg.get("type") == "page" and "index.html" in pg.get("url", ""):
                            ws = pg["webSocketDebuggerUrl"]
            except Exception:
                time.sleep(0.5)
        if not ws:
            print("CSP_BOOT_FALHOU sem CDP")
            return 1
        c = h.CDPClient(ws)
        c.call("Runtime.enable")  # também liga Log (violações de CSP)
        c.call("Page.enable")
        c.call("Page.reload")
        time.sleep(3)

        def js(expr: str):
            return c.eval_js(expr)

        def esperar(expr: str, limite: float = 20.0) -> bool:
            # Espera por condição (o boot sob carga varia muito); sleep fixo deixava a prova intermitente
            fim_espera = time.monotonic() + limite
            while time.monotonic() < fim_espera:
                try:
                    if js(expr):
                        return True
                except Exception:
                    pass
                time.sleep(0.25)
            return False

        esperar("!!(window.pywebview && window.pywebview.api && window.pywebview.api.login)")
        js("window.__csp = []; document.addEventListener('securitypolicyviolation', e => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));")
        js("window.pywebview.api.complete_first_access('variados', true).then(r => window.__fa = r)")
        esperar("window.__fa !== undefined")
        js("window.pywebview.api.login('admincentral', 'admin9438').then(r => window.__lg = r)")
        esperar("window.__lg !== undefined")
        js("location.hash = '#/inicio'; setTimeout(() => location.reload(), 50)")
        time.sleep(1)
        esperar("!!document.querySelector('.topbar')")
        js("window.__csp = window.__csp || []; document.addEventListener('securitypolicyviolation', e => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));")
        diag = js("JSON.stringify({hash: location.hash, fa: window.__fa || null, lg: window.__lg ? window.__lg.ok : null, txt: document.body.innerText.slice(0, 120)})")
        graficos = 0
        for _ in range(40):  # espera o dashboard montar os cards de gráfico
            graficos = js("document.querySelectorAll('.chart-card, .card svg').length") or 0
            if graficos >= 2:
                break
            time.sleep(0.5)
        js("location.hash = '#/t/vender'")
        pdv = esperar("!!document.querySelector('#pdv-busca')")
        time.sleep(1)  # deixa o PDV terminar de montar antes de ler violações e console
        violacoes = js("JSON.stringify(window.__csp || [])")
        erros = list(c.console_errors)
        print(json.dumps({"diag": diag, "svgs_inicio": graficos, "pdv": pdv, "violacoes": violacoes, "erros_console": erros[:5]}, ensure_ascii=False))
        if graficos and pdv and violacoes == "[]" and not erros:
            print("CSP_BOOT_OK")
            return 0
        print("CSP_BOOT_FALHOU")
        return 1
    finally:
        if c is not None:
            c.close()
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
