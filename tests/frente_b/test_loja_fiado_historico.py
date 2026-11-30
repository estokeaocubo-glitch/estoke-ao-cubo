# -*- coding: utf-8 -*-
"""F8a: fiado e histórico isolados por loja (migração v13) pela ponte real."""
from __future__ import annotations

import sqlite3

import migrations
from tests.frente_b.util import fail, logar_admin, ok


def _fiado(db, nome, valor):
    cid = db.adicionar_cliente(nome, "11988887777", "")
    db.registrar_fiado(cid, valor, f"Fiado {nome}")
    return int(db.conn.execute("SELECT MAX(id) FROM contas_receber").fetchone()[0])


def test_fiado_grava_loja_da_sessao_e_ponte_isola(bridge, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial Fiado")
    logar_admin(bridge)
    conta1 = _fiado(isolated_db, "Cliente Loja1", 50.0)
    ok(bridge.set_loja_ativa(loja2))
    conta2 = _fiado(isolated_db, "Cliente Loja2", 70.0)

    lojas = dict(isolated_db.conn.execute("SELECT id, loja_id FROM contas_receber").fetchall())
    assert lojas == {conta1: 1, conta2: loja2}

    # sessão na loja 2 vê só a conta 2 e o total só dela
    f2 = ok(bridge.relatorio_fiados("Todos"))
    assert [i["id"] for i in f2["itens"]] == [conta2] and f2["total_pendente"] == "70.00"
    assert ok(bridge.relatorio_dashboard())["fiado_pendente"] == "70.00"
    # a conta da outra loja não pode ser quitada nem cobrada por esta sessão
    fail(bridge.relatorio_fiado_quitar(conta1), "INVALID_INPUT", "Conta não encontrada.")
    fail(bridge.relatorio_fiado_cobranca(conta1, "11988887777"), "INVALID_INPUT", "Conta não encontrada.")

    ok(bridge.set_loja_ativa(1))
    f1 = ok(bridge.relatorio_fiados("Todos"))
    assert [i["id"] for i in f1["itens"]] == [conta1] and f1["total_pendente"] == "50.00"
    assert ok(bridge.relatorio_dashboard())["fiado_pendente"] == "50.00"

    # filtros opcionais do Database
    assert float(isolated_db.total_fiado_pendente(loja_id=loja2)) == 70.0
    assert float(isolated_db.total_fiado_pendente()) == 120.0
    assert list(isolated_db.listar_fiados(loja_id=1)["id"]) == [conta1]


def test_historico_isolado_por_loja(bridge, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial Hist")
    logar_admin(bridge)
    isolated_db.registrar_alteracao("Venda Teste", "evento da loja 1")
    ok(bridge.set_loja_ativa(loja2))
    isolated_db.registrar_alteracao("Venda Teste", "evento da loja 2")
    isolated_db.registrar_alteracao("Venda Teste", "explícito na loja 1", loja_id=1)

    h2 = ok(bridge.relatorio_historico("Hoje", "Venda"))
    assert {i["detalhe"] for i in h2["itens"]} == {"evento da loja 2"}
    ok(bridge.set_loja_ativa(1))
    h1 = ok(bridge.relatorio_historico("Hoje", "Venda"))
    assert {i["detalhe"] for i in h1["itens"]} == {"evento da loja 1", "explícito na loja 1"}
    assert len(isolated_db.listar_historico(loja_id=loja2)) >= 1
    assert isolated_db.verificar_integridade_auditoria()[0] is True  # loja_id não entra no hash


def test_sem_loja_na_sessao_usa_a_padrao(isolated_db):
    isolated_db.set_current_user(None)
    assert isolated_db.current_loja_id is None
    cid = isolated_db.adicionar_cliente("Sem Sessão", "", "")
    isolated_db.registrar_fiado(cid, 10.0, "sem sessão")
    assert isolated_db.conn.execute("SELECT loja_id FROM contas_receber").fetchone()[0] == isolated_db._loja_padrao_id()


def _banco_v12():
    """Banco v12 com dados: 2 lojas, venda da loja 2 com fiado vinculado, fiado solto e histórico legado."""
    conn = sqlite3.connect(":memory:")
    # esquema mínimo da v12 (sem loja_id nas duas tabelas alvo); só a v13 roda adiante
    conn.executescript(
        """
        CREATE TABLE lojas (id INTEGER PRIMARY KEY, nome TEXT, ativa INTEGER DEFAULT 1, data_criacao TEXT);
        CREATE TABLE vendas (id INTEGER PRIMARY KEY, produto_id INTEGER, quantidade INTEGER, valor_total REAL, data_venda TEXT, loja_id INTEGER);
        CREATE TABLE clientes (id INTEGER PRIMARY KEY, nome TEXT);
        CREATE TABLE contas_receber (id INTEGER PRIMARY KEY AUTOINCREMENT, cliente_id INTEGER, valor REAL, data_venda TEXT, descricao TEXT);
        CREATE TABLE historico (id INTEGER PRIMARY KEY AUTOINCREMENT, data_hora TEXT, acao TEXT, detalhe TEXT);
        PRAGMA user_version = 12;
        """
    )
    assert migrations.get_user_version(conn) == 12
    conn.execute("INSERT INTO lojas (id, nome, ativa, data_criacao) VALUES (1, 'Matriz', 1, 'x')")
    conn.execute("INSERT INTO lojas (id, nome, ativa, data_criacao) VALUES (2, 'Filial', 1, 'x')")
    conn.execute(
        "INSERT INTO vendas (id, produto_id, quantidade, valor_total, data_venda, loja_id) VALUES (77, NULL, 1, 10, '2026-01-01', 2)"
    )
    conn.execute("INSERT INTO contas_receber (valor, data_venda, descricao) VALUES (10, '2026-01-01', 'Venda PDV #77 (1 itens)')")
    conn.execute("INSERT INTO contas_receber (valor, data_venda, descricao) VALUES (20, '2026-01-02', 'Fiado manual')")
    conn.execute("INSERT INTO historico (data_hora, acao, detalhe) VALUES ('2026-01-01 10:00:00', 'Venda', 'legado')")
    conn.commit()
    return conn


def test_migracao_v13_backfill_e_idempotencia():
    conn = _banco_v12()
    assert migrations.run_migrations(conn) == 13
    assert migrations.run_migrations(conn) == 13  # 2ª rodada: sem erro, sem mudar nada
    migrations.migration_013_loja_fiado_e_historico(conn.cursor())  # corpo também idempotente

    por_desc = dict(conn.execute("SELECT descricao, loja_id FROM contas_receber").fetchall())
    assert por_desc["Venda PDV #77 (1 itens)"] == 2  # herdou da venda
    assert por_desc["Fiado manual"] == 1  # loja padrão (menor id ativo)
    assert conn.execute("SELECT loja_id FROM historico").fetchone()[0] == 1
    for tabela, indice in (("contas_receber", "idx_contas_receber_loja"), ("historico", "idx_historico_loja")):
        assert indice in {r[1] for r in conn.execute(f"PRAGMA index_list({tabela})")}
    assert "loja_id" not in {r[1] for r in conn.execute("PRAGMA table_info(clientes)")}  # clientes segue global


def test_migracao_v13_loja_padrao_ignora_inativas():
    conn = _banco_v12()
    conn.execute("UPDATE lojas SET ativa = 0 WHERE id = 1")
    conn.commit()
    migrations.run_migrations(conn)
    assert conn.execute("SELECT loja_id FROM contas_receber WHERE descricao = 'Fiado manual'").fetchone()[0] == 2
