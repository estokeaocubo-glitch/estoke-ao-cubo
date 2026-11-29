# -*- coding: utf-8 -*-
"""
Guarda de arquitetura da camada de ponte (bloco r2).

Regras para todo ``bridge/*.py``:
- não importar ``sqlite3``;
- não chamar ``.execute`` / ``.executemany`` / ``.executescript`` (SQL mora nos services);
- no máximo 400 linhas (``bridge/__init__.py`` tem teto congelado em 874 até ser fatiado).
"""
from __future__ import annotations

import ast
import pathlib

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
BRIDGE_DIR = RAIZ / "bridge"

MAX_LINHAS = 400
TETO_INIT = 874  # Teto congelado de bridge/__init__.py: só pode diminuir.
METODOS_SQL = {"execute", "executemany", "executescript"}


def _arquivos_bridge() -> list[pathlib.Path]:
    return sorted(BRIDGE_DIR.glob("*.py"))


def _violacoes(caminho: pathlib.Path) -> list[str]:
    fonte = caminho.read_text(encoding="utf-8")
    arvore = ast.parse(fonte, filename=str(caminho))
    erros: list[str] = []
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for alias in no.names:
                if alias.name.split(".")[0] == "sqlite3":
                    erros.append(f"{caminho.name}:{no.lineno} importa sqlite3")
        elif isinstance(no, ast.ImportFrom):
            if (no.module or "").split(".")[0] == "sqlite3":
                erros.append(f"{caminho.name}:{no.lineno} importa sqlite3")
        elif isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute) and no.func.attr in METODOS_SQL:
            erros.append(f"{caminho.name}:{no.lineno} chama .{no.func.attr}()")
    linhas = len(fonte.splitlines())
    teto = TETO_INIT if caminho.name == "__init__.py" else MAX_LINHAS
    if linhas > teto:
        erros.append(f"{caminho.name} tem {linhas} linhas (máximo {teto})")
    return erros


def test_existem_arquivos_de_ponte():
    nomes = {p.name for p in _arquivos_bridge()}
    assert "pdv_bridge.py" in nomes
    assert "__init__.py" in nomes


@pytest.mark.parametrize("caminho", _arquivos_bridge(), ids=lambda p: p.name)
def test_ponte_sem_sql_e_dentro_do_limite_de_linhas(caminho: pathlib.Path):
    assert _violacoes(caminho) == []

