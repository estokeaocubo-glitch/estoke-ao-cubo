# -*- coding: utf-8 -*-
"""
Testes do F1b Lote 8C — fechamento de comanda (itens reais, Misto, NFC-e e estoque divergente).

100% offline: Focus NFe mockada e urllib.request.urlopen bloqueado.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import urllib.request

import pytest

import database
from services.restaurante_service import RestauranteService


@pytest.fixture(autouse=True)
def _bloquear_urlopen(monkeypatch):
    def _bloqueado(*_args, **_kwargs):
        raise AssertionError("Chamada HTTP real via urlopen proibida durante os testes!")

    monkeypatch.setattr(urllib.request, "urlopen", _bloqueado)


@pytest.fixture
def db():
    tmpdir = tempfile.mkdtemp(prefix="estoke_lote8c_")
    orig = database.get_app_data_path
    database.get_app_data_path = lambda *parts: os.path.join(tmpdir, *parts) if parts else tmpdir
    banco = database.Database(db_name="lote8c_test.db")
    try:
        yield banco
    finally:
        try:
            banco.conn.close()
        except Exception:
            pass
        database.get_app_data_path = orig
        shutil.rmtree(tmpdir, ignore_errors=True)


def _produto(db, nome: str, qtd: float = 20, preco: float = 10.0, preco_compra: float = 4.0,
             ncm: str = "22021000", cfop: str = "5102", cst: str = "102") -> int:
    db.adicionar_produto(nome, qtd, preco, preco_compra=preco_compra, categoria="Bebidas")
    pid = int(db.conn.execute("SELECT id FROM produtos WHERE nome=? ORDER BY id DESC LIMIT 1", (nome,)).fetchone()[0])
    db.conn.execute(
        "UPDATE produtos SET ncm=?, cfop=?, cst_csosn=?, origem='0' WHERE id=?",
        (ncm, cfop, cst, pid),
    )
    db.conn.commit()
    return pid


# ---------------------------------------------------------------------------
# Commit 2a: 1 linha por item em vendas + taxa fora de vendas + Misto
# ---------------------------------------------------------------------------


def test_fechar_comanda_grava_um_item_por_linha_sem_taxa_em_vendas(db):
    ok_cx, _ = db.abrir_caixa(100.0, "Caixa C2a", usuario_id=1, loja_id=1)
    assert ok_cx

    p1 = _produto(db, "Suco Natural", qtd=15, preco=12.00, preco_compra=4.50, ncm="20098990")
    p2 = _produto(db, "Prato Feito", qtd=10, preco=35.00, preco_compra=14.00, ncm="21069090")

    svc = RestauranteService(db)
    cid = svc.abrir_comanda(cliente="Carlos Mesa")
    svc.adicionar_item_comanda(cid, p1, "Suco Natural", 2, 12.00)  # 24.00
    svc.adicionar_item_comanda(cid, p2, "Prato Feito", 1, 35.00)   # 35.00 -> subtotal 59.00

    # Taxa 10% = 5.90, desconto = 5.00 -> total cobrado = 59.90, total fiscal = 54.00
    res = svc.fechar_comanda(
        cid,
        forma_pagamento="PIX",
        aplicar_taxa_10=True,
        desconto="5.00",
        observacao="Mesa 4",
    )
    assert res["subtotal"] == pytest.approx(59.00)
    assert res["taxa_servico"] == pytest.approx(5.90)
    assert res["desconto"] == pytest.approx(5.00)
    assert res["valor_fiscal"] == pytest.approx(54.00)
    assert res["total_final"] == pytest.approx(59.90)
    assert len(res["venda_ids"]) == 2

    rows = db.conn.execute(
        """SELECT id, produto_id, quantidade, valor_total, desconto, lucro,
                  valor_pix, transacao_id, token_recibo
           FROM vendas WHERE transacao_id = ? ORDER BY id ASC""",
        (res["transacao_id"],),
    ).fetchall()
    assert len(rows) == 2
    assert [r[1] for r in rows] == [p1, p2]
    assert [r[2] for r in rows] == [2, 1]
    assert round(sum(r[3] for r in rows), 2) == pytest.approx(59.00)
    assert round(sum(r[4] for r in rows), 2) == pytest.approx(5.00)
    assert round(sum(r[6] for r in rows), 2) == pytest.approx(54.00)
    assert len({r[7] for r in rows}) == 1
    assert len({r[8] for r in rows}) == 1

    # Lucro por item: (24 - desc1 - 9.00) + (35 - desc2 - 14.00) = 54 - 23 = 31.00
    assert round(sum(r[5] for r in rows), 2) == pytest.approx(31.00)

    # Taxa preservada na comanda; caixa/entrada recebeu subtotal + taxa - desconto
    com_row = db.conn.execute("SELECT taxa_servico, total, status FROM comandas WHERE id = ?", (cid,)).fetchone()
    assert com_row == (pytest.approx(5.90), pytest.approx(59.90), "fechada")
    ent_val = db.conn.execute("SELECT valor FROM entradas ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert ent_val == pytest.approx(59.90)


def test_fechar_comanda_misto_por_forma_e_validacao_soma(db):
    ok_cx, _ = db.abrir_caixa(50.0, "Caixa Misto", usuario_id=1, loja_id=1)
    assert ok_cx

    p1 = _produto(db, "Lanche Misto", qtd=10, preco=40.00, preco_compra=15.00)
    p2 = _produto(db, "Sobremesa Misto", qtd=10, preco=20.00, preco_compra=8.00)

    svc = RestauranteService(db)
    cid = svc.abrir_comanda(cliente="Ana Misto")
    svc.adicionar_item_comanda(cid, p1, "Lanche Misto", 1, 40.00)
    svc.adicionar_item_comanda(cid, p2, "Sobremesa Misto", 1, 20.00)  # subtotal 60.00

    # Soma divergente -> ValueError e comanda continua aberta
    with pytest.raises(ValueError, match="soma dos pagamentos"):
        svc.fechar_comanda(
            cid,
            forma_pagamento="Misto",
            aplicar_taxa_10=True,  # total = 66.00
            pagamentos={"dinheiro": 30.00, "pix": 30.00},
        )
    assert svc.get_comanda(cid)["status"] == "aberta"

    # Soma exata = 66.00 (40 dinheiro + 26 pix) -> grava valor_dinheiro/valor_pix proporcionais aos R$ 60,00 dos itens
    res = svc.fechar_comanda(
        cid,
        forma_pagamento="Misto",
        aplicar_taxa_10=True,
        pagamentos={"dinheiro": 40.00, "pix": 26.00},
    )
    rows = db.conn.execute(
        "SELECT valor_dinheiro, valor_pix, valor_cartao_debito, valor_cartao_credito, formas_pagamento "
        "FROM vendas WHERE transacao_id = ?",
        (res["transacao_id"],),
    ).fetchall()
    assert round(sum(r[0] for r in rows), 2) == pytest.approx(36.36)
    assert round(sum(r[1] for r in rows), 2) == pytest.approx(23.64)
    assert round(sum(r[0] + r[1] for r in rows), 2) == pytest.approx(60.00)
    assert sum(r[2] + r[3] for r in rows) == 0.0
    assert "Dinheiro: 40.00" in rows[0][4] and "PIX: 26.00" in rows[0][4]


def test_cancelamento_venda_antiga_agregada_produto_null_continua_funcionando(db):
    ok_cx, _ = db.abrir_caixa(50.0, "Caixa Legado", usuario_id=1, loja_id=1)
    assert ok_cx
    cx_id = db.caixa_aberto()["id"]
    tx_legado = "tx_com_antiga"

    # Simula venda legada gravada antes do Lote 8C (linha única agregada com produto_id NULL)
    db.conn.execute(
        """INSERT INTO vendas (
            produto_id, quantidade, valor_total, data_venda, lucro, forma_pagamento, cliente, status,
            desconto, caixa_id, valor_dinheiro, formas_pagamento, transacao_id, loja_id
        ) VALUES (NULL, 3, 110.0, '2026-11-27T12:00:00', 70.0, 'Dinheiro', 'Legado', 'Concluída',
                  0.0, ?, 110.0, 'Dinheiro', ?, 1)""",
        (cx_id, tx_legado),
    )
    db.conn.commit()

    ok_canc, msg_canc = db.cancelar_venda(tx_legado, motivo="Erro na comanda antiga", usuario_id=1)
    assert ok_canc, msg_canc
    st = db.conn.execute("SELECT status FROM vendas WHERE transacao_id = ?", (tx_legado,)).fetchone()[0]
    assert st == "Cancelada"
    estorno = db.conn.execute("SELECT valor FROM entradas ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert estorno == pytest.approx(-110.0)
