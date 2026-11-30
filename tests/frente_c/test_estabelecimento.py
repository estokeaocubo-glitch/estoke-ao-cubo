# -*- coding: utf-8 -*-
"""Tela Estabelecimento (estabelecimento_manager): tarefas operacionais por loja."""
from __future__ import annotations

import pytest

from tests.frente_c.conftest import falha, logar_perfil, ok

METODOS = (
    lambda b: b.estabelecimento_listar(),
    lambda b: b.estabelecimento_criar({}),
    lambda b: b.estabelecimento_avancar(1),
    lambda b: b.estabelecimento_remover(1),
)


def test_exige_login(bridge):
    for chamada in METODOS:
        falha(chamada(bridge), "NOT_AUTHENTICATED")


@pytest.mark.parametrize("perfil", ["vendedor", "caixa"])
def test_sem_chave_recusado(bridge, isolated_db, perfil):
    logar_perfil(bridge, isolated_db, perfil)
    for chamada in METODOS:
        falha(chamada(bridge), "PERMISSION_DENIED")


def test_gerente_acessa(bridge, isolated_db):
    logar_perfil(bridge, isolated_db, "gerente")
    ok(bridge.estabelecimento_listar())


def test_criar_listar_ciclo_e_remover(admin):
    assert ok(admin.estabelecimento_listar()) == {"tarefas": [], "prioridades": ["Baixa", "Média", "Alta"]}
    assert ok(admin.estabelecimento_criar({"area_local": "Cozinha", "tarefa": "Limpar coifa", "prioridade": "Alta"}))["mensagem"] == "Tarefa adicionada!"
    ok(admin.estabelecimento_criar({"area_local": "Estoque", "tarefa": "Organizar prateleiras"}))  # prioridade padrão: Média
    tarefas = ok(admin.estabelecimento_listar())["tarefas"]
    assert [t["prioridade"] for t in tarefas] == ["Alta", "Média"]  # ordenadas por prioridade
    tid = tarefas[0]["id"]
    assert tarefas[0]["status"] == "Pendente"

    # ciclo do legado: Pendente -> Em Progresso -> Concluído -> Pendente
    assert [ok(admin.estabelecimento_avancar(tid))["status"] for _ in range(3)] == ["Em Progresso", "Concluído", "Pendente"]
    assert ok(admin.estabelecimento_remover(tid))["mensagem"] == "Tarefa removida."
    assert len(ok(admin.estabelecimento_listar())["tarefas"]) == 1


def test_validacoes(admin):
    assert falha(admin.estabelecimento_criar({"area_local": "", "tarefa": "x"}), "INVALID_INPUT")["message"] == "Preencha Área/Local e Tarefa."
    assert falha(admin.estabelecimento_criar({"area_local": "Salão", "tarefa": "  "}), "INVALID_INPUT")["message"] == "Preencha Área/Local e Tarefa."
    assert "Prioridade inválida" in falha(admin.estabelecimento_criar({"area_local": "a", "tarefa": "b", "prioridade": "Urgente"}), "INVALID_INPUT")["message"]
    falha(admin.estabelecimento_criar("x"), "INVALID_INPUT")
    assert falha(admin.estabelecimento_avancar(999), "INVALID_INPUT")["message"] == "Tarefa não encontrada."
    falha(admin.estabelecimento_remover("x"), "INVALID_INPUT")


def test_tarefa_de_outra_loja_e_invisivel(admin, isolated_db):
    ok(admin.estabelecimento_criar({"area_local": "Salão", "tarefa": "Varrer", "loja_id": 99}))  # loja_id do JS é ignorado
    tid = ok(admin.estabelecimento_listar())["tarefas"][0]["id"]
    loja2 = isolated_db.adicionar_loja("Filial Tarefas")
    ok(admin.set_loja_ativa(loja2))
    assert ok(admin.estabelecimento_listar())["tarefas"] == []
    assert falha(admin.estabelecimento_avancar(tid), "INVALID_INPUT")["message"] == "Tarefa não encontrada."
    assert falha(admin.estabelecimento_remover(tid), "INVALID_INPUT")["message"] == "Tarefa não encontrada."
