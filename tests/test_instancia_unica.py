# -*- coding: utf-8 -*-
"""F8a: instância única com 2 processos reais e isolamento por pasta de dados."""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

import instancia_unica

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Processo filho: só adquire o lock, avisa e espera a linha "sair" no stdin.
_FILHO = (
    "import sys, instancia_unica as i\n"
    "ok = i.adquirir(sys.argv[1], backend=(sys.argv[2] if len(sys.argv) > 2 else None))\n"
    "print('LOCK' if ok else 'JA_EXISTE', flush=True)\n"
    "sys.stdin.readline()\n"
    "i.liberar()\n"
)


def _filho(pasta, backend=None):
    args = [sys.executable, "-c", _FILHO, str(pasta)] + ([backend] if backend else [])
    env = dict(os.environ, PYTHONPATH=RAIZ)
    return subprocess.Popen(args, cwd=RAIZ, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def _resposta(proc):
    return proc.stdout.readline().strip()


def _encerrar(proc):
    try:
        proc.stdin.write("sair\n")
        proc.stdin.flush()
    except OSError:
        pass
    proc.wait(timeout=20)


@pytest.mark.parametrize("backend", [None, "arquivo"])
def test_segundo_processo_detecta_o_primeiro(tmp_path, backend):
    if backend is None and os.name != "nt":
        pytest.skip("mutex nomeado é só do Windows (aqui o padrão já é arquivo)")
    primeiro = _filho(tmp_path, backend)
    try:
        assert _resposta(primeiro) == "LOCK"
        segundo = _filho(tmp_path, backend)
        try:
            assert _resposta(segundo) == "JA_EXISTE"
        finally:
            _encerrar(segundo)
        assert segundo.returncode == 0
    finally:
        _encerrar(primeiro)
    # depois que o primeiro sai, o lock volta a ficar livre
    terceiro = _filho(tmp_path, backend)
    try:
        assert _resposta(terceiro) == "LOCK"
    finally:
        _encerrar(terceiro)


@pytest.mark.parametrize("backend", [None, "arquivo"])
def test_pastas_de_dados_diferentes_nao_colidem(tmp_path, backend):
    if backend is None and os.name != "nt":
        pytest.skip("mutex nomeado é só do Windows")
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    p1, p2 = _filho(a, backend), _filho(b, backend)
    try:
        assert _resposta(p1) == "LOCK"
        assert _resposta(p2) == "LOCK"
    finally:
        _encerrar(p1)
        _encerrar(p2)


def test_nome_do_mutex_deriva_da_pasta(tmp_path):
    assert instancia_unica.nome_mutex(str(tmp_path / "x")) != instancia_unica.nome_mutex(str(tmp_path / "y"))
    assert instancia_unica.nome_mutex(str(tmp_path / "x")) == instancia_unica.nome_mutex(str(tmp_path / "x"))


def test_liberar_permite_readquirir_no_mesmo_processo(tmp_path):
    assert instancia_unica.adquirir(str(tmp_path), backend="arquivo") is True
    instancia_unica.liberar()
    assert instancia_unica.adquirir(str(tmp_path), backend="arquivo") is True
    instancia_unica.liberar()


def test_garantir_foca_janela_quando_ja_existe(monkeypatch, tmp_path):
    chamadas = []
    monkeypatch.setattr(instancia_unica, "adquirir", lambda data_dir=None, backend=None: False)
    monkeypatch.setattr(instancia_unica, "focar_janela_existente", lambda titulo=instancia_unica.TITULO_JANELA: chamadas.append(titulo) or True)
    assert instancia_unica.garantir_instancia_unica(str(tmp_path)) is False
    assert chamadas == ["Estoke ao Cubo"]
