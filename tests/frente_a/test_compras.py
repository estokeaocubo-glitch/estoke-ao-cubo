# -*- coding: utf-8 -*-
"""Tela COMPRAS (sugestao_compras_dialog): sugestão 30/60/90, PDF na pasta escolhida, texto dos pedidos e loja da sessão."""
from __future__ import annotations

import datetime

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, linha, login_perfil, ok


def _venda(db, pid, qtd, loja_id=1, dias_atras=5):
    data = (datetime.date.today() - datetime.timedelta(days=dias_atras)).isoformat()
    with db._lock:
        db.conn.execute(
            "INSERT INTO vendas (produto_id, quantidade, valor_total, data_venda, lucro, status, loja_id) VALUES (?, ?, ?, ?, 0, 'Concluída', ?)",
            (pid, qtd, qtd * 10, data, loja_id),
        )
        db.conn.commit()


def _fornecedor(db, nome="Dist Sul", contato="CNPJ: 11 | Tel: (11) 99999-8888") -> int:
    with db._lock:
        cur = db.conn.execute("INSERT INTO fornecedores (nome, contato) VALUES (?, ?)", (nome, contato))
        db.conn.commit()
        return int(cur.lastrowid)


def _pasta(bridge, tmp_path) -> str:
    destino = tmp_path / "pdfs"
    destino.mkdir(exist_ok=True)
    return bridge._arquivos()._emitir(str(destino), "pasta")["id"]


def test_permissoes(bridge, isolated_db):
    chamadas = [lambda: bridge.compras_sugestao(), lambda: bridge.compras_exportar_pdf({}, "x"), lambda: bridge.compras_pedidos()]
    for c in chamadas:
        fail(c(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "caixa")  # caixa não tem "adicionar"
    for c in chamadas:
        fail(c(), "PERMISSION_DENIED")


def test_sugestao_calculo_e_formato(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    forn = _fornecedor(isolated_db)
    pid = inserir_produto(isolated_db, nome="Caneta", qtd=2, custo=3.5, estoque_minimo=5, fornecedor_id=forn)
    inserir_produto(isolated_db, nome="Cheio", qtd=500, custo=1.0)
    _venda(isolated_db, pid, 30)
    r = ok(bridge.compras_sugestao({"janela_dias": 30, "dias_cobertura": 15, "lead_time_dias": 7}))
    assert (r["janela_dias"], r["dias_cobertura"], r["lead_time_dias"]) == (30, 15, 7)
    assert [i["nome"] for i in r["itens"]] == ["Caneta"]  # só quem precisa comprar
    it = r["itens"][0]
    assert it["prioridade"] == "CRÍTICA" and it["fornecedor_nome"] == "Dist Sul" and it["fornecedor_telefone"] == "11999998888"
    # giro 1/dia * (7+15) = 22; alvo = ceil(22+5) = 27; sugerido = 27 - 2 = 25
    assert it["qtd_sugerida"] == 25 and it["custo_estimado"] == "87.50" and it["preco_compra"] == "3.50"
    assert "fornecedor_contato" not in it  # contato bruto (CNPJ) não vai para a tela
    assert r["resumo"] == {"produtos": 1, "unidades": 25, "custo_total": "87.50"}


def test_parametros_validos_e_padroes(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    for janela in (30, 60, 90, "60"):
        assert ok(bridge.compras_sugestao({"janela_dias": janela}))["janela_dias"] == int(janela)
    for ruim in (45, 0, "abc", 3.5):
        fail(bridge.compras_sugestao({"janela_dias": ruim}), "INVALID_INPUT", "Janela de análise inválida. Use 30, 60 ou 90 dias.")
    for vazia in (None, "", "  "):  # None/vazia caem em 30, como no legado
        assert ok(bridge.compras_sugestao({"janela_dias": vazia}))["janela_dias"] == 30
    r = ok(bridge.compras_sugestao({"janela_dias": 30, "dias_cobertura": "x", "lead_time_dias": ""}))
    assert (r["dias_cobertura"], r["lead_time_dias"]) == (15, 7)  # fallback silencioso do legado
    r = ok(bridge.compras_sugestao({"janela_dias": 30, "dias_cobertura": 0, "lead_time_dias": -4}))
    assert (r["dias_cobertura"], r["lead_time_dias"]) == (1, 1)  # mínimo 1
    assert ok(bridge.compras_sugestao())["janela_dias"] == 30  # sem parâmetros: padrão do legado


def test_loja_da_sessao(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    outra = criar_loja(isolated_db)
    alheio = inserir_produto(isolated_db, nome="Alheio", qtd=0, loja_id=outra)
    meu = inserir_produto(isolated_db, nome="Meu", qtd=0, loja_id=1)
    _venda(isolated_db, alheio, 50, loja_id=outra)
    _venda(isolated_db, meu, 3, loja_id=1)
    _venda(isolated_db, meu, 99, loja_id=outra)  # venda de outra loja não entra no giro
    itens = ok(bridge.compras_sugestao({"janela_dias": 30}))["itens"]
    assert [i["nome"] for i in itens] == ["Meu"] and itens[0]["vendas_janela"] == 3
    assert [g["fornecedor_nome"] for g in ok(bridge.compras_pedidos({"janela_dias": 30}))["pedidos"]] == ["Sem Fornecedor"]
    assert "Alheio" not in ok(bridge.compras_pedidos({"janela_dias": 30}))["pedidos"][0]["texto"]


def test_pedidos_texto_por_fornecedor(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    fail(bridge.compras_pedidos({"janela_dias": 30}), "INVALID_INPUT", "Não há itens para enviar pedido.")
    forn = _fornecedor(isolated_db)
    inserir_produto(isolated_db, nome="Caneta", qtd=0, custo=2.0, fornecedor_id=forn, codigo_barras="789111")
    inserir_produto(isolated_db, nome="Lápis", qtd=0, custo=1.0)  # sem fornecedor
    pedidos = ok(bridge.compras_pedidos({"janela_dias": 30}))["pedidos"]
    por_nome = {p["fornecedor_nome"]: p for p in pedidos}
    assert set(por_nome) == {"Dist Sul", "Sem Fornecedor"}
    d = por_nome["Dist Sul"]
    assert d["tem_telefone"] is True and d["fornecedor_telefone"] == "11999998888" and d["itens"] == 1
    assert "5x Caneta (EAN: 789111)" in d["texto"] and "Fornecedor: *Dist Sul*" in d["texto"] and d["custo_total"] == "10.00"
    assert por_nome["Sem Fornecedor"]["tem_telefone"] is False
    assert linha(isolated_db, "SELECT COUNT(*) FROM outbox")[0][0] == 0  # só gera o texto: nada é enfileirado nem enviado


def test_exportar_pdf_na_pasta(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    pasta = _pasta(bridge, tmp_path)
    fail(bridge.compras_exportar_pdf({"janela_dias": 30}, pasta), "INVALID_INPUT", "Não há itens com necessidade de compra no momento.")
    inserir_produto(isolated_db, nome="Caneta <b>", qtd=0, custo=2.0)
    res = ok(bridge.compras_exportar_pdf({"janela_dias": 30, "dias_cobertura": 10}, pasta))
    assert res["arquivo"].startswith("sugestao_compras_") and res["arquivo"].endswith(".pdf") and "\\" not in res["arquivo"] and "/" not in res["arquivo"]
    assert (tmp_path / "pdfs" / res["arquivo"]).read_bytes().startswith(b"%PDF")
    res2 = ok(bridge.compras_exportar_pdf({"janela_dias": 30}, pasta))
    assert res2["arquivo"] != res["arquivo"] and len(list((tmp_path / "pdfs").iterdir())) == 2  # nunca sobrescreve


def test_pdf_recusa_caminho_cru_e_tipo_errado(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    inserir_produto(isolated_db, nome="Caneta", qtd=0)
    for ruim in (str(tmp_path), "C:\\Windows\\Temp", "..\\..", None, "", 123, "arq_" + "z" * 30):
        fail(bridge.compras_exportar_pdf({"janela_dias": 30}, ruim), "PERMISSION_DENIED")
    arq = bridge._arquivos()._emitir(str(tmp_path / "x.csv"), "arquivo")["id"]
    fail(bridge.compras_exportar_pdf({"janela_dias": 30}, arq), "PERMISSION_DENIED")
    assert list(tmp_path.rglob("*.pdf")) == []
