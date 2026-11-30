# -*- coding: utf-8 -*-
"""Pedido B4 (Marco 4): o pacote do contador com loja_id só leva entradas e gastos da loja (NULL = compartilhado)."""
from __future__ import annotations

import datetime
import urllib.request
import zipfile

import pytest

from database import Database


@pytest.fixture
def db(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rede proibida")))
    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    d = Database()
    yield d
    d.close()


def test_pacote_filtra_loja(db, tmp_path):
    hoje = datetime.date.today()
    comp = hoje.strftime("%Y-%m")
    dia = hoje.isoformat()
    db.adicionar_gasto(dia, 10.0, "Material", "gasto loja 1", loja_id=1)
    db.adicionar_gasto(dia, 20.0, "Material", "gasto loja 2", loja_id=2)
    db.adicionar_entrada(30.0, "entrada loja 1", loja_id=1)
    db.adicionar_entrada(40.0, "entrada loja 2", loja_id=2)

    ok_todas, todas = db.exportar_pacote_contador(mes_ano=comp, destino_zip_path=str(tmp_path / "todas.zip"))
    ok_l1, loja1 = db.exportar_pacote_contador(mes_ano=comp, destino_zip_path=str(tmp_path / "l1.zip"), loja_id=1)
    assert ok_todas and ok_l1
    assert todas["qtd_gastos"] == 2 and todas["qtd_entradas"] == 2
    assert loja1["qtd_gastos"] == 1 and loja1["qtd_entradas"] == 1
    with zipfile.ZipFile(tmp_path / "l1.zip") as z:
        conteudo = "".join(z.read(n).decode("utf-8-sig", "ignore") for n in z.namelist() if n.endswith(".csv"))
    assert "gasto loja 1" in conteudo and "gasto loja 2" not in conteudo
    assert "entrada loja 2" not in conteudo
