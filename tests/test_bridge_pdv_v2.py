# -*- coding: utf-8 -*-
"""
Testes completos da Bridge do PDV v2.0 (#/t/vender — Marco 3 Parte 2):
- Todos os cenários de venda de test_pdv_finalizar_venda.py via bridge
  (dinheiro com troco, PIX, cartão TEF, Misto, Fiado com/sem cliente, desconto
   com/sem grant, TEF aprovado/recusado/cancelado, estorno automático e manual,
   NFC-e autorizada/pendente/rejeitada e falha de impressora + reimpressão)
- checkout_id idempotente, grant de desconto amarrado ao hash do carrinho,
  caixa fechado, guarda de logout/fechamento durante TEF ativo, PIX SVG offline
  com valor (ID 54), limite de frame de scanner (200 KB) e isolamento multi-loja.
"""
from __future__ import annotations

import base64
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from decimal import Decimal

import pytest

from bridge import EstokeBridge
from database import Database
from services.fiscal_service import FiscalService, FocusNFeProvider
from services.mercadopago_service import MercadoPagoService
from services.outbox_service import OutboxService
from services.relatorio_service import RelatorioService

ADMIN_LOGIN = "admincentral"
ADMIN_SENHA = "admin9438"
SENHA_FORTE = "Senha@Forte2026"


class _WindowEvtMock:
    def __init__(self) -> None:
        self.eventos: list[tuple[str, dict]] = []

    def evaluate_js(self, script: str) -> None:
        # Extrai (evento, payload) de window.__estokeEmit("nome", {...})
        pref = "window.__estokeEmit("
        if pref in script:
            miolo = script.split(pref, 1)[1].rsplit(")", 1)[0]
            nome_raw, payload_raw = miolo.split(",", 1)
            self.eventos.append((json.loads(nome_raw), json.loads(payload_raw)))


@pytest.fixture(autouse=True)
def _bloquear_urlopen(monkeypatch):
    def _bloqueado(*_args, **_kwargs):
        raise AssertionError("Chamada HTTP real via urlopen proibida durante os testes!")

    monkeypatch.setattr(urllib.request, "urlopen", _bloqueado)


def _ok(res):
    assert res["ok"] is True, f"Esperava ok=True, veio {res!r}"
    assert res["error"] is None
    return res["data"]


def _fail(res, code=None):
    assert res["ok"] is False, f"Esperava ok=False, veio {res!r}"
    assert res["data"] is None
    if code is not None:
        assert res["error"]["code"] == code, f"Esperava code={code}, veio {res!r}"
    return res["error"]


@pytest.fixture
def env_pdv(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))

    db = Database()
    db.abrir_caixa(100.0, "Caixa PDV v2", usuario_id=1, loja_id=1)
    db.adicionar_produto("Café Especial", 20, 25.00, categoria="Bebidas", codigo_barras="7890001", preco_compra=12.00)
    db.adicionar_produto("Biscoito Integral", 30, 10.00, categoria="Alimentos", codigo_barras="7890002", preco_compra=4.00)
    db.adicionar_cliente("João Fiado", "(11) 99999-0000", "")
    prods = db.listar_produtos()
    pid_cafe = int(prods[prods["nome"] == "Café Especial"].iloc[0]["id"])
    pid_bisc = int(prods[prods["nome"] == "Biscoito Integral"].iloc[0]["id"])

    yield {"db": db, "tmp_path": tmp_path, "pid_cafe": pid_cafe, "pid_bisc": pid_bisc}
    try:
        db.close()
    except Exception:
        pass


def _make_bridge(env_pdv, **kw):
    win = _WindowEvtMock()
    b = EstokeBridge(
        db=env_pdv["db"],
        update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")),
        **kw,
    )
    b._bind_window(win)
    return b, win


def _esperar_job(win: _WindowEvtMock, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for ev, payload in list(win.eventos):
            if ev in ("job_done", "job_failed") and payload.get("job_id") == job_id:
                return payload
        time.sleep(0.02)
    raise AssertionError(f"Timeout aguardando job {job_id}: {win.eventos}")


def _item_cafe(env_pdv, qtd: str = "2", preco: str = "25.00", preco_orig: str = "25.00"):
    return {
        "id": env_pdv["pid_cafe"],
        "type": "produto",
        "nome": "Café Especial",
        "qtd": qtd,
        "preco": preco,
        "preco_original": preco_orig,
        "preco_compra": "12.00",
    }


def _item_bisc(env_pdv, qtd: str = "3", preco: str = "10.00"):
    return {
        "id": env_pdv["pid_bisc"],
        "type": "produto",
        "nome": "Biscoito Integral",
        "qtd": qtd,
        "preco": preco,
        "preco_original": preco,
        "preco_compra": "4.00",
    }


# ---------------------------------------------------------------------------
# Fluxos de venda (espelho de test_pdv_finalizar_venda.py + novos contratos)
# ---------------------------------------------------------------------------

def test_dinheiro_com_troco_busca_qtd_codigo_e_idempotencia_checkout(env_pdv):
    b, _win = _make_bridge(env_pdv)
    try:
        _ok(b.login(ADMIN_LOGIN, ADMIN_SENHA))
        aux = _ok(b.pdv_carregar_auxiliares())
        assert aux["caixa_aberto"] is True

        busca = _ok(b.pdv_buscar_produtos("2*7890001"))
        assert busca["multiplicador_explicito"] is True
        assert busca["quantidade_detectada"] == "2"
        assert busca["itens"][0]["id"] == env_pdv["pid_cafe"]

        chk = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        payload = {
            "checkout_id": chk,
            "itens": [_item_cafe(env_pdv, "2")],
            "pagamentos": [{"forma": "Dinheiro", "valor": "50.00"}],
            "valor_recebido_dinheiro": "60.00",
        }
        v1 = _ok(b.pdv_finalizar_venda(payload))
        assert v1["idempotente"] is False
        assert v1["total"] == "50.00"
        assert v1["troco"] == "10.00"
        assert v1["forma_pagamento"] == "Dinheiro"

        # Checkout_id repetido -> devolve exatamente a mesma venda (idempotente), 1 gravação
        v2 = _ok(b.pdv_finalizar_venda(payload))
        assert v2["idempotente"] is True
        assert v2["transacao_id"] == v1["transacao_id"]

        db = env_pdv["db"]
        assert db.conn.execute("SELECT COUNT(*) FROM vendas").fetchone()[0] == 1
        assert db.conn.execute("SELECT quantidade FROM produtos WHERE id = ?", (env_pdv["pid_cafe"],)).fetchone()[0] == 18
        assert db.resumo_caixa_atual(usuario_id=1)["total_vendas"] == pytest.approx(50.00)
        assert RelatorioService(db).dados_dashboard(loja_id=1)["faturamento_hoje"] == pytest.approx(50.00)
    finally:
        b._shutdown()


def test_pix_dinamico_e_fallback_offline_svg_e_fiado(env_pdv):
    db = env_pdv["db"]
    db.salvar_config_nota(
        {
            "empresa_nome": "Mercado SVG",
            "pix_recebedor": "MERCADO SVG",
            "pix_cidade": "SAO PAULO",
            "chave_pix": "12345678000199",
        }
    )

    class _MPAlternativo:
        def __init__(self):
            self.online = True

        def esta_configurado(self):
            return self.online

        def criar_cobranca_pix(self, **kw):
            return {"sucesso": True, "payment_id": "PIX-DIN-1", "qr_code": "00020101021226PIXDINAMICO"}

    mp_alt = _MPAlternativo()
    b, _win = _make_bridge(env_pdv, mp_service=mp_alt)
    try:
        _ok(b.login(ADMIN_LOGIN, ADMIN_SENHA))
        chk1 = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        pix_din = _ok(b.pdv_gerar_pix_pdv(chk1, "35.50", "Consumidor Final"))
        assert pix_din["modo"] == "dinamico"
        assert pix_din["payment_id"] == "PIX-DIN-1"
        assert pix_din["qr_svg"].startswith("<svg ") and "<path d=" in pix_din["qr_svg"]

        mp_alt.online = False
        pix_est = _ok(b.pdv_gerar_pix_pdv(chk1, "35.50", "Consumidor Final"))
        assert pix_est["modo"] == "estatico_fallback"
        assert "540535.50" in pix_est["copia_e_cola"]  # Campo 54 com valor exato
        assert pix_est["qr_svg"].startswith("<svg ") and "<path d=" in pix_est["qr_svg"]
        assert "http://" not in pix_est["qr_svg"] and "<script" not in pix_est["qr_svg"].lower()

        # Fiado sem cliente cadastrado -> INVALID_INPUT
        err_f = _fail(
            b.pdv_finalizar_venda(
                {
                    "checkout_id": chk1,
                    "itens": [_item_cafe(env_pdv, "1")],
                    "pagamentos": [{"forma": "Fiado", "valor": "25.00"}],
                    "cliente": "Consumidor Final",
                }
            ),
            "INVALID_INPUT",
        )
        assert "cliente" in err_f["message"].lower()

        # Fiado com cliente cadastrado -> OK e cria conta fiado
        res_f = _ok(
            b.pdv_finalizar_venda(
                {
                    "checkout_id": chk1,
                    "itens": [_item_cafe(env_pdv, "1")],
                    "pagamentos": [{"forma": "Fiado", "valor": "25.00"}],
                    "cliente": "João Fiado",
                }
            )
        )
        assert res_f["total"] == "25.00"
        assert db.conn.execute("SELECT SUM(valor_fiado) FROM vendas WHERE transacao_id = ?", (res_f["transacao_id"],)).fetchone()[0] == pytest.approx(25.00)
    finally:
        b._shutdown()


def test_pagamento_misto_e_desconto_com_grant_amarrado_ao_carrinho(env_pdv):
    db = env_pdv["db"]
    assert db.adicionar_usuario("Vend Desc", "vend_desc", SENHA_FORTE, perfil="vendedor", loja_id=1)[0]
    assert db.adicionar_usuario("Ger Desc", "ger_desc", SENHA_FORTE, perfil="gerente", loja_id=1)[0]
    db.salvar_config_nota({"desconto_max_sem_senha": 10.0})

    b, _win = _make_bridge(env_pdv)
    try:
        _ok(b.login("vend_desc", SENHA_FORTE))
        itens_100 = [_item_cafe(env_pdv, "4")]  # R$ 100,00
        tot = _ok(b.pdv_calcular_totais(itens_100, "20.00", "R$"))
        assert tot["subtotal"] == "100.00"
        assert tot["total"] == "80.00"
        assert tot["exige_supervisor_desconto"] is True

        chk = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        # Desconto 20% sem grant -> PERMISSION_DENIED
        _fail(
            b.pdv_finalizar_venda(
                {
                    "checkout_id": chk,
                    "itens": itens_100,
                    "desconto": "20.00",
                    "tipo_desconto": "R$",
                    "pagamentos": [{"forma": "PIX", "valor": "80.00"}],
                }
            ),
            "PERMISSION_DENIED",
        )

        # Grant emitido para o carrinho de R$ 100,00 / desc 20,00
        g_desc = _ok(
            b.autorizar_supervisor(
                "ger_desc",
                SENHA_FORTE,
                "desconto",
                {"hash_carrinho": tot["hash_carrinho"], "subtotal": tot["subtotal"], "desconto": tot["desconto_total"]},
            )
        )["grant_id"]

        # Carrinho alterado DEPOIS do grant (incluiu biscoito) -> grant recusado!
        itens_alterados = [_item_cafe(env_pdv, "4"), _item_bisc(env_pdv, "1")]
        _fail(
            b.pdv_finalizar_venda(
                {
                    "checkout_id": chk,
                    "itens": itens_alterados,
                    "desconto": "20.00",
                    "tipo_desconto": "R$",
                    "grant_desconto_id": g_desc,
                    "pagamentos": [{"forma": "PIX", "valor": "90.00"}],
                }
            ),
            "PERMISSION_DENIED",
        )

        # No carrinho original, o mesmo grant ainda válido conclui venda Mista (Dinheiro + PIX + Cartão)
        res_ok = _ok(
            b.pdv_finalizar_venda(
                {
                    "checkout_id": chk,
                    "itens": itens_100,
                    "desconto": "20.00",
                    "tipo_desconto": "R$",
                    "grant_desconto_id": g_desc,
                    "pagamentos": [
                        {"forma": "Dinheiro", "valor": "20.00"},
                        {"forma": "PIX", "valor": "30.00"},
                        {"forma": "Cartão Débito", "valor": "30.00"},
                    ],
                }
            )
        )
        assert res_ok["total"] == "80.00"
        sums = db.conn.execute(
            "SELECT SUM(valor_dinheiro), SUM(valor_pix), SUM(valor_cartao_debito) FROM vendas WHERE transacao_id = ?",
            (res_ok["transacao_id"],),
        ).fetchone()
        assert sums == (pytest.approx(20.0), pytest.approx(30.0), pytest.approx(30.0))
    finally:
        b._shutdown()


def test_tef_job_progress_aprovado_recusado_cancelado_e_guarda_logout(env_pdv):
    db = env_pdv["db"]
    db.salvar_config_nota({"mp_point_device_id": "PAX_A910_V2"})

    class _FakeMPPoint:
        def __init__(self) -> None:
            self.modo = "approved"
            self.cancelamentos = []
            self.consultas = 0
            self.liberado = threading.Event()

        def esta_configurado(self):
            return True

        def criar_intencao_point(self, **kw):
            return {"sucesso": True, "intent_id": f"INT-{kw['id_venda']}", "device_id": kw["device_id"]}

        def consultar_intencao_point(self, intent_id):
            self.consultas += 1
            if self.modo == "wait_until_cancel":
                return {"sucesso": True, "intent_id": intent_id, "finalizado": False, "state": "WAITING"}
            if self.modo == "declined":
                return {"sucesso": True, "intent_id": intent_id, "finalizado": True, "aprovado": False, "recusado": True, "erro": "Cartão recusado"}
            return {"sucesso": True, "intent_id": intent_id, "finalizado": True, "aprovado": True, "payment_id": "PAY-OK-1", "nsu": "NSU-OK-1"}

        def cancelar_intencao_point(self, device_id, intent_id):
            self.cancelamentos.append((device_id, intent_id))
            return {"sucesso": True, "cancelado": True}

    mp = _FakeMPPoint()
    b, win = _make_bridge(env_pdv, mp_service=mp)
    try:
        _ok(b.login(ADMIN_LOGIN, ADMIN_SENHA))
        chk = _ok(b.pdv_iniciar_checkout())["checkout_id"]

        # 1) TEF ativo -> bloqueia logout e _on_window_closing; libera após cancelamento
        mp.modo = "wait_until_cancel"
        job_c = _ok(b.pdv_iniciar_tef_point(chk, "50.00", "credit_card", 1, poll_interval=0.05))["job_id"]
        time.sleep(0.08)

        err_out = _fail(b.logout(), "TEF_ACTIVE")
        assert err_out["message"] == "Há um pagamento em andamento na maquininha. Cancele ou aguarde."
        assert b._on_window_closing() is False
        assert any(ev == "tef_close_blocked" for ev, _ in b._events.history)

        _ok(b.pdv_cancelar_tef_point(job_c))
        done_c = _esperar_job(win, job_c)
        assert done_c["ok"] is True and done_c["data"]["cancelado"] is True
        assert len(mp.cancelamentos) >= 1
        assert b._on_window_closing() is True
        _ok(b.logout())

        # 2) TEF recusado
        _ok(b.login(ADMIN_LOGIN, ADMIN_SENHA))
        mp.modo = "declined"
        chk2 = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        job_r = _ok(b.pdv_iniciar_tef_point(chk2, "50.00", "debit_card", 1, poll_interval=0.02))["job_id"]
        done_r = _esperar_job(win, job_r)
        assert done_r["data"]["aprovado"] is False and done_r["data"]["recusado"] is True

        # 3) TEF aprovado -> grava pagamentos_mp na venda
        mp.modo = "approved"
        job_ok = _ok(b.pdv_iniciar_tef_point(chk2, "50.00", "credit_card", 2, poll_interval=0.02))["job_id"]
        done_ok = _esperar_job(win, job_ok)
        assert done_ok["data"]["aprovado"] is True
        assert any(ev == "job_progress" and p.get("data", {}).get("estado") == "aprovado" for ev, p in win.eventos)

        res_v = _ok(
            b.pdv_finalizar_venda(
                {
                    "checkout_id": chk2,
                    "itens": [_item_cafe(env_pdv, "2")],
                    "pagamentos": [{"forma": "Cartão Crédito", "valor": "50.00"}],
                }
            )
        )
        assert res_v["tef_integrado"] is True
        assert db.conn.execute("SELECT status, valor FROM pagamentos_mp WHERE payment_id = 'PAY-OK-1'").fetchone() == ("approved", pytest.approx(50.0))
    finally:
        b._shutdown()


def test_tef_aprovado_falha_banco_estorna_automatico_e_falha_estorno_loga_pendencia(env_pdv, monkeypatch, caplog):
    db = env_pdv["db"]
    db.salvar_config_nota({"mp_point_device_id": "PAX_A910_EST"})

    estornos = []

    class _MP(MercadoPagoService):
        def __init__(self, estorno_ok: bool) -> None:
            super().__init__(access_token="APP_USR-TEST")
            self.estorno_ok = estorno_ok

        def criar_intencao_point(self, **kw):
            return {"sucesso": True, "intent_id": "INT-EST-V2", "device_id": kw["device_id"]}

        def consultar_intencao_point(self, intent_id):
            return {"sucesso": True, "intent_id": intent_id, "finalizado": True, "aprovado": True, "payment_id": "PAY-EST-V2", "nsu": "NSU-887766"}

        def estornar_pagamento(self, payment_id, valor=None, idempotency_key=None):
            estornos.append((payment_id, valor, self.estorno_ok))
            if self.estorno_ok:
                return {"sucesso": True, "refund_id": "REF-V2", "payment_id": payment_id}
            return {"sucesso": False, "erro": "Gateway 504"}

    mp = _MP(estorno_ok=True)
    b, win = _make_bridge(env_pdv, mp_service=mp)
    try:
        _ok(b.login(ADMIN_LOGIN, ADMIN_SENHA))
        chk1 = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        j1 = _ok(b.pdv_iniciar_tef_point(chk1, "50.00", "credit_card", 1, poll_interval=0.02))["job_id"]
        assert _esperar_job(win, j1)["data"]["aprovado"] is True

        monkeypatch.setattr(db, "registrar_venda_detalhada", lambda *a, **kw: (False, "database locked"))
        err1 = _fail(
            b.pdv_finalizar_venda(
                {"checkout_id": chk1, "itens": [_item_cafe(env_pdv, "2")], "pagamentos": [{"forma": "Cartão Crédito", "valor": "50.00"}]}
            ),
            "INVALID_INPUT",
        )
        assert "estornada automaticamente" in err1["message"]
        assert "NSU-887766" in err1["message"]
        assert db.conn.execute("SELECT status FROM pagamentos_mp WHERE payment_id = 'PAY-EST-V2'").fetchone() == ("refunded",)

        # Agora simular falha no estorno -> status estorno_pendente + log CRITICAL com NSU e valor
        mp.estorno_ok = False
        chk2 = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        j2 = _ok(b.pdv_iniciar_tef_point(chk2, "50.00", "debit_card", 1, poll_interval=0.02))["job_id"]
        assert _esperar_job(win, j2)["data"]["aprovado"] is True

        with caplog.at_level(logging.CRITICAL, logger="EstokeAoCubo.bridge.pdv"):
            err2 = _fail(
                b.pdv_finalizar_venda(
                    {"checkout_id": chk2, "itens": [_item_cafe(env_pdv, "2")], "pagamentos": [{"forma": "Cartão Débito", "valor": "50.00"}]}
                ),
                "INVALID_INPUT",
            )
        assert "estorno manual" in err2["message"].lower()
        assert db.conn.execute("SELECT status FROM pagamentos_mp WHERE payment_id = 'PAY-EST-V2'").fetchone() == ("estorno_pendente",)
        assert any(r.levelno == logging.CRITICAL and "NSU-887766" in r.message and "50.00" in r.message for r in caplog.records)
        assert db.conn.execute("SELECT COUNT(*) FROM vendas").fetchone()[0] == 0
    finally:
        b._shutdown()


def test_nfce_autorizada_e_pendente_impressora_falha_e_reimpressao(env_pdv):
    db = env_pdv["db"]
    db.salvar_config_nota({"empresa_nome": "Loja Fiscal", "empresa_cnpj": "12345678000199", "token_api": "TOK_V2", "ambiente": "homologacao"})
    db.conn.execute("UPDATE produtos SET ncm = '09012100', cfop = '5102' WHERE id = ?", (env_pdv["pid_cafe"],))
    db.conn.commit()

    chave_44 = "35261112345678000199650010000001111000001110"
    outbox = OutboxService(db, connectivity_checker=lambda: True)

    class _PrinterFake:
        def __init__(self, fail_first: bool = False) -> None:
            self.fail_first = fail_first
            self.chamadas = []

        def imprimir_danfe_nfce(self, dados_nfce, itens, cfg, **kw):
            self.chamadas.append(("danfe", dados_nfce["chave_acesso"]))

        def imprimir_comprovante_pendente_nfce(self, tx_id, itens, cfg, **kw):
            self.chamadas.append(("pendente", tx_id))

        def print_text(self, text, **kw):
            if self.fail_first:
                raise RuntimeError("Impressora desligada")
            self.chamadas.append(("text", kw.get("venda_id")))

    printer = _PrinterFake(fail_first=False)
    fsrv = FiscalService(
        db,
        provider=FocusNFeProvider(
            token_api="TOK_V2",
            ambiente="homologacao",
            http_requester=lambda req, timeout: (201, {"status": "autorizado", "chave_nfe": chave_44, "numero": "111", "protocolo": "13526001"}),
        ),
        outbox_service=outbox,
    )

    b, _win = _make_bridge(env_pdv, fiscal_service=fsrv, outbox_service=outbox, printer_factory=lambda: printer)
    try:
        _ok(b.login(ADMIN_LOGIN, ADMIN_SENHA))
        chk1 = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        res1 = _ok(
            b.pdv_finalizar_venda(
                {
                    "checkout_id": chk1,
                    "itens": [_item_cafe(env_pdv, "2")],
                    "pagamentos": [{"forma": "Dinheiro", "valor": "50.00"}],
                    "emitir_nfce": True,
                    "imprimir": True,
                }
            )
        )
        assert res1["nfce"]["status"] == "autorizado"
        assert ("danfe", chave_44) in printer.chamadas

        # Cancelar venda com NFC-e autorizada agenda cancelamento na outbox (nfce_cancel:<tx>)
        g_canc = _ok(
            b.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "cancelar_venda", {"transacao_id": res1["transacao_id"]})
        )["grant_id"]
        canc_f = _ok(b.pdv_cancelar_venda(res1["transacao_id"], "Erro no pedido", g_canc))
        assert canc_f["nfce_cancelamento"]["status"] in ("sefaz", "local", "cancelamento_pendente")
        assert any(j["chave_idempotencia"] == f"nfce_cancel:{res1['transacao_id']}" for j in outbox.listar_itens())

        # Simular NFC-e rejeitada (HTTP 422) -> venda mantida e status rejeitado
        fsrv._explicit_provider = FocusNFeProvider(
            token_api="TOK_V2",
            ambiente="homologacao",
            http_requester=lambda req, timeout: (422, {"status": "erro_autorizacao", "mensagem_sefaz": "Rejeição 528"}),
        )
        chk_rej = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        res_rej = _ok(
            b.pdv_finalizar_venda(
                {
                    "checkout_id": chk_rej,
                    "itens": [_item_cafe(env_pdv, "1")],
                    "pagamentos": [{"forma": "PIX", "valor": "25.00"}],
                    "emitir_nfce": True,
                }
            )
        )
        assert res_rej["nfce"]["status"] == "rejeitado"

        # Simular SEFAZ fora + impressora falhando -> venda mantida, NFC-e pendente na outbox e reimpressão OK
        fsrv._explicit_provider = FocusNFeProvider(
            token_api="TOK_V2",
            ambiente="homologacao",
            http_requester=lambda req, timeout: (_ for _ in ()).throw(urllib.error.URLError("SEFAZ fora")),
        )
        printer.fail_first = True
        chk2 = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        res2 = _ok(
            b.pdv_finalizar_venda(
                {
                    "checkout_id": chk2,
                    "itens": [_item_cafe(env_pdv, "1")],
                    "pagamentos": [{"forma": "PIX", "valor": "25.00"}],
                    "emitir_nfce": True,
                    "imprimir": True,
                }
            )
        )
        assert res2["nfce"]["status"] == "pendente_emissao"
        assert any(j["chave_idempotencia"] == f"nfce:{res2['transacao_id']}" for j in outbox.listar_itens())

        # Compra sem NFC-e com impressora quebrada -> impressao_ok=False; recupera depois na reimpressão
        chk3 = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        res3 = _ok(
            b.pdv_finalizar_venda(
                {
                    "checkout_id": chk3,
                    "itens": [_item_bisc(env_pdv, "1")],
                    "pagamentos": [{"forma": "Dinheiro", "valor": "10.00"}],
                    "imprimir": True,
                }
            )
        )
        assert res3["impressao_ok"] is False and "Impressora desligada" in res3["impressao_erro"]
        printer.fail_first = False
        reimp = _ok(b.pdv_reimprimir_ultimo_cupom())
        assert reimp["ok"] is True
        assert ("text", res3["venda_id"]) in printer.chamadas
    finally:
        b._shutdown()


def test_caixa_fechado_loja_injetada_scanner_limite_suspensa_e_cancelamento_grant(env_pdv, caplog):
    db = env_pdv["db"]
    loja2 = db.adicionar_loja("Filial PDV")
    assert db.adicionar_usuario("Vend Canc", "vend_canc", SENHA_FORTE, perfil="vendedor", loja_id=1)[0]

    class _FakeHW:
        def decodificar_frame(self, raw):
            return ("7890001", [raw])

    b, _win = _make_bridge(env_pdv, hardware_service=_FakeHW())
    try:
        _ok(b.login("vend_canc", SENHA_FORTE))

        # Scanner: frame <= 200 KB OK, > 200 KB -> INVALID_INPUT
        ok_scan = _ok(b.pdv_decodificar_barcode_imagem(base64.b64encode(b"ok").decode("ascii")))
        assert ok_scan["codigo"] == "7890001"
        grande_b64 = base64.b64encode(b"x" * 210_000).decode("ascii")
        _fail(b.pdv_decodificar_barcode_imagem(grande_b64), "INVALID_INPUT")

        # Suspender e retomar venda + rascunho
        _ok(b.pdv_salvar_rascunho({"itens": [_item_bisc(env_pdv, "2")], "cliente": "João Fiado"}))
        assert _ok(b.pdv_carregar_auxiliares())["rascunho"] is not None
        susp = _ok(b.pdv_suspender_venda({"itens": [_item_bisc(env_pdv, "2")], "cliente": "João Fiado"}))
        assert len(_ok(b.pdv_listar_suspensas())["suspensas"]) == 1
        ret = _ok(b.pdv_retomar_suspensa(susp["id"]))
        assert len(ret["itens"]) == 1
        assert _ok(b.pdv_listar_suspensas())["suspensas"] == []

        # Finalizar venda na loja 1 mesmo tentando injetar loja_id=loja2 no payload
        chk = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        with caplog.at_level(logging.WARNING, logger="EstokeAoCubo.bridge"):
            res_v = _ok(
                b.pdv_finalizar_venda(
                    {
                        "checkout_id": chk,
                        "loja_id": loja2,
                        "itens": [_item_cafe(env_pdv, "1")],
                        "pagamentos": [{"forma": "Dinheiro", "valor": "25.00"}],
                    }
                )
            )
        assert res_v["loja_id"] == 1
        assert any("ignorado(s)" in r.message for r in caplog.records)

        # Cancelar venda exige grant cancelar_venda amarrado a transacao_id
        _fail(b.pdv_cancelar_venda(res_v["transacao_id"], "Erro operacional"), "PERMISSION_DENIED")
        g_canc = _ok(
            b.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "cancelar_venda", {"transacao_id": res_v["transacao_id"]})
        )["grant_id"]
        canc = _ok(b.pdv_cancelar_venda(res_v["transacao_id"], "Desistência cliente", g_canc))
        assert canc["transacao_id"] == res_v["transacao_id"]
        assert db.conn.execute("SELECT quantidade FROM produtos WHERE id = ?", (env_pdv["pid_cafe"],)).fetchone()[0] == 20

        # Caixa fechado -> ValueError ("Abra o caixa para vender.")
        db.fechar_caixa(100.0, "Fim", usuario_id=1)
        assert _ok(b.pdv_carregar_auxiliares())["caixa_aberto"] is False
        chk_closed = _ok(b.pdv_iniciar_checkout())["checkout_id"]
        err_closed = _fail(
            b.pdv_finalizar_venda(
                {"checkout_id": chk_closed, "itens": [_item_cafe(env_pdv, "1")], "pagamentos": [{"forma": "Dinheiro", "valor": "25.00"}]}
            ),
            "INVALID_INPUT",
        )
        assert err_closed["message"] == "Abra o caixa para vender."
    finally:
        b._shutdown()
