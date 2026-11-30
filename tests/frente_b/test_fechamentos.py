# -*- coding: utf-8 -*-
"""Fechamentos de caixa (relatorio_fechamentos / relatorio_fechamento_pdf): listagem, PDF só por seletor e loja da sessão."""
from __future__ import annotations

import datetime
import json

from tests.frente_b.util import fail, logar_admin, ok

AGORA = datetime.datetime.now().isoformat(timespec="seconds")


def _fechado(db, loja_id=1, esperado=100.0, informado=90.0, obs="Quebra <b>teste</b>"):
    cur = db.conn.execute(
        "INSERT INTO caixa (data_abertura, data_fechamento, valor_abertura, valor_fechamento, total_vendas, total_dinheiro, "
        "total_pix, total_cartao, diferenca, observacao, status, usuario_id, loja_id, valor_fechamento_declarado, "
        "valor_fechamento_calculado) VALUES (?, ?, 50, ?, 300, 100, 150, 50, ?, ?, 'fechado', 1, ?, ?, ?)",
        (AGORA, AGORA, informado, round(informado - esperado, 2), obs, loja_id, informado, esperado),
    )
    cid = cur.lastrowid
    db.conn.execute("INSERT INTO sangrias (caixa_id, usuario_id, valor, motivo) VALUES (?, 1, 20, 'Banco')", (cid,))
    db.conn.execute(
        "INSERT INTO auditoria_caixa (caixa_id, data_hora, tipo_operacao, valores_depois) VALUES (?, ?, 'FECHAMENTO', ?)",
        (cid, AGORA, json.dumps({"conciliacao_pix": {"total_pix_pdv": 150.0, "total_pix_mp": 140.0, "diferenca_total": -10.0}})),
    )
    db.conn.commit()
    return cid


def test_listar_fechamentos_por_loja_e_periodo(bridge, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial Cx")
    c1 = _fechado(isolated_db)
    _fechado(isolated_db, loja_id=loja2, informado=1.0)
    isolated_db.conn.execute("UPDATE caixa SET status = 'aberto' WHERE id = ?", (_fechado(isolated_db, informado=100.0),))
    isolated_db.conn.commit()
    logar_admin(bridge)
    res = ok(bridge.relatorio_fechamentos())
    assert res["periodo"] == "30" and [i["id"] for i in res["itens"]] == [c1]
    item = res["itens"][0]
    assert item["esperado"] == "100.00" and item["informado"] == "90.00" and item["diferenca"] == "-10.00" and item["divergente"] is True
    assert item["total_sangrias"] == "20.00" and item["total_pix"] == "150.00"
    assert res["total_diferenca"] == "-10.00" and res["qtd_divergentes"] == 1
    assert all(isinstance(item[k], str) for k in ("esperado", "informado", "total_vendas"))
    for per in ("90", "365", "todos"):
        assert len(ok(bridge.relatorio_fechamentos(per))["itens"]) == 1
    fail(bridge.relatorio_fechamentos("7"), "INVALID_INPUT", "Período inválido")
    ok(bridge.set_loja_ativa(loja2))
    assert [i["informado"] for i in ok(bridge.relatorio_fechamentos())["itens"]] == ["1.00"]


def test_pdf_do_fechamento(bridge, isolated_db, tmp_path):
    cid = _fechado(isolated_db)
    outra = _fechado(isolated_db, loja_id=isolated_db.adicionar_loja("Filial Pdf"))
    logar_admin(bridge)
    destino = tmp_path / "pdfs"
    destino.mkdir()
    pasta_id = bridge._arquivos()._emitir(str(destino), "pasta")["id"]
    fail(bridge.relatorio_fechamento_pdf("x", pasta_id), "INVALID_INPUT", "Selecione um fechamento.")
    fail(bridge.relatorio_fechamento_pdf(outra, pasta_id), "INVALID_INPUT", "Fechamento não encontrado.")  # outra loja
    res = ok(bridge.relatorio_fechamento_pdf(cid, pasta_id))
    assert res["arquivo"].startswith(f"fechamento_caixa_{cid}_") and res["arquivo"].endswith(".pdf")
    assert (destino / res["arquivo"]).read_bytes().startswith(b"%PDF")  # observação com marcação não derruba o ReportLab
    assert len(list(destino.iterdir())) == 1


def test_fechamento_sem_loja_aparece_como_nas_demais_consultas(bridge, isolated_db):
    legado = _fechado(isolated_db)
    isolated_db.conn.execute("UPDATE caixa SET loja_id = NULL WHERE id = ?", (legado,))
    isolated_db.conn.commit()
    logar_admin(bridge)
    assert [c["id"] for c in ok(bridge.relatorio_fechamentos("todos"))["itens"]] == [legado]
