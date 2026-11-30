# -*- coding: utf-8 -*-
"""
Replay dos payloads gravados pela harness (`tests/fixtures/pdv_payloads.json`)
na ponte real (`EstokeBridge`/`PdvBridge`) e testes críticos do lote corretivo r1.
"""
from __future__ import annotations

import json
import math
import pathlib
import threading
import time
import urllib.request
from decimal import Decimal

import pytest

from bridge import EstokeBridge
from database import Database
from services.outbox_service import OutboxService

ADMIN_LOGIN = "admincentral"
ADMIN_SENHA = "admin9438"
SENHA_FORTE = "Senha@Forte2026"
FIXTURE_PATH = pathlib.Path(__file__).resolve().parent / "fixtures" / "pdv_payloads.json"


class _WindowEvtMock:
    def __init__(self) -> None:
        self.eventos: list[tuple[str, dict]] = []

    def evaluate_js(self, script: str) -> None:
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
def env_r1(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))

    db = Database()
    db.abrir_caixa(100.0, "Caixa r1", usuario_id=1, loja_id=1)
    # Mantém IDs 1 e 2 alinhados com mock-bridge.js
    db.adicionar_produto("Café Especial 500g", 100, 25.00, categoria="Bebidas", codigo_barras="7890001", preco_compra=12.00)
    db.adicionar_produto("Biscoito Integral", 100, 10.00, categoria="Alimentos", codigo_barras="7890002", preco_compra=4.00)
    db.adicionar_produto("Queijo Minas Frescal", 20, 42.00, categoria="Frios", codigo_barras="7890003", preco_compra=22.00)
    db.adicionar_cliente("João Fiado", "(11) 99999-0000", "")
    db.salvar_config_nota({"chave_pix": "11999998888", "mp_point_device_id": "PAX_R1"})

    assert db.adicionar_usuario("Gerente R1", "gerente1", SENHA_FORTE, perfil="gerente", loja_id=1)[0]
    assert db.adicionar_usuario("Vendedor R1", "vendedor1", SENHA_FORTE, perfil="vendedor", loja_id=1)[0]
    assert db.adicionar_usuario("Caixa R1", "caixa1", SENHA_FORTE, perfil="caixa", loja_id=1)[0]

    yield {"db": db, "tmp_path": tmp_path}
    try:
        db.close()
    except Exception:
        pass


def _make_bridge(env_r1, **kw):
    win = _WindowEvtMock()
    b = EstokeBridge(
        db=env_r1["db"],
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


def _item_cafe(qtd: str = "1", preco: str = "25.00", nome: str = "Café Especial 500g"):
    return {
        "id": 1,
        "type": "produto",
        "nome": nome,
        "qtd": qtd,
        "preco": preco,
        "preco_original": preco,
        "preco_compra": "12.00",
    }


def _remapear_args(
    obj,
    checkout_map: dict[str, str],
    grant_map: dict[str, str],
    hash_map: dict[str, str],
):
    if isinstance(obj, str):
        if obj in checkout_map:
            return checkout_map[obj]
        if obj in grant_map:
            return grant_map[obj]
        if obj in hash_map:
            return hash_map[obj]
        return obj
    if isinstance(obj, list):
        return [_remapear_args(x, checkout_map, grant_map, hash_map) for x in obj]
    if isinstance(obj, dict):
        return {k: _remapear_args(v, checkout_map, grant_map, hash_map) for k, v in obj.items()}
    return obj


# ---------------------------------------------------------------------------
# Replay dos payloads gravados pela harness na ponte real
# ---------------------------------------------------------------------------

def test_replay_payloads_harness_na_ponte_real(env_r1):
    assert FIXTURE_PATH.exists(), f"Fixture não encontrada: {FIXTURE_PATH}"
    dados = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    cenarios = dados.get("cenarios") or {}
    esperados = (
        "dinheiro_exato_vazio",
        "dinheiro_com_troco",
        "pagamento_misto",
        "pix_qr_svg",
        "suspensa_e_retomada",
        "desconto_supervisor",
        "remover_item_supervisor",
    )
    for nome in esperados:
        assert nome in cenarios and cenarios[nome], f"Cenário ausente ou vazio no fixture: {nome}"

    class _MpOff:
        def esta_configurado(self):
            return False

    bridge, _ = _make_bridge(env_r1, mp_service=_MpOff())
    try:
        checkout_map: dict[str, str] = {}
        grant_map: dict[str, str] = {}
        hash_map: dict[str, str] = {}
        suspensa_map: dict[int, int] = {}
        perfil_atual = None

        for nome_cen in esperados:
            for passo in cenarios[nome_cen]:
                perfil = passo.get("perfil") or "admin"
                if perfil != perfil_atual:
                    login_alvo = ADMIN_LOGIN if perfil == "admin" else ("vendedor1" if perfil == "vendedor" else "caixa1")
                    senha_alvo = ADMIN_SENHA if perfil == "admin" else SENHA_FORTE
                    _ok(bridge.login(login_alvo, senha_alvo))
                    perfil_atual = perfil

                metodo = passo["metodo"]
                args = _remapear_args(passo.get("args") or [], checkout_map, grant_map, hash_map)

                if metodo == "autorizar_supervisor":
                    # Substitui credenciais fictícias da harness por supervisor real do banco isolado
                    args = ["gerente1", SENHA_FORTE, args[2], args[3], *(args[4:] if len(args) > 4 else [])]
                elif metodo == "pdv_retomar_suspensa" and args:
                    sid = int(args[0])
                    args[0] = suspensa_map.get(sid, sid)

                res = getattr(bridge, metodo)(*args)
                data = _ok(res)
                ret = passo.get("retorno") or {}
                if isinstance(data, dict):
                    if ret.get("checkout_id") and data.get("checkout_id"):
                        checkout_map[ret["checkout_id"]] = data["checkout_id"]
                    if ret.get("grant_id") and data.get("grant_id"):
                        grant_map[ret["grant_id"]] = data["grant_id"]
                    if ret.get("hash_carrinho") and data.get("hash_carrinho"):
                        hash_map[ret["hash_carrinho"]] = data["hash_carrinho"]
                    if metodo == "pdv_suspender_venda" and ret.get("id") and data.get("id"):
                        suspensa_map[int(ret["id"])] = int(data["id"])

                if nome_cen == "dinheiro_exato_vazio" and metodo == "pdv_finalizar_venda":
                    assert data["troco"] == "0.00"
                elif nome_cen == "dinheiro_com_troco" and metodo == "pdv_finalizar_venda":
                    assert data["troco"] == "50.00"
                elif nome_cen == "pix_qr_svg" and metodo == "pdv_gerar_pix_pdv":
                    assert data["qr_svg"].startswith("<svg ") and "</svg>" in data["qr_svg"]
                elif nome_cen == "remover_item_supervisor" and metodo == "pdv_remover_item":
                    assert data["itens"] == []
    finally:
        bridge._shutdown()


# ---------------------------------------------------------------------------
# 9 cenários críticos do r1
# ---------------------------------------------------------------------------

def test_01_dinheiro_vazio_valor_exato_e_menor_recusado(env_r1):
    bridge, _ = _make_bridge(env_r1)
    try:
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        chk1 = _ok(bridge.pdv_iniciar_checkout())["checkout_id"]
        res_ok = _ok(bridge.pdv_finalizar_venda({
            "checkout_id": chk1,
            "itens": [_item_cafe("1", "25.00")],
            "pagamentos": [{"forma": "Dinheiro", "valor": "25.00"}],
            "valor_recebido_dinheiro": None,
            "emitir_nfce": False,
            "imprimir": False,
        }))
        assert res_ok["troco"] == "0.00"

        for ruim in ("", "0", "19.99"):
            chk_bad = _ok(bridge.pdv_iniciar_checkout())["checkout_id"]
            _fail(bridge.pdv_finalizar_venda({
                "checkout_id": chk_bad,
                "itens": [_item_cafe("1", "25.00")],
                "pagamentos": [{"forma": "Dinheiro", "valor": "25.00"}],
                "valor_recebido_dinheiro": ruim,
                "emitir_nfce": False,
                "imprimir": False,
            }), "INVALID_INPUT")
    finally:
        bridge._shutdown()


def test_02_tef_pre_validacao_e_estorno_apos_aprovacao(env_r1):
    class _MpFake:
        def __init__(self):
            self.criadas = 0
            self.estornos = []

        def esta_configurado(self):
            return True

        def criar_intencao_pagamento(self, *a, **kw):
            self.criadas += 1
            return {"sucesso": True, "intent_id": "INT-R1-02"}

        def criar_intencao_point(self, **kw):
            self.criadas += 1
            return {"sucesso": True, "intent_id": "INT-R1-02"}

        def consultar_intencao_point(self, intent_id):
            return {"finalizado": True, "aprovado": True, "payment_id": "PAY-R1-02", "nsu": "NSU-02", "valor": 25.0}

        def cancelar_intencao_point(self, device_id, intent_id):
            return {"sucesso": True}

        def estornar_pagamento(self, payment_id, valor=None, **_kw):
            self.estornos.append(str(payment_id))
            return {"sucesso": True, "status": "refunded"}

    mp = _MpFake()
    bridge, win = _make_bridge(env_r1, mp_service=mp)
    try:
        _ok(bridge.login("vendedor1", SENHA_FORTE))
        chk = _ok(bridge.pdv_iniciar_checkout())["checkout_id"]

        # Pré-validação: Fiado sem cliente cadastrado falha antes de criar intenção TEF
        _fail(bridge.pdv_iniciar_tef_point(
            chk, "25.00", "credit_card", 1, 0.01, None,
            {"itens": [_item_cafe("1", "25.00")], "cliente": "Consumidor Final", "pagamentos": [{"forma": "Fiado", "valor": "25.00"}]},
        ), "INVALID_INPUT")
        # Estoque insuficiente também falha antes de cobrar
        _fail(bridge.pdv_iniciar_tef_point(
            chk, "25.00", "credit_card", 1, 0.01, None,
            {"itens": [_item_cafe("9999", "25.00")], "cliente": "Consumidor Final", "pagamentos": [{"forma": "Cartão Crédito", "valor": "25.00"}]},
        ), "INVALID_INPUT")
        # Desconto alto sem grant falha antes de cobrar
        _fail(bridge.pdv_iniciar_tef_point(
            chk, "15.00", "credit_card", 1, 0.01, None,
            {"itens": [_item_cafe("1", "25.00")], "desconto": "10.00", "tipo_desconto": "R$", "cliente": "Consumidor Final", "pagamentos": [{"forma": "Cartão Crédito", "valor": "15.00"}]},
        ), "PERMISSION_DENIED")
        assert mp.criadas == 0

        # Agora inicia TEF válido -> aprova na maquininha
        job = _ok(bridge.pdv_iniciar_tef_point(
            chk, "25.00", "credit_card", 1, 0.01, None,
            {"itens": [_item_cafe("1", "25.00")], "cliente": "Consumidor Final", "pagamentos": [{"forma": "Cartão Crédito", "valor": "25.00"}]},
        ))
        done = _esperar_job(win, job["job_id"])
        assert done["data"]["aprovado"] is True

        # Quebra pré-condição antes de gravar no banco (zera estoque) -> deve estornar TEF aprovado
        env_r1["db"].atualizar_produto(1, "Café Especial 500g", 0, 25.00, "Bebidas")
        _fail(bridge.pdv_finalizar_venda({
            "checkout_id": chk,
            "itens": [_item_cafe("1", "25.00")],
            "pagamentos": [{"forma": "Cartão Crédito", "valor": "25.00"}],
            "emitir_nfce": False,
            "imprimir": False,
        }), "INVALID_INPUT")
        assert mp.estornos == ["PAY-R1-02"]
    finally:
        bridge._shutdown()


def test_03_checkout_invalidado_apos_estorno_recusa_segundo_clique(env_r1):
    class _MpFake:
        def esta_configurado(self):
            return True

        def criar_intencao_point(self, **kw):
            return {"sucesso": True, "intent_id": "INT-R1-03"}

        def consultar_intencao_point(self, intent_id):
            return {"finalizado": True, "aprovado": True, "payment_id": "PAY-R1-03", "nsu": "NSU-03", "valor": 25.0}

        def cancelar_intencao_point(self, device_id, intent_id):
            return {"sucesso": True}

        def estornar_pagamento(self, payment_id, valor=None, **_kw):
            return {"sucesso": True}

    bridge, win = _make_bridge(env_r1, mp_service=_MpFake())
    try:
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        chk = _ok(bridge.pdv_iniciar_checkout())["checkout_id"]
        job = _ok(bridge.pdv_iniciar_tef_point(chk, "25.00", "credit_card", 1, 0.01))
        assert _esperar_job(win, job["job_id"])["data"]["aprovado"] is True

        env_r1["db"].atualizar_produto(1, "Café Especial 500g", 0, 25.00, "Bebidas")
        _fail(bridge.pdv_finalizar_venda({
            "checkout_id": chk,
            "itens": [_item_cafe("1", "25.00")],
            "pagamentos": [{"forma": "Cartão Crédito", "valor": "25.00"}],
            "emitir_nfce": False,
            "imprimir": False,
        }), "INVALID_INPUT")

        # Restaura estoque e tenta clicar de novo no mesmo checkout_id -> recusado!
        env_r1["db"].atualizar_produto(1, "Café Especial 500g", 50, 25.00, "Bebidas")
        err2 = _fail(bridge.pdv_finalizar_venda({
            "checkout_id": chk,
            "itens": [_item_cafe("1", "25.00")],
            "pagamentos": [{"forma": "Cartão Crédito", "valor": "25.00"}],
            "emitir_nfce": False,
            "imprimir": False,
        }), "INVALID_INPUT")
        assert "invalidado" in err2["message"].lower()
        _fail(bridge.pdv_iniciar_tef_point(chk, "25.00", "credit_card", 1, 0.01), "INVALID_INPUT")
    finally:
        bridge._shutdown()


def test_04_estorno_pendente_fallback_intent_id_outbox_e_alerta(env_r1):
    class _MpOscilante:
        def __init__(self):
            self.falhar_estorno = True

        def esta_configurado(self):
            return True

        def criar_intencao_point(self, **kw):
            return {"sucesso": True, "intent_id": "INT-PEND-04"}

        def consultar_intencao_point(self, intent_id):
            if self.falhar_estorno:
                # Sem payment_id inicial para testar fallback em intent_id
                return {"finalizado": True, "aprovado": True, "payment_id": "", "nsu": "NSU-PEND-04", "valor": 25.0}
            return {"finalizado": True, "aprovado": True, "payment_id": "PAY-RES-04", "nsu": "NSU-PEND-04", "valor": 25.0}

        def cancelar_intencao_point(self, device_id, intent_id):
            return {"sucesso": True}

        def estornar_pagamento(self, payment_id, valor=None, **_kw):
            if self.falhar_estorno:
                return {"sucesso": False, "erro": "Timeout HTTP 503"}
            return {"sucesso": True, "status": "refunded", "payment_id": payment_id}

    mp = _MpOscilante()
    outbox = OutboxService(
        env_r1["db"],
        connectivity_checker=lambda: True,
        mp_service_getter=lambda: mp,
    )
    bridge, win = _make_bridge(env_r1, mp_service=mp, outbox_service=outbox)
    try:
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        chk = _ok(bridge.pdv_iniciar_checkout())["checkout_id"]
        job = _ok(bridge.pdv_iniciar_tef_point(chk, "25.00", "credit_card", 1, 0.01))
        assert _esperar_job(win, job["job_id"])["data"]["aprovado"] is True

        env_r1["db"].atualizar_produto(1, "Café Especial 500g", 0, 25.00, "Bebidas")
        _fail(bridge.pdv_finalizar_venda({
            "checkout_id": chk,
            "itens": [_item_cafe("1", "25.00")],
            "pagamentos": [{"forma": "Cartão Crédito", "valor": "25.00"}],
            "emitir_nfce": False,
            "imprimir": False,
        }), "INVALID_INPUT")

        rows = env_r1["db"].conn.execute(
            "SELECT payment_id, status FROM pagamentos_mp WHERE status = 'estorno_pendente'"
        ).fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "INT-PEND-04"

        itens_out = [i for i in outbox.listar_itens(limit=20) if i["tipo"] == "mp_estorno_pendente"]
        assert len(itens_out) == 1

        # O EventDispatcher entrega os eventos por uma thread própria: espera a entrega em vez de ler na hora
        limite = time.monotonic() + 3.0
        ev_pend = []
        while not ev_pend and time.monotonic() < limite:
            ev_pend = [p for n, p in list(win.eventos) if n == "tef_estorno_pendente"]
            if not ev_pend:
                time.sleep(0.02)
        assert ev_pend and "Estorno pendente" in ev_pend[0]["mensagem"]

        alertas = _ok(bridge.get_alertas())
        assert len(alertas["estorno_pendente"]) == 1
        assert alertas["estorno_pendente_total"] >= 1

        # Reprocessa pela Outbox após recuperação do Mercado Pago
        mp.falhar_estorno = False
        stats = outbox.processar_pendentes(limit=10)
        assert stats["enviados"] >= 1
        alertas_pos = _ok(bridge.get_alertas())
        assert alertas_pos["estorno_pendente"] == []
        assert alertas_pos["estorno_pendente_total"] == 0
    finally:
        bridge._shutdown()


def test_05_concorrencia_checkout_id_duas_threads(env_r1, monkeypatch):
    entrou = threading.Event()
    liberar = threading.Event()
    impressoes = []
    emissoes = []

    class _PrinterFake:
        def imprimir_danfe_nfce(self, *a, **kw):
            impressoes.append(a)
            return True

        def print_text(self, *a, **kw):
            impressoes.append(a)
            return True

    class _FiscalFake:
        def emitir_pos_venda(self, *a, **kw):
            emissoes.append(a)
            return {"status": "autorizado"}

    orig_fin = env_r1["db"].registrar_venda_detalhada

    def _slow_fin(*a, **kw):
        entrou.set()
        liberar.wait(timeout=3.0)
        return orig_fin(*a, **kw)

    monkeypatch.setattr(env_r1["db"], "registrar_venda_detalhada", _slow_fin)

    bridge, _ = _make_bridge(env_r1, fiscal_service=_FiscalFake(), printer_factory=lambda: _PrinterFake())
    try:
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        chk = _ok(bridge.pdv_iniciar_checkout())["checkout_id"]
        payload = {
            "checkout_id": chk,
            "itens": [_item_cafe("1", "25.00")],
            "pagamentos": [{"forma": "Dinheiro", "valor": "25.00"}],
            "valor_recebido_dinheiro": "25.00",
            "emitir_nfce": True,
            "imprimir": True,
        }

        resultados = []
        def _run():
            resultados.append(bridge.pdv_finalizar_venda(dict(payload)))

        t1 = threading.Thread(target=_run)
        t1.start()
        assert entrou.wait(timeout=2.0)

        res_conc = bridge.pdv_finalizar_venda(dict(payload))
        _fail(res_conc, "CHECKOUT_IN_PROGRESS")

        liberar.set()
        t1.join(timeout=3.0)
        assert len(resultados) == 1
        d1 = _ok(resultados[0])
        assert d1["idempotente"] is False

        d_replay = _ok(bridge.pdv_finalizar_venda(dict(payload)))
        assert d_replay["idempotente"] is True

        qtd_vendas = env_r1["db"].conn.execute("SELECT COUNT(*) FROM vendas").fetchone()[0]
        assert qtd_vendas == 1
        assert len(impressoes) == 1
        assert len(emissoes) == 1
    finally:
        liberar.set()
        bridge._shutdown()


def test_06_logout_e_set_loja_limpam_sessao_e_bloqueiam_tef_ativo(env_r1):
    bridge, _ = _make_bridge(env_r1)
    try:
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        chk = _ok(bridge.pdv_iniciar_checkout())["checkout_id"]
        _ok(bridge.pdv_finalizar_venda({
            "checkout_id": chk,
            "itens": [_item_cafe("1", "25.00")],
            "pagamentos": [{"forma": "Dinheiro", "valor": "25.00"}],
            "emitir_nfce": False,
            "imprimir": False,
        }))
        _ok(bridge.pdv_reimprimir_ultimo_cupom())

        _ok(bridge.logout())
        _ok(bridge.login("caixa1", SENHA_FORTE))
        _fail(bridge.pdv_reimprimir_ultimo_cupom(), "INVALID_INPUT")
        _fail(bridge.pdv_finalizar_venda({
            "checkout_id": chk,
            "itens": [_item_cafe("1", "25.00")],
            "pagamentos": [{"forma": "Dinheiro", "valor": "25.00"}],
            "emitir_nfce": False,
            "imprimir": False,
        }), "INVALID_INPUT")

        # Simula TEF ativo e valida bloqueio de set_loja_ativa
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        with bridge._pdv._lock:
            bridge._pdv._tef_ativos["job-fake"] = {"done": False, "checkout_id": "x"}
        _fail(bridge.set_loja_ativa(1), "TEF_ACTIVE")
        with bridge._pdv._lock:
            bridge._pdv._tef_ativos.clear()
        _ok(bridge.set_loja_ativa(1))
    finally:
        bridge._shutdown()


def test_07_tef_timeout_infinito_ignorado_e_reconciliacao_tardia(env_r1, monkeypatch):
    timeout_cfg = ["5"]
    orig_cfg = env_r1["db"].get_config_nota

    def _cfg_mock():
        d = dict(orig_cfg() or {})
        d["tef_timeout_seconds"] = timeout_cfg[0]
        return d

    monkeypatch.setattr(env_r1["db"], "get_config_nota", _cfg_mock)
    tempo = [1000.0]

    class _MpTimeoutTardio:
        def __init__(self):
            self.consultas = 0
            self.estornos = []

        def esta_configurado(self):
            return True

        def criar_intencao_point(self, **kw):
            return {"sucesso": True, "intent_id": "INT-TO-07"}

        def cancelar_intencao_point(self, device_id, intent_id):
            return {"sucesso": False, "erro": "Falha de rede no cancelamento"}

        def consultar_intencao_point(self, intent_id):
            self.consultas += 1
            if self.consultas == 1:
                tempo[0] += 10.0  # estoura timeout configurado (5s), ignorando Infinity do JS
                return {"finalizado": False}
            return {"finalizado": True, "aprovado": True, "payment_id": "PAY-TARDIO-07", "nsu": "NSU-07", "valor": 25.0}

        def estornar_pagamento(self, payment_id, valor=None, **_kw):
            self.estornos.append(str(payment_id))
            return {"sucesso": True}

    mp = _MpTimeoutTardio()
    bridge, win = _make_bridge(env_r1, mp_service=mp)
    bridge._session._clock = lambda: tempo[0]
    try:
        assert math.isfinite(bridge._pdv._timeout_tef_config())
        assert bridge._pdv._timeout_tef_config() == 5.0
        timeout_cfg[0] = "99999"
        assert bridge._pdv._timeout_tef_config() == 180.0
        timeout_cfg[0] = "inf"
        assert bridge._pdv._timeout_tef_config() == 120.0
        timeout_cfg[0] = "5"

        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        chk = _ok(bridge.pdv_iniciar_checkout())["checkout_id"]
        job = _ok(bridge.pdv_iniciar_tef_point(chk, "25.00", "credit_card", 1, 0.001, float("inf")))
        done = _esperar_job(win, job["job_id"], timeout=5.0)
        assert done["data"]["aprovado"] is False
        assert done["data"]["cancelado"] is True
        assert done["data"]["estornado_tardio"] is True
        assert mp.estornos == ["PAY-TARDIO-07"]
    finally:
        bridge._shutdown()


def test_08_pdv_remover_item_exige_supervisor_e_isenta_gerente(env_r1):
    bridge, _ = _make_bridge(env_r1)
    try:
        itens = [_item_cafe("1", "25.00")]
        _ok(bridge.login("caixa1", SENHA_FORTE))
        hash_c = _ok(bridge.pdv_calcular_totais(itens))["hash_carrinho"]

        _fail(bridge.pdv_remover_item(itens, 0, None, None), "PERMISSION_DENIED")

        # Grant de outra quantidade é recusado
        gid_errado = _ok(bridge.autorizar_supervisor(
            "gerente1", SENHA_FORTE, "remover_item",
            {"checkout_ou_hash": hash_c, "item_id": 1, "qtd": "9.000"},
        ))["grant_id"]
        _fail(bridge.pdv_remover_item(itens, 0, gid_errado, None), "PERMISSION_DENIED")

        # Grant válido consome e remove
        gid_ok = _ok(bridge.autorizar_supervisor(
            "gerente1", SENHA_FORTE, "remover_item",
            {"checkout_ou_hash": hash_c, "item_id": 1, "qtd": "1.000"},
        ))["grant_id"]
        res_rem = _ok(bridge.pdv_remover_item(itens, 0, gid_ok, None))
        assert res_rem["itens"] == []

        # Perfil gerente é isento
        _ok(bridge.login("gerente1", SENHA_FORTE))
        res_ger = _ok(bridge.pdv_remover_item(itens, 0, None, None))
        assert res_ger["itens"] == []
    finally:
        bridge._shutdown()


def test_09_nome_produto_xss_preservado_como_texto_literal(env_r1):
    nome_xss = '<img src=x onerror="window.__xss=1"> Produto Teste'
    env_r1["db"].adicionar_produto(nome_xss, 10, 15.00, categoria="Geral", codigo_barras="7890999", preco_compra=7.00)
    prods = env_r1["db"].listar_produtos()
    pid_xss = int(prods[prods["nome"] == nome_xss].iloc[0]["id"])

    bridge, _ = _make_bridge(env_r1)
    try:
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        busca = _ok(bridge.pdv_buscar_produtos("7890999"))
        assert busca["itens"][0]["nome"] == nome_xss

        item_xss = {
            "id": pid_xss,
            "type": "produto",
            "nome": nome_xss,
            "qtd": "1",
            "preco": "15.00",
            "preco_original": "15.00",
            "preco_compra": "7.00",
        }
        tot = _ok(bridge.pdv_calcular_totais([item_xss]))
        assert tot["total"] == "15.00"
        chk = _ok(bridge.pdv_iniciar_checkout())["checkout_id"]
        fin = _ok(bridge.pdv_finalizar_venda({
            "checkout_id": chk,
            "itens": [item_xss],
            "pagamentos": [{"forma": "Dinheiro", "valor": "15.00"}],
            "emitir_nfce": False,
            "imprimir": False,
        }))
        assert "<img src=x" in fin["cupom_texto"]
    finally:
        bridge._shutdown()
