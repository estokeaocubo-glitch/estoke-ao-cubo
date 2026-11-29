# -*- coding: utf-8 -*-
"""
Auditoria completa da Camada Visual da SPA (screenshots, contraste AA, sem vidro
aninhado e benchmark CDP com Emulation.setCPUThrottlingRate=4).

Ferramenta de desenvolvimento (r2): fica em tools/ e nunca entra no spec.
Uso: python tools/visual_audit.py [--out-dir DIR] [--so-bench-pdv]
  --so-bench-pdv mede só a digitação de 30 caracteres na busca do PDV (rate=1).
"""
from __future__ import annotations

import json
import math
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))

from harness_smoke import CDPClient, CHROME_PATH, close_chrome, start_server, wait_selector, wait_text  # noqa: E402


def start_chrome_gpu(url: str, width: int, height: int):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    dbg_port = s.getsockname()[1]
    s.close()
    profile_dir = tempfile.mkdtemp(prefix="estoke_cdp_gpu_")
    proc = subprocess.Popen(
        [
            CHROME_PATH,
            "--headless=new",
            "--no-sandbox",
            f"--remote-debugging-port={dbg_port}",
            f"--user-data-dir={profile_dir}",
            f"--window-size={width},{height}",
            url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 25.0
    ws_url = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{dbg_port}/json", timeout=1.0) as resp:
                for p in json.loads(resp.read().decode("utf-8")):
                    if p.get("type") == "page" and "webSocketDebuggerUrl" in p:
                        ws_url = p["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
        except Exception:
            time.sleep(0.2)
    if not ws_url:
        proc.kill()
        raise RuntimeError("Chrome CDP não respondeu.")
    return proc, ws_url, profile_dir

# Definido em main(): --out-dir ou tempfile.mkdtemp().
SHOT_DIR = pathlib.Path(tempfile.gettempdir())


def _parse_rgb(s: str) -> tuple[float, float, float, float]:
    s = s.strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 6:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (1.0,)
    assert s.startswith("rgb"), f"Cor inesperada: {s}"
    inner = s[s.find("(") + 1:s.rfind(")")]
    parts = [float(p.strip()) for p in inner.split(",")]
    if len(parts) == 3:
        return parts[0], parts[1], parts[2], 1.0
    return parts[0], parts[1], parts[2], parts[3]


def _blend(fg: tuple[float, float, float, float], bg: tuple[float, float, float]) -> tuple[float, float, float]:
    a = fg[3]
    return (
        fg[0] * a + bg[0] * (1.0 - a),
        fg[1] * a + bg[1] * (1.0 - a),
        fg[2] * a + bg[2] * (1.0 - a),
    )


def _rel_lum(rgb: tuple[float, float, float]) -> float:
    def _c(v: float) -> float:
        x = v / 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4

    r, g, b = _c(rgb[0]), _c(rgb[1]), _c(rgb[2])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(fg: tuple[float, float, float], bg: tuple[float, float, float]) -> float:
    l1 = _rel_lum(fg)
    l2 = _rel_lum(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _nav(c: CDPClient, url: str, sel: str) -> None:
    c.console_errors.clear()
    c.call("Page.navigate", {"url": url})
    time.sleep(0.25)
    wait_selector(c, sel, timeout=12.0)


def _check_no_nested_glass(c: CDPClient, label: str) -> None:
    viol = c.eval_js("""(() => {
      const out = [];
      const hasBlur = (el) => {
        const cs = getComputedStyle(el);
        const bf = cs.backdropFilter || cs.webkitBackdropFilter || 'none';
        return bf && bf !== 'none';
      };
      for (const el of document.querySelectorAll('*')) {
        if (!hasBlur(el)) continue;
        let p = el.parentElement;
        while (p) {
          if (hasBlur(p)) {
            out.push((el.className || el.tagName) + ' <= ' + (p.className || p.tagName));
            break;
          }
          p = p.parentElement;
        }
      }
      return out;
    })()""")
    assert viol == [], f"Vidro aninhado em {label}: {viol}"


def medir_contraste(c: CDPClient, base: str) -> list[dict]:
    tabela = []
    # Pior ponto do fundo atrás dos cards por tema:
    # - Claro: base #A0E9FF + orbe #20BCED alpha 0.30 -> rgb(121.6, 219.5, 250.2)
    # - Escuro: base #071A3D + orbe #16A6B6 alpha 0.32 -> rgb(11.8, 70.8, 99.8)
    piores = {
        "light": (121.6, 219.5, 250.2),
        "dark": (11.8, 70.8, 99.8),
    }
    for tema in ("light", "dark"):
        _nav(c, f"{base}?perfil=admin&theme={tema}&efeitos=completo&route=/t/vender&caixa=aberto&clean=1", "#pdv-busca")
        c.eval_js("""(() => {
          document.querySelector('[data-prod-id="1"]').click();
          if (window.__estokeEmit) {
            window.__estokeEmit('tef_estorno_pendente', {
              transacao_id: 'tx-audit',
              pendencias: [{ nsu: 'NSU-AUDIT', valor: '25.00' }],
              mensagem: 'Estorno pendente — não refaça a cobrança; acompanhe em Alertas'
            });
          }
        })()""")
        wait_selector(c, "#pdv-modal-estorno-pendente")
        estilos = c.eval_js("""(() => {
          const rs = getComputedStyle(document.documentElement);
          const card = document.querySelector('#pdv-pane-carrinho');
          const modal = document.querySelector('#pdv-modal-estorno-pendente');
          const alertEl = modal.querySelector('.alert-danger');
          return {
            text: rs.getPropertyValue('--text').trim(),
            text2: rs.getPropertyValue('--text-2').trim(),
            cardBg: getComputedStyle(card).backgroundColor,
            modalBg: getComputedStyle(modal).backgroundColor,
            alertText: getComputedStyle(alertEl).color,
            alertBg: getComputedStyle(alertEl).backgroundColor,
          };
        })()""")
        pior_fundo = piores[tema]
        card_comp = _blend(_parse_rgb(estilos["cardBg"]), pior_fundo)
        modal_comp = _blend(_parse_rgb(estilos["modalBg"]), pior_fundo)
        alert_comp = _blend(_parse_rgb(estilos["alertBg"]), modal_comp)

        r_pri = _contrast_ratio(_parse_rgb(estilos["text"])[:3], card_comp)
        r_sec = _contrast_ratio(_parse_rgb(estilos["text2"])[:3], card_comp)
        r_mod_pri = _contrast_ratio(_parse_rgb(estilos["text"])[:3], modal_comp)
        r_mod_err = _contrast_ratio(_parse_rgb(estilos["alertText"])[:3], alert_comp)

        for nome, val in (
            ("card .glass-content · texto principal (--text)", r_pri),
            ("card .glass-content · texto secundário (--text-2)", r_sec),
            ("modal estorno_pendente .glass-modal · título", r_mod_pri),
            ("modal estorno_pendente .alert-danger · texto", r_mod_err),
        ):
            assert val >= 4.5, f"Contraste abaixo de 4.5:1 ({tema} / {nome}): {val:.2f}"
            tabela.append({"tema": tema, "elemento": nome, "contraste": round(val, 2)})
    return tabela


def capturar_telas_e_layout(c: CDPClient, base: str) -> list[str]:
    shots = []
    rotas = [
        ("login", "/login", "#login-usuario", None),
        ("dashboard", "/inicio", ".dashboard .kpi", None),
        ("caixa", "/m/caixa", "#cx-abrir-valor,#cx-fechar-din", None),
        ("servico", "/t/servico", "#os-descricao", None),
    ]
    for nivel in ("completo", "leve"):
        for tema in ("light", "dark"):
            for nome, rota, sel, _ in rotas:
                _nav(c, f"{base}?perfil=admin&theme={tema}&efeitos={nivel}&route={rota}&caixa=aberto&clean=1", sel)
                if nome == "dashboard":
                    wait_text(c, "Faturamento")
                _check_no_nested_glass(c, f"{nome}/{nivel}/{tema}")
                for w, h in ((1366, 768), (1920, 1080)):
                    c.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False})
                    time.sleep(0.18)
                    out = SHOT_DIR / f"{nome}_{nivel}_{w}x{h}_{tema}.png"
                    c.screenshot(str(out))
                    assert c.console_errors == [], f"Console errors em {out}: {c.console_errors}"
                    shots.append(str(out))

            # PDV carrinho + layout r1 + modal pagamento + estorno_pendente (.glass-modal)
            c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
            _nav(c, f"{base}?perfil=admin&theme={tema}&efeitos={nivel}&route=/t/vender&caixa=aberto&clean=1", "#pdv-busca")
            c.eval_js("document.querySelector('[data-prod-id=\"1\"]').click(); document.querySelector('[data-prod-id=\"2\"]').click();")
            wait_text(c, "R$ 35,00")
            layout = c.eval_js("""(() => {
              const d = document.querySelector('#pdv-desconto-val').getBoundingClientRect();
              const pane = document.querySelector('#pdv-pane-carrinho').getBoundingClientRect();
              const btn = document.querySelector('#pdv-btn-finalizar').getBoundingClientRect();
              return { descW: Math.round(d.width), btnBottom: Math.round(btn.bottom), paneBottom: Math.round(pane.bottom) };
            })()""")
            assert layout["descW"] == 120, f"Esperava #pdv-desconto-val 120px: {layout}"
            assert layout["btnBottom"] <= layout["paneBottom"], f"Botão finalizar cortado: {layout}"
            _check_no_nested_glass(c, f"pdv_carrinho/{nivel}/{tema}")

            for w, h in ((1366, 768), (1920, 1080)):
                c.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False})
                time.sleep(0.18)
                out = SHOT_DIR / f"pdv_carrinho_{nivel}_{w}x{h}_{tema}.png"
                c.screenshot(str(out))
                shots.append(str(out))

            # Modal pagamento (.glass-modal) e verificação de pausa no PDV
            c.eval_js("document.querySelector('#pdv-btn-finalizar').click()")
            wait_selector(c, "#pdv-pg-recebido")
            assert c.eval_js("document.getElementById('bg-scene')?.dataset.pdvBusy") == "true"
            if nivel == "completo":
                orb_st = c.eval_js("getComputedStyle(document.querySelector('.bg-orb-1')).animationPlayState")
                assert orb_st == "paused", f"Orbe deveria pausar com modal aberto: {orb_st}"
            _check_no_nested_glass(c, f"pdv_pagamento/{nivel}/{tema}")
            for w, h in ((1366, 768), (1920, 1080)):
                c.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False})
                time.sleep(0.18)
                out = SHOT_DIR / f"pdv_pagamento_{nivel}_{w}x{h}_{tema}.png"
                c.screenshot(str(out))
                shots.append(str(out))

            # Fecha modal de pagamento e abre modal bloqueante de estorno_pendente (.glass-modal)
            c.eval_js("document.querySelector('.modal-backdrop').click()")
            time.sleep(0.12)
            c.eval_js("""window.__estokeEmit('tef_estorno_pendente', {
              transacao_id: 'tx-visual',
              pendencias: [{ nsu: 'NSU-9012', valor: '89.90' }],
              mensagem: 'Estorno pendente — não refaça a cobrança; acompanhe em Alertas'
            })""")
            wait_selector(c, "#pdv-modal-estorno-pendente.glass-modal")
            _check_no_nested_glass(c, f"pdv_estorno_pendente/{nivel}/{tema}")
            for w, h in ((1366, 768), (1920, 1080)):
                c.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False})
                time.sleep(0.18)
                out = SHOT_DIR / f"pdv_estorno_pendente_{nivel}_{w}x{h}_{tema}.png"
                c.screenshot(str(out))
                shots.append(str(out))
    return shots


def _bench_pdv_typing(c: CDPClient) -> dict:
    return c.eval_js("""new Promise((resolve) => {
      const inp = document.querySelector('#pdv-busca');
      inp.value = '';
      const texto = 'cafe especial organico 500g!!!';
      const deltas = [];
      let prev = null;
      let maxHandler = 0;
      let longTasks = 0;
      let obs = null;
      if (typeof PerformanceObserver === 'function') {
        try {
          obs = new PerformanceObserver((list) => {
            for (const e of list.getEntries()) {
              if (e.duration > 50) longTasks += 1;
            }
          });
          obs.observe({ entryTypes: ['longtask'] });
        } catch {}
      }

      let rafAtivo = true;
      function acompanharRaf(now) {
        if (prev !== null) deltas.push(now - prev);
        prev = now;
        if (rafAtivo) requestAnimationFrame(acompanharRaf);
      }
      requestAnimationFrame(acompanharRaf);

      let idx = 0;
      function enviarProximo() {
        const t0 = performance.now();
        inp.value += texto[idx++];
        inp.dispatchEvent(new Event('input', { bubbles: true }));
        void inp.offsetWidth;
        const dt = performance.now() - t0;
        if (dt > maxHandler) maxHandler = dt;
        if (idx < texto.length) {
          setTimeout(enviarProximo, 40);
        } else {
          setTimeout(() => {
            rafAtivo = false;
            if (obs) obs.disconnect();
            const max = deltas.length ? Math.max(...deltas) : 0;
            const media = deltas.length ? deltas.reduce((s, v) => s + v, 0) / deltas.length : 0;
            resolve({
              chars: texto.length,
              frames: deltas.length,
              raf_max_ms: max,
              raf_media_ms: media,
              max_handler_ms: maxHandler,
              longtasks_gt50ms: longTasks,
            });
          }, 120);
        }
      }
      setTimeout(enviarProximo, 0);
    })""")


def benchmark_cdp(c: CDPClient, base: str) -> dict:
    c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
    resultados = {}
    try:
        # Primeiro rate=1 (GPU real) no PDV para completo e leve
        c.call("Emulation.setCPUThrottlingRate", {"rate": 1})
        for nivel in ("completo", "leve"):
            _nav(c, f"{base}?perfil=admin&theme=light&efeitos={nivel}&route=/t/vender&caixa=aberto&clean=1", "#pdv-catalogo-lista .pdv-prod-row")
            time.sleep(0.4)
            t1 = _bench_pdv_typing(c)
            resultados.setdefault(nivel, {})["pdv_digitacao_30_rate1"] = {
                k: round(v, 2) if isinstance(v, float) else v for k, v in t1.items()
            }

        # Sob CPUThrottlingRate=4: completo, leve e controle desligado
        c.call("Emulation.setCPUThrottlingRate", {"rate": 4})
        for nivel in ("completo", "leve", "desligado"):
            if nivel in ("completo", "leve"):
                # (a) 10s parado no Dashboard
                _nav(c, f"{base}?perfil=admin&theme=light&efeitos={nivel}&route=/inicio&clean=1", ".dashboard .kpi")
                wait_text(c, "Faturamento")
                time.sleep(0.35)
                res_idle = c.eval_js("""new Promise((resolve) => {
                  const deltas = [];
                  let prev = null;
                  let fim = 0;
                  function tick(now) {
                    if (prev === null) {
                      prev = now;
                      fim = now + 10000;
                      requestAnimationFrame(tick);
                      return;
                    }
                    deltas.push(now - prev);
                    prev = now;
                    if (now >= fim) {
                      const ord = [...deltas].sort((a, b) => a - b);
                      const media = deltas.reduce((s, v) => s + v, 0) / deltas.length;
                      const p95 = ord[Math.min(ord.length - 1, Math.floor(ord.length * 0.95))];
                      const max = ord[ord.length - 1];
                      resolve({ frames: deltas.length, media_ms: media, p95_ms: p95, max_ms: max });
                      return;
                    }
                    requestAnimationFrame(tick);
                  }
                  requestAnimationFrame(tick);
                })""")

            # (b) digitar 30 caracteres na busca do PDV (40ms/tecla)
            _nav(c, f"{base}?perfil=admin&theme=light&efeitos={nivel}&route=/t/vender&caixa=aberto&clean=1", "#pdv-catalogo-lista .pdv-prod-row")
            time.sleep(0.4)
            res_type = _bench_pdv_typing(c)

            if nivel in ("completo", "leve"):
                # (c) janela oculta -> animações pausadas
                hidden_check = c.eval_js("""(() => {
                  Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
                  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
                  document.dispatchEvent(new Event('visibilitychange'));
                  const running = document.getAnimations().filter(a => a.playState === 'running').length;
                  return { bgPaused: document.documentElement.dataset.bgPaused, running };
                })()""")
                assert hidden_check["bgPaused"] == "true" and hidden_check["running"] == 0, hidden_check
                resultados[nivel]["dashboard_10s"] = {k: round(v, 2) for k, v in res_idle.items()}
                resultados[nivel]["oculto"] = hidden_check

            resultados.setdefault(nivel, {})["pdv_digitacao_30_rate4"] = {
                k: round(v, 2) if isinstance(v, float) else v for k, v in res_type.items()
            }
    finally:
        c.call("Emulation.setCPUThrottlingRate", {"rate": 1})
    return resultados


def bench_pdv_rate1(c: CDPClient, base: str) -> dict:
    """Só a digitação de 30 caracteres na busca do PDV, rate=1, completo e leve."""
    c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
    c.call("Emulation.setCPUThrottlingRate", {"rate": 1})
    res = {}
    for nivel in ("completo", "leve"):
        _nav(c, f"{base}?perfil=admin&theme=light&efeitos={nivel}&route=/t/vender&caixa=aberto&clean=1", "#pdv-catalogo-lista .pdv-prod-row")
        time.sleep(0.4)
        busy = c.eval_js("document.getElementById('bg-scene')?.dataset.pdvBusy")
        assert busy == "true", f"pdvBusy deveria ficar ligado na rota do PDV ({nivel}): {busy!r}"
        t1 = _bench_pdv_typing(c)
        res[nivel] = {k: round(v, 2) if isinstance(v, float) else v for k, v in t1.items()}
    return res


def main() -> None:
    global SHOT_DIR
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=None, help="padrão: tempfile.mkdtemp()")
    ap.add_argument("--so-bench-pdv", action="store_true")
    args = ap.parse_args()
    SHOT_DIR = pathlib.Path(args.out_dir or tempfile.mkdtemp(prefix="estoke_audit_"))
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    srv, port = start_server()
    base = f"http://127.0.0.1:{port}/dev/preview.html"
    p, wurl, _ = start_chrome_gpu(f"{base}?perfil=admin&theme=light&efeitos=completo&route=/inicio&clean=1", 1366, 768)
    c = CDPClient(wurl)
    try:
        c.call("Runtime.enable")
        c.call("Page.enable")
        if args.so_bench_pdv:
            res = {"pdv_digitacao_30_rate1": bench_pdv_rate1(c, base)}
            out_json = SHOT_DIR / "bench_pdv.json"
            out_json.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
            print("BENCH_PDV_OK", out_json)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return
        contraste = medir_contraste(c, base)
        shots = capturar_telas_e_layout(c, base)
        perf = benchmark_cdp(c, base)
        res = {"shots_count": len(shots), "shots": shots, "contraste": contraste, "desempenho": perf}
        out_json = SHOT_DIR / "audit_metrics.json"
        out_json.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print("VISUAL_AUDIT_OK", out_json)
        print(json.dumps({"contraste": contraste, "desempenho": perf}, ensure_ascii=False, indent=2))
    finally:
        close_chrome(c, p)
        srv.shutdown()


if __name__ == "__main__":
    main()
