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


# Igual ao app (launcher/main): sem argumento, a pasta vem só de ESTOKE_DATA_DIR (ou do padrão).
_FILHO_ENV = (
    "import sys, instancia_unica as i\n"
    "ok = i.adquirir(None, backend=BACKEND)\n"
    "print('LOCK' if ok else 'JA_EXISTE', flush=True)\n"
    "sys.stdin.readline()\n"
    "i.liberar()\n"
)


def _filho_env(valor_env, backend=None):
    """Processo real que lê a pasta de ESTOKE_DATA_DIR=valor_env (None = variável ausente: padrão)."""
    env = dict(os.environ, PYTHONPATH=RAIZ)
    env.pop("ESTOKE_DATA_DIR", None)
    if valor_env is not None:
        env["ESTOKE_DATA_DIR"] = valor_env
    codigo = _FILHO_ENV.replace("BACKEND", repr(backend))
    return subprocess.Popen([sys.executable, "-c", codigo], cwd=RAIZ, env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True)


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


@pytest.mark.parametrize("backend", [None, "arquivo"])
def test_mesma_pasta_escrita_de_formas_diferentes_so_uma_instancia(tmp_path, backend):
    """ESTOKE_DATA_DIR com barra final, caixa diferente e ``..`` aponta para a mesma pasta: só 1 adquire."""
    if backend is None and os.name != "nt":
        pytest.skip("mutex nomeado é só do Windows")
    pasta = tmp_path / "Dados"
    pasta.mkdir()
    formas = [str(pasta), str(pasta) + os.sep, str(pasta).upper() if os.name == "nt" else str(pasta),
              str(tmp_path / "Dados" / ".." / "Dados")]
    procs = []
    try:
        primeiro = _filho_env(formas[0], backend)
        procs.append(primeiro)
        assert _resposta(primeiro) == "LOCK"
        for forma in formas[1:]:
            outro = _filho_env(forma, backend)
            procs.append(outro)
            assert _resposta(outro) == "JA_EXISTE", forma
    finally:
        for proc in procs:
            _encerrar(proc)


def test_pastas_diferentes_via_env_adquirem_as_duas(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    p1, p2 = _filho_env(str(a)), _filho_env(str(b))
    try:
        assert _resposta(p1) == "LOCK"
        assert _resposta(p2) == "LOCK"
    finally:
        _encerrar(p1)
        _encerrar(p2)


def test_nome_do_mutex_ignora_grafia_da_pasta(tmp_path):
    base = tmp_path / "Dados"
    base.mkdir()
    esperado = instancia_unica.nome_mutex(str(base))
    assert instancia_unica.nome_mutex(str(base) + os.sep) == esperado
    assert instancia_unica.nome_mutex(str(base / ".." / "Dados")) == esperado
    if os.name == "nt":
        assert instancia_unica.nome_mutex(str(base).upper()) == esperado


def test_nome_do_mutex_padrao_segue_o_env_resolvido(monkeypatch, tmp_path):
    """Sem argumento o nome vem da pasta resolvida de ESTOKE_DATA_DIR; sem a variável, do padrão do app."""
    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path / "e1"))
    n1 = instancia_unica.nome_mutex()
    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path / "e1") + os.sep)
    assert instancia_unica.nome_mutex() == n1
    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path / "e2"))
    assert instancia_unica.nome_mutex() != n1
    monkeypatch.delenv("ESTOKE_DATA_DIR")
    monkeypatch.setattr(instancia_unica.paths, "get_app_data_path", lambda *a: str(tmp_path / "padrao"))
    assert instancia_unica.nome_mutex() == instancia_unica.nome_mutex(str(tmp_path / "padrao"))
