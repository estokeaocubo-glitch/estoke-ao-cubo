# -*- coding: utf-8 -*-
"""
Testes do Commit 0 pós-8C: contagem de vendas/pedidos por transação única.

Cenário:
- 1 venda no PDV com 3 itens (mesmo transacao_id)
- 1 comanda com 4 itens (mesmo transacao_id)
- 1 venda legada agregada sem transacao_id (produto_id NULL)
Total de linhas em `vendas` = 8, mas todas as contagens de vendas = 3,
enquanto rankings/Curva ABC continuam somando quantidades de itens reais.
"""
from __future__ import annotations

import datetime
import json
import os
import shutil
import tempfile
import urllib.request

import pytest

import database
from services.outbox_service import OutboxService
from services.relatorio_service import RelatorioService
from services.restaurante_service import RestauranteService
from services.scheduler import RoutineScheduler


@pytest.fixture(autouse=True)
def _bloquear_urlopen(monkeypatch):
    def _bloqueado(*_args, **_kwargs):
        raise AssertionError("Chamada HTTP real via urlopen proibida durante os testes!")

    monkeypatch.setattr(urllib.request, "urlopen", _bloqueado)


@pytest.fixture
def db():
    tmpdir = tempfile.mkdtemp(prefix="estoke_cnt_tx_")
    orig = database.get_app_data_path
    database.get_app_data_path = lambda *parts: os.path.join(tmpdir, *parts) if parts else tmpdir
    banco = database.Database(db_name="contagem_tx.db")
    try:
        yield banco
    finally:
        try:
            banco.conn.close()
        except Exception:
            pass
        database.get_app_data_path = orig
        shutil.rmtree(tmpdir, ignore_errors=True)


def _criar_produto(db, nome: str, preco: float, preco_compra: float = 4.0) -> int:
    db.adicionar_produto(nome, 50, preco, preco_compra=preco_compra, categoria="Geral")
    row = db.conn.execute("SELECT id FROM produtos WHERE nome = ? ORDER BY id DESC LIMIT 1", (nome,)).fetchone()
    return int(row[0])


def test_contagem_vendas_por_transacao_vs_itens(db):
    ok_cx, _ = db.abrir_caixa(100.0, "Cx Principal", usuario_id=1, loja_id=1)
    assert ok_cx
    caixa_id = int(db.resumo_caixa_atual(usuario_id=1, loja_id=1)["id"])

    db.conn.execute(
        "INSERT INTO vendedores (nome, comissao, loja_id) VALUES (?, ?, ?)",
        ("Ana", 10.0, 1),
    )
    db.conn.commit()

    p1 = _criar_produto(db, "Prod PDV 1", 10.0, 4.0)
    p2 = _criar_produto(db, "Prod PDV 2", 20.0, 8.0)
    p3 = _criar_produto(db, "Prod PDV 3", 30.0, 12.0)

    p4 = _criar_produto(db, "Prod Comanda 1", 15.0, 5.0)
    p5 = _criar_produto(db, "Prod Comanda 2", 25.0, 10.0)
    p6 = _criar_produto(db, "Prod Comanda 3", 12.0, 4.0)
    p7 = _criar_produto(db, "Prod Comanda 4", 8.0, 3.0)

    # 1) 1 venda no PDV com 3 itens (total 60.00)
    itens_pdv = [
        {"id": p1, "nome": "Prod PDV 1", "qtd": 1, "preco": 10.0, "subtotal": 10.0},
        {"id": p2, "nome": "Prod PDV 2", "qtd": 1, "preco": 20.0, "subtotal": 20.0},
        {"id": p3, "nome": "Prod PDV 3", "qtd": 1, "preco": 30.0, "subtotal": 30.0},
    ]
    res_pdv = db.registrar_venda_detalhada(
        itens_pdv,
        60.0,
        desconto=0.0,
        cliente="Cliente Teste",
        forma_pagamento="Dinheiro",
        vendedor="Ana",
        usuario_id=1,
        loja_id=1,
    )
    assert res_pdv[0] is True

    # 2) 1 comanda fechada com 4 itens (subtotal 60.00)
    rest = RestauranteService(db)
    cid = rest.abrir_comanda(cliente="Cliente Teste", loja_id=1)
    for pid, nome, preco in [
        (p4, "Prod Comanda 1", 15.0),
        (p5, "Prod Comanda 2", 25.0),
        (p6, "Prod Comanda 3", 12.0),
        (p7, "Prod Comanda 4", 8.0),
    ]:
        rest.adicionar_item_comanda(cid, pid, nome, 1, preco)
    res_com = rest.fechar_comanda(cid, forma_pagamento="Dinheiro", loja_id=1)
    tx_com = res_com["transacao_id"]
    # Vincular vendedora às linhas da comanda para validar vendas_por_vendedor / comissões
    db.conn.execute("UPDATE vendas SET vendedor = 'Ana' WHERE transacao_id = ?", (tx_com,))
    db.conn.commit()

    # 3) 1 venda legada agregada sem transacao_id (50.00)
    hoje_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.conn.execute(
        """INSERT INTO vendas (
            produto_id, quantidade, valor_total, data_venda, lucro, forma_pagamento,
            cliente, status, desconto, vendedor, caixa_id,
            valor_dinheiro, valor_pix, valor_cartao_debito, valor_cartao_credito,
            valor_fiado, transacao_id, loja_id
        ) VALUES (NULL, 2, 50.0, ?, 20.0, 'Dinheiro', 'Cliente Teste', 'Concluída',
                  0.0, 'Ana', ?, 50.0, 0.0, 0.0, 0.0, 0.0, NULL, 1)""",
        (hoje_ts, caixa_id),
    )
    db.conn.commit()

    # Conferir base bruta: 3 + 4 + 1 = 8 linhas na tabela vendas; soma total = 170.00
    assert db.conn.execute("SELECT COUNT(*) FROM vendas").fetchone()[0] == 8

    # Todas as métricas de contagem de VENDAS devem retornar 3 e valores preservados (170.00)
    dash = RelatorioService(db).dados_dashboard(loja_id=1)
    assert dash["qtd_vendas_hoje"] == 3
    assert dash["faturamento_hoje"] == pytest.approx(170.00)

    resumo_cx = db.resumo_caixa_atual(usuario_id=1, loja_id=1)
    assert resumo_cx["dinheiro"]["quantidade"] == 3
    assert resumo_cx["total_vendas"] == pytest.approx(170.00)

    rel_cx = db.relatorio_discrepancia(caixa_id)
    assert rel_cx["vendas_resumo"]["total"]["quantidade"] == 3
    assert rel_cx["vendas_resumo"]["dinheiro"]["quantidade"] == 3

    df_vend = db.vendas_por_vendedor(dias=30)
    assert int(df_vend.loc[df_vend["vendedor"] == "Ana", "num_vendas"].iloc[0]) == 3
    assert float(df_vend.loc[df_vend["vendedor"] == "Ana", "total_vendido"].iloc[0]) == pytest.approx(170.00)

    df_dia = db.vendas_por_dia(dias=30)
    assert int(df_dia["qtd_vendas"].sum()) == 3
    assert float(df_dia["faturamento"].sum()) == pytest.approx(170.00)

    comp = db.comparativo_mensal()
    assert comp["atual"]["vendas"] == 3
    assert float(comp["atual"]["faturamento"]) == pytest.approx(170.00)

    df_fp = db.vendas_por_forma_pagamento(periodo="mes")
    assert int(df_fp.loc[df_fp["forma"] == "Dinheiro", "qtd"].iloc[0]) == 3
    assert float(df_fp.loc[df_fp["forma"] == "Dinheiro", "total"].iloc[0]) == pytest.approx(170.00)

    df_com = db.calcular_comissoes(periodo="mes", loja_id=1)["vendas"]
    assert int(df_com.loc[df_com["vendedor"] == "Ana", "num_vendas"].iloc[0]) == 3
    assert float(df_com.loc[df_com["vendedor"] == "Ana", "faturamento"].iloc[0]) == pytest.approx(170.00)

    # Scheduler resumo diário
    outbox = OutboxService(db)
    sched = RoutineScheduler(db, outbox)
    enq = sched._executar_resumo_diario(datetime.datetime.now(), {"telefone_destino": "5511999999999"})
    assert enq == 1
    payload_raw = db.conn.execute(
        "SELECT payload FROM outbox WHERE chave_idempotencia = ?",
        (f"resumo_diario:{datetime.date.today().isoformat()}",),
    ).fetchone()[0]
    msg_resumo = json.loads(payload_raw)["mensagem"]
    assert "Vendas concluídas: 3" in msg_resumo
    assert "Faturamento líquido: R$ 170.00" in msg_resumo

    # Métricas de ITENS (ranking e Curva ABC) continuam somando itens (7 produtos reais + 2 da linha legada = 9)
    rank = db.ranking_produtos_por_lucro(periodo="mes", limit=20)
    assert float(rank["total_vendido"].sum()) == pytest.approx(9.0)

    abc = db.curva_abc(periodo="mes")
    assert float(abc["total_vendido"].sum()) == pytest.approx(9.0)
