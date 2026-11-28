# -*- coding: utf-8 -*-
"""
Testes do F1b Lote 8B (Commit 1: Migração v11 — token_recibo e loja_id).

100% offline: banco SQLite em diretório temporário, sem rede, TEF, SEFAZ ou impressora.
"""
from __future__ import annotations

import os
import re
import shutil
import tempfile

import pytest

import database
import migrations

_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{22}$")

TABELAS_OPERACIONAIS_L6 = (
    "mesas",
    "comandas",
    "producao_diaria",
    "baixa_insumos",
    "trocas_devolucoes",
    "estabelecimento",
)
TABELAS_COMPARTILHADAS_L6 = (
    "kits",
    "fichas_tecnicas",
    "vendedores",
)


@pytest.fixture
def db():
    tmpdir = tempfile.mkdtemp(prefix="estoke_lote8b_")
    orig = database.get_app_data_path
    database.get_app_data_path = lambda *parts: os.path.join(tmpdir, *parts) if parts else tmpdir
    banco = database.Database(db_name="lote8b_test.db")
    try:
        yield banco
    finally:
        try:
            banco.conn.close()
        except Exception:
            pass
        database.get_app_data_path = orig
        shutil.rmtree(tmpdir, ignore_errors=True)


def _colunas(conn, tabela):
    return {r[1] for r in conn.execute(f"PRAGMA table_info({tabela})").fetchall()}


def _user_version(conn):
    return conn.execute("PRAGMA user_version").fetchone()[0]


def _rebaixar_para_v10(conn):
    """Remove colunas/índices adicionados pela v11 e volta PRAGMA user_version para 10."""
    conn.execute("DROP INDEX IF EXISTS idx_vendas_token_recibo")
    if "token_recibo" in _colunas(conn, "vendas"):
        conn.execute("ALTER TABLE vendas DROP COLUMN token_recibo")
    for tbl in TABELAS_OPERACIONAIS_L6 + TABELAS_COMPARTILHADAS_L6:
        conn.execute(f"DROP INDEX IF EXISTS idx_{tbl}_loja")
        if "loja_id" in _colunas(conn, tbl):
            conn.execute(f"ALTER TABLE {tbl} DROP COLUMN loja_id")
    conn.execute("PRAGMA user_version = 10")
    conn.commit()


# ---------------------------------------------------------------------------
# Commit 1: Schema v11, backfill e idempotência
# ---------------------------------------------------------------------------


def test_schema_novo_nasce_v11(db):
    assert migrations.LATEST_SCHEMA_VERSION == 11
    assert _user_version(db.conn) == 11
    assert "token_recibo" in _colunas(db.conn, "vendas")

    indices = {r[1]: r[2] for r in db.conn.execute("PRAGMA index_list(vendas)").fetchall()}
    assert "idx_vendas_token_recibo" in indices
    assert indices["idx_vendas_token_recibo"] == 0  # índice NÃO único

    for tbl in TABELAS_OPERACIONAIS_L6 + TABELAS_COMPARTILHADAS_L6:
        assert "loja_id" in _colunas(db.conn, tbl), f"Falta loja_id em {tbl}"


def test_migracao_v10_para_v11_backfill_e_idempotencia(db):
    conn = db.conn
    _rebaixar_para_v10(conn)

    # Popular dados legados v10:
    # 2 itens com o mesmo transacao_id, 1 outra transação e 2 linhas sem transacao_id
    ins_venda = (
        "INSERT INTO vendas (produto_id, quantidade, valor_total, data_venda, transacao_id) "
        "VALUES (1, 1, 25.0, '2026-01-10T10:00:00', ?)"
    )
    v_m1 = conn.execute(ins_venda, ("tx_multi",)).lastrowid
    v_m2 = conn.execute(ins_venda, ("tx_multi",)).lastrowid
    v_o1 = conn.execute(ins_venda, ("tx_outra",)).lastrowid
    v_s1 = conn.execute(ins_venda, (None,)).lastrowid
    v_s2 = conn.execute(ins_venda, ("",)).lastrowid

    # Dados nas 9 tabelas L6 (respeitando FKs de produtos/fichas_tecnicas/mesas)
    pid = conn.execute(
        "INSERT INTO produtos (nome, quantidade, preco, preco_compra) VALUES ('Prod Teste', 10, 25.0, 10.0)"
    ).lastrowid
    mesa_id = conn.execute(
        "INSERT INTO mesas (numero, capacidade, status, area) VALUES (901, 4, 'livre', 'Salão')"
    ).lastrowid
    conn.execute(
        "INSERT INTO comandas (mesa_id, tipo_atendimento, cliente, data_abertura, status) "
        "VALUES (?, 'mesa', 'Cli', '2026-01-10T10:00:00', 'aberta')",
        (mesa_id,),
    )
    conn.execute("INSERT INTO kits (nome, quantidade, preco_venda, preco_compra) VALUES ('Kit Legado', 0, 50, 20)")
    ficha_id = conn.execute(
        "INSERT INTO fichas_tecnicas (produto_id, nome, rendimento) VALUES (?, 'Receita Legada', 1)",
        (pid,),
    ).lastrowid
    conn.execute(
        "INSERT INTO producao_diaria (ficha_id, quantidade_produzida, data, observacao) "
        "VALUES (?, 5, '2026-01-10', 'Lote legado')",
        (ficha_id,),
    )
    conn.execute(
        "INSERT INTO baixa_insumos (insumo_id, quantidade, data, motivo) "
        "VALUES (?, 2, '2026-01-10', 'Uso')",
        (pid,),
    )
    conn.execute(
        "INSERT INTO trocas_devolucoes (data, cliente, produto_devolvido_id, produto_devolvido_nome, qtd_devolvida) "
        "VALUES ('2026-01-10', 'Cli', ?, 'Prod Teste', 1)",
        (pid,),
    )
    conn.execute(
        "INSERT INTO estabelecimento (area_local, tarefa, status, prioridade) "
        "VALUES ('Salão', 'Limpar', 'Pendente', 'Média')"
    )
    conn.execute("INSERT INTO vendedores (nome) VALUES ('Vendedor Legado')")
    conn.commit()

    assert migrations.run_migrations(conn) == 11
    assert _user_version(conn) == 11

    tokens = dict(conn.execute("SELECT id, token_recibo FROM vendas").fetchall())
    assert _TOKEN_RE.fullmatch(tokens[v_m1])
    assert tokens[v_m1] == tokens[v_m2]
    assert _TOKEN_RE.fullmatch(tokens[v_o1])
    assert tokens[v_o1] != tokens[v_m1]
    assert _TOKEN_RE.fullmatch(tokens[v_s1])
    assert _TOKEN_RE.fullmatch(tokens[v_s2])
    assert len({tokens[v_m1], tokens[v_o1], tokens[v_s1], tokens[v_s2]}) == 4

    loja_padrao = db._loja_padrao_id()
    for tbl in TABELAS_OPERACIONAIS_L6:
        valores = {r[0] for r in conn.execute(f"SELECT loja_id FROM {tbl}").fetchall()}
        assert valores == {loja_padrao}, f"Tabela operacional {tbl} não recebeu backfill esperado"

    for tbl in TABELAS_COMPARTILHADAS_L6:
        valores = {r[0] for r in conn.execute(f"SELECT loja_id FROM {tbl}").fetchall()}
        assert valores == {None}, f"Tabela compartilhada {tbl} deveria manter NULL"

    # Idempotência: rodar de novo não altera tokens nem loja_id
    snap_antes = (
        conn.execute("SELECT id, token_recibo FROM vendas ORDER BY id").fetchall(),
        [conn.execute(f"SELECT id, loja_id FROM {t} ORDER BY id").fetchall() for t in TABELAS_OPERACIONAIS_L6 + TABELAS_COMPARTILHADAS_L6],
    )
    assert migrations.run_migrations(conn) == 11
    migrations.migration_011_token_recibo_e_lojas(conn.cursor())
    conn.commit()
    snap_depois = (
        conn.execute("SELECT id, token_recibo FROM vendas ORDER BY id").fetchall(),
        [conn.execute(f"SELECT id, loja_id FROM {t} ORDER BY id").fetchall() for t in TABELAS_OPERACIONAIS_L6 + TABELAS_COMPARTILHADAS_L6],
    )
    assert snap_antes == snap_depois
