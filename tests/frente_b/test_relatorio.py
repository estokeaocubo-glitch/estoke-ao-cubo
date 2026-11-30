# -*- coding: utf-8 -*-
"""RELATÓRIO (relatorio_*): abas, validações, arquivos só por seletor, permissão e loja da sessão."""
from __future__ import annotations

import datetime
import zipfile

from tests.frente_b.util import fail, logar_admin, logar_perfil, ok

HOJE = datetime.date.today().isoformat()

METODOS_SEM_ARGUMENTO = ("relatorio_dashboard", "relatorio_lucro_ranking", "relatorio_vendas", "relatorio_fiados", "relatorio_historico", "relatorio_fechamentos")


def _vender(db, valor, lucro, loja_id=1, forma="Dinheiro", tx="tx1", status="Concluída", produto=None):
    db.conn.execute(
        "INSERT INTO vendas (produto_id, quantidade, valor_total, data_venda, lucro, forma_pagamento, cliente, status, "
        "desconto, loja_id, vendedor, transacao_id) VALUES (?, 1, ?, ?, ?, ?, 'Zeca', ?, 0, ?, 'Ana', ?)",
        (produto, valor, HOJE + "T10:00:00", lucro, forma, status, loja_id, tx),
    )
    db.conn.commit()


def _pasta(bridge, tmp_path, nome="saida"):
    destino = tmp_path / nome
    destino.mkdir()
    return bridge._arquivos()._emitir(str(destino), "pasta")["id"], destino


def test_sem_login_e_sem_permissao(bridge, isolated_db):
    chamadas = [getattr(bridge, n) for n in METODOS_SEM_ARGUMENTO] + [
        lambda: bridge.relatorio_fiado_quitar(1),
        lambda: bridge.relatorio_fiado_cobranca(1),
        lambda: bridge.relatorio_historico_exportar("x"),
        lambda: bridge.relatorio_pacote_contador("x"),
        lambda: bridge.relatorio_fechamento_pdf(1, "x"),
    ]
    for chamada in chamadas:
        fail(chamada(), "NOT_AUTHENTICATED")
    logar_perfil(bridge, isolated_db, "vend_rel", "vendedor")
    for chamada in chamadas:
        fail(chamada(), "PERMISSION_DENIED")


def test_dashboard_kpis_isolados_por_loja_e_dinheiro_como_texto(bridge, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial Rel")
    _vender(isolated_db, 200.0, 80.0, loja_id=1, tx="a")
    _vender(isolated_db, 999.0, 10.0, loja_id=loja2, tx="b")
    isolated_db.conn.execute("INSERT INTO produtos (nome, quantidade, estoque_minimo, preco, loja_id) VALUES ('Pouco', 1, 5, 10, 1)")
    isolated_db.conn.execute("INSERT INTO produtos (nome, quantidade, estoque_minimo, preco, loja_id) VALUES ('OutraLoja', 0, 5, 10, ?)", (loja2,))
    ontem = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    isolated_db.conn.execute("INSERT INTO produtos (nome, quantidade, estoque_minimo, preco, data_validade, loja_id) VALUES ('Vencido', 9, 0, 10, ?, 1)", (ontem,))
    isolated_db.conn.commit()
    logar_admin(bridge)
    dash = ok(bridge.relatorio_dashboard())
    assert dash["faturamento_hoje"] == "200.00" and dash["qtd_vendas_hoje"] == 1
    assert dash["lucro_mes"] == "80.00" and dash["faturamento_mes"] == "200.00"
    assert [a["nome"] for a in dash["alertas_estoque"]] == ["Pouco"]
    assert [a["nome"] for a in dash["alertas_validade"]] == ["Vencido"] and dash["alertas_validade"][0]["vencido"] is True
    assert dash["previsao_gastos"]["valor"] == "0.00"
    assert all(isinstance(dash[k], str) for k in ("faturamento_hoje", "lucro_mes", "fiado_pendente", "variacao_mensal_pct"))
    ok(bridge.set_loja_ativa(loja2))
    assert ok(bridge.relatorio_dashboard())["faturamento_hoje"] == "999.00"


def test_previsao_de_gastos_usa_media_da_loja(bridge, isolated_db):
    primeiro = datetime.date.today().replace(day=1)
    mes1 = (primeiro - datetime.timedelta(days=1)).replace(day=10).isoformat()
    mes2 = (primeiro - datetime.timedelta(days=40)).replace(day=10).isoformat()
    isolated_db.adicionar_gasto(mes1, 100.0, "Aluguel", "a", tipo="Fixo", loja_id=1)
    isolated_db.adicionar_gasto(mes2, 300.0, "Aluguel", "b", tipo="Fixo", loja_id=1)
    isolated_db.adicionar_gasto(mes1, 5000.0, "Aluguel", "outra", tipo="Fixo", loja_id=isolated_db.adicionar_loja("Outra"))
    logar_admin(bridge)
    assert ok(bridge.relatorio_dashboard())["previsao_gastos"]["valor"] == "200.00"


def test_vendas_periodo_cancelavel_e_loja(bridge, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial V")
    _vender(isolated_db, 50.0, 20.0, tx="t1", forma="PIX")
    _vender(isolated_db, 70.0, 30.0, tx="t2", status="Cancelada")
    _vender(isolated_db, 999.0, 1.0, loja_id=loja2, tx="t3")
    logar_admin(bridge)
    v = ok(bridge.relatorio_vendas("hoje"))
    assert [(i["transacao_id"], i["status"]) for i in v["itens"]] == [("t2", "Cancelada"), ("t1", "Concluída")]  # canceladas listadas
    assert [i["cancelavel"] for i in v["itens"]] == [False, True]
    assert v["total_valor"] == "50.00" and v["total_lucro"] == "20.00" and v["qtd_vendas"] == 1
    assert v["formas_pagamento_mes"] == [{"forma": "PIX", "total": "50.00", "qtd": 1}]
    assert ok(bridge.relatorio_vendas())["periodo"] == "mes"
    for per in ("semana", "ano", "todos"):
        assert len(ok(bridge.relatorio_vendas(per))["itens"]) == 2
    fail(bridge.relatorio_vendas("decada"), "INVALID_INPUT", "Período inválido")
    assert ok(bridge.relatorio_vendas("hoje", loja_id=loja2))["total_valor"] == "50.00"  # loja_id do JS é descartado


def test_lucro_ranking_e_curva_abc(bridge, isolated_db):
    isolated_db.conn.execute("INSERT INTO produtos (id, nome, quantidade, preco, tamanho, loja_id) VALUES (901, 'Camisa', 10, 50, 'M', 1)")
    isolated_db.conn.execute("INSERT INTO produtos (id, nome, quantidade, preco, tamanho, loja_id) VALUES (902, 'Meia', 10, 5, 'U', 1)")
    isolated_db.conn.commit()
    _vender(isolated_db, 900.0, 400.0, tx="r1", produto=901)
    _vender(isolated_db, 100.0, 20.0, tx="r2", produto=902)
    _vender(isolated_db, 5000.0, 1000.0, loja_id=isolated_db.adicionar_loja("Outra LR"), tx="r3", produto=901)
    logar_admin(bridge)
    d = ok(bridge.relatorio_lucro_ranking())
    assert d["lucros_periodo"]["hoje"] == {"lucro": "420.00", "faturamento": "1000.00"}
    assert [r["nome"] for r in d["ranking_vendidos"]] == ["Camisa", "Meia"] or len(d["ranking_vendidos"]) == 2
    assert d["ranking_lucro"][0]["nome"] == "Camisa" and d["ranking_lucro"][0]["tamanho"] == "M" and d["ranking_lucro"][0]["lucro"] == "400.00"
    abc = d["curva_abc"]
    # mesma regra do Database.curva_abc: classe pelo % acumulado (<=80 A, <=95 B, resto C); 90% acumulado já cai em B
    assert [i["classe"] for i in abc["itens"]] == ["B", "C"] and abc["contagem"] == {"A": 0, "B": 1, "C": 1}
    assert abc["itens"][0]["pct"] == "90.00" and abc["itens"][1]["pct_acum"] == "100.00"
    assert d["serie_diaria"] == [{"dia": HOJE, "faturamento": "1000.00", "lucro": "420.00"}]


def _fiado(db, valor=80.0, contato="11988887777"):
    cid = db.adicionar_cliente("Maria Fiada", contato, "")
    db.registrar_fiado(cid, valor, "Fiado teste")
    return int(db.conn.execute("SELECT MAX(id) FROM contas_receber").fetchone()[0])


def test_fiados_listar_quitar(bridge, isolated_db):
    conta = _fiado(isolated_db)
    logar_admin(bridge)
    f = ok(bridge.relatorio_fiados())
    assert f["total_pendente"] == "80.00" and f["itens"][0]["cliente"] == "Maria Fiada" and f["itens"][0]["telefone"] == "11988887777"
    fail(bridge.relatorio_fiados("Qualquer"), "INVALID_INPUT", "Status inválido")
    fail(bridge.relatorio_fiado_quitar("abc"), "INVALID_INPUT", "Selecione uma conta.")
    fail(bridge.relatorio_fiado_quitar(9999), "INVALID_INPUT", "Conta não encontrada.")
    assert ok(bridge.relatorio_fiado_quitar(conta))["mensagem"] == "Conta quitada!"
    fail(bridge.relatorio_fiado_quitar(conta), "INVALID_INPUT", "Esta conta já consta como paga.")
    assert ok(bridge.relatorio_fiados())["itens"] == []
    assert ok(bridge.relatorio_fiados("Todos"))["itens"][0]["status"] == "Pago"
    fail(bridge.relatorio_fiado_cobranca(conta), "INVALID_INPUT", "Esta conta já consta como paga.")


def test_cobranca_so_gera_texto_sem_rede(bridge, isolated_db):
    isolated_db.salvar_config_nota({"empresa_nome": "Loja Teste", "chave_pix": "pix@loja.com"})
    conta = _fiado(isolated_db, valor=80.0, contato="")
    logar_admin(bridge)
    fail(bridge.relatorio_fiado_cobranca(conta), "INVALID_INPUT", "não possui telefone cadastrado")
    fail(bridge.relatorio_fiado_cobranca(conta, "123"), "INVALID_INPUT", "Número de telefone inválido ou incompleto.")
    c = ok(bridge.relatorio_fiado_cobranca(conta, "(11) 98888-7777"))  # urlopen está bloqueado pela fixture
    assert c["telefone"] == "11988887777" and c["telefone_whatsapp"] == "5511988887777" and c["valor"] == "80.00"
    assert "Maria Fiada" in c["mensagem"] and "Loja Teste" in c["mensagem"] and c["payload_pix"] and c["origem_pix"] != "mercadopago"
    assert isolated_db.conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 0  # nada foi enfileirado


def test_historico_filtros_e_exportacao_csv(bridge, isolated_db, tmp_path):
    isolated_db.registrar_alteracao("Venda teste", "=HYPERLINK(1)")
    isolated_db.registrar_alteracao("Gasto teste", "x")
    logar_admin(bridge)
    todos = ok(bridge.relatorio_historico())
    assert todos["total"] >= 2
    venda = ok(bridge.relatorio_historico("Hoje", "Venda"))
    assert venda["total"] == 1 and venda["itens"][0]["acao"] == "Venda teste"
    assert ok(bridge.relatorio_historico("Últimos 30 dias", "Financeiro"))["total"] == 1
    fail(bridge.relatorio_historico("Ontem"), "INVALID_INPUT", "Período inválido")
    fail(bridge.relatorio_historico("Hoje", "Outro"), "INVALID_INPUT", "Tipo inválido")
    pasta_id, destino = _pasta(bridge, tmp_path)
    res = ok(bridge.relatorio_historico_exportar(pasta_id, "Hoje", "Venda"))
    assert res["mensagem"] == "Relatório exportado!" and res["linhas"] == 1
    assert "/" not in res["arquivo"] and "\\" not in res["arquivo"]
    texto = (destino / res["arquivo"]).read_text(encoding="utf-8-sig")
    assert "'=HYPERLINK(1)" in texto  # fórmula neutralizada
    res2 = ok(bridge.relatorio_historico_exportar(pasta_id, "Hoje", "Venda"))
    assert res2["arquivo"] != res["arquivo"] and len(list(destino.iterdir())) == 2  # nome inédito, nada sobrescrito


def test_arquivos_recusam_caminho_cru(bridge, isolated_db, tmp_path):
    logar_admin(bridge)
    alvo = tmp_path / "alvo"
    alvo.mkdir()
    cru = str(alvo)
    fail(bridge.relatorio_historico_exportar(cru), "PERMISSION_DENIED")
    fail(bridge.relatorio_pacote_contador(cru), "PERMISSION_DENIED")
    fail(bridge.relatorio_fechamento_pdf(1, cru), "PERMISSION_DENIED")
    arq = bridge._arquivos()._emitir(str(alvo / "x.csv"), "arquivo")["id"]  # tipo errado também é recusado
    fail(bridge.relatorio_pacote_contador(arq), "PERMISSION_DENIED")
    assert list(alvo.iterdir()) == []


def test_pacote_do_contador_gera_zip_e_devolve_so_o_nome(bridge, isolated_db, tmp_path):
    _vender(isolated_db, 120.0, 40.0, tx="p1")
    logar_admin(bridge)
    pasta_id, destino = _pasta(bridge, tmp_path)
    fail(bridge.relatorio_pacote_contador(pasta_id, "03/26x"), "INVALID_INPUT", "Competência inválida")
    res = ok(bridge.relatorio_pacote_contador(pasta_id))
    assert res["competencia"] == datetime.date.today().strftime("%Y-%m") and res["qtd_vendas"] == 1
    assert res["arquivo"].startswith("pacote_contador_") and res["arquivo"].endswith(".zip") and "zip_path" not in res
    assert zipfile.is_zipfile(destino / res["arquivo"])
    res2 = ok(bridge.relatorio_pacote_contador(pasta_id, res["competencia"]))
    assert res2["arquivo"] != res["arquivo"]
