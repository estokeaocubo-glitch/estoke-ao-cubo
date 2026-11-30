# -*- coding: utf-8 -*-
"""F8a (C2): reinício ordenado após restaurar backup, com Popen e janela mockados."""
from __future__ import annotations

import os
import sys

import instancia_unica
import reinicio
from bridge import EstokeBridge


class _Rec:
    def __init__(self, ordem, nome):
        self._ordem, self._nome = ordem, nome

    def __getattr__(self, metodo):
        def _f(*a, **k):
            self._ordem.append(f"{self._nome}.{metodo}")
        return _f


class _BridgeFalsa:
    def __init__(self, ordem):
        self._jobs = _Rec(ordem, "jobs")
        self._dash = type("D", (), {"_shutdown": lambda s: ordem.append("dash")})()
        self._db = _Rec(ordem, "db")
        self._window = _Rec(ordem, "janela")
        self._finalizadores = [lambda: ordem.append("workers.stop")]


def test_ordem_jobs_db_liberar_popen_destroy(monkeypatch):
    ordem = []
    monkeypatch.setattr(instancia_unica, "liberar", lambda: ordem.append("liberar_lock"))
    lancamentos = []

    def popen(linha, **kw):
        ordem.append("popen")
        lancamentos.append(linha)

    reinicio.encerrar_e_relancar(_BridgeFalsa(ordem), popen=popen, argv=["py", "main.py"])
    assert ordem == ["jobs.parar", "workers.stop", "dash", "db.close", "liberar_lock", "popen", "janela.destroy"]
    assert lancamentos == [["py", "main.py"]]


def test_falha_no_popen_ainda_fecha_a_janela(monkeypatch):
    ordem = []
    monkeypatch.setattr(instancia_unica, "liberar", lambda: None)

    def popen(*a, **k):
        raise OSError("sem permissão")

    reinicio.encerrar_e_relancar(_BridgeFalsa(ordem), popen=popen, argv=["x"])
    assert ordem[-1] == "janela.destroy"


def test_argv_nao_congelado_usa_python_script_e_flags():
    linha = reinicio.argv_relancar(frozen=False, executable="C:/py/python.exe", argv=["main.py", "--ui=legacy", "--self-test"])
    assert linha == ["C:/py/python.exe", os.path.abspath("main.py"), "--ui=legacy"]


def test_argv_congelado_e_so_o_executavel():
    assert reinicio.argv_relancar(frozen=True, executable="C:/Estoke/Estoke.exe", argv=["Estoke.exe", "--ui=web"]) == ["C:/Estoke/Estoke.exe"]


def test_argv_padrao_usa_sys_executable():
    assert reinicio.argv_relancar(frozen=False, argv=["main.py"])[0] == sys.executable


def test_agendar_roda_em_thread_com_popen_injetado(monkeypatch):
    ordem = []
    monkeypatch.setattr(instancia_unica, "liberar", lambda: ordem.append("liberar_lock"))
    monkeypatch.setattr(reinicio, "argv_relancar", lambda *a, **k: ["py"])
    reinicio.agendar(_BridgeFalsa(ordem), atraso=0, popen=lambda l, **k: ordem.append("popen")).join(5)
    assert ordem[-3:] == ["liberar_lock", "popen", "janela.destroy"]


def test_ponte_so_agenda_reinicio_quando_habilitada(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    db = db_mod.Database()
    try:
        b = EstokeBridge(db=db, update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")))
        chamadas = []
        monkeypatch.setattr(reinicio, "agendar", lambda bridge, *a, **k: chamadas.append(bridge))
        assert reinicio.agendar_se_habilitado(b) is False  # sem habilitar: nunca relança (testes)
        reinicio.habilitar(b, lambda: None)
        assert reinicio.agendar_se_habilitado(b) is False  # habilitado mas sem janela
        b._bind_window(type("J", (), {"destroy": lambda s: None, "evaluate_js": lambda s, *a, **k: None})())
        assert reinicio.agendar_se_habilitado(b) is True and chamadas == [b]
    finally:
        db.close()
