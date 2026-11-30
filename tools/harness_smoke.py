# -*- coding: utf-8 -*-
"""
Smoke E2E e captura de screenshots na harness `web/dev/preview.html`
usando servidor HTTP estático em 127.0.0.1 + Chrome DevTools Protocol (stdlib pura).

Ferramenta de desenvolvimento (r2): fica em tools/ e nunca entra no spec.
Saídas (screenshots e o payload capturado do PDV) vão para --out-dir ou para um
diretório de tempfile.mkdtemp(); nunca grava em tests/fixtures/.
Usa o Chrome ou o Edge já instalados (sem instalar pacote).
"""
from __future__ import annotations

import argparse
import base64
import functools
import hashlib
import http.server
import json
import os
import pathlib
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

RAIZ_REPO = pathlib.Path(__file__).resolve().parents[1]
WEB_ROOT = str(RAIZ_REPO / "web")


def _localizar_navegador() -> str:
    """Chrome ou Edge instalados; a variável ESTOKE_CDP_BROWSER tem prioridade."""
    candidatos = [os.environ.get("ESTOKE_CDP_BROWSER", "")]
    for base in (
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
        os.environ.get("LOCALAPPDATA", ""),
    ):
        if not base:
            continue
        candidatos.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
        candidatos.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
    for caminho in candidatos:
        if caminho and os.path.isfile(caminho):
            return caminho
    raise SystemExit("Chrome/Edge não encontrado; defina ESTOKE_CDP_BROWSER.")


CHROME_PATH = _localizar_navegador()
# Nota r2: os scripts finalizam só animações finitas (finish() em animação infinita,
# como o orbe do fundo, lança InvalidStateError).


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, format, *args):
        pass


QuietHandler.extensions_map.update({".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"})


class LocalHTTP(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128


# Tempos coerentes entre si (o app só precisa ficar "pronto" uma vez por navegação; cada seletor depois
# disso é rápido). Máquina carregada (outros agentes/pytest em paralelo) deixa o Chrome 3-5x mais lento.
CDP_TIMEOUT_S = 30.0  # resposta de um comando CDP (navegação incluída)
CHROME_BOOT_TIMEOUT_S = 40.0  # Chrome headless com perfil novo até expor a porta de depuração
APP_PRONTO_TIMEOUT_S = 40.0  # documento novo carregado e "Carregando Preview…" substituído pelo shell


class CDPClient:
    def __init__(self, ws_url: str) -> None:
        assert ws_url.startswith("ws://")
        rest = ws_url[5:]
        host_port, path = rest.split("/", 1)
        host, port_s = host_port.split(":")
        self.sock = socket.create_connection((host, int(port_s)), timeout=CDP_TIMEOUT_S)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET /{path} HTTP/1.1\r\n"
            f"Host: {host_port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.sock.recv(4096)
        self._msg_id = 0
        self.console_errors = []

    def _send_frame(self, text: str) -> None:
        data = text.encode("utf-8")
        mask = os.urandom(4)
        header = bytearray([0x81])
        n = len(data)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(bytes(header) + masked)

    def _recv_exact(self, n: int) -> bytes:
        out = bytearray()
        while len(out) < n:
            chunk = self.sock.recv(n - len(out))
            if not chunk:
                raise ConnectionError("WebSocket closed")
            out.extend(chunk)
        return bytes(out)

    def _recv_frame(self) -> str:
        while True:
            b1, b2 = self._recv_exact(2)
            opcode = b1 & 0x0F
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            if b2 & 0x80:
                mask = self._recv_exact(4)
                raw = self._recv_exact(length)
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(raw))
            else:
                payload = self._recv_exact(length)
            if opcode == 0x8:
                raise ConnectionError("WS close")
            if opcode == 0x9:
                # Ping -> ignorar ou seguir
                continue
            if opcode == 0x1:
                return payload.decode("utf-8")

    def call(self, method: str, params: dict | None = None) -> dict:
        self._msg_id += 1
        mid = self._msg_id
        self._send_frame(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self._recv_frame())
            if msg.get("method") == "Runtime.exceptionThrown":
                self.console_errors.append(json.dumps(msg["params"], ensure_ascii=False))
            elif msg.get("method") == "Runtime.consoleAPICalled" and msg["params"].get("type") == "error":
                self.console_errors.append(json.dumps(msg["params"], ensure_ascii=False))
            elif msg.get("method") == "Log.entryAdded" and msg["params"].get("entry", {}).get("level") == "error":
                # Violação de CSP e erros de rede/segurança chegam pelo domínio Log
                self.console_errors.append(json.dumps(msg["params"], ensure_ascii=False))
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} erro: {msg['error']}")
                if method == "Runtime.enable":
                    self.call("Log.enable")  # captura violações de CSP (D2) em todo cenário
                return msg.get("result", {})

    def eval_js(self, expr: str):
        res = self.call("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True})
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    def screenshot(self, out_path: str) -> None:
        res = self.call("Page.captureScreenshot", {"format": "png"})
        pathlib.Path(out_path).write_bytes(base64.b64decode(res["data"]))

    def close(self) -> None:
        try:
            self.sock.close()
        except Exception:
            pass


def start_server():
    handler = functools.partial(QuietHandler, directory=WEB_ROOT)
    srv = LocalHTTP(("127.0.0.1", 0), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, srv.server_address[1]


# Todo Chrome headless aberto pelo harness é encerrado na saída do processo (mesmo após assert
# ou exceção), para não deixar chrome.exe órfão consumindo memória entre rodadas.
_CHROMES_ABERTOS: list = []


def _encerrar_chromes_abertos() -> None:
    for proc in list(_CHROMES_ABERTOS):
        try:
            if proc.poll() is None:
                if sys.platform == "win32":
                    # /T derruba também os processos-filho (renderer, GPU) do Chrome
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10)
                else:
                    proc.kill()
        except Exception:
            pass
    _CHROMES_ABERTOS.clear()


import atexit  # noqa: E402

atexit.register(_encerrar_chromes_abertos)


def start_chrome(url: str, width: int, height: int):
    # Porta livre para remote debugging
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    dbg_port = s.getsockname()[1]
    s.close()

    profile_dir = tempfile.mkdtemp(prefix="estoke_cdp_")
    proc = subprocess.Popen(
        [
            CHROME_PATH,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            # Perfil novo a cada abertura: sem primeira execução, rede em segundo plano nem atualizador de
            # componentes disputando CPU/disco com a carga do app.
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-sync",
            "--disable-extensions",
            # Janela headless pode ser tratada como oculta/ocluída: timers e rAF ficam estrangulados e o
            # boot do app (módulos ES + animações) demora ou trava em "Carregando Preview…".
            "--disable-background-timer-throttling",
            "--disable-renderer-backgrounding",
            "--disable-backgrounding-occluded-windows",
            "--disable-features=CalculateNativeWinOcclusion,Translate",
            f"--remote-debugging-port={dbg_port}",
            f"--user-data-dir={profile_dir}",
            f"--window-size={width},{height}",
            url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _CHROMES_ABERTOS.append(proc)
    deadline = time.monotonic() + CHROME_BOOT_TIMEOUT_S
    ws_url = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{dbg_port}/json", timeout=1.0) as resp:
                pages = json.loads(resp.read().decode("utf-8"))
                for p in pages:
                    if p.get("type") == "page" and "webSocketDebuggerUrl" in p:
                        ws_url = p["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
        except Exception:
            time.sleep(0.2)
    if not ws_url:
        proc.kill()
        raise RuntimeError("Chrome CDP não respondeu a tempo.")
    return proc, ws_url, profile_dir


def close_chrome(cdp: CDPClient, proc: subprocess.Popen) -> None:
    cdp.close()
    try:
        if sys.platform == "win32" and proc.poll() is None:
            # terminate() no Windows só derruba o processo principal e deixa renderers órfãos
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10)
        else:
            proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    if proc in _CHROMES_ABERTOS:
        _CHROMES_ABERTOS.remove(proc)


def wait_selector(cdp: CDPClient, sel: str, timeout: float = 8.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ok = cdp.eval_js(f"Boolean(document.querySelector({json.dumps(sel)}))")
        if ok:
            return
        time.sleep(0.1)
    try:
        estado = cdp.eval_js("document.readyState + ' | boot=' + Boolean(document.querySelector('#app .boot'))")
    except Exception as exc:  # diagnóstico nunca mascara a falha original
        estado = f"indisponível ({exc})"
    raise AssertionError(f"Seletor não apareceu: {sel} (estado da página: {estado})")


def wait_text(cdp: CDPClient, text: str, timeout: float = 8.0) -> None:
    deadline = time.monotonic() + timeout
    last_txt = ""
    while time.monotonic() < deadline:
        last_txt = cdp.eval_js("document.body.innerText || ''") or ""
        if text in last_txt:
            return
        time.sleep(0.1)
    raise AssertionError(f"Texto não apareceu: {text!r}\n--- innerText ---\n{last_txt[-600:]}")


def run_caixa(port: int, shot_dir: pathlib.Path) -> None:
    base = f"http://127.0.0.1:{port}/dev/preview.html"
    # 1) Smoke funcional completo com perfil caixa (obriga modal supervisor na sangria e fechamento cego com 3 campos vazios):
    #    abrir -> suprimento -> sangria via modal -> validar campo vazio -> fechar cego -> histórico
    url_smoke = f"{base}?perfil=caixa&theme=light&route=/m/caixa&clean=1"
    proc, ws_url, _ = start_chrome(url_smoke, 1366, 768)
    cdp = CDPClient(ws_url)
    try:
        cdp.call("Runtime.enable")
        cdp.call("Page.enable")
        wait_selector(cdp, "#cx-abrir-valor")

        # Abrir caixa
        cdp.eval_js("""(() => {
          document.querySelector('#cx-abrir-valor').value = '200,00';
          document.querySelector('#cx-abrir-obs').value = 'Smoke Caixa';
          document.querySelector('form button[type=submit]').click();
        })()""")
        wait_text(cdp, "CAIXA ABERTO")
        assert not cdp.eval_js("document.body.innerText.includes('Esperado:')")

        # Ir para Sangrias / Suprimentos -> Suprimento
        cdp.eval_js("document.querySelector('#tab-cx-movimentos').click()")
        wait_selector(cdp, "#cx-mov-valor")
        cdp.eval_js("""(() => {
          document.querySelector('#cx-mov-valor').value = '50,00';
          document.querySelector('form button[type=submit]').click();
        })()""")
        wait_text(cdp, "Reforço de troco")

        # Mudar para Sangria -> submeter -> abre modal de supervisor -> autorizar
        cdp.eval_js("""(() => {
          const sel = document.querySelector('#cx-mov-tipo');
          sel.value = 'sangria';
          sel.dispatchEvent(new Event('change'));
          document.querySelector('#cx-mov-valor').value = '30,00';
          document.querySelector('form button[type=submit]').click();
        })()""")
        wait_selector(cdp, "#sup-login")
        cdp.eval_js("""(() => {
          document.querySelector('#sup-login').value = 'gerente';
          document.querySelector('#sup-senha').value = '123456';
          document.querySelector('.modal button[type=submit]').click();
        })()""")
        wait_text(cdp, "- R$ 30,00")

        # Voltar para aba Caixa -> garantir que os 3 campos começam vazios e barram submissão vazia
        cdp.eval_js("document.querySelector('#tab-cx-caixa').click()")
        wait_selector(cdp, "#cx-fechar-din")
        vazios = cdp.eval_js("[document.querySelector('#cx-fechar-din').value, document.querySelector('#cx-fechar-pix').value, document.querySelector('#cx-fechar-cart').value]")
        assert vazios == ["", "", ""], f"Esperava campos vazios no fechamento cego: {vazios}"
        cdp.eval_js("document.querySelector('form button[type=submit]').click()")
        wait_text(cdp, "Informe o valor contado (digite 0 se não houver)")

        # Preencher os 3 campos e fechar cego
        cdp.eval_js("""(() => {
          document.querySelector('#cx-fechar-din').value = '370,00';
          document.querySelector('#cx-fechar-pix').value = '0';
          document.querySelector('#cx-fechar-cart').value = '0';
          document.querySelector('form button[type=submit]').click();
        })()""")
        wait_text(cdp, "RESULTADO DA CONFERÊNCIA")

        # Conferir Histórico
        cdp.eval_js("document.querySelector('#tab-cx-historico').click()")
        wait_selector(cdp, ".data-table")
        assert cdp.console_errors == [], f"Erros no console: {cdp.console_errors}"
        print("SMOKE_CAIXA_HARNESS_OK")
    finally:
        cdp.close()
        proc.terminate()

    # 2) Screenshots nos 2 tamanhos e 2 temas com padrão visual novo + caixa aberto (reusa 1 instância Chrome)
    p, wurl, _ = start_chrome(f"{base}?perfil=caixa&theme=light&route=/m/caixa&clean=1", 1366, 768)
    c = CDPClient(wurl)
    try:
        c.call("Runtime.enable")
        c.call("Page.enable")
        wait_selector(c, "#cx-abrir-valor")
        c.eval_js("""(() => {
          document.querySelector('#cx-abrir-valor').value = '250,00';
          document.querySelector('form button[type=submit]').click();
        })()""")
        wait_selector(c, "#cx-fechar-din")
        for w, h in ((1366, 768), (1920, 1080)):
            for tema in ("light", "dark"):
                c.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False})
                c.eval_js(f"window.pywebview.api.set_theme({json.dumps(tema)}).then(() => document.documentElement.dataset.theme = {json.dumps(tema)})")
                time.sleep(0.35)
                out = shot_dir / f"caixa_padrao_{w}x{h}_{tema}.png"
                c.screenshot(str(out))
                assert c.console_errors == [], f"Erros no console ({w}x{h} {tema}): {c.console_errors}"
                print(f"SHOT_OK {out}")
    finally:
        close_chrome(c, p)


def run_servico(port: int, shot_dir: pathlib.Path) -> None:
    base = f"http://127.0.0.1:{port}/dev/preview.html"
    # 1) Smoke funcional: conferir cabeçalho sem emoji + rodapé amigável + registrar OS -> avançar -> nota sem custo
    url_smoke = f"{base}?perfil=vendedor&theme=light&nicho=loja_roupa&route=/t/servico&clean=1"
    proc, ws_url, _ = start_chrome(url_smoke, 1366, 768)
    cdp = CDPClient(ws_url)
    try:
        cdp.call("Runtime.enable")
        cdp.call("Page.enable")
        wait_selector(cdp, "#os-descricao")
        h1_txt = cdp.eval_js("document.querySelector('h1').textContent")
        assert h1_txt == "Ajustes e Costuras", f"Título inesperado: {h1_txt!r}"
        foot_txt = cdp.eval_js("document.querySelector('.sidebar-foot').innerText")
        assert "Loja de Roupas Geral" in foot_txt and "loja_roupa" not in foot_txt, foot_txt
        assert cdp.eval_js("document.body.innerText.includes('Peça / Item:')")

        cdp.eval_js("""(() => {
          document.querySelector('#os-descricao').value = 'Ajuste de barra de vestido';
          document.querySelector('#os-valor').value = '320,00';
          document.querySelector('#os-custo').value = '111,47';
          document.querySelector('#os-equip').value = 'Vestido Longo Azul';
          document.querySelector('#os-status').value = 'Recebido';
          document.querySelector('form button[type=submit]').click();
        })()""")
        wait_selector(cdp, ".nota-pre")
        nota_auto = cdp.eval_js("document.querySelector('.nota-pre').textContent")
        assert "320.00" in nota_auto or "320,00" in nota_auto
        assert "111.47" not in nota_auto and "111,47" not in nota_auto
        cdp.eval_js("document.querySelector('.modal button:not(.btn-primary)').click()")

        cdp.eval_js("document.querySelector('#tab-os-historico').click()")
        wait_text(cdp, "Ajuste de barra de vestido")
        cdp.eval_js("document.querySelector('[data-action=\"avancar-os\"]').click()")
        wait_text(cdp, "Em Ajuste")

        cdp.eval_js("document.querySelector('[data-action=\"nota-os\"]').click()")
        wait_selector(cdp, ".nota-pre")
        nota_txt = cdp.eval_js("document.querySelector('.nota-pre').textContent")
        assert "320.00" in nota_txt or "320,00" in nota_txt
        assert "111.47" not in nota_txt and "111,47" not in nota_txt
        assert cdp.console_errors == [], f"Erros no console: {cdp.console_errors}"
        print("SMOKE_SERVICO_HARNESS_OK")
    finally:
        cdp.close()
        proc.terminate()

    # 2) Screenshots nos 2 tamanhos e 2 temas com padrão visual novo (reusa 1 instância Chrome)
    p, wurl, _ = start_chrome(f"{base}?perfil=gerente&theme=light&nicho=loja_roupa&route=/t/servico&clean=1", 1366, 768)
    c = CDPClient(wurl)
    try:
        c.call("Runtime.enable")
        c.call("Page.enable")
        wait_selector(c, "#os-descricao")
        for w, h in ((1366, 768), (1920, 1080)):
            for tema in ("light", "dark"):
                c.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False})
                c.eval_js(f"window.pywebview.api.set_theme({json.dumps(tema)}).then(() => document.documentElement.dataset.theme = {json.dumps(tema)})")
                time.sleep(0.35)
                out = shot_dir / f"servico_padrao_{w}x{h}_{tema}.png"
                c.screenshot(str(out))
                assert c.console_errors == [], f"Erros no console ({w}x{h} {tema}): {c.console_errors}"
                print(f"SHOT_OK {out}")
    finally:
        close_chrome(c, p)


def _capturar_4_temas(c: CDPClient, shot_dir: pathlib.Path, prefixo: str) -> None:
    for tema in ("light", "dark"):
        c.eval_js(
            f"(async () => {{ document.documentElement.dataset.theme = {json.dumps(tema)}; "
            f"await window.pywebview.api.set_theme({json.dumps(tema)}); "
            f"document.getAnimations().forEach(a => {{ const t = a.effect && a.effect.getComputedTiming(); if (t && Number.isFinite(t.endTime)) a.finish(); }}); "
            f"await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); }})()"
        )
        time.sleep(0.20)
        c.eval_js("document.getAnimations().forEach(a => { const t = a.effect && a.effect.getComputedTiming(); if (t && Number.isFinite(t.endTime)) a.finish(); });")
        for w, h in ((1366, 768), (1920, 1080)):
            c.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False})
            c.eval_js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            out = shot_dir / f"{prefixo}_{w}x{h}_{tema}.png"
            c.screenshot(str(out))
            assert c.console_errors == [], f"Erros no console ({prefixo} {w}x{h} {tema}): {c.console_errors}"
            print(f"SHOT_OK {out}", flush=True)


def aguardar_app_pronto(c: CDPClient, timeout: float = APP_PRONTO_TIMEOUT_S) -> None:
    """Espera o DOCUMENTO NOVO (marca ``__smoke_nav`` do anterior sumiu) terminar de carregar e o shell
    trocar o "Carregando Preview…". Só depois disso o tempo de cada seletor é medido: a carga do primeiro
    módulo (importações ES em cascata, Chrome frio) deixa de ser confundida com tela que não renderiza."""
    deadline = time.monotonic() + timeout
    estado = ""
    while time.monotonic() < deadline:
        try:
            estado = c.eval_js(
                "(window.__smoke_nav === undefined && document.readyState === 'complete' "
                "&& !document.querySelector('#app .boot')) ? 'ok' : "
                "('nav=' + window.__smoke_nav + ' ready=' + document.readyState)"
            )
        except RuntimeError:  # contexto destruído no meio da troca de documento: tentar de novo
            estado = "troca de documento"
        if estado == "ok":
            return
        time.sleep(0.1)
    raise AssertionError(f"App não ficou pronto em {timeout:.0f}s (último estado: {estado})")


def _navegar(c: CDPClient, url: str, selector: str) -> None:
    c.console_errors.clear()
    c.eval_js("window.__smoke_nav = 1")  # sumirá quando o documento novo substituir este
    c.call("Page.navigate", {"url": url})
    aguardar_app_pronto(c)
    wait_selector(c, selector, timeout=12.0)


def _coletar_chamadas(c: CDPClient, acumulado: list[dict]) -> None:
    chamadas = c.eval_js("window.__chamadas || []") or []
    if isinstance(chamadas, list):
        acumulado.extend(chamadas)


def run_pdv(port: int, shot_dir: pathlib.Path) -> None:
    base = f"http://127.0.0.1:{port}/dev/preview.html"
    chamadas_acumuladas: list[dict] = []
    cenarios_replay = (
        "dinheiro_exato_vazio",
        "dinheiro_com_troco",
        "pagamento_misto",
        "pix_qr_svg",
        "suspensa_e_retomada",
        "desconto_supervisor",
        "remover_item_supervisor",
    )

    # Reutiliza 1 única instância do Chrome durante todo o smoke do PDV para evitar sobrecarga de sockets/threads
    p, wurl, _ = start_chrome(f"{base}?perfil=admin&theme=light&route=/t/vender&caixa=aberto&clean=1", 1366, 768)
    c = CDPClient(wurl)
    try:
        c.call("Runtime.enable")
        c.call("Page.enable")
        wait_selector(c, "#pdv-busca")

        # 1a-0. Dinheiro exato com campo vazio (Café = R$ 25 -> envia null -> Troco R$ 0,00)
        c.eval_js("window.__cenarioAtual = 'dinheiro_exato_vazio'")
        c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click()")
        wait_text(c, "R$ 25,00")
        c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
        wait_selector(c, "#pdv-pg-recebido")
        assert c.eval_js("document.querySelector('#pdv-pg-recebido').value") == ""
        c.eval_js("document.querySelector('#pdv-btn-confirmar-pgto').click()")
        wait_text(c, "concluída")

        # 1a. Dinheiro com troco (Café x 2 = R$ 50 -> R$ 100 -> Troco R$ 50)
        c.eval_js("window.__cenarioAtual = 'dinheiro_com_troco'")
        c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click(); document.querySelector('[data-prod-id=\"1\"]').click();")
        wait_text(c, "R$ 50,00")
        c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
        wait_selector(c, "#pdv-pg-recebido")
        c.eval_js("""(() => {
          const inp = document.querySelector('#pdv-pg-recebido');
          inp.value = '100,00';
          inp.dispatchEvent(new Event('input'));
        })()""")
        wait_text(c, "Troco: R$ 50,00")
        c.eval_js("document.querySelector('#pdv-btn-confirmar-pgto').click()")
        wait_text(c, "concluída")

        # 1b. Pagamento Misto (Café + Biscoito = R$ 35 -> linhas iniciam vazias; digita R$ 15 + R$ 20)
        c.eval_js("window.__cenarioAtual = 'pagamento_misto'")
        c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click(); document.querySelector('[data-prod-id=\"2\"]').click();")
        wait_text(c, "R$ 35,00")
        c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
        wait_selector(c, "[data-forma-tab='Misto']")
        c.eval_js("document.querySelector(\"[data-forma-tab='Misto']\").click()")
        wait_selector(c, ".pdv-misto-row input")
        c.eval_js("""(() => {
          const inps = document.querySelectorAll('.pdv-misto-row input');
          inps[0].value = '15,00';
          inps[0].dispatchEvent(new Event('input'));
          inps[0].dispatchEvent(new Event('blur'));
          inps[1].value = '20,00';
          inps[1].dispatchEvent(new Event('input'));
          inps[1].dispatchEvent(new Event('blur'));
        })()""")
        wait_text(c, "Soma conferida: R$ 35,00")
        c.eval_js("document.querySelector('#pdv-btn-confirmar-pgto').click()")
        wait_text(c, "R$ 35,00")

        # 1c. PIX com QR SVG visível
        c.eval_js("window.__cenarioAtual = 'pix_qr_svg'")
        c.eval_js("document.querySelector('[data-prod-id=\"2\"]').click()")
        wait_text(c, "R$ 10,00")
        c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
        wait_selector(c, "[data-forma-tab='PIX']")
        c.eval_js("document.querySelector(\"[data-forma-tab='PIX']\").click()")
        wait_selector(c, "#pdv-pix-qr svg path")
        c.eval_js("document.querySelector('#pdv-btn-confirmar-pgto').click()")
        wait_text(c, "concluída")

        # 1d. Venda suspensa e retomada
        c.eval_js("window.__cenarioAtual = 'suspensa_e_retomada'")
        c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click()")
        wait_text(c, "R$ 25,00")
        c.eval_js("document.querySelector('#pdv-btn-suspender').click()")
        wait_text(c, "suspensa.")
        c.eval_js("document.querySelector('#pdv-btn-suspensas').click()")
        wait_selector(c, "[data-action='retomar-suspensa']")
        c.eval_js("document.querySelector('[data-action=\"retomar-suspensa\"]').click()")
        wait_text(c, "retomada no carrinho.")

        # Screenshots Estado 1: Carrinho cheio (limpa toasts anteriores antes da captura)
        c.eval_js("window.__cenarioAtual = 'screenshots'")
        c.eval_js("document.querySelector('[data-prod-id=\"2\"]').click()")
        wait_text(c, "R$ 35,00")
        c.eval_js("const t = document.querySelector('#toasts'); if (t) t.innerHTML = '';")
        _capturar_4_temas(c, shot_dir, "pdv_carrinho")

        # Screenshots Estado 2: Modal de pagamento (Dinheiro)
        c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
        wait_selector(c, "#pdv-pg-recebido")
        _capturar_4_temas(c, shot_dir, "pdv_pagamento")

        # 2) Desconto acima do limite (vendedor -> supervisor) + remover item supervisor + XSS + TEF
        _coletar_chamadas(c, chamadas_acumuladas)
        c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
        _navegar(c, f"{base}?perfil=vendedor&theme=light&route=/t/vender&caixa=aberto&tef_mode=aprovado&clean=1", "#pdv-busca")

        # 2a. Desconto R$ 20 em R$ 100 -> supervisor modal -> conclui venda
        c.eval_js("window.__cenarioAtual = 'desconto_supervisor'")
        c.eval_js("for(let i=0;i<4;i++) document.querySelector('[data-prod-id=\"1\"]').click();")
        wait_text(c, "R$ 100,00")
        c.eval_js("""(() => {
          const d = document.querySelector('#pdv-desconto-val');
          d.value = '20,00';
          d.dispatchEvent(new Event('input'));
        })()""")
        wait_text(c, "Exige supervisor")
        c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
        wait_selector(c, "#pdv-btn-confirmar-pgto")
        c.eval_js("document.querySelector('#pdv-btn-confirmar-pgto').click()")
        wait_selector(c, "#sup-login")
        c.eval_js("""(() => {
          document.querySelector('#sup-login').value = 'gerente';
          document.querySelector('#sup-senha').value = '123456';
          document.querySelector('.modal button[type=submit]').click();
        })()""")
        wait_text(c, "concluída")

        # 2a-2. Remover item exige supervisor para vendedor
        c.eval_js("window.__cenarioAtual = 'remover_item_supervisor'")
        c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click()")
        wait_text(c, "R$ 25,00")
        c.eval_js("document.querySelector('button[aria-label^=\"Remover\"]').click()")
        wait_selector(c, "#sup-login")
        c.eval_js("""(() => {
          document.querySelector('#sup-login').value = 'gerente';
          document.querySelector('#sup-senha').value = '123456';
          document.querySelector('.modal button[type=submit]').click();
        })()""")
        wait_text(c, "Carrinho vazio")

        # 2a-3. Produto com nome XSS (<img src=x onerror="window.__xss=1">) renderizado apenas como texto
        c.eval_js("window.__cenarioAtual = 'xss_probe'")
        c.eval_js("""(() => {
          const b = document.querySelector('#pdv-busca');
          b.value = '__xss__';
          b.dispatchEvent(new Event('input'));
        })()""")
        wait_selector(c, "[data-prod-id='99']")
        c.eval_js("document.querySelector('[data-prod-id=\"99\"]').click()")
        wait_text(c, "Cabo Blindado")
        assert c.eval_js("window.__xss === undefined"), "XSS executado no PDV!"
        assert c.eval_js("document.querySelectorAll('#pdv-pane-carrinho img, #pdv-catalogo-lista img').length === 0")
        assert c.eval_js("document.querySelector('#pdv-carrinho-itens').textContent.includes('<img src=x')"), "Texto literal XSS ausente"

        # 2b. TEF em andamento + cancelar no meio
        _coletar_chamadas(c, chamadas_acumuladas)
        _navegar(c, f"{base}?perfil=vendedor&theme=light&route=/t/vender&caixa=aberto&tef_mode=aprovado&clean=1", "#pdv-busca")
        c.eval_js("window.__cenarioAtual = 'tef'")
        c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click()")
        wait_text(c, "R$ 25,00")
        c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
        wait_selector(c, "[data-forma-tab='Cartão']")
        c.eval_js("document.querySelector(\"[data-forma-tab='Cartão']\").click()")
        wait_selector(c, "#pdv-btn-confirmar-pgto")
        c.eval_js("document.querySelector('#pdv-btn-confirmar-pgto').click()")
        wait_selector(c, "#pdv-btn-cancelar-tef")
        c.eval_js("document.querySelector('#pdv-btn-cancelar-tef').click()")
        wait_text(c, "cancelada na maquininha")

        # 2c. TEF aprovado (aguarda 5s reais)
        c.eval_js("document.querySelector('#pdv-btn-confirmar-pgto').click()")
        wait_selector(c, "#pdv-btn-cancelar-tef")
        wait_text(c, "concluída", timeout=10.0)

        # 2d. Screenshots dedicadas de TEF em andamento (light e dark separados para não expirar 5s)
        for tema in ("light", "dark"):
            _coletar_chamadas(c, chamadas_acumuladas)
            c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
            _navegar(c, f"{base}?perfil=admin&theme={tema}&route=/t/vender&caixa=aberto&tef_mode=aprovado&clean=1", "#pdv-busca")
            c.eval_js("window.__cenarioAtual = 'screenshots_tef'")
            c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click()")
            wait_text(c, "R$ 25,00")
            c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
            wait_selector(c, "[data-forma-tab='Cartão']")
            c.eval_js("document.querySelector(\"[data-forma-tab='Cartão']\").click()")
            wait_selector(c, "#pdv-btn-confirmar-pgto")
            c.eval_js("document.querySelector('#pdv-btn-confirmar-pgto').click()")
            wait_selector(c, "#pdv-btn-cancelar-tef")
            for w, h in ((1366, 768), (1920, 1080)):
                c.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False})
                time.sleep(0.25)
                out = shot_dir / f"pdv_tef_{w}x{h}_{tema}.png"
                c.screenshot(str(out))
                assert c.console_errors == [], f"Erros no console (TEF {w}x{h} {tema}): {c.console_errors}"
                print(f"SHOT_OK {out}")
            c.eval_js("document.querySelector('#pdv-btn-cancelar-tef').click()")
            wait_text(c, "cancelada na maquininha")

        # 3) NFC-e pendente na outbox + Screenshots Estado 4
        _coletar_chamadas(c, chamadas_acumuladas)
        c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
        _navegar(c, f"{base}?perfil=admin&theme=light&route=/t/vender&caixa=aberto&nfce_mode=pendente&clean=1", "#pdv-busca")
        c.eval_js("window.__cenarioAtual = 'screenshots_nfce'")
        c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click()")
        wait_text(c, "R$ 25,00")
        c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
        wait_selector(c, "#pdv-btn-confirmar-pgto")
        c.eval_js("document.querySelector('#pdv-btn-confirmar-pgto').click()")
        wait_selector(c, "#pdv-nfce-pendente-card")
        _capturar_4_temas(c, shot_dir, "pdv_nfce_pendente")

        # 4) Caixa fechado: perfil caixa vê "Abrir caixa" e vendedor vê "Peça ao responsável para abrir o caixa"
        for perfil, texto_esperado in (("caixa", "Abrir caixa"), ("vendedor", "Peça ao responsável para abrir o caixa")):
            _coletar_chamadas(c, chamadas_acumuladas)
            _navegar(c, f"{base}?perfil={perfil}&theme=light&route=/t/vender&caixa=fechado&clean=1", "#pdv-banner-caixa-fechado")
            wait_text(c, texto_esperado)
            assert c.console_errors == [], f"Erros no console (caixa fechado {perfil}): {c.console_errors}"

        _coletar_chamadas(c, chamadas_acumuladas)
        agrupado = {nome: [] for nome in cenarios_replay}
        for item in chamadas_acumuladas:
            cen = item.get("cenario")
            if cen in agrupado and item.get("ok"):
                agrupado[cen].append(item)
        # r2: o payload capturado fica no diretório de saída, nunca em tests/fixtures/.
        fixture_path = shot_dir / "pdv_payloads.json"
        fixture_path.parent.mkdir(parents=True, exist_ok=True)
        fixture_path.write_text(
            json.dumps({"cenarios": agrupado}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"FIXTURE_OK {fixture_path} ({sum(len(v) for v in agrupado.values())} chamadas)")
    finally:
        close_chrome(c, p)

    print("SMOKE_PDV_HARNESS_OK")


def _fixar_tema_e_capturar(c: CDPClient, tema: str, out: pathlib.Path, rotulo: str) -> None:
    """Fixa o tema, termina animações finitas e grava 1 screenshot 1366x768 (dsf 1)."""
    c.eval_js(
        f"(async () => {{ document.documentElement.dataset.theme = {json.dumps(tema)}; "
        f"await window.pywebview.api.set_theme({json.dumps(tema)}); "
        f"document.getAnimations().forEach(a => {{ const t = a.effect && a.effect.getComputedTiming(); if (t && Number.isFinite(t.endTime)) a.finish(); }}); "
        f"await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); }})()"
    )
    time.sleep(0.20)
    c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
    c.eval_js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    c.screenshot(str(out))
    assert c.console_errors == [], f"Erros no console ({rotulo} {tema}): {c.console_errors}"
    print(f"SHOT_OK {out}", flush=True)


def run_telas(port: int, shot_dir: pathlib.Path) -> None:
    """Topbar (início e PDV) e PDV Misto Dinheiro + Cartão Crédito com a Point em andamento; 1366x768, light/dark."""
    base = f"http://127.0.0.1:{port}/dev/preview.html"
    p, wurl, _ = start_chrome(f"{base}?perfil=admin&theme=light&route=/inicio&caixa=aberto&clean=1", 1366, 768)
    c = CDPClient(wurl)
    try:
        c.call("Runtime.enable")
        c.call("Page.enable")
        c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
        for tema in ("light", "dark"):
            # 1) Início: topbar com VENDER sem destaque de selecionado
            _navegar(c, f"{base}?perfil=admin&theme={tema}&route=/inicio&caixa=aberto&clean=1", ".topbar .tb-btn")
            time.sleep(0.4)
            assert c.eval_js("!document.querySelector('.tb-btn-primary[aria-current=\"page\"]')"), "VENDER não deveria estar ativo no início"
            c.eval_js("const t = document.querySelector('#toasts'); if (t) t.innerHTML = '';")
            _fixar_tema_e_capturar(c, tema, shot_dir / f"topbar_inicio_1366x768_{tema}.png", "topbar início")

            # 2) PDV: topbar com VENDER ativo
            _navegar(c, f"{base}?perfil=admin&theme={tema}&route=/t/vender&caixa=aberto&clean=1", "#pdv-busca")
            wait_selector(c, ".tb-btn-primary[aria-current='page']")
            _fixar_tema_e_capturar(c, tema, shot_dir / f"topbar_pdv_1366x768_{tema}.png", "topbar PDV")

            # 3) Misto Dinheiro R$ 15 + Cartão Crédito R$ 20 (total R$ 35), Point em andamento (mock segura 5s)
            _navegar(c, f"{base}?perfil=admin&theme={tema}&route=/t/vender&caixa=aberto&tef_mode=aprovado&clean=1", "#pdv-busca")
            c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click(); document.querySelector('[data-prod-id=\"2\"]').click();")
            wait_text(c, "R$ 35,00")
            c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
            wait_selector(c, "[data-forma-tab='Misto']")
            c.eval_js("document.querySelector(\"[data-forma-tab='Misto']\").click()")
            wait_selector(c, ".pdv-misto-row input")
            c.eval_js("""(() => {
              const linhas = document.querySelectorAll('.pdv-misto-row');
              const def = [['Dinheiro', '15,00'], ['Cartão Crédito', '20,00']];
              def.forEach(([forma, valor], i) => {
                const sel = linhas[i].querySelector('select');
                sel.value = forma;
                sel.dispatchEvent(new Event('change'));
                const inp = linhas[i].querySelector('input');
                inp.value = valor;
                inp.dispatchEvent(new Event('input'));
                inp.dispatchEvent(new Event('blur'));
              });
            })()""")
            wait_text(c, "Soma conferida: R$ 35,00")
            c.eval_js("document.querySelector('#pdv-btn-confirmar-pgto').click()")
            wait_selector(c, "#pdv-tef-progress")
            wait_selector(c, "#pdv-btn-cancelar-tef")
            _fixar_tema_e_capturar(c, tema, shot_dir / f"pdv_misto_point_1366x768_{tema}.png", "PDV Misto Point")
            c.eval_js("document.querySelector('#pdv-btn-cancelar-tef').click()")
            wait_text(c, "cancelada na maquininha")
    finally:
        close_chrome(c, p)
    print("SMOKE_TELAS_HARNESS_OK")


def _preencher_misto(c: CDPClient, formas_valores: list[tuple[str, str]]) -> None:
    """Preenche as linhas do Misto (forma + valor) e espera a conferência da soma."""
    c.eval_js("document.querySelector(\"[data-forma-tab='Misto']\").click()")
    wait_selector(c, ".pdv-misto-row input")
    c.eval_js(
        """((def) => {
          const linhas = document.querySelectorAll('.pdv-misto-row');
          def.forEach(([forma, valor], i) => {
            const sel = linhas[i].querySelector('select');
            sel.value = forma;
            sel.dispatchEvent(new Event('change'));
            const inp = linhas[i].querySelector('input');
            inp.value = valor;
            inp.dispatchEvent(new Event('input'));
            inp.dispatchEvent(new Event('blur'));
          });
        })(""" + json.dumps(formas_valores) + ")"
    )
    wait_text(c, "Soma conferida: R$ 35,00")


def _contar_chamadas(c: CDPClient, metodo: str) -> int:
    return int(c.eval_js(f"window.__chamadas.filter((x) => x.metodo === {json.dumps(metodo)}).length") or 0)


def run_clique_duplo(port: int) -> None:
    """Dois cliques no mesmo tick em 'Confirmar Venda': só 1 confirmação segue, sem aviso falso de 'mudaram'.
    Sem Point (manual) -> 1 pdv_finalizar_venda; com Point -> 1 pdv_iniciar_tef_point."""
    base = f"http://127.0.0.1:{port}/dev/preview.html"
    clique_duplo = "(() => { const b = document.querySelector('#pdv-btn-confirmar-pgto'); b.click(); b.click(); })()"
    p, wurl, _ = start_chrome(f"{base}?perfil=admin&theme=light&route=/t/vender&caixa=aberto&tef=0&clean=1", 1366, 768)
    c = CDPClient(wurl)
    try:
        c.call("Runtime.enable")
        c.call("Page.enable")
        wait_selector(c, "#pdv-busca")

        # Sem Point: Misto Dinheiro R$ 15 + PIX R$ 20 (Café + Biscoito = R$ 35)
        c.eval_js("window.__cenarioAtual = 'clique_duplo_manual'")
        c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click(); document.querySelector('[data-prod-id=\"2\"]').click();")
        wait_text(c, "R$ 35,00")
        c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
        wait_selector(c, "[data-forma-tab='Misto']")
        _preencher_misto(c, [("Dinheiro", "15,00"), ("PIX", "20,00")])
        c.eval_js(clique_duplo)
        wait_text(c, "concluída")
        time.sleep(0.6)
        corpo = c.eval_js("document.body.innerText") or ""
        assert "mudaram" not in corpo, "Aviso falso de 'valores mudaram' após clique duplo (sem Point)"
        n = _contar_chamadas(c, "pdv_finalizar_venda")
        assert n == 1, f"clique duplo sem Point gerou {n} pdv_finalizar_venda (esperado 1)"
        assert _contar_chamadas(c, "pdv_iniciar_tef_point") == 0, "Sem Point não pode iniciar TEF"

        # Com Point: Misto Dinheiro R$ 15 + Cartão Crédito R$ 20
        _navegar(c, f"{base}?perfil=admin&theme=light&route=/t/vender&caixa=aberto&tef_mode=aprovado&clean=1", "#pdv-busca")
        c.eval_js("window.__cenarioAtual = 'clique_duplo_point'")
        c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click(); document.querySelector('[data-prod-id=\"2\"]').click();")
        wait_text(c, "R$ 35,00")
        c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
        wait_selector(c, "[data-forma-tab='Misto']")
        _preencher_misto(c, [("Dinheiro", "15,00"), ("Cartão Crédito", "20,00")])
        c.eval_js(clique_duplo)
        wait_selector(c, "#pdv-btn-cancelar-tef")
        time.sleep(0.6)
        corpo = c.eval_js("document.body.innerText") or ""
        assert "mudaram" not in corpo, "Aviso falso de 'valores mudaram' após clique duplo (com Point)"
        n = _contar_chamadas(c, "pdv_iniciar_tef_point")
        assert n == 1, f"clique duplo com Point gerou {n} pdv_iniciar_tef_point (esperado 1)"
        c.eval_js("document.querySelector('#pdv-btn-cancelar-tef').click()")
        wait_text(c, "cancelada na maquininha")
        assert "mudaram" not in (c.eval_js("document.body.innerText") or "")
    finally:
        close_chrome(c, p)
    print("SMOKE_CLIQUE_DUPLO_OK")


FRENTES_SMOKE = ("catalogo", "financeiro", "operacao")


def run_frentes(port: int, shot_dir: pathlib.Path) -> None:
    """Marco 4: abre o shell (os 3 pages/<frente>/index.js são importados) sem erro de console e roda
    tools/smoke/<frente>.py quando existir. Cada módulo expõe ``rodar(port, shot_dir, h)``, onde ``h`` é
    este módulo (start_chrome, CDPClient, _navegar, wait_selector, _fixar_tema_e_capturar...)."""
    import importlib.util

    base = f"http://127.0.0.1:{port}/dev/preview.html"
    p, wurl, _ = start_chrome("about:blank", 1366, 768)  # só uma carga da página (a do _navegar)
    c = CDPClient(wurl)
    try:
        c.call("Runtime.enable")
        c.call("Page.enable")
        _navegar(c, f"{base}?perfil=admin&theme=light&route=/inicio&caixa=aberto&clean=1", ".topbar .tb-btn")
        time.sleep(0.5)
        assert c.console_errors == [], f"Erros no console ao carregar as frentes: {c.console_errors}"
    finally:
        close_chrome(c, p)
    este = sys.modules[__name__]
    for frente in FRENTES_SMOKE:
        caminho = pathlib.Path(__file__).resolve().parent / "smoke" / f"{frente}.py"
        if not caminho.exists():
            print(f"FRENTE_SEM_SMOKE {frente}")
            continue
        spec = importlib.util.spec_from_file_location(f"smoke_{frente}", caminho)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.rodar(port, shot_dir, este)
        print(f"SMOKE_FRENTE_OK {frente}")
    print("SMOKE_FRENTES_HARNESS_OK")


def main():
    ap = argparse.ArgumentParser(
        description="Smoke E2E da harness web/dev/preview.html. Modos: caixa, servico, pdv "
        "(inclui as telas do modo 'telas' ao final) e telas (somente os 6 screenshots 1366x768: "
        "topbar_inicio, topbar_pdv e pdv_misto_point, em light e dark) e frentes (Marco 4: shell com as "
        "3 frentes e tools/smoke/<frente>.py). Porta HTTP e porta do Chrome são sempre aleatórias."
    )
    ap.add_argument("--mode", choices=("caixa", "servico", "pdv", "telas", "frentes"), required=True)
    ap.add_argument("--out-dir", default=None, help="padrão: tempfile.mkdtemp()")
    args = ap.parse_args()

    shot_dir = pathlib.Path(args.out_dir or tempfile.mkdtemp(prefix="estoke_smoke_"))
    print(f"SAIDA {shot_dir}")
    shot_dir.mkdir(parents=True, exist_ok=True)
    srv, port = start_server()
    try:
        if args.mode == "caixa":
            run_caixa(port, shot_dir)
        elif args.mode == "servico":
            run_servico(port, shot_dir)
        elif args.mode == "telas":
            run_telas(port, shot_dir)
        elif args.mode == "frentes":
            run_frentes(port, shot_dir)
        else:
            run_pdv(port, shot_dir)
            run_telas(port, shot_dir)
            run_clique_duplo(port)
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
