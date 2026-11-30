# -*- coding: utf-8 -*-
"""Tela INVENTÁRIO (inventario_dialog): sessões, bipe, modo cego, revelar, ajuste com supervisor, CSV e loja da sessão."""
from __future__ import annotations

from tests.frente_a.conftest import ADMIN_LOGIN, ADMIN_SENHA, criar_loja, fail, inserir_produto, linha, login_perfil, ok


def _sessao(bridge) -> int:
    return ok(bridge.inventario_criar("Teste"))["sessao_id"]


def _pasta(bridge, tmp_path) -> str:
    destino = tmp_path / "saida"
    destino.mkdir(exist_ok=True)
    return bridge._arquivos()._emitir(str(destino), "pasta")["id"]


def test_permissoes(bridge, isolated_db):
    chamadas = [
        lambda: bridge.inventario_sessoes(), lambda: bridge.inventario_criar(), lambda: bridge.inventario_itens(1),
        lambda: bridge.inventario_registrar(1, "x"), lambda: bridge.inventario_revelar(1), lambda: bridge.inventario_aplicar(1, "m"),
        lambda: bridge.inventario_exportar_csv(1, "x"),
    ]
    for c in chamadas:
        fail(c(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "vendedor")  # vendedor não tem a chave "editar"
    for c in chamadas:
        fail(c(), "PERMISSION_DENIED")


def test_sessoes_e_loja_da_sessao(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    assert ok(bridge.inventario_sessoes()) == {"sessoes": [], "isento_supervisor": True}
    sid = _sessao(bridge)
    # sessão de outra loja nunca aparece nem é acessível
    outra = criar_loja(isolated_db)
    ok_alheia = isolated_db.criar_sessao_inventario("alheia", loja_id=outra)[1]
    lista = ok(bridge.inventario_sessoes())["sessoes"]
    assert [s["id"] for s in lista] == [sid] and lista[0]["status"] == "aberto"
    for res in (bridge.inventario_itens(ok_alheia), bridge.inventario_registrar(ok_alheia, "1"), bridge.inventario_revelar(ok_alheia)):
        fail(res, "INVALID_INPUT", "Sessão de inventário não encontrada.")
    fail(bridge.inventario_aplicar(ok_alheia, "m"), "INVALID_INPUT", "Sessão de inventário não encontrada.")
    fail(bridge.inventario_itens(None), "INVALID_INPUT", "Crie ou selecione uma sessão de inventário.")
    assert linha(isolated_db, "SELECT loja_id FROM inventarios WHERE id=?", (sid,))[0][0] == 1


def test_bipe_multiplicador_somar_e_validacoes(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    inserir_produto(isolated_db, nome="Caneta", qtd=10, custo=2.0, codigo_barras="789111")
    inserir_produto(isolated_db, nome="Alheio", qtd=5, loja_id=criar_loja(isolated_db), codigo_barras="789999")
    sid = _sessao(bridge)
    r = ok(bridge.inventario_registrar(sid, "5*789111", True))
    assert (r["nome_produto"], r["qtd_contada"]) == ("Caneta", 5)
    assert ok(bridge.inventario_registrar(sid, "789111", True))["qtd_contada"] == 6  # soma
    assert ok(bridge.inventario_registrar(sid, "caneta", True))["qtd_contada"] == 7  # por nome
    assert ok(bridge.inventario_registrar(sid, "3*789111", False))["qtd_contada"] == 3  # substitui
    fail(bridge.inventario_registrar(sid, "", True), "INVALID_INPUT", "Informe o código de barras ou nome do produto.")
    fail(bridge.inventario_registrar(sid, "0*789111", True), "INVALID_INPUT", "maior que zero")
    fail(bridge.inventario_registrar(sid, "789999", True), "INVALID_INPUT", "Produto não encontrado para '789999'.")
    fail(bridge.inventario_registrar(sid, "inexistente", True), "INVALID_INPUT", "Produto não encontrado para 'inexistente'.")
    fail(bridge.inventario_registrar(None, "789111"), "INVALID_INPUT", "Crie ou selecione uma sessão de inventário.")
    assert linha(isolated_db, "SELECT COUNT(*) FROM inventario_itens")[0][0] == 1


def test_modo_cego_revelar_e_divergencias(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    inserir_produto(isolated_db, nome="Caneta", qtd=10, custo=2.5, codigo_barras="789111")
    sid = _sessao(bridge)
    ok(bridge.inventario_registrar(sid, "7*789111"))
    cego = ok(bridge.inventario_itens(sid))
    assert cego["cego"] is True and cego["resumo"] == {"itens_contados": 1, "itens_divergentes": None, "impacto_total": None}
    assert cego["itens"][0]["qtd_sistema"] is None and cego["itens"][0]["divergencia"] is None and cego["itens"][0]["impacto"] is None
    rev = ok(bridge.inventario_revelar(sid))
    it = rev["itens"][0]
    assert rev["cego"] is False and (it["qtd_sistema"], it["qtd_contada"], it["divergencia"], it["impacto"]) == (10, 7, -3, "-7.50")
    assert rev["resumo"] == {"itens_contados": 1, "itens_divergentes": 1, "impacto_total": "-7.50"}
    assert ok(bridge.inventario_itens(sid))["cego"] is False  # continua revelada para o mesmo operador
    ok(bridge.inventario_revelar(sid))  # idempotente: audita uma vez só
    assert linha(isolated_db, "SELECT COUNT(*) FROM historico WHERE acao='Revelar Divergências Inventário'")[0][0] == 1


def test_exportar_csv_na_pasta_escolhida(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    inserir_produto(isolated_db, nome="=SOMA(A1)", qtd=4, custo=1.5, codigo_barras="789111")
    sid = _sessao(bridge)
    pasta = _pasta(bridge, tmp_path)
    ok(bridge.inventario_registrar(sid, "6*789111"))
    fail(bridge.inventario_exportar_csv(sid, pasta), "INVALID_INPUT", "Clique em 'Revelar Divergências' antes de exportar o relatório completo.")
    ok(bridge.inventario_revelar(sid))
    res = ok(bridge.inventario_exportar_csv(sid, pasta))
    assert res["arquivo"].startswith(f"inventario_{sid}_") and res["arquivo"].endswith(".csv") and "\\" not in res["arquivo"] and "/" not in res["arquivo"]
    texto = (tmp_path / "saida" / res["arquivo"]).read_text(encoding="utf-8-sig")
    linhas = texto.splitlines()
    assert linhas[0] == "Codigo Barras;Produto;Qtd Sistema;Qtd Contada;Divergencia;Impacto R$"
    assert linhas[1] == "789111;'=SOMA(A1);4;6;2;3,00"  # fórmula neutralizada; vírgula decimal


def test_exportar_sem_itens_e_caminho_cru(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    sid = _sessao(bridge)
    pasta = _pasta(bridge, tmp_path)
    ok(bridge.inventario_revelar(sid))
    fail(bridge.inventario_exportar_csv(sid, pasta), "INVALID_INPUT", "Nenhum item contado para exportar.")
    # caminho cru do JS, id de arquivo no lugar de pasta e id inventado: tudo recusado
    for ruim in (str(tmp_path), "C:\\Windows", "../..", "arq_" + "x" * 30, None, ""):
        fail(bridge.inventario_exportar_csv(sid, ruim), "PERMISSION_DENIED")
    arq = bridge._arquivos()._emitir(str(tmp_path / "a.csv"), "arquivo")["id"]
    fail(bridge.inventario_exportar_csv(sid, arq), "PERMISSION_DENIED")
    assert list((tmp_path / "saida").iterdir()) == []


def test_aplicar_ajuste_gerente_isento(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    pid = inserir_produto(isolated_db, nome="Caneta", qtd=10, codigo_barras="789111")
    sid = _sessao(bridge)
    ok(bridge.inventario_registrar(sid, "7*789111"))
    fail(bridge.inventario_aplicar(sid, "contagem"), "INVALID_INPUT", "Revele as divergências antes de aplicar o ajuste.")
    ok(bridge.inventario_revelar(sid))
    fail(bridge.inventario_aplicar(sid, "  "), "INVALID_INPUT", "Motivo do ajuste é obrigatório.")
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (pid,))[0][0] == 10
    res = ok(bridge.inventario_aplicar(sid, "Contagem anual"))
    assert res == {"itens_ajustados": 1, "mensagem": "Ajuste concluído com sucesso! 1 item(ns) atualizado(s) no estoque."}
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (pid,))[0][0] == 7
    assert linha(isolated_db, "SELECT status, motivo_ajuste FROM inventarios WHERE id=?", (sid,))[0] == ("concluido", "Contagem anual")
    # sessão concluída: não conta mais, já aparece sem cegueira e não aplica de novo
    fail(bridge.inventario_registrar(sid, "789111"), "INVALID_INPUT", "Inicie uma nova sessão para continuar contando.")
    assert ok(bridge.inventario_itens(sid))["cego"] is False
    fail(bridge.inventario_aplicar(sid, "de novo"), "INVALID_INPUT", "já foi finalizada")


def test_aplicar_sem_itens(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    sid = _sessao(bridge)
    ok(bridge.inventario_revelar(sid))
    fail(bridge.inventario_aplicar(sid, "x"), "INVALID_INPUT", "Nenhum item foi contado nesta sessão de inventário.")


def test_aplicar_com_grant_de_supervisor(bridge, isolated_db, monkeypatch):
    monkeypatch.setitem(type(isolated_db).PERFIS_PERMISSOES["vendedor"], "editar", True)  # só neste teste o vendedor edita
    login_perfil(bridge, isolated_db, "vendedor")
    pid = inserir_produto(isolated_db, nome="Caneta", qtd=10, codigo_barras="789111")
    sid = _sessao(bridge)
    assert ok(bridge.inventario_sessoes())["isento_supervisor"] is False
    ok(bridge.inventario_registrar(sid, "4*789111"))
    ok(bridge.inventario_revelar(sid))
    fail(bridge.inventario_aplicar(sid, "m"), "PERMISSION_DENIED", "Autorização de supervisor obrigatória")
    fail(bridge.inventario_aplicar(sid, "m", "grant-inexistente"), "PERMISSION_DENIED")
    # grant emitido para outra sessão não vale
    g_errado = ok(bridge.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "inventario_ajuste", {"inventario_id": "999"}, "x", True))["grant_id"]
    fail(bridge.inventario_aplicar(sid, "m", g_errado), "PERMISSION_DENIED")
    g = ok(bridge.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "inventario_ajuste", {"inventario_id": str(sid)}, "Contagem do mês", True))["grant_id"]
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (pid,))[0][0] == 10
    ok(bridge.inventario_aplicar(sid, "", g))  # motivo vem do grant
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (pid,))[0][0] == 4
    sup_id, motivo = linha(isolated_db, "SELECT supervisor_id, motivo_ajuste FROM inventarios WHERE id=?", (sid,))[0]
    assert motivo == "Contagem do mês" and sup_id == linha(isolated_db, "SELECT id FROM usuarios WHERE login=?", (ADMIN_LOGIN,))[0][0]
    fail(bridge.inventario_aplicar(sid, "m", g), "PERMISSION_DENIED", "já utilizada")  # grant de uso único


def test_revelacao_nao_vaza_para_outro_operador(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    inserir_produto(isolated_db, nome="Caneta", qtd=10, codigo_barras="789111")
    sid = _sessao(bridge)
    ok(bridge.inventario_registrar(sid, "1*789111"))
    ok(bridge.inventario_revelar(sid))
    ok(bridge.logout())
    login_perfil(bridge, isolated_db, "admin")
    assert ok(bridge.inventario_itens(sid))["cego"] is True
