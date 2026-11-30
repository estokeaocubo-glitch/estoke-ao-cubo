# -*- coding: utf-8 -*-
"""
Marco 4: toda ação do menu (BOTAO_ACAO_MAP) e todo botão da topbar tem tela registrada na SPA,
então nenhum item cai mais no placeholder "ainda roda na interface clássica".
"""
from __future__ import annotations

import pathlib
import re

from bridge.app_bridge import TOPBAR_BOTOES
from services.nicho_service import BOTAO_ACAO_MAP

WEB_JS = pathlib.Path(__file__).resolve().parent.parent / "web" / "js"
# Telas do núcleo roteadas direto no main.js (não passam pelo registro)
TOPBAR_NUCLEO = {"vender", "servico"}


def _chaves_registradas() -> set[str]:
    chaves: set[str] = set()
    for arq in WEB_JS.rglob("*.js"):
        texto = arq.read_text(encoding="utf-8")
        chaves.update(re.findall(r'registrarTela\(\s*"([^"]+)"', texto))
        chaves.update(re.findall(r'registrar\(\s*\[\s*"([^"]+)"', texto))  # helper da Frente A
    return chaves


def _slug(texto: str) -> str:
    from bridge.app_bridge import slugify

    return slugify(texto)


def test_toda_acao_do_menu_tem_tela():
    registradas = _chaves_registradas()
    faltando = sorted({acao for acao in BOTAO_ACAO_MAP.values()} - registradas)
    assert faltando == [], f"Ações sem tela registrada (cairiam no placeholder): {faltando}"


def test_todo_botao_da_topbar_tem_tela():
    registradas = _chaves_registradas()
    faltando = sorted(s for s in (_slug(t) for t in TOPBAR_BOTOES) if s not in TOPBAR_NUCLEO and f"t:{s}" not in registradas)
    assert faltando == [], f"Botões da topbar sem tela: {faltando}"
