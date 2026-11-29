# -*- coding: utf-8 -*-
"""
Commit 3 — TEF no pagamento Misto (ponte real + MP Point mockado, sem rede).

Regras: no máximo 1 parcela de cartão no Misto; valor/tipo do TEF = parcela; finalizar exige TEF
aprovado do mesmo checkout; recusa/cancelamento não gravam e o checkout segue reutilizável;
falha pós-TEF estorna (etapas estornado + invalidado). Cartão puro/Misto sem cartão não mudam.
"""
from __future__ import annotations

import json
import time
import urllib.request

import pytest

from bridge import EstokeBridge
from database import Database

ADMIN_LOGIN = "admincentral"
ADMIN_SENHA = "admin9438"
MSG_UMA_PARCELA = "O pagamento misto aceita só uma parcela de cartão por venda."


@pytest.fixture(autouse=True)
def _bloquear_urlopen(monkeypatch):
    def _bloqueado(*_a, **_k):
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


class _Win:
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
    """Point mockada: ``modo`` = aprovado | recusado | cancelado (mutável entre tentativas)."""

    def __init__(self, modo="aprovado"):
        self.modo = modo
        self.estornos: list[str] = []
        self.criadas = 0

    def esta_configurado(self):
        return True

    def criar_intencao_point(self, **kw):
        self.criadas += 1
        return {"sucesso": True, "intent_id": f"INT-M{self.criadas}", "device_id": kw["device_id"]}

    def consultar_intencao_point(self, intent_id):
        base = {"sucesso": True, "intent_id": intent_id, "finalizado": True}
        if self.modo == "aprovado":
            return {**base, "aprovado": True, "payment_id": f"PAY-{intent_id}", "nsu": f"NSU-{intent_id}"}
        return {**base, "aprovado": False, "cancelado": self.modo == "cancelado", "erro": "Recusado pela maquininha."}

    def cancelar_intencao_point(self, device_id, intent_id):
        return {"sucesso": True, "cancelado": True}

    def estornar_pagamento(self, payment_id, valor=None, idempotency_key=None):
        self.estornos.append(payment_id)
        return {"sucesso": True, "payment_id": payment_id}


@pytest.fixture
def ponte(db):
    db.abrir_caixa(100.0, "Caixa misto", usuario_id=1, loja_id=1)
    db.adicionar_produto("Café Misto", 20, 25.00, categoria="Bebidas", codigo_barras="7890202", preco_compra=12.00)
    db.salvar_config_nota({"mp_point_device_id": "PAX_MISTO"})
    prods = db.listar_produtos()
    pid = int(prods[prods["nome"] == "Café Misto"].iloc[0]["id"])
    item = {"id": pid, "type": "produto", "nome": "Café Misto", "qtd": "2", "preco": "25.00",
            "preco_original": "25.00", "preco_compra": "12.00"}
    criadas: list[EstokeBridge] = []

    def _fazer(mp):
        win = _Win()
        b = EstokeBridge(db=db, update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")), mp_service=mp)
        b._bind_window(win)
        criadas.append(b)
        assert b.login(ADMIN_LOGIN, ADMIN_SENHA)["ok"] is True
        return b, win

    yield _fazer, item
    for b in criadas:
        b._shutdown()


def _misto(cartao="Cartão Crédito", v_din="20.00", v_cartao="30.00"):
    return [{"forma": "Dinheiro", "valor": v_din}, {"forma": cartao, "valor": v_cartao}]


def _final(cid, item, pagamentos):
    return {"checkout_id": cid, "itens": [item], "pagamentos": pagamentos}


def _vendas(db):
    return db.conn.execute("SELECT COUNT(*) FROM vendas").fetchone()[0]


def _etapas(db, cid):
    return [r[0] for r in db.conn.execute("SELECT etapa FROM checkout_diario WHERE checkout_id = ? ORDER BY id", (cid,))]


def _tef(b, cid, item, pagamentos, valor="30.00", tipo="credit_card"):
    return b.pdv_iniciar_tef_point(
        cid, valor, tipo, 1, poll_interval=0.02, dados_venda={"itens": [item], "pagamentos": pagamentos}
    )


def test_misto_aprovado_grava_venda_com_as_duas_parcelas(db, ponte):
    fazer, item = ponte
    b, win = fazer(_MPPoint())
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    pg = _misto()
    job = _tef(b, cid, item, pg)["data"]["job_id"]
    assert _esperar_job(win, job)["data"]["aprovado"] is True
    res = b.pdv_finalizar_venda(_final(cid, item, pg))
    assert res["ok"] is True, res
    assert res["data"]["tef_integrado"] is True and res["data"]["total"] == "50.00"
    linha = db.conn.execute("SELECT valor_dinheiro, valor_cartao_credito FROM vendas").fetchone()
    assert (float(linha[0]), float(linha[1])) == (20.0, 30.0)
    assert _etapas(db, cid)[-1] == "gravado"


def test_duas_parcelas_de_cartao_no_misto_dao_erro(db, ponte):
    fazer, item = ponte
    b, _win = fazer(_MPPoint())
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    pg = [{"forma": "Cartão Débito", "valor": "20.00"}, {"forma": "Cartão Crédito", "valor": "30.00"}]
    res = _tef(b, cid, item, pg)
    assert res["ok"] is False and MSG_UMA_PARCELA in res["error"]["message"]
    res_f = b.pdv_finalizar_venda(_final(cid, item, pg))
    assert res_f["ok"] is False and MSG_UMA_PARCELA in res_f["error"]["message"]
    assert _vendas(db) == 0


def test_valor_do_tef_diferente_da_parcela_e_tipo_divergente_dao_erro(db, ponte):
    fazer, item = ponte
    mp = _MPPoint()
    b, _win = fazer(mp)
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    pg = _misto()
    res = _tef(b, cid, item, pg, valor="50.00")
    assert res["ok"] is False and "igual à parcela de cartão" in res["error"]["message"]
    res_t = _tef(b, cid, item, pg, tipo="debit_card")
    assert res_t["ok"] is False and "não corresponde" in res_t["error"]["message"]
    assert mp.criadas == 0 and _vendas(db) == 0


def test_finalizar_misto_com_cartao_sem_tef_aprovado_nao_grava(db, ponte):
    fazer, item = ponte
    mp = _MPPoint()
    b, _win = fazer(mp)
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    res = b.pdv_finalizar_venda(_final(cid, item, _misto()))
    assert res["ok"] is False and "aprove na maquininha" in res["error"]["message"]
    assert _vendas(db) == 0 and mp.estornos == []
    assert "estornado" not in _etapas(db, cid) and "invalidado" not in _etapas(db, cid)


def test_misto_sem_cartao_continua_sem_tef(db, ponte):
    fazer, item = ponte
    b, _win = fazer(_MPPoint())
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    pg = [{"forma": "Dinheiro", "valor": "20.00"}, {"forma": "PIX", "valor": "30.00"}]
    res = b.pdv_finalizar_venda(_final(cid, item, pg))
    assert res["ok"] is True, res
    assert res["data"]["tef_integrado"] is False and _vendas(db) == 1


@pytest.mark.parametrize("modo", ["recusado", "cancelado"])
def test_recusa_e_cancelamento_nao_gravam_e_checkout_reutilizavel(db, ponte, modo):
    fazer, item = ponte
    mp = _MPPoint(modo)
    b, win = fazer(mp)
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    pg = _misto()
    job = _tef(b, cid, item, pg)["data"]["job_id"]
    assert _esperar_job(win, job)["data"]["aprovado"] is False
    assert _vendas(db) == 0 and "tef_recusado" in _etapas(db, cid)
    assert "invalidado" not in _etapas(db, cid)
    res_f = b.pdv_finalizar_venda(_final(cid, item, pg))
    assert res_f["ok"] is False and _vendas(db) == 0

    mp.modo = "aprovado"  # segunda tentativa no MESMO checkout
    job2 = _tef(b, cid, item, pg)["data"]["job_id"]
    assert _esperar_job(win, job2)["data"]["aprovado"] is True
    res = b.pdv_finalizar_venda(_final(cid, item, pg))
    assert res["ok"] is True, res
    assert _vendas(db) == 1


def test_falha_pos_tef_estorna_e_grava_estornado_e_invalidado(db, ponte, monkeypatch):
    fazer, item = ponte
    mp = _MPPoint()
    b, win = fazer(mp)
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    pg = _misto()
    job = _tef(b, cid, item, pg)["data"]["job_id"]
    assert _esperar_job(win, job)["data"]["aprovado"] is True
    monkeypatch.setattr(db, "registrar_venda_detalhada", lambda *a, **kw: (False, "database locked"))
    res = b.pdv_finalizar_venda(_final(cid, item, pg))
    assert res["ok"] is False
    et = _etapas(db, cid)
    assert et[-2:] == ["estornado", "invalidado"] and "gravado" not in et
    assert len(mp.estornos) == 1 and _vendas(db) == 0


def test_misto_com_cartao_sem_point_grava_manual(db, ponte):
    """Sem device_id da Point: Misto com cartão grava manual (sem TEF), inclusive 2 parcelas de cartão."""
    fazer, item = ponte
    db.salvar_config_nota({"mp_point_device_id": ""})  # loja sem maquininha integrada
    mp = _MPPoint()
    b, _win = fazer(mp)
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    res = b.pdv_finalizar_venda(_final(cid, item, _misto()))
    assert res["ok"] is True, res
    assert _vendas(db) == 1 and mp.criadas == 0 and mp.estornos == []
    cid2 = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    dois = [{"forma": "Cartão Débito", "valor": "20.00"}, {"forma": "Cartão Crédito", "valor": "30.00"}]
    assert b.pdv_finalizar_venda(_final(cid2, item, dois))["ok"] is True
    assert _vendas(db) == 2


def test_misto_com_cartao_point_configurada_sem_tef_e_recusado(db, ponte):
    """Com Point configurada (device_id + MP) o Misto com cartão sem TEF aprovado é recusado."""
    fazer, item = ponte
    b, _win = fazer(_MPPoint())
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    res = b.pdv_finalizar_venda(_final(cid, item, _misto()))
    assert res["ok"] is False and "aprove na maquininha" in res["error"]["message"]
    assert _vendas(db) == 0


def test_d8_misto_com_point_desligada_pelo_operador_grava_manual(db, ponte):
    """D8: com a Point configurada, o interruptor "usar Point" desligado grava a parcela de cartão manual."""
    fazer, item = ponte
    mp = _MPPoint()
    b, _win = fazer(mp)
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    payload = {**_final(cid, item, _misto()), "usar_point": False}
    res = b.pdv_finalizar_venda(payload)
    assert res["ok"] is True, res
    assert _vendas(db) == 1


@pytest.mark.parametrize("valor", [None, "false", 0, "nao"])
def test_d8_so_o_booleano_false_desliga_a_point(db, ponte, valor):
    """Qualquer valor que não seja o booleano False mantém a exigência de TEF no Misto com Point."""
    fazer, item = ponte
    b, _win = fazer(_MPPoint())
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    payload = {**_final(cid, item, _misto()), "usar_point": valor}
    res = b.pdv_finalizar_venda(payload)
    assert res["ok"] is False and "aprove na maquininha" in res["error"]["message"]
    assert _vendas(db) == 0
