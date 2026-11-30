# -*- coding: utf-8 -*-
"""F8a: roteamento de argv do cutover (web padrão, --ui=legacy, --ui=web sinônimo)."""
from __future__ import annotations

import pytest

import instancia_unica
import launcher


@pytest.mark.parametrize(
    "argv, esperado",
    [
        ([], "web"),
        (["--ui=web"], "web"),
        (["--ui=legacy"], "legacy"),
        (["--self-test"], "self-test"),
        (["--self-test", "--ui=legacy"], "self-test"),
        (["--outra-flag"], "web"),
    ],
)
def test_escolher_ui(argv, esperado):
    assert launcher.escolher_ui(argv) == esperado


def test_rodar_web_despacha_sem_flags_de_ui(monkeypatch):
    monkeypatch.setattr(instancia_unica, "garantir_instancia_unica", lambda data_dir=None: True)
    recebido = []
    rc = launcher.rodar_web(["--ui=web", "--x"], web_main=lambda a: recebido.append(a) or 0)
    assert rc == 0 and recebido == [["--x"]]


def test_rodar_web_sai_com_zero_se_ja_ha_instancia(monkeypatch):
    monkeypatch.setattr(instancia_unica, "garantir_instancia_unica", lambda data_dir=None: False)
    chamado = []
    assert launcher.rodar_web([], web_main=lambda a: chamado.append(a) or 7) == 0
    assert chamado == []


def test_rodar_web_repassa_codigo_de_saida(monkeypatch):
    monkeypatch.setattr(instancia_unica, "garantir_instancia_unica", lambda data_dir=None: True)
    assert launcher.rodar_web([], web_main=lambda a: 3) == 3


def test_main_py_usa_o_launcher_como_padrao():
    import os, re
    src = open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "main.py"), encoding="utf-8").read()
    assert re.search(r'escolher_ui\(sys\.argv\[1:\]\) == "web"', src)
    assert "launcher.rodar_web" in src
