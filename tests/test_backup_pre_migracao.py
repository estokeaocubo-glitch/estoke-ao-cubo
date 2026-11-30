# -*- coding: utf-8 -*-
"""F8b: backup automático (cifrado) antes de migrar o schema de um banco que já tinha dados."""
from __future__ import annotations

import gc
import os
import sqlite3

import pytest

import database
import migrations


def _pasta_backups(dados):
    return os.path.join(dados, "backups")


def _pre_migracao(dados):
    pasta = _pasta_backups(dados)
    if not os.path.isdir(pasta):
        return []
    return sorted(f for f in os.listdir(pasta) if f.startswith("pre_migracao_"))


@pytest.fixture
def dados(tmp_path, monkeypatch):
    pasta = str(tmp_path / "dados")
    monkeypatch.setenv("ESTOKE_DATA_DIR", pasta)
    abertos = []
    yield pasta, abertos
    for d in abertos:
        try:
            d.close()
        except Exception:
            pass
    gc.collect()


def _abrir(dados_fix):
    pasta, abertos = dados_fix
    db = database.Database()
    abertos.append(db)
    return db


def _banco_v12_com_dados(dados_fix):
    """Cria o banco já migrado, força user_version=12 (a migração 13 é idempotente) e fecha."""
    db = _abrir(dados_fix)
    db.conn.execute("INSERT INTO clientes (nome) VALUES ('Cliente Backup')")
    db.conn.execute("PRAGMA user_version = 12")
    db.conn.commit()
    n_usuarios = db.conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
    n_clientes = db.conn.execute("SELECT COUNT(*) FROM clientes").fetchone()[0]
    db.close()
    return n_usuarios, n_clientes


def test_banco_v12_com_dados_gera_backup_integro_e_migra(dados):
    n_usuarios, n_clientes = _banco_v12_com_dados(dados)
    assert _pre_migracao(dados[0]) == []  # banco novo na primeira abertura: sem backup

    db = _abrir(dados)
    arquivos = _pre_migracao(dados[0])
    assert len(arquivos) == 1
    assert arquivos[0].startswith("pre_migracao_v12_") and arquivos[0].endswith(".db.enc")
    assert migrations.get_user_version(db.conn) == migrations.LATEST_SCHEMA_VERSION

    # mesmo formato dos backups normais: Fernet; decifra, integrity_check ok e contagens iguais
    bruto = os.path.join(_pasta_backups(dados[0]), arquivos[0])
    claro = bruto + ".teste.db"
    database._decrypt_file(bruto, claro, db._enc_key)
    conn = sqlite3.connect(claro)
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 12
        assert conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == n_usuarios
        assert conn.execute("SELECT COUNT(*) FROM clientes").fetchone()[0] == n_clientes
    finally:
        conn.close()
        os.remove(claro)
    # nada em texto claro sobrou na pasta de backups
    assert not [f for f in os.listdir(_pasta_backups(dados[0])) if f.endswith(".db")]


def test_banco_ja_na_versao_atual_nao_gera_backup(dados):
    _abrir(dados).close()
    _abrir(dados)
    assert _pre_migracao(dados[0]) == []


def test_banco_novo_sem_tabelas_nao_gera_backup(dados):
    db = _abrir(dados)
    assert migrations.get_user_version(db.conn) == migrations.LATEST_SCHEMA_VERSION
    assert _pre_migracao(dados[0]) == []


def test_falha_na_copia_aborta_e_nao_migra(dados, monkeypatch):
    _banco_v12_com_dados(dados)

    def quebrado(self, versao_origem):
        raise OSError("disco cheio simulado")

    monkeypatch.setattr(database.Database, "_backup_pre_migracao", quebrado)
    with pytest.raises(migrations.MigracaoAbortadaError, match="Nada foi alterado"):
        database.Database()
    monkeypatch.undo()

    # o banco continua na v12: nenhuma migração rodou
    claro = os.path.join(dados[0], "estoque.db")
    if not os.path.exists(claro):  # banco fica cifrado em repouso; reabrir com a migração desligada
        database._decrypt_file(claro + ".enc", claro, database._load_or_create_key())
    conn = sqlite3.connect(claro)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 12
    finally:
        conn.close()


def test_run_migrations_so_chama_gancho_com_pendencia_e_dados():
    conn = sqlite3.connect(":memory:")
    chamadas = []
    mig = [(1, "um", lambda c: c.execute("CREATE TABLE t (x)"))]
    migrations.run_migrations(conn, mig, antes_de_migrar=chamadas.append)
    assert chamadas == []  # banco vazio: sem backup
    conn.execute("INSERT INTO t VALUES (1)")
    conn.execute("CREATE TABLE usuarios (id)")
    conn.execute("INSERT INTO usuarios VALUES (1)")
    mig2 = mig + [(2, "dois", lambda c: c.execute("CREATE TABLE u (y)"))]
    migrations.run_migrations(conn, mig2, antes_de_migrar=chamadas.append)
    assert chamadas == [1]
    migrations.run_migrations(conn, mig2, antes_de_migrar=chamadas.append)
    assert chamadas == [1]  # nada pendente: não repete
