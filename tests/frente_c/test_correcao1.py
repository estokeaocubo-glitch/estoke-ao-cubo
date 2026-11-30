# -*- coding: utf-8 -*-
"""Correções da rodada 1 da Frente C: loja da sessão, erros sem vazamento, segredos, desempenho por loja."""
from __future__ import annotations

import datetime

from services.impressao_service import ImpressaoService
from tests.frente_c.conftest import falha, ok


def test_desativar_loja_sem_loja_ativa_na_sessao_usa_a_do_usuario(admin, isolated_db):
    isolated_db.adicionar_loja("Filial Sessão")
    admin._session._loja_ativa_id = None  # sessão sem loja ativa explícita: vale a loja do usuário (1)
    err = falha(admin.loja_remover(1), "INVALID_INPUT")
    assert "loja ativa da sessão" in err["message"]


def test_impressora_e_preview_nao_vazam_texto_da_excecao(admin, monkeypatch, tmp_path):
    def quebra(self):
        raise OSError("SEGREDO-DO-DRIVER")

    monkeypatch.setattr(ImpressaoService, "_get_printer", quebra)
    assert "SEGREDO" not in falha(admin.config_impressora_testar(), "INVALID_INPUT")["message"]

    def quebra_preview(self, cfg, destino_png=None):
        raise KeyError("SEGREDO-DO-CAMINHO")

    monkeypatch.setattr(ImpressaoService, "gerar_preview_cupom", quebra_preview)
    msg = falha(admin.config_nota_preview({}), "INVALID_INPUT")["message"]
    assert msg == "Erro ao gerar pré-visualização." and "SEGREDO" not in msg


def test_chat_ia_enviar_sem_a_chave_imagem(admin):
    # sem "imagem" não pode dar KeyError: segue para a validação da pergunta
    assert falha(admin.chat_ia_enviar({"pergunta": ""}), "INVALID_INPUT")["message"]


def test_limpar_token_e_csc_explicitamente(admin):
    ok(admin.config_nota_salvar({"token_api": "T-1", "csc": "C-1"}))
    assert ok(admin.config_nota_obter())["segredos"] == {"token_api": True, "csc": True}
    ok(admin.config_nota_salvar({"token_api": "", "csc": ""}))  # vazio mantém
    assert ok(admin.config_nota_obter())["segredos"] == {"token_api": True, "csc": True}
    ok(admin.config_nota_salvar({"limpar_token_api": True}))
    assert ok(admin.config_nota_obter())["segredos"] == {"token_api": False, "csc": True}
    ok(admin.config_nota_salvar({"limpar_csc": True}))
    assert ok(admin.config_nota_obter())["segredos"] == {"token_api": False, "csc": False}


def test_titulo_curto_e_longo_tem_mensagens_separadas(admin):
    desc = "Descrição com mais de dez caracteres"
    assert falha(admin.anotacao_criar({"titulo": "ab", "descricao": desc}), "INVALID_INPUT")["message"] == "O título deve ter pelo menos 3 caracteres."
    assert "no máximo 100" in falha(admin.anotacao_criar({"titulo": "x" * 101, "descricao": desc}), "INVALID_INPUT")["message"]


def test_estabelecimento_emite_metas_changed(admin):
    colhidos: list[str] = []
    original = admin._events.emit

    def coletor(evento, payload=None):
        colhidos.append(evento)
        return original(evento, payload)

    admin._events.emit = coletor
    ok(admin.estabelecimento_criar({"area_local": "Salão", "tarefa": "Varrer"}))
    tid = ok(admin.estabelecimento_listar())["tarefas"][0]["id"]
    ok(admin.estabelecimento_avancar(tid))
    ok(admin.estabelecimento_remover(tid))
    assert colhidos.count("metas_changed") == 3


def _venda(db, vendedor, valor, loja_id):
    db.conn.execute(
        "INSERT INTO vendas (produto_id, quantidade, valor_total, data_venda, lucro, forma_pagamento, cliente, status, desconto, vendedor, loja_id) "
        "VALUES (NULL, 1, ?, ?, 1, 'PIX', 'X', 'Concluída', 0, ?, ?)",
        (valor, datetime.datetime.now().isoformat(), vendedor, loja_id),
    )
    db.conn.commit()


def test_desempenho_filtra_pela_loja_e_usa_comissao_da_propria_loja(admin, isolated_db):
    loja2 = isolated_db.adicionar_loja("Filial Desempenho")
    ok(admin.vendedor_criar({"nome": "Ana", "comissao": "10"}))  # loja 1
    ok(admin.set_loja_ativa(loja2))
    ok(admin.vendedor_criar({"nome": "Ana", "comissao": "20"}))  # homônima na loja 2
    _venda(isolated_db, "Ana", 100.0, 1)
    _venda(isolated_db, "Ana", 200.0, loja2)
    _venda(isolated_db, "Bia", 50.0, 1)
    d2 = ok(admin.vendedor_desempenho())["itens"]
    assert [(i["vendedor"], i["total_vendido"], i["comissao_pct"], i["comissao_valor"]) for i in d2] == [("Ana", "200.00", "20.00", "40.00")]
    ok(admin.set_loja_ativa(1))
    d1 = {i["vendedor"]: i for i in ok(admin.vendedor_desempenho())["itens"]}
    assert set(d1) == {"Ana", "Bia"} and d1["Ana"]["total_vendido"] == "100.00" and d1["Ana"]["comissao_valor"] == "10.00"
    assert d1["Bia"]["comissao_pct"] == "0.00"


def test_clientes_sao_globais_paridade_com_o_legado(admin, isolated_db):
    """Paridade com o legado: a tabela clientes não tem loja; o mesmo cadastro aparece em qualquer loja ativa."""
    ok(admin.cliente_criar({"nome": "Cliente Global"}))
    loja2 = isolated_db.adicionar_loja("Filial Clientes")
    ok(admin.set_loja_ativa(loja2))
    assert [c["nome"] for c in ok(admin.cliente_listar())["clientes"]] == ["Cliente Global"]
