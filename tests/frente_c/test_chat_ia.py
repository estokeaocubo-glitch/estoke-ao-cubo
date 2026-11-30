# -*- coding: utf-8 -*-
"""Tela Chat IA (chat_ai, chave chat_ia): conversa com o ai_module em job, cancelamento e aviso ao dashboard."""
from __future__ import annotations

import logging
import threading
import time

import pytest

from tests.frente_c.conftest import falha, logar_perfil, ok

PNG = bytes.fromhex("89504e470d0a1a0a")


class IaFalsa:
    """Substitui o ExpensePredictor: nada de Gemini nem rede."""

    resposta = "Você vendeu R$ 100,00 hoje."
    espera: threading.Event | None = None
    erro: Exception | None = None
    chamadas: list = []

    def __init__(self, db):
        self.db = db

    def process_query(self, pergunta, imagem_path=None):
        IaFalsa.chamadas.append((pergunta, imagem_path))
        if IaFalsa.espera is not None:
            IaFalsa.espera.wait(5)
        if IaFalsa.erro is not None:
            raise IaFalsa.erro
        return IaFalsa.resposta


@pytest.fixture(autouse=True)
def ia_falsa(monkeypatch):
    import ai_module

    IaFalsa.resposta = "Você vendeu R$ 100,00 hoje."
    IaFalsa.espera = None
    IaFalsa.erro = None
    IaFalsa.chamadas = []
    monkeypatch.setattr(ai_module, "ExpensePredictor", IaFalsa)


@pytest.fixture
def eventos(admin):
    colhidos: list[tuple[str, dict]] = []
    original = admin._events.emit

    def coletor(evento, payload=None):
        colhidos.append((evento, payload))
        return original(evento, payload)

    admin._events.emit = coletor
    return colhidos


def esperar(eventos, nome, timeout=5.0):
    fim = time.monotonic() + timeout
    while time.monotonic() < fim:
        for ev, payload in eventos:
            if ev == nome:
                return payload
        time.sleep(0.02)
    raise AssertionError(f"Evento {nome} não chegou: {eventos}")


def test_exige_login(bridge):
    falha(bridge.chat_ia_enviar({"pergunta": "oi"}), "NOT_AUTHENTICATED")
    falha(bridge.chat_ia_cancelar("x"), "NOT_AUTHENTICATED")


def test_caixa_sem_chave_recusado_e_vendedor_passa(bridge, isolated_db):
    logar_perfil(bridge, isolated_db, "caixa")
    falha(bridge.chat_ia_enviar({"pergunta": "oi"}), "PERMISSION_DENIED")
    falha(bridge.chat_ia_cancelar("x"), "PERMISSION_DENIED")
    bridge.logout()
    logar_perfil(bridge, isolated_db, "vendedor", login="vend_chat")
    ok(bridge.chat_ia_enviar({"pergunta": "oi"}))


def test_resposta_chega_por_evento_job_done(admin, eventos):
    job = ok(admin.chat_ia_enviar({"pergunta": "Quanto vendi hoje?"}))["job_id"]
    pronto = esperar(eventos, "job_done")
    assert pronto["job_id"] == job and pronto["nome"] == "chat_ia" and pronto["ok"] is True
    assert pronto["data"] == {"resposta": "Você vendeu R$ 100,00 hoje.", "atualizou": False}
    assert IaFalsa.chamadas == [("Quanto vendi hoje?", None)]
    assert not [e for e, _ in eventos if e == "dashboard:tick"]


def test_acao_no_banco_avisa_o_dashboard(admin, eventos):
    IaFalsa.resposta = "✅ Gasto de R$ 50,00 registrado em Material."
    ok(admin.chat_ia_enviar({"pergunta": "Registre um gasto de 50 em Material"}))
    pronto = esperar(eventos, "job_done")
    assert pronto["data"]["atualizou"] is True
    assert esperar(eventos, "dashboard:tick") == {"origem": "chat_ia"}  # o evento que o dashboard já escuta


def test_validacoes(admin):
    assert falha(admin.chat_ia_enviar({"pergunta": "   "}), "INVALID_INPUT")["message"] == "Digite uma pergunta ou comando."
    assert "no máximo" in falha(admin.chat_ia_enviar({"pergunta": "x" * 2001}), "INVALID_INPUT")["message"]
    falha(admin.chat_ia_enviar("oi"), "INVALID_INPUT")
    falha(admin.chat_ia_enviar({"pergunta": 123}), "INVALID_INPUT")
    assert IaFalsa.chamadas == []


def test_imagem_so_por_identificador(admin, eventos, tmp_path):
    img = tmp_path / "foto.png"
    img.write_bytes(PNG)
    assert falha(admin.chat_ia_enviar({"pergunta": "Adicione produto Tinta", "imagem": str(img)}), "PERMISSION_DENIED")["message"].startswith("Seleção de arquivo inválida")
    txt = tmp_path / "x.txt"
    txt.write_text("oi")
    ident_txt = admin._arquivos()._emitir(str(txt), "arquivo")["id"]
    assert "Anexe uma imagem" in falha(admin.chat_ia_enviar({"pergunta": "oi", "imagem": ident_txt}), "INVALID_INPUT")["message"]
    ident = admin._arquivos()._emitir(str(img), "arquivo")["id"]
    ok(admin.chat_ia_enviar({"pergunta": "Adicione produto Tinta", "imagem": ident}))
    esperar(eventos, "job_done")
    assert IaFalsa.chamadas == [("Adicione produto Tinta", str(img))]


def test_cancelamento_e_uma_pergunta_por_vez(admin, eventos):
    IaFalsa.espera = threading.Event()
    job = ok(admin.chat_ia_enviar({"pergunta": "Resumo do mês"}))["job_id"]
    assert "Aguarde a resposta anterior" in falha(admin.chat_ia_enviar({"pergunta": "outra"}), "INVALID_INPUT")["message"]
    assert ok(admin.chat_ia_cancelar("outro-job")) == {"cancelado": False}
    assert ok(admin.chat_ia_cancelar(job)) == {"cancelado": True}
    IaFalsa.espera.set()
    falhou = esperar(eventos, "job_failed")
    assert falhou["job_id"] == job and falhou["error"]["code"] == "JOB_CANCELLED"
    assert not [e for e, _ in eventos if e == "job_done"]
    # liberado: dá para perguntar de novo
    time.sleep(0.1)
    ok(admin.chat_ia_enviar({"pergunta": "Resumo do dia"}))
    esperar(eventos, "job_done")


def test_cancelar_depois_da_acao_avisa_que_ela_ocorreu(admin, eventos):
    IaFalsa.espera = threading.Event()
    IaFalsa.resposta = "✅ Venda registrada."
    job = ok(admin.chat_ia_enviar({"pergunta": "Venda 3 unidades de Tinta"}))["job_id"]
    ok(admin.chat_ia_cancelar(job))
    IaFalsa.espera.set()
    falhou = esperar(eventos, "job_failed")
    assert "já tinha sido concluída" in falhou["error"]["message"]
    assert esperar(eventos, "dashboard:tick")  # o banco mudou: o dashboard precisa saber


def test_erro_da_ia_nao_vaza_detalhe_nem_a_pergunta(admin, eventos, caplog):
    IaFalsa.erro = RuntimeError("falha com a chave SEGREDO-API-XYZ")
    caplog.set_level(logging.DEBUG)
    ok(admin.chat_ia_enviar({"pergunta": "Chave para ia: SEGREDO-API-XYZ"}))
    falhou = esperar(eventos, "job_failed")
    assert falhou["error"]["code"] == "AI_ERROR" and "SEGREDO" not in str(falhou)
    assert "SEGREDO" not in caplog.text
