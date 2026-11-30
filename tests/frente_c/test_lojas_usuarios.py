# -*- coding: utf-8 -*-
"""Tela Lojas e Usuários (open_lojas_dialog / open_usuarios_dialog): gestão a partir da CONFIG."""
from __future__ import annotations

import json

import pytest

from tests.frente_c.conftest import SENHA_FORTE, falha, logar_perfil, ok

METODOS = (
    lambda b: b.loja_listar(),
    lambda b: b.loja_criar({"nome": "X"}),
    lambda b: b.loja_remover(1),
    lambda b: b.usuario_listar(),
    lambda b: b.usuario_criar({"nome": "A", "login": "a", "senha": SENHA_FORTE}),
    lambda b: b.usuario_desativar(1),
    lambda b: b.usuario_alterar_senha(1, SENHA_FORTE),
)


def test_exige_login(bridge):
    for chamada in METODOS:
        falha(chamada(bridge), "NOT_AUTHENTICATED")


@pytest.mark.parametrize("perfil", ["vendedor", "caixa"])
def test_perfis_sem_ver_config_recusados(bridge, isolated_db, perfil):
    # o legado só abre estes diálogos depois do gate de admin/gerente da CONFIG
    logar_perfil(bridge, isolated_db, perfil)
    for chamada in METODOS:
        falha(chamada(bridge), "PERMISSION_DENIED")


def test_gerente_passa_no_gate_como_no_legado(bridge, isolated_db):
    logar_perfil(bridge, isolated_db, "gerente")
    ok(bridge.loja_listar())
    ok(bridge.usuario_listar())


def test_lojas_ciclo_e_validacoes(admin):
    assert len(ok(admin.loja_listar())["lojas"]) == 1
    novo = ok(admin.loja_criar({"nome": "Filial Centro", "endereco": "Rua A", "telefone": "1199", "cnpj": "00"}))
    assert novo["mensagem"] == "Loja adicionada!"
    lojas = ok(admin.loja_listar())["lojas"]
    assert lojas[0].keys() == {"id", "nome", "endereco", "telefone", "cnpj"}
    assert falha(admin.loja_criar({"nome": "  "}), "INVALID_INPUT")["message"] == "Nome obrigatório."
    falha(admin.loja_criar("x"), "INVALID_INPUT")
    assert falha(admin.loja_remover(999), "INVALID_INPUT")["message"] == "Loja não encontrada."
    falha(admin.loja_remover("x"), "INVALID_INPUT")
    assert ok(admin.loja_remover(novo["id"]))["mensagem"] == "Loja desativada."
    assert len(ok(admin.loja_listar())["lojas"]) == 1


def test_loja_unica_ou_ativa_nao_desativa(admin, isolated_db):
    unica = ok(admin.loja_listar())["lojas"][0]["id"]
    assert "única loja ativa" in falha(admin.loja_remover(unica), "INVALID_INPUT")["message"]
    outra = isolated_db.adicionar_loja("Filial 2")
    ok(admin.set_loja_ativa(outra))
    assert "loja ativa da sessão" in falha(admin.loja_remover(outra), "INVALID_INPUT")["message"]
    ok(admin.loja_remover(unica))  # a que não é a da sessão pode


def test_usuario_criar_listar_sem_hash(admin):
    loja_id = ok(admin.loja_listar())["lojas"][0]["id"]
    res = ok(admin.usuario_criar({"nome": "Maria", "login": "maria", "senha": SENHA_FORTE, "perfil": "caixa", "loja": loja_id}))
    assert res["mensagem"] == "Usuário criado com sucesso."
    dados = ok(admin.usuario_listar())
    maria = next(u for u in dados["usuarios"] if u["login"] == "maria")
    assert maria["perfil"] == "caixa" and maria["ativo"] is True and maria["loja"]
    assert dados["perfis"] == ["admin", "gerente", "vendedor", "caixa"]
    texto = json.dumps(dados)
    assert "senha" not in texto and "hash" not in texto and SENHA_FORTE not in texto
    # sem loja = "Todas"
    ok(admin.usuario_criar({"nome": "Joao", "login": "joao", "senha": SENHA_FORTE}))
    assert next(u for u in ok(admin.usuario_listar())["usuarios"] if u["login"] == "joao")["loja"] == "Todas"


def test_usuario_criar_validacoes(admin):
    base = {"nome": "Zé", "login": "ze", "senha": SENHA_FORTE}
    assert falha(admin.usuario_criar({**base, "nome": ""}), "INVALID_INPUT")["message"] == "Preencha todos os campos."
    assert "8 caracteres" in falha(admin.usuario_criar({**base, "senha": "Ab1@"}), "INVALID_INPUT")["message"]
    assert "Perfil inválido" in falha(admin.usuario_criar({**base, "perfil": "root"}), "INVALID_INPUT")["message"]
    assert falha(admin.usuario_criar({**base, "loja": 999}), "INVALID_INPUT")["message"] == "Loja não encontrada ou inativa."
    ok(admin.usuario_criar(base))
    assert falha(admin.usuario_criar(base), "INVALID_INPUT")["message"] == "Login já existe."
    falha(admin.usuario_criar("x"), "INVALID_INPUT")
    falha(admin.usuario_criar({**base, "login": "z2", "loja": "abc"}), "INVALID_INPUT")


def test_desativar_e_alterar_senha(admin, isolated_db):
    ok(admin.usuario_criar({"nome": "Ana", "login": "ana", "senha": SENHA_FORTE}))
    uid = next(u["id"] for u in ok(admin.usuario_listar())["usuarios"] if u["login"] == "ana")
    assert ok(admin.usuario_alterar_senha(uid, "NovaSenha@2027"))["mensagem"] == "Senha alterada!"
    assert isolated_db.autenticar_usuario("ana", "NovaSenha@2027")
    assert "8 caracteres" in falha(admin.usuario_alterar_senha(uid, "abc"), "INVALID_INPUT")["message"]
    assert falha(admin.usuario_alterar_senha(uid, "  "), "INVALID_INPUT")["message"] == "Informe a nova senha."
    assert falha(admin.usuario_alterar_senha(999, SENHA_FORTE), "INVALID_INPUT")["message"] == "Usuário não encontrado."
    assert ok(admin.usuario_desativar(uid))["mensagem"] == "Usuário desativado."
    assert next(u for u in ok(admin.usuario_listar())["usuarios"] if u["id"] == uid)["ativo"] is False


def test_nao_desativa_a_si_mesmo(admin):
    meu = next(u["id"] for u in ok(admin.usuario_listar())["usuarios"] if u["login"] == "admincentral")
    erro = falha(admin.usuario_desativar(meu), "PERMISSION_DENIED")
    assert "próprio usuário" in erro["message"]


def test_gerente_nao_mexe_em_administrador(bridge, isolated_db):
    admin_id = next(u["id"] for u in isolated_db.listar_usuarios().to_dict("records") if u["perfil"] == "admin")
    logar_perfil(bridge, isolated_db, "gerente")
    falha(bridge.usuario_criar({"nome": "Novo", "login": "novoadm", "senha": SENHA_FORTE, "perfil": "admin"}), "PERMISSION_DENIED")
    falha(bridge.usuario_alterar_senha(admin_id, SENHA_FORTE), "PERMISSION_DENIED")
    falha(bridge.usuario_desativar(admin_id), "PERMISSION_DENIED")
    ok(bridge.usuario_criar({"nome": "Novo", "login": "novoven", "senha": SENHA_FORTE, "perfil": "vendedor"}))


def test_loja_id_do_js_e_ignorado(admin):
    # "loja_id" é campo de sessão: o saneador o descarta e o usuário sai como "Todas"
    ok(admin.usuario_criar({"nome": "Rui", "login": "rui", "senha": SENHA_FORTE, "loja_id": 99}))
    assert next(u for u in ok(admin.usuario_listar())["usuarios"] if u["login"] == "rui")["loja"] == "Todas"
