# -*- coding: utf-8 -*-
"""
D2 do Marco 4: CSP da SPA sem 'unsafe-inline' nem 'unsafe-eval' e código que respeita isso.
A prova em runtime fica no smoke (violações de CSP chegam como erro pelo domínio Log do CDP).
"""
from __future__ import annotations

import pathlib
import re

import pytest

WEB = pathlib.Path(__file__).resolve().parent.parent / "web"
PAGINAS = [WEB / "index.html", WEB / "dev" / "preview.html"]


def _csp(html: str) -> dict[str, list[str]]:
    m = re.search(r'http-equiv="Content-Security-Policy"\s+content="([^"]+)"', html)
    assert m, "meta CSP ausente"
    diretivas = {}
    for parte in m.group(1).split(";"):
        tokens = parte.split()
        if tokens:
            diretivas[tokens[0]] = tokens[1:]
    return diretivas


@pytest.mark.parametrize("pagina", PAGINAS, ids=lambda p: p.name)
def test_csp_estrita(pagina):
    d = _csp(pagina.read_text(encoding="utf-8"))
    assert d.get("default-src") == ["'self'"]
    assert d.get("script-src") == ["'self'"]
    assert d.get("style-src") == ["'self'"]
    todos = " ".join(" ".join(v) for v in d.values())
    assert "unsafe-inline" not in todos and "unsafe-eval" not in todos
    assert "http:" not in todos and "https:" not in todos


@pytest.mark.parametrize("pagina", PAGINAS, ids=lambda p: p.name)
def test_html_sem_script_ou_style_inline(pagina):
    html = pagina.read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html), "script inline"
    assert "<style" not in html, "bloco <style> inline"
    assert not re.search(r"\son[a-z]+\s*=", html), "handler on* inline"
    assert not re.search(r'\sstyle\s*=\s*"', html), "atributo style inline"


def _js_da_spa():
    return sorted(p for p in WEB.rglob("*.js") if "vendor" not in p.parts)


def test_js_sem_eval_nem_inline():
    proibidos = [
        (re.compile(r"\beval\s*\("), "eval("),
        (re.compile(r"\bnew\s+Function\s*\("), "new Function("),
        (re.compile(r"set(?:Timeout|Interval)\s*\(\s*['\"`]"), "setTimeout/Interval com string"),
        (re.compile(r"javascript:"), "URL javascript:"),
        (re.compile(r"setAttribute\(\s*['\"](?:style|on[a-z]+)['\"]"), "setAttribute de style/on*"),
        (re.compile(r"\sstyle\s*=\s*\\?[\"']"), "style inline em string de HTML/SVG"),
        (re.compile(r"\son[a-z]+\s*=\s*\\?[\"']"), "handler on* em string de HTML"),
    ]
    achados = []
    for arq in _js_da_spa():
        texto = arq.read_text(encoding="utf-8")
        for regex, nome in proibidos:
            for m in regex.finditer(texto):
                linha = texto.count("\n", 0, m.start()) + 1
                if "csp-ok:" in texto.splitlines()[linha - 1]:
                    continue  # exceção documentada na própria linha (ex.: carga de teste de XSS no mock)
                achados.append(f"{arq.relative_to(WEB)}:{linha} {nome}")
    assert achados == []


def test_sem_url_remota_em_web():
    remotas = []
    for arq in sorted(WEB.rglob("*")):
        if arq.suffix not in {".js", ".css", ".html"} or "vendor" in arq.parts:
            continue
        for m in re.finditer(r"""(?:src|href|url\()\s*=?\s*["']?(https?://[^"')\s]+)""", arq.read_text(encoding="utf-8")):
            remotas.append(f"{arq.relative_to(WEB)}: {m.group(1)}")
    assert remotas == []
