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


def test_schema_novo_nasce_na_versao_atual(db):
    assert migrations.LATEST_SCHEMA_VERSION == 13
    assert _user_version(db.conn) == 13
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

    assert migrations.run_migrations(conn) == 13
    assert _user_version(conn) == 13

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
    assert migrations.run_migrations(conn) == 13
    migrations.migration_011_token_recibo_e_lojas(conn.cursor())
    conn.commit()
    snap_depois = (
        conn.execute("SELECT id, token_recibo FROM vendas ORDER BY id").fetchall(),
        [conn.execute(f"SELECT id, loja_id FROM {t} ORDER BY id").fetchall() for t in TABELAS_OPERACIONAIS_L6 + TABELAS_COMPARTILHADAS_L6],
    )
    assert snap_antes == snap_depois


# ---------------------------------------------------------------------------
# Commit 2: token_recibo, /recibo, pagamentos autenticados, rotas, CadastroService
# ---------------------------------------------------------------------------


def _criar_api_e_token(db):
    from api_server import EstokeAPI

    db.adicionar_usuario("Admin Teste", "adm_api", "SenhaSegura123!", "admin")
    api = EstokeAPI(db, port=0)
    api.app.config["TESTING"] = True
    client = api.app.test_client()
    resp = client.post("/api/login", json={"login": "adm_api", "senha": "SenhaSegura123!"})
    assert resp.status_code == 200
    token = resp.get_json()["token"]
    return client, {"Authorization": f"Bearer {token}"}


def _add_prod(db, nome, qtd, preco, preco_compra=0.0):
    db.adicionar_produto(nome, qtd, preco, preco_compra=preco_compra)
    row = db.conn.execute("SELECT id FROM produtos WHERE nome=? ORDER BY id DESC LIMIT 1", (nome,)).fetchone()
    return int(row[0])


def test_token_recibo_geracao_e_retry_idempotente(db):
    p1 = _add_prod(db, "Café", 20, 15.0, preco_compra=7.0)
    p2 = _add_prod(db, "Pão", 20, 8.5, preco_compra=3.0)
    ok_cx, _ = db.abrir_caixa(100.0, "Teste", usuario_id=1, loja_id=1)
    assert ok_cx

    # 1) registrar_venda simples
    res_s = db.registrar_venda(p1, 1, 15.0)
    tok_simples = res_s["token_recibo"]
    assert _TOKEN_RE.fullmatch(tok_simples)
    row_s = db.conn.execute("SELECT token_recibo FROM vendas WHERE produto_id=? ORDER BY id DESC LIMIT 1", (p1,)).fetchone()
    assert row_s[0] == tok_simples

    # 2) registrar_venda_detalhada multi-item + retry idempotente
    itens = [
        {"id": p1, "nome": "Café", "qtd": 2, "preco": 15.0},
        {"id": p2, "nome": "Pão", "qtd": 1, "preco": 8.5},
    ]
    res_det = db.registrar_venda_detalhada(itens, 38.5, 0.0, "Maria", "PIX", "", transacao_id="tx_idemp_8b")
    ok1, ids1 = res_det
    assert ok1 and len(ids1) == 2
    tok_det = res_det.token_recibo
    assert _TOKEN_RE.fullmatch(tok_det)
    toks_db = {r[0] for r in db.conn.execute("SELECT token_recibo FROM vendas WHERE transacao_id='tx_idemp_8b'").fetchall()}
    assert toks_db == {tok_det}

    # Retry idempotente reutiliza exatamente o mesmo token sem duplicar linhas
    res_det2 = db.registrar_venda_detalhada(itens, 38.5, 0.0, "Maria", "PIX", "", transacao_id="tx_idemp_8b")
    ok2, ids2 = res_det2
    assert ok2 and ids2 == ids1
    assert res_det2.token_recibo == tok_det

    # 3) fechar_comanda também gera token_recibo no retorno
    mesa_id = db.conn.execute("INSERT INTO mesas (numero, capacidade, status, area) VALUES (801, 4, 'livre', 'Salão')").lastrowid
    com_id = db.abrir_comanda(mesa_id=mesa_id, cliente="João")
    db.adicionar_item_comanda(com_id, p2, "Pão", 2, 8.5)
    res_com = db.fechar_comanda(com_id, "Dinheiro")
    ok_f, _ = res_com
    assert ok_f
    tok_com = res_com.token_recibo
    assert _TOKEN_RE.fullmatch(tok_com)
    assert tok_com not in (tok_simples, tok_det)


def test_token_recibo_concorrente_20_threads(db):
    """20 threads registrando vendas paralelas recebem cada uma o token da própria venda."""
    import concurrent.futures

    prod_id = _add_prod(db, "Item Concorrente", 100, 10.0, preco_compra=4.0)
    db.abrir_caixa(100.0, "Concorrencia", usuario_id=1, loja_id=1)

    def _vender(idx: int):
        tx = f"tx_conc_{idx:02d}"
        res = db.registrar_venda_detalhada(
            [{"id": prod_id, "nome": "Item Concorrente", "qtd": 1, "preco": 10.0}],
            10.0,
            0.0,
            "Consumidor Final",
            "PIX",
            "",
            transacao_id=tx,
        )
        ok, ids = res
        assert ok and len(ids) == 1
        return tx, res.token_recibo

    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
        resultados = list(pool.map(_vender, range(20)))

    assert len({tok for _, tok in resultados}) == 20
    for tx, tok in resultados:
        assert _TOKEN_RE.fullmatch(tok)
        row = db.conn.execute("SELECT token_recibo FROM vendas WHERE transacao_id=?", (tx,)).fetchone()
        assert row and row[0] == tok


def test_recibo_token_e_bloqueio_enumeracao(db):
    p1 = _add_prod(db, "Bolo", 10, 32.5, preco_compra=12.0)
    db.abrir_caixa(50.0, "Cx", usuario_id=1, loja_id=1)
    res = db.registrar_venda_detalhada(
        [{"id": p1, "nome": "Bolo", "qtd": 2, "preco": 32.5}],
        65.0,
        0.0,
        "Ana Recibo",
        "PIX",
        "",
    )
    ok, ids = res
    assert ok
    tok = res.token_recibo
    venda_id = ids[0]

    client, _ = _criar_api_e_token(db)

    r_ok = client.get(f"/recibo/{tok}")
    assert r_ok.status_code == 200
    body = r_ok.get_data(as_text=True)
    assert "Bolo" in body
    assert "Ana Recibo" in body

    # ID numérico, formato inválido e token 22 chars inexistente -> 404 (sem fallback R$ 100)
    assert client.get(f"/recibo/{venda_id}").status_code == 404
    assert client.get("/recibo/1").status_code == 404
    assert client.get("/recibo/token_curto").status_code == 404
    assert client.get("/recibo/AAAAAAAAAAAAAAAAAAAAAA").status_code == 404


def test_pagamentos_exigem_auth_decimal_e_parcelas(db, monkeypatch):
    client, headers = _criar_api_e_token(db)

    # Sem token -> 401
    assert client.post("/api/pagamento/pix", json={"valor": 10.0}).status_code == 401
    assert client.post("/api/pagamento/cartao", json={"token": "tok_card", "valor": 10.0}).status_code == 401

    # Mock do serviço MercadoPago
    chamadas = []

    class FakeMP:
        def criar_cobranca_pix(self, valor, **kwargs):
            chamadas.append(("pix", valor, kwargs))
            return {"sucesso": True, "payment_id": "123", "qr_code": "000201..."}

        def processar_pagamento_cartao(self, token, valor, parcelas=1, **kwargs):
            chamadas.append(("cartao", token, valor, parcelas, kwargs))
            return {"sucesso": True, "status": "approved"}

    import services.mercadopago_service as mp_mod
    monkeypatch.setattr(mp_mod, "get_mercadopago_service", lambda: FakeMP())

    # Valores inválidos -> 400
    for invalido in (0, -5, "abc", "NaN", "Infinity", True, ""):
        assert client.post("/api/pagamento/pix", headers=headers, json={"valor": invalido}).status_code == 400
        assert (
            client.post("/api/pagamento/cartao", headers=headers, json={"token": "t", "valor": invalido}).status_code
            == 400
        )

    # Parcelas inválidas -> 400
    for parc_inv in (0, -1, 13, 1.5, True, "abc"):
        r = client.post(
            "/api/pagamento/cartao",
            headers=headers,
            json={"token": "tok_card", "valor": "50.00", "parcelas": parc_inv},
        )
        assert r.status_code == 400

    # Válidos com arredondamento ROUND_HALF_UP
    r_pix = client.post("/api/pagamento/pix", headers=headers, json={"valor": "10.005"})
    assert r_pix.status_code == 200
    assert chamadas[0][0] == "pix" and chamadas[0][1] == pytest.approx(10.01)

    r_card = client.post(
        "/api/pagamento/cartao",
        headers=headers,
        json={"token": "tok_card", "valor": "120,345", "parcelas": 12},
    )
    assert r_card.status_code == 200
    assert chamadas[1][0] == "cartao" and chamadas[1][2] == pytest.approx(120.35) and chamadas[1][3] == 12


def test_rotas_mortas_removidas_e_raiz_minimalista(db):
    client, _ = _criar_api_e_token(db)

    r_root = client.get("/")
    assert r_root.status_code == 200
    assert r_root.get_json() == {"status": "ok"}

    for rota in ("/loja", "/scanner", "/pdv-web"):
        assert client.get(rota).status_code == 404

    spec_path = os.path.join(os.path.dirname(__file__), "..", "EstokeAoCubo.spec")
    with open(spec_path, "r", encoding="utf-8") as f:
        spec_txt = f.read()
    assert "index.html" not in spec_txt
    assert "live_scanner.html" not in spec_txt


def test_cadastro_service_protecoes_usuario(db):
    from services.cadastro_service import CadastroService

    svc = CadastroService(db)
    # Banco nasce com o admin padrão 'admincentral' (único admin ativo inicial)
    usuarios_ini = {u["login"]: u for u in svc.listar_usuarios()}
    adm_padrao_id = int(usuarios_ini["admincentral"]["id"])

    ok2, _ = svc.adicionar_usuario("Vendedor Um", "vend1", "Senha123!", perfil="vendedor")
    assert ok2
    vend1_id = int({u["login"]: u for u in svc.listar_usuarios()}["vend1"]["id"])

    # (c) Perfil inválido -> ValueError
    with pytest.raises(ValueError):
        svc.adicionar_usuario("Invalido", "inv1", "Senha123!", perfil="superusuario")
    with pytest.raises(ValueError):
        svc.atualizar_usuario(vend1_id, "Vendedor Um", "root", True)

    # (a) Último admin ativo não pode ser removido, desativado ou rebaixado
    with pytest.raises(PermissionError):
        svc.remover_usuario(adm_padrao_id)
    with pytest.raises(PermissionError):
        svc.atualizar_usuario(adm_padrao_id, "Administrador", "admin", False)
    with pytest.raises(PermissionError):
        svc.atualizar_usuario(adm_padrao_id, "Administrador", "gerente", True)

    # Criando um segundo admin, torna possível remover/rebaixar outro, mas NÃO a si mesmo (b)
    ok3, _ = svc.adicionar_usuario("Admin Dois", "adm2", "Senha123!", perfil="admin")
    assert ok3
    adm2_id = int({u["login"]: u for u in svc.listar_usuarios()}["adm2"]["id"])

    with pytest.raises(PermissionError):
        svc.remover_usuario(adm_padrao_id, operador_id=adm_padrao_id)
    with pytest.raises(PermissionError):
        svc.atualizar_usuario(adm_padrao_id, "Administrador", "admin", False, operador_id=adm_padrao_id)
    with pytest.raises(PermissionError):
        svc.atualizar_usuario(adm_padrao_id, "Administrador", "gerente", True, operador_id=adm_padrao_id)

    # Admin padrão pode desativar Admin 2
    svc.remover_usuario(adm2_id, operador_id=adm_padrao_id)
    usuarios_pos = {u["login"]: u for u in svc.listar_usuarios()}
    assert int(usuarios_pos["adm2"]["ativo"]) == 0


def test_api_cadastros_via_service(db):
    client, headers = _criar_api_e_token(db)

    assert client.post("/api/clientes", headers=headers, json={"nome": "Cliente API", "contato": "11999"}).status_code == 201
    clientes = client.get("/api/clientes", headers=headers).get_json()
    cid = next(c["id"] for c in clientes if c["nome"] == "Cliente API")
    assert client.put(f"/api/clientes/{cid}", headers=headers, json={"nome": "Cliente Editado"}).status_code == 200
    assert client.delete(f"/api/clientes/{cid}", headers=headers).status_code == 200

    assert client.get("/api/lojas", headers=headers).status_code == 200
    assert client.get("/api/categorias", headers=headers).status_code == 200

    assert client.post("/api/tarefas", headers=headers, json={"tarefa": "Conferir estoque"}).status_code == 201
    tarefas = client.get("/api/tarefas", headers=headers).get_json()
    tid = next(t["id"] for t in tarefas if t["tarefa"] == "Conferir estoque")
    assert client.put(f"/api/tarefas/{tid}", headers=headers, json={"status": "Concluído"}).status_code == 200
    assert client.delete(f"/api/tarefas/{tid}", headers=headers).status_code == 200


# ---------------------------------------------------------------------------
# Commit 3: propagação de loja_id multi-loja (operacionais vs compartilhadas)
# ---------------------------------------------------------------------------


def test_isolamento_multiloja_operacionais_e_compartilhadas(db):
    from services.cadastro_service import CadastroService
    from services.estoque_service import EstoqueService
    from services.producao_service import ProducaoService
    from services.restaurante_service import RestauranteService
    from services.troca_service import TrocaService

    loja1 = db._loja_padrao_id()
    loja2 = db.adicionar_loja("Filial Sul")

    # Produtos base (compartilhados loja_id=NULL por padrão)
    prod_venda = _add_prod(db, "Suco Laranja", 50, 12.0, preco_compra=5.0)
    db.conn.execute("INSERT INTO produtos (nome, quantidade, preco, tipo_produto) VALUES ('Laranja Insumo', 100, 2.0, 'insumo')")
    db.conn.commit()
    ins_id = int(db.conn.execute("SELECT id FROM produtos WHERE nome='Laranja Insumo'").fetchone()[0])

    rest_svc = RestauranteService(db)
    prod_svc = ProducaoService(db)
    troca_svc = TrocaService(db)
    est_svc = EstoqueService(db)
    cad_svc = CadastroService(db)

    # 1) Mesas + comandas + cozinha isoladas por loja
    assert rest_svc.criar_mesas(2, area="L1", loja_id=loja1) == 2
    assert rest_svc.criar_mesas(1, area="L2", loja_id=loja2) == 1
    m1 = rest_svc.listar_mesas(loja_id=loja1)
    m2 = rest_svc.listar_mesas(loja_id=loja2)
    assert len(m1) == 2 and all(m["loja_id"] == loja1 for m in m1)
    assert len(m2) == 1 and m2[0]["loja_id"] == loja2
    # Sem loja_id (loja única) mantém visão total
    assert len(rest_svc.listar_mesas()) == 3

    c1 = rest_svc.abrir_comanda(mesa_id=m1[0]["id"], cliente="Cli L1")
    c2 = rest_svc.abrir_comanda(mesa_id=m2[0]["id"], cliente="Cli L2")
    rest_svc.adicionar_item_comanda(c1, prod_venda, "Suco Laranja", 1, 12.0)
    rest_svc.adicionar_item_comanda(c2, prod_venda, "Suco Laranja", 2, 12.0)

    assert [c["cliente"] for c in rest_svc.listar_comandas_abertas(loja_id=loja1)] == ["Cli L1"]
    assert [c["cliente"] for c in rest_svc.listar_comandas_abertas(loja_id=loja2)] == ["Cli L2"]
    assert len(rest_svc.itens_cozinha_pendentes(loja_id=loja1)) == 1
    assert rest_svc.itens_cozinha_pendentes(loja_id=loja2)[0]["quantidade"] == 2

    # 2) Produção diária e baixas de insumos isoladas por loja; ficha técnica compartilhada
    ficha_comp_id = prod_svc.criar_ficha(prod_venda, "Receita Padrão", 1, [{"insumo_id": ins_id, "quantidade": 2}])
    ficha_l1_id = prod_svc.criar_ficha(
        prod_venda, "Receita Exclusiva L1", 1, [{"insumo_id": ins_id, "quantidade": 1}], loja_id=loja1
    )
    assert {f["nome"] for _, f in prod_svc.listar_fichas_tecnicas(loja_id=loja1).iterrows()} == {
        "Receita Padrão",
        "Receita Exclusiva L1",
    }
    assert {f["nome"] for _, f in prod_svc.listar_fichas_tecnicas(loja_id=loja2).iterrows()} == {"Receita Padrão"}

    prod_svc.produzir(ficha_comp_id, 3, observacao="Lote Loja 1", loja_id=loja1)
    prod_svc.produzir(ficha_comp_id, 5, observacao="Lote Loja 2", loja_id=loja2)
    assert list(prod_svc.listar_producoes(loja_id=loja1)["observacao"]) == ["Lote Loja 1"]
    assert list(prod_svc.listar_producoes(loja_id=loja2)["observacao"]) == ["Lote Loja 2"]

    prod_svc.baixar_insumo(ins_id, 2, motivo="Perda L1", loja_id=loja1)
    prod_svc.baixar_insumo(ins_id, 4, motivo="Perda L2", loja_id=loja2)
    assert list(prod_svc.listar_baixas_insumos(loja_id=loja1)["motivo"]) == ["Perda L1"]
    assert list(prod_svc.listar_baixas_insumos(loja_id=loja2)["motivo"]) == ["Perda L2"]

    # 3) Trocas e tarefas de estabelecimento isoladas por loja
    troca_svc.registrar("Cli Troca 1", prod_venda, 1, tipo="devolucao", diferenca=-12.0, loja_id=loja1)
    troca_svc.registrar("Cli Troca 2", prod_venda, 1, tipo="devolucao", diferenca=-12.0, loja_id=loja2)
    assert list(troca_svc.listar_trocas(loja_id=loja1)["cliente"]) == ["Cli Troca 1"]
    assert list(troca_svc.listar_trocas(loja_id=loja2)["cliente"]) == ["Cli Troca 2"]

    cad_svc.adicionar_tarefa_estabelecimento("Balcão", "Limpar cafeteira L1", loja_id=loja1)
    cad_svc.adicionar_tarefa_estabelecimento("Salão", "Organizar mesas L2", loja_id=loja2)
    assert [t["tarefa"] for t in cad_svc.listar_tarefas_estabelecimento(loja_id=loja1)] == ["Limpar cafeteira L1"]
    assert [t["tarefa"] for t in cad_svc.listar_tarefas_estabelecimento(loja_id=loja2)] == ["Organizar mesas L2"]

    # 4) Kits e vendedores compartilhados (NULL aparece em todas as lojas; específico só na loja dona)
    est_svc.criar_kit("Kit Global", "20.00", [{"nome": "Suco Laranja", "quantidade": 2}])
    est_svc.criar_kit("Kit Só L1", "18.00", [{"nome": "Suco Laranja", "quantidade": 2}], loja_id=loja1)
    assert set(est_svc.listar_kits(loja_id=loja1)["nome"]) == {"Kit Global", "Kit Só L1"}
    assert set(est_svc.listar_kits(loja_id=loja2)["nome"]) == {"Kit Global"}

    cad_svc.adicionar_vendedor("Vend Global", "00:00", "23:59", 5.0)
    cad_svc.adicionar_vendedor("Vend Só L1", "00:00", "23:59", 5.0, loja_id=loja1)
    assert {v["nome"] for v in cad_svc.listar_vendedores(loja_id=loja1)} == {"Vend Global", "Vend Só L1"}
    assert {v["nome"] for v in cad_svc.listar_vendedores(loja_id=loja2)} == {"Vend Global"}
    assert cad_svc.vendedor_no_turno(loja_id=loja2) == "Vend Global"
    assert isinstance(ficha_l1_id, int)


def test_api_vendas_e_caixa_ignoram_loja_e_usuario_do_payload(db):
    from api_server import EstokeAPI

    loja1 = db._loja_padrao_id()
    loja2 = db.adicionar_loja("Loja Dois API")
    prod_id = _add_prod(db, "Produto API Multi", 30, 40.0, preco_compra=15.0)

    db.adicionar_usuario("Operador L2", "op_l2", "SenhaSegura123!", perfil="admin", loja_id=loja2)
    op_row = db.conn.execute("SELECT id FROM usuarios WHERE login='op_l2'").fetchone()
    op_id = int(op_row[0])

    api = EstokeAPI(db, port=0)
    api.app.config["TESTING"] = True
    client = api.app.test_client()
    r_login = client.post("/api/login", json={"login": "op_l2", "senha": "SenhaSegura123!"})
    assert r_login.status_code == 200
    headers = {"Authorization": f"Bearer {r_login.get_json()['token']}"}

    # Payload malicioso tenta forçar loja_id=1 e usuario_id=1 -> servidor deve ignorar e usar os do token
    r_cx = client.post(
        "/api/caixa/abrir",
        headers=headers,
        json={"valor_abertura": 150.0, "observacao": "Abertura L2", "loja_id": loja1, "usuario_id": 1},
    )
    assert r_cx.status_code == 200
    cx_row = db.conn.execute("SELECT usuario_id, loja_id FROM caixa WHERE status='aberto' ORDER BY id DESC LIMIT 1").fetchone()
    assert cx_row == (op_id, loja2)

    r_vd = client.post(
        "/api/vendas",
        headers=headers,
        json={
            "itens": [{"id": prod_id, "nome": "Produto API Multi", "qtd": 2, "preco": 40.0}],
            "total": 80.0,
            "desconto": 0.0,
            "cliente": "Consumidor Final",
            "forma_pagamento": "PIX",
            "loja_id": loja1,
            "usuario_id": 1,
        },
    )
    assert r_vd.status_code == 200
    vd_row = db.conn.execute("SELECT loja_id, token_recibo FROM vendas ORDER BY id DESC LIMIT 1").fetchone()
    assert vd_row[0] == loja2
    assert _TOKEN_RE.fullmatch(vd_row[1])


