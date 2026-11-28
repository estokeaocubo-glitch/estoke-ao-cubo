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


# ---------------------------------------------------------------------------
# Commit 2b: NFC-e no fechamento de comanda pelo mesmo fluxo do PDV
# ---------------------------------------------------------------------------


def _configurar_fiscal_db(db, *, emitir_auto: int = 1, taxa_servico_nfce: str = "fora"):
    db.salvar_config_nota({
        "empresa_nome": "Restaurante Teste LTDA",
        "empresa_cnpj": "11222333000181",
        "empresa_ie": "123456789",
        "regime_tributario": "1",
        "ambiente": "homologacao",
        "token_api": "tok_focus_teste",
        "emitir_nfce_automatico": emitir_auto,
        "taxa_servico_nfce": taxa_servico_nfce,
    })


def test_comanda_fecha_com_nfce_autorizada_ncm_cfop_reais_sem_taxa(db):
    from services.fiscal_service import FiscalProvider, FiscalEmitResult, FiscalService
    from services.outbox_service import OutboxService

    _configurar_fiscal_db(db, emitir_auto=1, taxa_servico_nfce="fora")
    db.abrir_caixa(100.0, "Cx NFCe", usuario_id=1, loja_id=1)

    p1 = _produto(db, "Cerveja IPA", qtd=10, preco=20.00, preco_compra=8.00, ncm="22030000", cfop="5405", cst="500")
    p2 = _produto(db, "Porção Fritas", qtd=10, preco=30.00, preco_compra=10.00, ncm="20041000", cfop="5102", cst="102")

    chamadas = []

    class FakeFocusOk(FiscalProvider):
        def emitir_nfce(self, doc):
            chamadas.append(doc)
            return FiscalEmitResult(
                sucesso=True,
                status="autorizado",
                referencia=doc.referencia,
                chave_acesso="35261111222333000181650010000000101000000101",
                numero="10",
                serie="1",
                protocolo="135260000000010",
                qrcode_url="https://nfce.fazenda.sp.gov.br/qr?p=1",
                mensagem_sefaz="Autorizado o uso da NFC-e",
            )

        def consultar_nfce(self, referencia):
            raise AssertionError("Não esperado consultar")

        def cancelar_nfce(self, referencia, justificativa):
            raise AssertionError("Não esperado cancelar")

    outbox = OutboxService(db)
    fsrv = FiscalService(db, provider=FakeFocusOk(), outbox_service=outbox)
    svc = RestauranteService(db)

    cid = svc.abrir_comanda(cliente="Pedro NFCe")
    svc.adicionar_item_comanda(cid, p1, "Cerveja IPA", 2, 20.00)     # 40.00
    svc.adicionar_item_comanda(cid, p2, "Porção Fritas", 1, 30.00)   # 30.00 -> subtotal 70.00

    # Taxa 10% = 7.00, desconto = 10.00 -> cobrado = 67.00, fiscal = 60.00 (sem taxa!)
    res = svc.fechar_comanda(
        cid,
        forma_pagamento="Misto",
        aplicar_taxa_10=True,
        desconto=10.00,
        pagamentos={"dinheiro": 37.00, "pix": 30.00},
        fiscal_service=fsrv,
        outbox_service=outbox,
    )
    assert len(chamadas) == 1
    doc = chamadas[0]
    assert res["nfce"]["status"] == "autorizado"
    assert doc.referencia == res["transacao_id"]
    assert doc.valor_total == pytest.approx(60.00)
    assert doc.valor_desconto == pytest.approx(10.00)

    # NCM/CFOP/CSOSN reais dos produtos da comanda
    assert [(it.ncm, it.cfop, it.cst_csosn) for it in doc.itens] == [
        ("22030000", "5405", "500"),
        ("20041000", "5102", "102"),
    ]
    # Misto com 2 formas -> detPag com 2 entradas (01 Dinheiro e 17 PIX) e tipo_integracao='2'
    assert [(p.forma_sefaz, round(p.valor, 2), p.tipo_integracao) for p in doc.pagamentos] == [
        ("01", pytest.approx(33.13), "2"),
        ("17", pytest.approx(26.87), "2"),
    ]
    assert round(sum(p.valor for p in doc.pagamentos), 2) == pytest.approx(60.00)

    doc_db = fsrv.obter_documento(res["transacao_id"])
    assert doc_db and doc_db["status"] == "autorizado"


def test_comanda_focus_fora_ar_enfileira_outbox_e_drena_para_autorizado(db):
    from services.fiscal_service import FiscalProvider, FiscalEmitResult, FiscalService
    from services.outbox_service import OutboxService

    _configurar_fiscal_db(db, emitir_auto=1)
    db.abrir_caixa(100.0, "Cx Off", usuario_id=1, loja_id=1)
    p1 = _produto(db, "Agua Mineral", qtd=10, preco=10.00, ncm="22011000")

    modo = {"online": False}

    class FakeFocusToggle(FiscalProvider):
        def emitir_nfce(self, doc):
            if not modo["online"]:
                return FiscalEmitResult(
                    sucesso=False,
                    status="erro_comunicacao",
                    referencia=doc.referencia,
                    mensagem_sefaz="Timeout Focus",
                )
            return FiscalEmitResult(
                sucesso=True,
                status="autorizado",
                referencia=doc.referencia,
                chave_acesso="35261111222333000181650010000000111000000111",
                numero="11",
                serie="1",
                protocolo="135260000000011",
                mensagem_sefaz="Autorizado",
            )

        def consultar_nfce(self, referencia):
            raise AssertionError("Não esperado")

        def cancelar_nfce(self, referencia, justificativa):
            raise AssertionError("Não esperado")

    outbox = OutboxService(db)
    fsrv = FiscalService(db, provider=FakeFocusToggle(), outbox_service=outbox)
    svc = RestauranteService(db)

    cid = svc.abrir_comanda(cliente="Off Cli")
    svc.adicionar_item_comanda(cid, p1, "Agua Mineral", 2, 10.00)
    res = svc.fechar_comanda(cid, forma_pagamento="Dinheiro", fiscal_service=fsrv, outbox_service=outbox)

    assert res["nfce"]["status"] == "pendente_emissao"
    assert fsrv.obter_documento(res["transacao_id"])["status"] == "pendente_emissao"

    # Drenar outbox quando Focus volta
    modo["online"] = True
    stats = outbox.processar_pendentes()
    assert stats["enviados"] >= 1
    assert fsrv.obter_documento(res["transacao_id"])["status"] == "autorizado"


def test_comanda_toggle_desligado_nao_chama_fiscal(db):
    from services.fiscal_service import FiscalProvider, FiscalService

    _configurar_fiscal_db(db, emitir_auto=0)
    db.abrir_caixa(50.0, "Cx Desl", usuario_id=1, loja_id=1)
    p1 = _produto(db, "Cafe Expresso", qtd=10, preco=8.00)

    chamadas = []

    class FakeNaoChamado(FiscalProvider):
        def emitir_nfce(self, doc):
            chamadas.append(doc)
            raise AssertionError("Não deve chamar fiscal com toggle desligado")

        def consultar_nfce(self, referencia):
            raise AssertionError("Não deve chamar")

        def cancelar_nfce(self, referencia, justificativa):
            raise AssertionError("Não deve chamar")

    fsrv = FiscalService(db, provider=FakeNaoChamado())
    svc = RestauranteService(db)
    cid = svc.abrir_comanda()
    svc.adicionar_item_comanda(cid, p1, "Cafe Expresso", 1, 8.00)
    res = svc.fechar_comanda(cid, forma_pagamento="Dinheiro", fiscal_service=fsrv)

    assert res["nfce"] is None
    assert chamadas == []
    assert fsrv.obter_documento(res["transacao_id"]) is None


def test_comanda_nfce_idempotencia_e_rejeicao_voutro(db):
    from services.fiscal_service import FiscalProvider, FiscalEmitResult, FiscalService
    from services.outbox_service import OutboxService

    _configurar_fiscal_db(db, emitir_auto=1, taxa_servico_nfce="vOutro")
    db.abrir_caixa(50.0, "Cx vOutro", usuario_id=1, loja_id=1)
    p1 = _produto(db, "Prato vOutro", qtd=10, preco=50.00)

    svc = RestauranteService(db)
    cid = svc.abrir_comanda()
    svc.adicionar_item_comanda(cid, p1, "Prato vOutro", 1, 50.00)

    # taxa_servico_nfce="vOutro" -> ValueError antes de fechar
    with pytest.raises(ValueError, match="vOutro"):
        svc.fechar_comanda(cid, forma_pagamento="PIX", aplicar_taxa_10=True)
    assert svc.get_comanda(cid)["status"] == "aberta"

    # Voltando para "fora": fechar e tentar emitir novamente -> apenas 1 chamada HTTP
    _configurar_fiscal_db(db, emitir_auto=1, taxa_servico_nfce="fora")
    chamadas = []

    class FakeOnce(FiscalProvider):
        def emitir_nfce(self, doc):
            chamadas.append(doc)
            return FiscalEmitResult(sucesso=True, status="autorizado", referencia=doc.referencia, numero="15")

        def consultar_nfce(self, referencia):
            return FiscalEmitResult(sucesso=True, status="autorizado", referencia=referencia)

        def cancelar_nfce(self, referencia, justificativa):
            return FiscalEmitResult(sucesso=True, status="cancelado", referencia=referencia)

    outbox = OutboxService(db)
    fsrv = FiscalService(db, provider=FakeOnce(), outbox_service=outbox)
    res = svc.fechar_comanda(cid, forma_pagamento="PIX", aplicar_taxa_10=True, fiscal_service=fsrv, outbox_service=outbox)
    # Retry via emitir_pos_venda ou tentativa de fechar de novo
    res_retry = fsrv.emitir_pos_venda(res["transacao_id"], emitir_habilitado=True, outbox_service=outbox)
    assert len(chamadas) == 1
    assert res_retry["status"] == "autorizado"
    with pytest.raises(ValueError, match="fechada"):
        svc.fechar_comanda(cid, forma_pagamento="PIX", fiscal_service=fsrv)


def test_comanda_cancelamento_pos_nfce_segue_outbox_sem_http_sob_lock(db):
    from services.fiscal_service import FiscalProvider, FiscalEmitResult, FiscalService
    from services.outbox_service import OutboxService

    _configurar_fiscal_db(db, emitir_auto=1)
    db.abrir_caixa(50.0, "Cx Canc", usuario_id=1, loja_id=1)
    p1 = _produto(db, "Drink Canc", qtd=10, preco=25.00)

    cancel_calls = []

    class FakeCanc(FiscalProvider):
        def emitir_nfce(self, doc):
            return FiscalEmitResult(
                sucesso=True,
                status="autorizado",
                referencia=doc.referencia,
                numero="20",
                chave_acesso="35261111222333000181650010000000201000000201",
                protocolo="135260000000020",
            )

        def consultar_nfce(self, referencia):
            raise AssertionError("Não esperado")

        def cancelar_nfce(self, referencia, justificativa):
            # Garante que não segura _lock durante HTTP de cancelamento
            cancel_calls.append((referencia, justificativa))
            return FiscalEmitResult(sucesso=True, status="cancelado", referencia=referencia, protocolo="canc123")

    outbox = OutboxService(db)
    fsrv = FiscalService(db, provider=FakeCanc(), outbox_service=outbox)
    svc = RestauranteService(db)

    cid = svc.abrir_comanda(cliente="Cli Canc")
    svc.adicionar_item_comanda(cid, p1, "Drink Canc", 2, 25.00)
    res = svc.fechar_comanda(cid, forma_pagamento="Dinheiro", fiscal_service=fsrv, outbox_service=outbox)
    assert res["nfce"]["status"] == "autorizado"

    # Cancelamento via fluxo do Lote 3: cancela localmente + enfileira cancelamento fiscal (sem HTTP sob lock)
    ok_v, _ = db.cancelar_venda(res["transacao_id"], motivo="Cliente desistiu", usuario_id=1)
    assert ok_v
    st_f, msg_f = fsrv.cancelar_nfce_venda(res["transacao_id"], "Cliente desistiu do pedido")
    assert st_f is True
    assert "enfileirado" in msg_f.lower()
    assert cancel_calls == []  # HTTP nunca ocorre sob lock no momento do cancelamento
    outbox.processar_pendentes()
    assert len(cancel_calls) == 1
    assert fsrv.obter_documento(res["transacao_id"])["status"] == "cancelado"


def test_comanda_nfce_nao_segura_lock_durante_http(db):
    import threading
    import time
    from services.fiscal_service import FiscalProvider, FiscalEmitResult, FiscalService

    _configurar_fiscal_db(db, emitir_auto=1)
    db.abrir_caixa(50.0, "Cx Lock", usuario_id=1, loja_id=1)
    p1 = _produto(db, "Item Lock", qtd=10, preco=18.00)

    entrou_http = threading.Event()
    tempo_leitura = []

    class FakeSlowFocus(FiscalProvider):
        def emitir_nfce(self, doc):
            entrou_http.set()
            time.sleep(3.0)
            return FiscalEmitResult(sucesso=True, status="autorizado", referencia=doc.referencia, numero="99")

        def consultar_nfce(self, referencia):
            raise AssertionError("Não esperado")

        def cancelar_nfce(self, referencia, justificativa):
            raise AssertionError("Não esperado")

    fsrv = FiscalService(db, provider=FakeSlowFocus())
    svc = RestauranteService(db)
    cid = svc.abrir_comanda()
    svc.adicionar_item_comanda(cid, p1, "Item Lock", 1, 18.00)

    def _leitor():
        assert entrou_http.wait(timeout=5.0)
        t0 = time.monotonic()
        df = db.listar_produtos()
        tempo_leitura.append((time.monotonic() - t0, len(df)))

    t_read = threading.Thread(target=_leitor)
    t_read.start()
    res = svc.fechar_comanda(cid, forma_pagamento="PIX", fiscal_service=fsrv)
    t_read.join(timeout=5.0)

    assert res["nfce"]["status"] == "autorizado"
    assert len(tempo_leitura) == 1
    assert tempo_leitura[0][0] < 0.5, f"Leitura concorrente bloqueou por {tempo_leitura[0][0]:.2f}s!"


# ---------------------------------------------------------------------------
# Commit 3: Estoque divergente no fechar_comanda (não bloqueia, auditoria + tarefa única)
# ---------------------------------------------------------------------------


def test_fechar_comanda_estoque_divergente_auditoria_e_tarefa_sem_duplicar(db):
    loja2 = db.adicionar_loja("Filial Divergencia")
    db.abrir_caixa(50.0, "Cx Div", usuario_id=1, loja_id=loja2)
    pid = _produto(db, "Cerveja Artesanal", qtd=2, preco=20.00, preco_compra=8.00)

    svc = RestauranteService(db)
    cid1 = svc.abrir_comanda(cliente="Mesa Div 1", loja_id=loja2)
    svc.adicionar_item_comanda(cid1, pid, "Cerveja Artesanal", 5, 20.00)

    # Não bloqueia fechamento; estoque zera; auditoria + 1 tarefa na loja da comanda
    res1 = svc.fechar_comanda(cid1, forma_pagamento="Dinheiro", loja_id=loja2, emitir_nfce=False)
    assert res1["total_final"] == pytest.approx(100.00)

    qtd_pos = db.conn.execute("SELECT quantidade FROM produtos WHERE id = ?", (pid,)).fetchone()[0]
    assert qtd_pos == 0

    hist_rows = db.conn.execute(
        "SELECT detalhe, antes_json, depois_json FROM historico "
        "WHERE acao = 'Divergência Estoque Comanda' ORDER BY id ASC"
    ).fetchall()
    assert len(hist_rows) == 1
    assert "Cerveja Artesanal" in hist_rows[0][0]
    assert "antes=2" in hist_rows[0][0]
    assert "vendida=5" in hist_rows[0][0]
    assert "faltante=3" in hist_rows[0][0]
    assert '"quantidade": 2' in hist_rows[0][1]
    assert '"quantidade": 0' in hist_rows[0][2]
    assert '"faltante": 3' in hist_rows[0][2]

    tarefas = db.conn.execute(
        "SELECT area_local, tarefa, status, loja_id FROM estabelecimento "
        "WHERE tarefa LIKE 'Conferir estoque: Cerveja Artesanal%' ORDER BY id ASC"
    ).fetchall()
    assert len(tarefas) == 1
    assert tarefas[0] == ("Estoque", "Conferir estoque: Cerveja Artesanal — faltaram 3 un.", "Pendente", loja2)

    # Repetir venda acima do estoque do mesmo produto na mesma loja -> não duplica tarefa aberta
    cid2 = svc.abrir_comanda(cliente="Mesa Div 2", loja_id=loja2)
    svc.adicionar_item_comanda(cid2, pid, "Cerveja Artesanal", 2, 20.00)
    svc.fechar_comanda(cid2, forma_pagamento="PIX", loja_id=loja2, emitir_nfce=False)

    tarefas_pos = db.conn.execute(
        "SELECT id FROM estabelecimento WHERE tarefa LIKE 'Conferir estoque: Cerveja Artesanal%' AND status != 'Concluído'"
    ).fetchall()
    assert len(tarefas_pos) == 1

    hist_pos = db.conn.execute(
        "SELECT COUNT(*) FROM historico WHERE acao = 'Divergência Estoque Comanda'"
    ).fetchone()[0]
    assert hist_pos == 2


