# -*- coding: utf-8 -*-
"""
Commit 4 — robustez do TEF e do Misto (sem rede: MP/Point mockados, urlopen bloqueado).

1. Grant de desconto sobrevive a TEF recusado/cancelado no mesmo checkout e morre com a venda gravada.
2. Estorno idempotente: chave ``estorno:{payment_id}`` nos dois caminhos e consulta prévia (refunded).
3. Misto no front: debounce de 200 ms e descarte de resposta fora de sequência (teste estático de pdv.js).
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from bridge import EstokeBridge
from database import Database
from services.checkout_diario_service import chave_idempotencia_estorno
from services.outbox_service import OutboxService
from services.pdv_tef_service import PdvTefService

SENHA = "Senha@Forte2026"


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
            nome_raw, payload_raw = script.split(pref, 1)[1].rsplit(")", 1)[0].split(",", 1)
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
    def __init__(self, modo="recusado"):
        self.modo = modo
        self.criadas = 0

    def esta_configurado(self):
        return True

    def criar_intencao_point(self, **kw):
        self.criadas += 1
        return {"sucesso": True, "intent_id": f"INT-R{self.criadas}", "device_id": kw["device_id"]}

    def consultar_intencao_point(self, intent_id):
        base = {"sucesso": True, "intent_id": intent_id, "finalizado": True}
        if self.modo == "aprovado":
            return {**base, "aprovado": True, "payment_id": f"PAY-{intent_id}", "nsu": f"NSU-{intent_id}"}
        return {**base, "aprovado": False, "cancelado": self.modo == "cancelado", "erro": "Recusado pela maquininha."}

    def cancelar_intencao_point(self, device_id, intent_id):
        return {"sucesso": True, "cancelado": True}

    def estornar_pagamento(self, payment_id, valor=None, idempotency_key=None):
        return {"sucesso": True, "payment_id": payment_id}


# ------------------------------------------------------------------ 1. grant de desconto
@pytest.fixture
def cenario(db):
    db.abrir_caixa(100.0, "Caixa grant", usuario_id=1, loja_id=1)
    db.adicionar_produto("Café Grant", 50, 25.00, categoria="Bebidas", codigo_barras="7890303", preco_compra=12.00)
    assert db.adicionar_usuario("Vend Rob", "vend_rob", SENHA, perfil="vendedor", loja_id=1)[0]
    assert db.adicionar_usuario("Ger Rob", "ger_rob", SENHA, perfil="gerente", loja_id=1)[0]
    db.salvar_config_nota({"mp_point_device_id": "PAX_ROB", "desconto_max_sem_senha": 10.0})
    prods = db.listar_produtos()
    pid = int(prods[prods["nome"] == "Café Grant"].iloc[0]["id"])

    def _item(qtd):
        return {"id": pid, "type": "produto", "nome": "Café Grant", "qtd": qtd, "preco": "25.00",
                "preco_original": "25.00", "preco_compra": "12.00"}

    criadas: list[EstokeBridge] = []

    def _fazer(mp):
        win = _Win()
        b = EstokeBridge(db=db, update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")), mp_service=mp)
        b._bind_window(win)
        criadas.append(b)
        assert b.login("vend_rob", SENHA)["ok"] is True
        return b, win

    yield _fazer, _item
    for b in criadas:
        b._shutdown()


def _dados(itens, pagamentos, grant_id=None):
    d = {"itens": itens, "desconto": "20.00", "tipo_desconto": "R$", "pagamentos": pagamentos}
    if grant_id:
        d["grant_desconto_id"] = grant_id
    return d


def _misto():
    return [{"forma": "Dinheiro", "valor": "50.00"}, {"forma": "Cartão Crédito", "valor": "30.00"}]


def _grant(b, itens):
    tot = b.pdv_calcular_totais(itens, "20.00", "R$")["data"]
    return b.autorizar_supervisor(
        "ger_rob", SENHA, "desconto",
        {"hash_carrinho": tot["hash_carrinho"], "subtotal": tot["subtotal"], "desconto": tot["desconto_total"]},
    )["data"]["grant_id"]


def _tef(b, cid, dados):
    return b.pdv_iniciar_tef_point(cid, "30.00", "credit_card", 1, poll_interval=0.02, dados_venda=dados)


@pytest.mark.parametrize("modo", ["recusado", "cancelado"])
def test_grant_sobrevive_a_tef_recusado_ou_cancelado_e_finaliza(db, cenario, modo):
    fazer, item = cenario
    mp = _MPPoint(modo)
    b, win = fazer(mp)
    itens = [item("4")]  # R$ 100,00 com R$ 20,00 de desconto
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    gid = _grant(b, itens)
    job = _tef(b, cid, _dados(itens, _misto(), gid))["data"]["job_id"]
    assert _esperar_job(win, job)["data"]["aprovado"] is False
    # Nova tentativa no mesmo checkout SEM grant_id e sem supervisor de novo
    mp.modo = "aprovado"
    res = _tef(b, cid, _dados(itens, _misto()))
    assert res["ok"] is True, res
    assert _esperar_job(win, res["data"]["job_id"])["data"]["aprovado"] is True
    fin = b.pdv_finalizar_venda({"checkout_id": cid, **_dados(itens, _misto())})
    assert fin["ok"] is True, fin
    assert db.conn.execute("SELECT COUNT(*) FROM vendas").fetchone()[0] >= 1


def test_carrinho_alterado_apos_recusa_continua_negado(db, cenario):
    fazer, item = cenario
    b, win = fazer(_MPPoint("recusado"))
    itens = [item("4")]
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    gid = _grant(b, itens)
    assert _esperar_job(win, _tef(b, cid, _dados(itens, _misto(), gid))["data"]["job_id"])["data"]["aprovado"] is False
    alterados = [item("5")]
    pg = [{"forma": "Dinheiro", "valor": "75.00"}, {"forma": "Cartão Crédito", "valor": "30.00"}]
    res = _tef(b, cid, _dados(alterados, pg))
    assert res["ok"] is False and res["error"]["code"] == "PERMISSION_DENIED"
    fin = b.pdv_finalizar_venda({"checkout_id": cid, **_dados(alterados, pg)})
    assert fin["ok"] is False and fin["error"]["code"] == "PERMISSION_DENIED"


def test_grant_nao_autoriza_outro_checkout_apos_gravado(db, cenario):
    fazer, item = cenario
    b, win = fazer(_MPPoint("aprovado"))
    itens = [item("4")]
    cid = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    gid = _grant(b, itens)
    assert _esperar_job(win, _tef(b, cid, _dados(itens, _misto(), gid))["data"]["job_id"])["data"]["aprovado"] is True
    assert b.pdv_finalizar_venda({"checkout_id": cid, **_dados(itens, _misto())})["ok"] is True
    cid2 = b.pdv_iniciar_checkout()["data"]["checkout_id"]
    res = _tef(b, cid2, _dados(itens, _misto()))  # sem grant próprio
    assert res["ok"] is False and res["error"]["code"] == "PERMISSION_DENIED"
    res2 = _tef(b, cid2, _dados(itens, _misto(), gid))  # grant já consumido
    assert res2["ok"] is False and res2["error"]["code"] == "PERMISSION_DENIED"


# ------------------------------------------------------------------ 2. estorno idempotente
class _MPServidor:
    """Simula o MP: o estorno é aplicado no 'servidor'; ``perder_resposta`` faz a 1ª chamada falhar (timeout)."""

    def __init__(self, perder_resposta=False, consulta_falha=False):
        self.perder_resposta = perder_resposta
        self.consulta_falha = consulta_falha
        self.estornos_servidor: dict[str, int] = {}
        self.chaves: list[str] = []
        self.vistas: set[str] = set()
        self.consultas = 0

    def consultar_pagamento(self, payment_id):
        self.consultas += 1
        if self.consulta_falha:
            raise TimeoutError("consulta caiu")
        status = "refunded" if self.estornos_servidor.get(payment_id) else "approved"
        return {"sucesso": True, "payment_id": payment_id, "status": status}

    def estornar_pagamento(self, payment_id, valor=None, idempotency_key=None):
        self.chaves.append(str(idempotency_key))
        if idempotency_key not in self.vistas:  # o MP deduplica pela chave
            self.vistas.add(idempotency_key)
            self.estornos_servidor[payment_id] = self.estornos_servidor.get(payment_id, 0) + 1
        if self.perder_resposta:
            self.perder_resposta = False
            return {"sucesso": False, "payment_id": payment_id, "erro": "timeout"}
        return {"sucesso": True, "payment_id": payment_id}


def _payload_outbox(pid="PAY-1"):
    return {"transacao_id": "TX1", "payment_id": pid, "intent_id": "INT-1", "mp_key": pid, "nsu": "N1", "valor": 30.0}


def test_resposta_perdida_retentativa_consulta_e_nao_estorna_de_novo(db):
    mp = _MPServidor(perder_resposta=True)
    outbox = OutboxService(db, connectivity_checker=lambda: True, mp_service_getter=lambda: mp)
    ok1, _msg, _ = outbox._handle_mp_estorno_pendente(_payload_outbox())
    assert ok1 is False and mp.estornos_servidor["PAY-1"] == 1
    ok2, _msg2, _ = outbox._handle_mp_estorno_pendente(_payload_outbox())
    assert ok2 is True
    assert mp.estornos_servidor["PAY-1"] == 1  # exatamente 1 estorno no servidor
    assert len(mp.chaves) == 1  # a retentativa nem chamou estornar_pagamento
    status = db.conn.execute("SELECT status FROM pagamentos_mp WHERE payment_id = 'PAY-1'").fetchone()
    assert status and status[0] == "refunded"


def test_chave_igual_nos_dois_caminhos(db):
    mp_outbox = _MPServidor()
    outbox = OutboxService(db, connectivity_checker=lambda: True, mp_service_getter=lambda: mp_outbox)
    outbox._handle_mp_estorno_pendente(_payload_outbox("PAY-7"))
    mp_tef = _MPServidor()
    tef = PdvTefService(
        db, mp_service_getter=lambda: mp_tef, outbox_service_getter=lambda: outbox,
        emit=lambda *_a: None, lock=threading.RLock(),
    )
    tef.estornar_tef_aprovados([{"payment_id": "PAY-7", "valor": 30.0, "nsu": "N", "intent_id": "I"}], "TX9", "erro", 1, loja_id=1)
    assert mp_outbox.chaves == mp_tef.chaves == [chave_idempotencia_estorno("PAY-7")] == ["estorno:PAY-7"]


def test_consulta_falhando_estorna_com_a_mesma_chave(db):
    mp = _MPServidor(consulta_falha=True)
    outbox = OutboxService(db, connectivity_checker=lambda: True, mp_service_getter=lambda: mp)
    ok, _msg, _ = outbox._handle_mp_estorno_pendente(_payload_outbox("PAY-9"))
    assert ok is True and mp.chaves == ["estorno:PAY-9"] and mp.consultas == 1


# ------------------------------------------------------------------ 3. debounce do Misto (estático)
def test_pdv_js_misto_tem_debounce_200ms_e_descarte_por_sequencia():
    js = (Path(__file__).resolve().parent.parent / "web" / "js" / "pages" / "pdv.js").read_text(encoding="utf-8")
    assert re.search(r"MISTO_DEBOUNCE_MS\s*=\s*200\b", js)
    assert "setTimeout(executar, MISTO_DEBOUNCE_MS)" in js and "clearTimeout(stModal.mistoTimer)" in js
    assert "++stModal.mistoSeq" in js and "seq === stModal.mistoSeq" in js
    # a confirmação usa o cálculo imediato mais recente (não os totais velhos)
    assert re.search(r"resMisto\s*=\s*await calcularTotaisMisto\(stModal,\s*\{\s*imediato:\s*true\s*\}\)", js)


def test_confirmar_tem_trava_de_envio_na_entrada():
    """Clique duplo/F12/Enter: a trava liga na entrada de confirmar e desliga num finally (sem aviso falso de 'mudaram')."""
    fonte = (Path(__file__).resolve().parents[1] / "web" / "js" / "pages" / "pdv.js").read_text(encoding="utf-8")
    m = re.search(r"const confirmar = async \(\) => \{(.*?)\n  \};", fonte, re.S)
    assert m, "confirmar não encontrado"
    corpo = m.group(1)
    # guarda logo no início, antes de qualquer await
    assert corpo.strip().startswith("if (stModal.confirmando || stModal.enviando) return;")
    assert corpo.index("stModal.confirmando = true") < corpo.index("await confirmarInterno()")
    assert re.search(r"finally\s*\{\s*stModal\.confirmando = false", corpo)
    # botão desabilitado e com "Processando..." enquanto confirma
    assert "disabled: stModal.enviando || stModal.confirmando" in fonte


def test_modal_point_mostra_valor_cobrado_e_nao_o_total():
    """No Misto o modal da Point mostra a parcela de cartão cobrada, não o total da venda."""
    fonte = (Path(__file__).resolve().parents[1] / "web" / "js" / "pages" / "pdv.js").read_text(encoding="utf-8")
    assert "formatBRL(stModal.tefEstado.valor || totalStr)" in fonte
    assert "${stModal.tipoCartao} · ${formatBRL(totalStr)}" not in fonte
