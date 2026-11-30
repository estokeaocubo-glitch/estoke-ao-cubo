# -*- coding: utf-8 -*-
"""Tela Configurações (config_dialog, chave ver_config): impressora, backup, exportar, nota, calculadora, nicho e admin."""
from __future__ import annotations

import json
import os

import pytest

from services.impressao_service import ImpressaoService
from tests.frente_c.conftest import falha, logar_perfil, ok

SEGREDO_TOKEN = "TOKEN-FOCUS-SECRETO-123"
SEGREDO_CSC = "CSC-SECRETO-456"
PNG_MINIMO = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")

METODOS = (
    lambda b: b.config_impressora_obter(),
    lambda b: b.config_impressora_salvar({}),
    lambda b: b.config_impressora_testar(),
    lambda b: b.config_backup_listar(),
    lambda b: b.config_backup_criar(),
    lambda b: b.config_backup_exportar("x"),
    lambda b: b.config_backup_restaurar("x", "RESTAURAR"),
    lambda b: b.config_relatorio_exportar("vendas", "mes"),
    lambda b: b.config_nota_obter(),
    lambda b: b.config_nota_salvar({}),
    lambda b: b.config_nota_logo("x"),
    lambda b: b.config_nota_preview({}),
    lambda b: b.config_calc_margem("1", "2"),
    lambda b: b.config_nicho_obter(),
    lambda b: b.config_nicho_salvar("variados"),
    lambda b: b.config_admin_obter(),
    lambda b: b.config_admin_salvar({}),
)


def _id_seletor(bridge, caminho, tipo):
    """Simula o seletor nativo: registra o caminho no Python e devolve só o identificador opaco."""
    return bridge._arquivos()._emitir(str(caminho), tipo)["id"]


def test_exige_login(bridge):
    for chamada in METODOS:
        falha(chamada(bridge), "NOT_AUTHENTICATED")


@pytest.mark.parametrize("perfil", ["vendedor", "caixa"])
def test_sem_ver_config_recusado(bridge, isolated_db, perfil):
    logar_perfil(bridge, isolated_db, perfil)
    for chamada in METODOS:
        falha(chamada(bridge), "PERMISSION_DENIED")


def test_gerente_passa_no_gate_mas_nao_troca_credencial_admin(bridge, isolated_db):
    logar_perfil(bridge, isolated_db, "gerente")
    ok(bridge.config_nicho_obter())
    falha(bridge.config_admin_salvar({"usuario": "x", "senha": "abcd", "confirmacao": "abcd"}), "PERMISSION_DENIED")


# ------------------------------------------------------------------ impressora
def test_impressora_ciclo(admin, monkeypatch):
    monkeypatch.setattr(ImpressaoService, "listar_impressoras", lambda self: ["HP LaserJet", "Epson TM"])
    d = ok(admin.config_impressora_obter())
    assert d["impressoras"] == ["HP LaserJet", "Epson TM"] and d["tipos"] == ["text", "windows", "escpos"]
    assert ok(admin.config_impressora_salvar({"enabled": True, "tipo": "windows", "printer_name": "Epson TM"}))["mensagem"] == "Configurações salvas!"
    d = ok(admin.config_impressora_obter())
    assert (d["enabled"], d["tipo"], d["printer_name"]) == (True, "windows", "Epson TM")
    ok(admin.config_impressora_salvar({"enabled": True, "tipo": "escpos", "interface": "network", "params_json": '{"host": "10.0.0.5"}'}))
    d = ok(admin.config_impressora_obter())
    assert d["interface"] == "network" and json.loads(d["params_json"]) == {"host": "10.0.0.5"}


def test_impressora_validacoes(admin):
    assert "Tipo de impressora inválido" in falha(admin.config_impressora_salvar({"tipo": "laser"}), "INVALID_INPUT")["message"]
    assert "Interface inválida" in falha(admin.config_impressora_salvar({"tipo": "escpos", "interface": "ftp"}), "INVALID_INPUT")["message"]
    assert "JSON" in falha(admin.config_impressora_salvar({"tipo": "escpos", "params_json": "{quebrado"}), "INVALID_INPUT")["message"]
    assert "JSON" in falha(admin.config_impressora_salvar({"tipo": "escpos", "params_json": "[1]"}), "INVALID_INPUT")["message"]
    falha(admin.config_impressora_salvar("x"), "INVALID_INPUT")


def test_impressora_testar_sucesso_e_falha(admin, monkeypatch):
    class Falsa:
        def print_text(self, _t):
            return None

    monkeypatch.setattr(ImpressaoService, "_get_printer", lambda self: Falsa())
    assert ok(admin.config_impressora_testar())["mensagem"] == "Envio concluído (ou mensagem registrada)."

    def quebra(self):
        raise OSError("impressora offline")

    monkeypatch.setattr(ImpressaoService, "_get_printer", quebra)
    msg = falha(admin.config_impressora_testar(), "INVALID_INPUT")["message"]
    assert "offline" not in msg and msg == "Falha ao testar a impressora. Verifique a conexão e a configuração."


# ------------------------------------------------------------------ backup
def test_backup_criar_listar_e_restaurar(admin):
    assert ok(admin.config_backup_listar())["backups"] == []
    criado = ok(admin.config_backup_criar())
    assert criado["mensagem"] == "Backup criado com sucesso!" and criado["arquivo"].startswith("estoque_backup_")
    backups = ok(admin.config_backup_listar())["backups"]
    assert backups and set(backups[0]) == {"nome", "data", "tamanho", "criptografado"}  # sem caminho

    # confirmação dupla: sem a palavra, nada acontece
    assert "RESTAURAR" in falha(admin.config_backup_restaurar(backups[0]["nome"], ""), "INVALID_INPUT")["message"]
    assert "RESTAURAR" in falha(admin.config_backup_restaurar(backups[0]["nome"], "sim"), "INVALID_INPUT")["message"]
    # caminho cru/inexistente nunca vira arquivo
    assert falha(admin.config_backup_restaurar("C:\\Windows\\system.ini", "RESTAURAR"), "INVALID_INPUT")["message"] == "Backup não encontrado."
    assert falha(admin.config_backup_restaurar("../../x.db.enc", "RESTAURAR"), "INVALID_INPUT")["message"] == "Backup não encontrado."
    res = ok(admin.config_backup_restaurar(backups[0]["nome"], "RESTAURAR"))
    # o app NÃO é fechado daqui: só o aviso para reabrir volta para a tela
    assert res["reabrir"] is True and "abra o Estoke novamente" in res["mensagem"]


def test_backup_exportar_so_por_identificador(admin, tmp_path):
    destino = tmp_path / "kit"
    destino.mkdir()
    # caminho cru vindo do JS é recusado
    assert falha(admin.config_backup_exportar(str(destino)), "PERMISSION_DENIED")["message"].startswith("Seleção de arquivo inválida")
    res = ok(admin.config_backup_exportar(_id_seletor(admin, destino, "pasta")))
    assert res["arquivo"].startswith("EstokeAoCubo_Backup_") and str(destino) not in json.dumps(res)
    assert any(p.name.startswith("EstokeAoCubo_Backup_") for p in destino.iterdir())
    # id de arquivo não vale como pasta
    falha(admin.config_backup_exportar(_id_seletor(admin, destino, "arquivo")), "PERMISSION_DENIED")


# ------------------------------------------------------------------ exportar relatório
def test_relatorio_exportar(admin, tmp_path):
    assert "Tipo de relatório inválido" in falha(admin.config_relatorio_exportar("x", "mes"), "INVALID_INPUT")["message"]
    assert "Período inválido" in falha(admin.config_relatorio_exportar("vendas", "século"), "INVALID_INPUT")["message"]
    padrao = ok(admin.config_relatorio_exportar("estoque", "todos"))
    assert padrao["arquivo"].startswith("relatorio_estoque_") and "Estoke" in padrao["mensagem"]
    pasta = tmp_path / "saida"
    pasta.mkdir()
    res = ok(admin.config_relatorio_exportar("vendas", "mes", _id_seletor(admin, pasta, "pasta")))
    assert (pasta / res["arquivo"]).exists()
    falha(admin.config_relatorio_exportar("vendas", "mes", str(pasta)), "PERMISSION_DENIED")


# ------------------------------------------------------------------ nota/recibo
def test_nota_segredos_nunca_voltam(admin):
    inicial = ok(admin.config_nota_obter())
    assert inicial["segredos"] == {"token_api": False, "csc": False} and inicial["ambiente"] == "homologacao"
    assert ok(admin.config_nota_salvar({"empresa_nome": "Loja X", "id_csc": "1", "ambiente": "producao", "emitir_nfce_automatico": True,
                                         "token_api": SEGREDO_TOKEN, "csc": SEGREDO_CSC}))["mensagem"] == "Configuração da nota salva!"
    d = ok(admin.config_nota_obter())
    assert d["empresa_nome"] == "Loja X" and d["ambiente"] == "producao" and d["emitir_nfce_automatico"] is True
    assert d["segredos"] == {"token_api": True, "csc": True}
    assert SEGREDO_TOKEN not in json.dumps(d) and SEGREDO_CSC not in json.dumps(d)
    # salvar de novo sem digitar segredo mantém o que já estava (campo "substituir")
    ok(admin.config_nota_salvar({"empresa_nome": "Loja Y", "token_api": "", "csc": ""}))
    assert ok(admin.config_nota_obter())["segredos"] == {"token_api": True, "csc": True}


def test_nota_validacoes(admin):
    assert "Ambiente inválido" in falha(admin.config_nota_salvar({"ambiente": "teste"}), "INVALID_INPUT")["message"]
    assert "no máximo" in falha(admin.config_nota_salvar({"empresa_nome": "x" * 500}), "INVALID_INPUT")["message"]
    falha(admin.config_nota_salvar("x"), "INVALID_INPUT")


def test_nota_logo_so_por_identificador(admin, tmp_path):
    img = tmp_path / "meulogo.png"
    img.write_bytes(PNG_MINIMO)
    assert falha(admin.config_nota_logo(str(img)), "PERMISSION_DENIED")["message"].startswith("Seleção de arquivo inválida")
    res = ok(admin.config_nota_logo(_id_seletor(admin, img, "arquivo")))
    assert res == {"logo": "logo_empresa.png"}
    assert ok(admin.config_nota_obter())["logo"] == "logo_empresa.png"
    txt = tmp_path / "x.txt"
    txt.write_text("oi")
    assert "Escolha uma imagem" in falha(admin.config_nota_logo(_id_seletor(admin, txt, "arquivo")), "INVALID_INPUT")["message"]


def test_nota_preview_devolve_imagem_e_nao_caminho(admin, tmp_path, monkeypatch):
    png = tmp_path / "prev.png"
    png.write_bytes(PNG_MINIMO)
    monkeypatch.setattr(ImpressaoService, "gerar_preview_cupom", lambda self, cfg, destino_png=None: {"png_path": str(png)})
    res = ok(admin.config_nota_preview({"empresa_nome": "Prévia"}))
    assert res["imagem"].startswith("data:image/png;base64,") and str(tmp_path) not in json.dumps(res)

    def sem_pillow(self, cfg, destino_png=None):
        raise ImportError("PIL")

    monkeypatch.setattr(ImpressaoService, "gerar_preview_cupom", sem_pillow)
    assert "Pillow não instalada" in falha(admin.config_nota_preview({}), "INVALID_INPUT")["message"]

    def erro_servico(self, cfg, destino_png=None):
        raise RuntimeError("Erro ao gerar pré-visualização.")

    monkeypatch.setattr(ImpressaoService, "gerar_preview_cupom", erro_servico)
    assert falha(admin.config_nota_preview({}), "INVALID_INPUT")["message"] == "Erro ao gerar pré-visualização."


# ------------------------------------------------------------------ calculadora, nicho, admin
def test_calc_margem(admin):
    assert ok(admin.config_calc_margem("50", "80,00")) == {"lucro": "30.00", "markup_pct": "60.0", "margem_pct": "37.5", "retorno_por_real": "1.60"}
    assert falha(admin.config_calc_margem("0", "10"), "INVALID_INPUT")["message"] == "Custo deve ser > 0"
    assert falha(admin.config_calc_margem("abc", "10"), "INVALID_INPUT")["message"] == "Valores inválidos!"
    assert falha(admin.config_calc_margem("nan", "10"), "INVALID_INPUT")["message"] == "Valores inválidos!"


def test_nicho(admin):
    d = ok(admin.config_nicho_obter())
    assert len(d["nichos"]) == 18 and d["atual"]
    assert falha(admin.config_nicho_salvar("inexistente"), "INVALID_INPUT")["message"] == "Tipo de negócio inválido."
    msg = ok(admin.config_nicho_salvar("restaurante"))["mensagem"]
    assert msg.startswith("Tipo alterado para: ") and ok(admin.config_nicho_obter())["atual"] == "restaurante"


def test_admin_credencial_sem_hash(admin):
    assert ok(admin.config_admin_obter()).keys() == {"usuario", "senha_configurada"}
    assert falha(admin.config_admin_salvar({"usuario": " ", "senha": "abcd", "confirmacao": "abcd"}), "INVALID_INPUT")["message"] == "Usuário não pode ser vazio."
    assert falha(admin.config_admin_salvar({"usuario": "boss", "senha": "abc", "confirmacao": "abc"}), "INVALID_INPUT")["message"] == "Senha deve ter pelo menos 4 caracteres."
    assert falha(admin.config_admin_salvar({"usuario": "boss", "senha": "abcd", "confirmacao": "abce"}), "INVALID_INPUT")["message"] == "As senhas não coincidem!"
    res = ok(admin.config_admin_salvar({"usuario": "boss", "senha": "abcd1234", "confirmacao": "abcd1234"}))
    assert res == {"mensagem": "Credenciais atualizadas com sucesso!"}
    d = ok(admin.config_admin_obter())
    assert d == {"usuario": "boss", "senha_configurada": True} and "abcd1234" not in json.dumps(d)
