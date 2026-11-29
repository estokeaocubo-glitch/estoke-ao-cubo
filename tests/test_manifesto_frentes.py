# -*- coding: utf-8 -*-
"""
Manifesto do swarm do Marco 4 (tools/manifesto_frentes.json).

Sempre: os padrões das frentes não se sobrepõem, não caem em arquivo congelado e os pontos de
encaixe criados pelo commit de integração existem.
Com ``ESTOKE_FRENTE=<A|B|C>`` e ``ESTOKE_BASE=<commit>``: todo arquivo do diff ``base...HEAD``
(mais a árvore de trabalho) tem de casar com os padrões da frente; senão o teste falha.
"""
from __future__ import annotations

import fnmatch
import json
import os
import pathlib
import subprocess

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
MANIFESTO = json.loads((RAIZ / "tools" / "manifesto_frentes.json").read_text(encoding="utf-8"))
FRENTES = MANIFESTO["frentes"]
CONGELADOS = MANIFESTO["congelados"]


def _casa(caminho: str, padroes: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(caminho, p) for p in padroes)


def _arquivos_do_repo() -> list[str]:
    saida = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout
    return [l.strip() for l in saida.splitlines() if l.strip()]


def test_padroes_das_frentes_nao_se_sobrepoem():
    candidatos = set(_arquivos_do_repo())
    # Inclui os nomes literais dos manifestos (arquivos que ainda vão nascer)
    for f in FRENTES.values():
        candidatos.update(p for p in f["padroes"] if "*" not in p)
    conflitos = []
    for arq in sorted(candidatos):
        donos = [k for k, f in FRENTES.items() if _casa(arq, f["padroes"])]
        if len(donos) > 1:
            conflitos.append(f"{arq}: {donos}")
        if donos and _casa(arq, CONGELADOS):
            conflitos.append(f"{arq}: frente {donos} e congelado")
    assert conflitos == []


def test_pontos_de_encaixe_existem():
    obrigatorios = [
        "bridge/fachada_catalogo.py", "bridge/fachada_financeiro.py", "bridge/fachada_operacao.py",
        "web/js/pages/catalogo/index.js", "web/js/pages/financeiro/index.js", "web/js/pages/operacao/index.js",
        "web/styles/pages/catalogo.css", "web/styles/pages/financeiro.css", "web/styles/pages/operacao.css",
        "web/dev/mock/catalogo.js", "web/dev/mock/financeiro.js", "web/dev/mock/operacao.js",
        "tools/pedidos/A.md", "tools/pedidos/B.md", "tools/pedidos/C.md",
    ]
    faltando = [p for p in obrigatorios if not (RAIZ / p).exists()]
    assert faltando == []


def test_diff_da_frente_respeita_o_manifesto():
    frente = os.environ.get("ESTOKE_FRENTE", "").strip().upper()
    base = os.environ.get("ESTOKE_BASE", "").strip()
    if not frente or not base:
        pytest.skip("Defina ESTOKE_FRENTE e ESTOKE_BASE para verificar o diff de uma frente.")
    assert frente in FRENTES, f"Frente desconhecida: {frente}"
    def _git(*args: str) -> list[str]:
        out = subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True, check=True).stdout
        return [l.strip() for l in out.splitlines() if l.strip()]
    alterados = set(_git("diff", "--name-only", f"{base}...HEAD"))
    alterados |= set(_git("diff", "--name-only"))
    alterados |= set(_git("ls-files", "--others", "--exclude-standard"))
    fora = sorted(a for a in alterados if not _casa(a, FRENTES[frente]["padroes"]))
    assert fora == [], f"Frente {frente} alterou arquivos fora do manifesto: {fora}"
