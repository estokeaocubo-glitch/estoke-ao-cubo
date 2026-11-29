# -*- coding: utf-8 -*-
"""
Gate de padrão UI do Marco 4 para o código das frentes (docs/PADRAO_UI_SPA.md):
- cor só via tokens (var(--...)) no CSS e no JS das frentes, nunca hex/rgb/hsl literais;
- seletores do CSS da frente prefixados com .pg-<frente>- (sem vazar estilo para outras telas);
- sem vidro sobre vidro: uma tela de frente não cria .glass-chrome (só o shell cria).
"""
from __future__ import annotations

import pathlib
import re

import pytest

WEB = pathlib.Path(__file__).resolve().parent.parent / "web"
FRENTES = ("catalogo", "financeiro", "operacao")
COR_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(")


def _sem_comentarios_css(texto: str) -> str:
    return re.sub(r"/\*.*?\*/", "", texto, flags=re.S)


@pytest.mark.parametrize("frente", FRENTES)
def test_css_da_frente_usa_tokens_e_prefixo(frente):
    css = _sem_comentarios_css((WEB / "styles" / "pages" / f"{frente}.css").read_text(encoding="utf-8"))
    assert not COR_LITERAL.search(css), f"cor literal em {frente}.css (use var(--token))"
    for bloco in re.finditer(r"([^{}]+)\{", css):
        for seletor in bloco.group(1).split(","):
            seletor = seletor.strip()
            if not seletor or seletor.startswith("@"):
                continue
            assert f".pg-{frente}-" in seletor, f"seletor sem prefixo .pg-{frente}-: {seletor!r}"


@pytest.mark.parametrize("frente", FRENTES)
def test_js_da_frente_sem_cor_literal_nem_vidro_de_chrome(frente):
    for arq in sorted((WEB / "js" / "pages" / frente).glob("*.js")):
        texto = arq.read_text(encoding="utf-8")
        assert not COR_LITERAL.search(texto), f"cor literal em {arq.name} (use token())"
        assert "glass-chrome" not in texto, f"{arq.name} cria vidro de chrome (só o shell cria)"
