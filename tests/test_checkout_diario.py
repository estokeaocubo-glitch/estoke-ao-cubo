# -*- coding: utf-8 -*-
"""
Commit 2 — diário de checkout (schema v12) e recuperação no boot.

Cobre: migração v11->v12 idempotente, CHECK de etapas, sequência de etapas no fluxo TEF real
(ponte), recuperação no boot (3 casos + dedup + processo atual intocado + consulta falhando) e
``BackgroundWorkers._start_bg`` apenas enfileirando. MP/Outbox sempre mockados; urlopen bloqueado.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import threading
import time
import types
import urllib.request

import pytest

import migrations
from bridge import EstokeBridge
from database import Database
from services import checkout_diario_service as cds
from services.checkout_diario_service import (
    PROCESSO_ID, CheckoutDiarioService, criar_handler_recuperacao, enfileirar_estorno_pendente,
)
from services.outbox_service import OutboxService
from services.pdv_tef_service import PdvTefService

ADMIN_LOGIN = "admincentral"
ADMIN_SENHA = "admin9438"
PROC_ANTIGO = "processo-anterior-0001"


@pytest.fixture(autouse=True)
def _bloquear_urlopen(monkeypatch):
    def _bloqueado(*_args, **_kwargs):
        raise AssertionError("Chamada HTTP real via urlopen proibida durante os testes!")

    monkeypatch.setattr(urllib.request, "urlopen", _bloqueado)


@pytest.fixture
def db(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    banco = Database()
    yield banco
    try:
        banco.close()
    except Exception:
        pass


def _etapas(db, cid):
    return [r[0] for r in db.conn.execute("SELECT etapa FROM checkout_diario WHERE checkout_id = ? ORDER BY id", (cid,))]


def _jobs_estorno(db):
    return db.conn.execute(
        "SELECT chave_idempotencia, payload FROM outbox WHERE tipo = 'mp_estorno_pendente' ORDER BY id"
    ).fetchall()


class _MPFalso:
    """MP mockado para a recuperação: sem rede."""

    def __init__(self, estado=None, falha_consulta=False):
        self.estado = estado or {}
        self.falha_consulta = falha_consulta
        self.cancelamentos: list[tuple[str, str]] = []

    def consultar_intencao_point(self, intent_id):
        if self.falha_consulta:
            return {"sucesso": False, "erro": "sem conexão"}
        return {"sucesso": True, "intent_id": intent_id, **self.estado}

    def cancelar_intencao_point(self, device_id, intent_id):
        self.cancelamentos.append((device_id, intent_id))
        return {"sucesso": True, "cancelado": True}


def _diario_antigo(db, cid, *etapas):
    """Grava linhas como se tivessem sido escritas por um processo anterior."""
    d = CheckoutDiarioService(db)
    for etapa, campos in etapas:
        assert d.registrar_etapa(cid, etapa, processo_id=PROC_ANTIGO, transacao_id="TX1", loja_id=1, **campos)


def _outbox(db):
    return OutboxService(db, connectivity_checker=lambda: True)


# ---------------------------------------------------------------------------
# Migração
# ---------------------------------------------------------------------------

def test_migracao_v11_para_v12_idempotente_e_check_etapa():
    conn = sqlite3.connect(":memory:")
    migrations.run_migrations(conn, [m for m in migrations.MIGRATIONS if m[0] <= 11])
    assert migrations.get_user_version(conn) == 11
    assert conn.execute("SELECT name FROM sqlite_master WHERE name = 'checkout_diario'").fetchone() is None

    assert migrations.run_migrations(conn) == 12
    assert migrations.run_migrations(conn) == 12  # segunda rodada sem erro
    migrations.migration_012_checkout_diario(conn.cursor())  # corpo também idempotente
    assert migrations.LATEST_SCHEMA_VERSION == 12

    indices = {r[1] for r in conn.execute("PRAGMA index_list(checkout_diario)")}
    assert {"idx_checkout_diario_checkout", "idx_checkout_diario_etapa"} <= indices

    conn.execute("INSERT INTO checkout_diario (checkout_id, etapa, processo_id, criado_em) VALUES ('c', 'criado', 'p', 'x')")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO checkout_diario (checkout_id, etapa, processo_id, criado_em) VALUES ('c', 'bogus', 'p', 'x')")


def test_registrar_etapa_nunca_levanta_e_valida_etapa(db):
    d = CheckoutDiarioService(db)
    assert d.registrar_etapa("c1", "etapa_inexistente") is False
    assert d.registrar_etapa("", "criado") is False
    db.conn.execute("DROP TABLE checkout_diario")
    assert d.registrar_etapa("c1", "criado") is False  # falha de SQL só loga


# ---------------------------------------------------------------------------
# Fluxo real pela ponte
# ---------------------------------------------------------------------------

class _WinMock:
    def __init__(self):
        self.eventos: list[tuple[str, dict]] = []

    def evaluate_js(self, script: str) -> None:
        pref = "window.__estokeEmit("
        if pref in script:
            miolo = script.split(pref, 1)[1].rsplit(")", 1)[0]
            nome_raw, payload_raw = miolo.split(",", 1)
            self.eventos.append((json.loads(nome_raw), json.loads(payload_raw)))


def _esperar_job(win, job_id, timeout=5.0):
    fim = time.monotonic() + timeout
    while time.monotonic() < fim:
        for ev, payload in list(win.eventos):
            if ev in ("job_done", "job_failed") and payload.get("job_id") == job_id:
                return payload
        time.sleep(0.02)
    raise AssertionError(f"Timeout aguardando job {job_id}")


class _MPPoint:
    def __init__(self, estorno_ok=True):
        self.estorno_ok = estorno_ok

    def esta_configurado(self):
        return True

    def criar_intencao_point(self, **kw):
        return {"sucesso": True, "intent_id": "INT-D1", "device_id": kw["device_id"]}

    def consultar_intencao_point(self, intent_id):
        return {"sucesso": True, "intent_id": intent_id, "finalizado": True, "aprovado": True, "payment_id": "PAY-D1", "nsu": "NSU-D1"}

    def cancelar_intencao_point(self, device_id, intent_id):
        return {"sucesso": True, "cancelado": True}

    def estornar_pagamento(self, payment_id, valor=None, idempotency_key=None):
        if self.estorno_ok:
            return {"sucesso": True, "payment_id": payment_id}
        return {"sucesso": False, "erro": "Gateway 504"}


@pytest.fixture
def ponte(db):
    db.abrir_caixa(100.0, "Caixa diário", usuario_id=1, loja_id=1)
    db.adicionar_produto("Café Diário", 20, 25.00, categoria="Bebidas", codigo_barras="7890101", preco_compra=12.00)
    db.salvar_config_nota({"mp_point_device_id": "PAX_DIARIO"})
    prods = db.listar_produtos()
    pid = int(prods[prods["nome"] == "Café Diário"].iloc[0]["id"])
    item = {"id": pid, "type": "produto", "nome": "Café Diário", "qtd": "2", "preco": "25.00",
            "preco_original": "25.00", "preco_compra": "12.00"}
    criadas: list[EstokeBridge] = []

    def _fazer(mp, outbox=None):
        win = _WinMock()
        kw = {"outbox_service": outbox} if outbox is not None else {}
        b = EstokeBridge(db=db, update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")), mp_service=mp, **kw)
        b._bind_window(win)
        criadas.append(b)
        assert b.login(ADMIN_LOGIN, ADMIN_SENHA)["ok"] is True
        return b, win

    yield _fazer, item
    for b in criadas:
        b._shutdown()


def test_fluxo_tef_aprovado_e_venda_gravada_sequencia_de_etapas(db, ponte):
    fazer, item = ponte
    b, win = fazer(_MPPoint())
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    job = b.pdv_iniciar_tef_point(cid, "50.00", "credit_card", 1, poll_interval=0.02,
                                  dados_venda={"itens": [item]})["data"]["job_id"]
    assert _esperar_job(win, job)["data"]["aprovado"] is True
    res = b.pdv_finalizar_venda({"checkout_id": cid, "itens": [item], "pagamentos": [{"forma": "Cartão Crédito", "valor": "50.00"}]})
    assert res["ok"] is True, res

    linhas = db.conn.execute(
        "SELECT etapa, intencao_id, payment_id, transacao_id, processo_id, detalhe FROM checkout_diario "
        "WHERE checkout_id = ? ORDER BY id", (cid,)
    ).fetchall()
    assert [l[0] for l in linhas] == [
        "criado", "pre_validado", "tef_iniciado", "tef_iniciado", "tef_aprovado", "pre_validado", "gravado",
    ]
    assert linhas[2][1] is None  # antes de criar a intenção
    assert linhas[3][1] == "INT-D1" and linhas[3][5] == "intencao_criada"
    assert linhas[4][1:3] == ("INT-D1", "PAY-D1")
    assert len({l[3] for l in linhas}) == 1 and linhas[0][3]  # transacao_id herdada em todas
    assert {l[4] for l in linhas} == {PROCESSO_ID}


def test_falha_de_banco_estorna_e_grava_estornado_e_invalidado(db, ponte, monkeypatch):
    fazer, item = ponte
    b, win = fazer(_MPPoint(estorno_ok=True))
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    job = b.pdv_iniciar_tef_point(cid, "50.00", "credit_card", 1, poll_interval=0.02)["data"]["job_id"]
    assert _esperar_job(win, job)["data"]["aprovado"] is True
    monkeypatch.setattr(db, "registrar_venda_detalhada", lambda *a, **kw: (False, "database locked"))
    res = b.pdv_finalizar_venda({"checkout_id": cid, "itens": [item], "pagamentos": [{"forma": "Cartão Crédito", "valor": "50.00"}]})
    assert res["ok"] is False
    et = _etapas(db, cid)
    assert et[-2:] == ["estornado", "invalidado"]
    assert "gravado" not in et


# ---------------------------------------------------------------------------
# Recuperação no boot
# ---------------------------------------------------------------------------

def test_boot_caso1_tef_aprovado_sem_gravado_enfileira_um_estorno(db):
    _diario_antigo(db, "C1", ("criado", {}), ("tef_iniciado", {"device_id": "D", "intencao_id": "I1"}),
                   ("tef_aprovado", {"intencao_id": "I1", "payment_id": "PAY-1", "valor": "50.00"}))
    ob = _outbox(db)
    ok, msg, perm = criar_handler_recuperacao(db, lambda: _MPFalso(), ob)({})
    assert (ok, perm) == (True, False), msg
    jobs = _jobs_estorno(db)
    assert [j[0] for j in jobs] == ["mp_estorno:PAY-1"]
    assert json.loads(jobs[0][1])["checkout_id"] == "C1"
    assert _etapas(db, "C1")[-1] == "invalidado"
    det = db.conn.execute("SELECT detalhe FROM checkout_diario WHERE checkout_id='C1' ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert det == "recuperacao_boot_estorno"
    # segunda execução (novo boot) não duplica nem reabre
    criar_handler_recuperacao(db, lambda: _MPFalso(), ob)({})
    assert len(_jobs_estorno(db)) == 1 and _etapas(db, "C1").count("invalidado") == 1


def test_boot_caso2_intencao_aberta_cancela_e_invalida(db):
    _diario_antigo(db, "C2", ("criado", {}), ("tef_iniciado", {"device_id": "D2"}),
                   ("tef_iniciado", {"device_id": "D2", "intencao_id": "I2"}))
    mp = _MPFalso({"finalizado": False, "state": "OPEN"})
    ok, msg, _ = criar_handler_recuperacao(db, lambda: mp, _outbox(db))({})
    assert ok, msg
    assert mp.cancelamentos == [("D2", "I2")]
    assert _etapas(db, "C2")[-1] == "invalidado"
    assert _jobs_estorno(db) == []


def test_boot_caso3_intencao_aprovada_enfileira_estorno(db):
    _diario_antigo(db, "C3", ("criado", {}), ("tef_iniciado", {"device_id": "D3", "intencao_id": "I3"}))
    mp = _MPFalso({"finalizado": True, "aprovado": True, "payment_id": "PAY-3", "valor": 30.0})
    ok, msg, _ = criar_handler_recuperacao(db, lambda: mp, _outbox(db))({})
    assert ok, msg
    assert [j[0] for j in _jobs_estorno(db)] == ["mp_estorno:PAY-3"]
    assert mp.cancelamentos == []
    et = _etapas(db, "C3")
    assert "tef_aprovado" in et and et[-1] == "invalidado"


def test_boot_intencao_finalizada_sem_aprovacao_grava_recusado_e_invalidado(db):
    _diario_antigo(db, "C4", ("criado", {}), ("tef_iniciado", {"device_id": "D", "intencao_id": "I4"}))
    mp = _MPFalso({"finalizado": True, "aprovado": False, "cancelado": True})
    ok, _, _ = criar_handler_recuperacao(db, lambda: mp, _outbox(db))({})
    assert ok and _etapas(db, "C4")[-2:] == ["tef_recusado", "invalidado"] and _jobs_estorno(db) == []


def test_boot_sem_intencao_e_abandonado(db):
    _diario_antigo(db, "C5", ("criado", {}), ("tef_iniciado", {"device_id": "D"}))
    _diario_antigo(db, "C6", ("criado", {}), ("pre_validado", {}))
    ok, _, _ = criar_handler_recuperacao(db, lambda: _MPFalso(), _outbox(db))({})
    assert ok
    det = lambda c: db.conn.execute("SELECT etapa, detalhe FROM checkout_diario WHERE checkout_id=? ORDER BY id DESC LIMIT 1", (c,)).fetchone()
    assert det("C5") == ("invalidado", "sem_intencao")
    assert det("C6") == ("invalidado", "abandonado")


def test_boot_ignora_gravado_e_checkouts_do_processo_atual(db):
    _diario_antigo(db, "G", ("criado", {}), ("tef_aprovado", {"payment_id": "PAY-G"}), ("gravado", {}))
    d = CheckoutDiarioService(db)
    d.registrar_etapa("VIVO", "criado")  # processo atual
    d.registrar_etapa("VIVO", "tef_aprovado", payment_id="PAY-VIVO", intencao_id="IV")
    mp = _MPFalso()
    ok, _, _ = criar_handler_recuperacao(db, lambda: mp, _outbox(db))({})
    assert ok
    assert _etapas(db, "G") == ["criado", "tef_aprovado", "gravado"]
    assert _etapas(db, "VIVO") == ["criado", "tef_aprovado"]
    assert _jobs_estorno(db) == [] and mp.cancelamentos == []


def test_boot_nao_estorna_venda_que_ja_foi_gravada_no_banco(db):
    """Crash entre a gravação da venda e a etapa 'gravado': reconcilia em vez de estornar."""
    _diario_antigo(db, "R", ("criado", {}), ("tef_aprovado", {"payment_id": "PAY-R"}))
    db.conn.execute(
        "INSERT INTO vendas (transacao_id, valor_total) "
        "VALUES ('TX1-1', 10)"
    )
    db.conn.commit()
    ok, _, _ = criar_handler_recuperacao(db, lambda: _MPFalso(), _outbox(db))({})
    assert ok and _jobs_estorno(db) == [] and _etapas(db, "R")[-1] == "gravado"


def test_boot_consulta_falhando_retenta_sem_gravar_invalidado(db):
    _diario_antigo(db, "CF", ("criado", {}), ("tef_iniciado", {"device_id": "D", "intencao_id": "IF"}))
    mp = _MPFalso(falha_consulta=True)
    ok, msg, permanente = criar_handler_recuperacao(db, lambda: mp, _outbox(db))({})
    assert ok is False and permanente is False and "IF" in msg
    assert _etapas(db, "CF") == ["criado", "tef_iniciado"]
    # exceção também vira falha temporária
    mp2 = types.SimpleNamespace(consultar_intencao_point=lambda _i: (_ for _ in ()).throw(ConnectionError("off")))
    ok2, _, perm2 = criar_handler_recuperacao(db, lambda: mp2, _outbox(db))({})
    assert ok2 is False and perm2 is False and _etapas(db, "CF") == ["criado", "tef_iniciado"]
    # Conexão volta: o item é concluído
    ok3, _, _ = criar_handler_recuperacao(db, lambda: _MPFalso({"finalizado": False}), _outbox(db))({})
    assert ok3 and _etapas(db, "CF")[-1] == "invalidado"


def test_boot_parcial_e_retentado_no_mesmo_processo(db):
    """Recuperação que trata só parte do checkout não pode esconder o resto da retentativa."""
    _diario_antigo(db, "PX", ("criado", {}), ("tef_iniciado", {"device_id": "D", "intencao_id": "IA"}),
                   ("tef_iniciado", {"device_id": "D", "intencao_id": "IB"}))
    estado = {"IB_falha": True}
    cancelados: list[tuple[str, str]] = []

    def _consultar(intencao_id):
        if intencao_id == "IB" and estado["IB_falha"]:
            return {"sucesso": False, "erro": "sem conexão"}
        return {"finalizado": False}

    def _cancelar(device_id, intencao_id):
        cancelados.append((device_id, intencao_id))
        return {"sucesso": True, "cancelado": True}

    mp = types.SimpleNamespace(consultar_intencao_point=_consultar, cancelar_intencao_point=_cancelar)
    ok, _, _ = criar_handler_recuperacao(db, lambda: mp, _outbox(db))({})
    assert ok is False and cancelados == [("D", "IA")]
    estado["IB_falha"] = False
    ok2, msg2, _ = criar_handler_recuperacao(db, lambda: mp, _outbox(db))({})
    assert ok2, msg2
    assert ("D", "IB") in cancelados and _etapas(db, "PX")[-1] == "invalidado"


def test_retentativa_pela_outbox_real_quando_consulta_falha(db):
    """O contrato (ok, msg, permanente) é respeitado pelo processar_pendentes da Outbox."""
    _diario_antigo(db, "OB", ("criado", {}), ("tef_iniciado", {"device_id": "D", "intencao_id": "IO"}))
    ob = _outbox(db)
    ob.register_handler("checkout_recuperacao", criar_handler_recuperacao(db, lambda: _MPFalso(falha_consulta=True), ob))
    ob.enfileirar("checkout_recuperacao", {}, chave_idempotencia="checkout_recuperacao:x", max_tentativas=8)
    st = ob.processar_pendentes()
    assert st["retentativas"] == 1 and st["enviados"] == 0
    assert db.conn.execute("SELECT status FROM outbox WHERE tipo='checkout_recuperacao'").fetchone()[0] == "falha_temporaria"


def test_dedup_estorno_caminho_normal_mais_boot_gera_um_unico_job(db, ponte, monkeypatch):
    fazer, item = ponte
    ob = _outbox(db)
    b, win = fazer(_MPPoint(estorno_ok=False), outbox=ob)
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    job = b.pdv_iniciar_tef_point(cid, "50.00", "credit_card", 1, poll_interval=0.02)["data"]["job_id"]
    assert _esperar_job(win, job)["data"]["aprovado"] is True
    monkeypatch.setattr(db, "registrar_venda_detalhada", lambda *a, **kw: (False, "database locked"))
    res = b.pdv_finalizar_venda({"checkout_id": cid, "itens": [item], "pagamentos": [{"forma": "Cartão Crédito", "valor": "50.00"}]})
    assert res["ok"] is False
    assert [j[0] for j in _jobs_estorno(db)] == ["mp_estorno:PAY-D1"]

    # Reinício: as linhas deste checkout passam a pertencer a "outro processo".
    db.conn.execute("UPDATE checkout_diario SET processo_id = ?", (PROC_ANTIGO,))
    db.conn.commit()
    ok, _, _ = criar_handler_recuperacao(db, lambda: _MPFalso(), ob)({})
    assert ok
    assert [j[0] for j in _jobs_estorno(db)] == ["mp_estorno:PAY-D1"]  # exatamente 1


def test_helper_enfileirar_estorno_chaves(db):
    ob = _outbox(db)
    enfileirar_estorno_pendente(ob, "P9", transacao_id="T")
    enfileirar_estorno_pendente(ob, "", transacao_id="T", intent_id="INT9", mp_key="INT9")
    assert [j[0] for j in _jobs_estorno(db)] == ["mp_estorno:P9", "mp_estorno:INT9"]


def test_outbox_estorno_concluido_grava_estornado_no_diario(db):
    _diario_antigo(db, "OK", ("criado", {}), ("tef_aprovado", {"payment_id": "PAY-OK", "valor": "10"}))
    mp = types.SimpleNamespace(estornar_pagamento=lambda **kw: {"sucesso": True})
    ob = OutboxService(db, connectivity_checker=lambda: True, mp_service_getter=lambda: mp)
    enfileirar_estorno_pendente(ob, "PAY-OK", transacao_id="TX1", mp_key="PAY-OK", valor=10.0, checkout_id="OK")
    assert ob.processar_pendentes()["enviados"] == 1
    assert _etapas(db, "OK")[-1] == "estornado"


# ---------------------------------------------------------------------------
# app_desktop: _start_bg só enfileira
# ---------------------------------------------------------------------------

def test_start_bg_apenas_enfileira_e_handler_roda_no_worker(db, monkeypatch):
    import app_desktop

    monkeypatch.setitem(sys.modules, "api_server", types.SimpleNamespace(api_disponivel=lambda: False))
    monkeypatch.setattr(db, "verificar_backup_diario", lambda: (True, "ok"))
    chamadas: list[str] = []
    monkeypatch.setattr(cds.CheckoutDiarioService, "recuperar", lambda self, *a, **k: chamadas.append("recuperar") or (True, "", False))

    w = app_desktop.BackgroundWorkers(db)
    assert "checkout_recuperacao" in w.outbox_service._handlers
    monkeypatch.setattr(w.outbox_service, "start_worker", lambda: threading.Thread())
    w._stop_event.set()  # encerra o loop do agendador de imediato
    w._start_bg()

    rows = db.conn.execute("SELECT tipo, chave_idempotencia, status FROM outbox WHERE tipo = 'checkout_recuperacao'").fetchall()
    assert rows == [("checkout_recuperacao", f"checkout_recuperacao:{PROCESSO_ID}", "pendente")]
    assert chamadas == []  # handler NÃO rodou na thread de boot
    w._start_bg()  # idempotente por processo
    assert db.conn.execute("SELECT COUNT(*) FROM outbox WHERE tipo = 'checkout_recuperacao'").fetchone()[0] == 1

    w.outbox_service.connectivity_checker = lambda: True
    assert w.outbox_service.processar_pendentes()["enviados"] == 1  # só o worker da Outbox executa
    assert chamadas == ["recuperar"]


def test_servico_sem_estado_extra():
    d = CheckoutDiarioService(object())
    assert set(vars(d)) == {"db"}
    assert set(vars(PdvTefService.__new__(PdvTefService))) == set()
