# -*- coding: utf-8 -*-
"""Ação "Importar imagens em lote" (ADICIONAR): prévia, associação, gravação na confirmação, loja e caminho cru recusado."""
from __future__ import annotations

import os

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, linha, login_perfil, ok

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
JPG = b"\xff\xd8\xff\xe0" + b"0" * 32
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"0" * 32


def _pasta(bridge, tmp_path, arquivos: dict[str, bytes]) -> str:
    destino = tmp_path / "lote"
    destino.mkdir(exist_ok=True)
    for nome, conteudo in arquivos.items():
        (destino / nome).write_bytes(conteudo)
    return bridge._arquivos()._emitir(str(destino), "pasta")["id"]


def _por_arquivo(res):
    return {i["arquivo"]: i for i in res["itens"]}


def test_permissoes(bridge, isolated_db):
    for c in (lambda: bridge.imagens_lote_analisar("x"), lambda: bridge.imagens_lote_confirmar("x")):
        fail(c(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "caixa")  # caixa não tem "adicionar"
    for c in (lambda: bridge.imagens_lote_analisar("x"), lambda: bridge.imagens_lote_confirmar("x")):
        fail(c(), "PERMISSION_DENIED")


def test_previa_associa_por_barras_nome_exato_e_parcial(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "vendedor")
    a = inserir_produto(isolated_db, nome="Caneta Azul", codigo_barras="789111")
    b = inserir_produto(isolated_db, nome="Lápis HB", imagem="antiga.png")
    c = inserir_produto(isolated_db, nome="Caderno Grande 96f")
    pasta = _pasta(bridge, tmp_path, {"789111.png": PNG, "lápis hb.jpg": JPG, "caderno.webp": WEBP, "nada.png": PNG, "leia.txt": b"x", "anim.gif": PNG})
    r = ok(bridge.imagens_lote_analisar(pasta))
    m = _por_arquivo(r)
    assert set(m) == {"789111.png", "lápis hb.jpg", "caderno.webp", "nada.png"}  # só png/jpg/jpeg/webp
    assert (m["789111.png"]["produto_id"], m["789111.png"]["tipo_match"], m["789111.png"]["status"]) == (a, "Código de Barras", "Associar")
    assert (m["lápis hb.jpg"]["produto_id"], m["lápis hb.jpg"]["tipo_match"], m["lápis hb.jpg"]["status"]) == (b, "Nome Exato", "Substituir Imagem")
    assert (m["caderno.webp"]["produto_id"], m["caderno.webp"]["tipo_match"]) == (c, "Nome Parcial")
    assert m["nada.png"]["status"] == "Não Correspondido" and m["nada.png"]["produto_id"] is None
    assert r["total"] == 4 and r["correspondidos"] == 3 and r["mensagem"] == ""
    assert all("caminho" not in i for i in r["itens"])  # nunca devolve caminho
    # a prévia não grava nada
    assert linha(isolated_db, "SELECT imagem FROM produtos WHERE id = ?", (a,))[0][0] in (None, "")


def test_confirmar_copia_para_pasta_de_dados_e_atualiza(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "vendedor")
    a = inserir_produto(isolated_db, nome="Caneta Azul", codigo_barras="789111")
    b = inserir_produto(isolated_db, nome="Lápis HB")
    pasta = _pasta(bridge, tmp_path, {"789111.png": PNG, "Lápis HB.jpg": JPG, "x.png": PNG})
    r = ok(bridge.imagens_lote_confirmar(pasta))
    assert r["associadas"] == 2 and r["mensagem"] == "2 imagens associadas aos produtos com sucesso!"
    imgs = {pid: nome for pid, nome in linha(isolated_db, "SELECT id, imagem FROM produtos")}
    assert imgs[a].endswith(".png") and imgs[b].endswith(".jpg")
    pasta_imgs = tmp_path / "product_images"
    assert sorted(os.listdir(pasta_imgs)) == sorted([imgs[a], imgs[b]])
    assert (pasta_imgs / imgs[a]).read_bytes() == PNG
    assert (tmp_path / "lote" / "789111.png").exists()  # origem intacta
    assert linha(isolated_db, "SELECT COUNT(*) FROM historico WHERE acao = 'Importar Imagens Lote'")[0][0] == 1


def test_confirmar_registra_o_operador_no_historico(bridge, isolated_db, tmp_path):
    sessao = login_perfil(bridge, isolated_db, "vendedor")
    inserir_produto(isolated_db, nome="Caneta Azul", codigo_barras="789111")
    isolated_db.current_user_id = None  # prova que não depende do usuário "atual" do banco
    pasta = _pasta(bridge, tmp_path, {"789111.png": PNG})
    ok(bridge.imagens_lote_confirmar(pasta))
    uid = linha(isolated_db, "SELECT id FROM usuarios WHERE login = 'vendedor_fa1'")[0][0]
    reg = linha(isolated_db, "SELECT usuario_id FROM historico WHERE acao = 'Importar Imagens Lote'")[0][0]
    assert reg == uid and sessao is not None


def test_confirmar_sem_correspondencia_e_sem_produtos(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "vendedor")
    pasta = _pasta(bridge, tmp_path, {"x.png": PNG})
    fail(bridge.imagens_lote_analisar(pasta), "INVALID_INPUT", "Não há produtos cadastrados no sistema para associar.")
    inserir_produto(isolated_db, nome="Caneta")
    fail(bridge.imagens_lote_confirmar(pasta), "INVALID_INPUT", "Nenhuma imagem correspondida a produtos.")
    vazia = bridge._arquivos()._emitir(str(tmp_path / "vazia"), "pasta")["id"]
    (tmp_path / "vazia").mkdir()
    r = ok(bridge.imagens_lote_analisar(vazia))
    assert r["itens"] == [] and r["mensagem"] == "Nenhuma imagem válida encontrada nesta pasta."


def test_limites_e_arquivo_invalido(bridge, isolated_db, tmp_path, monkeypatch):
    import services.produto_service as ps

    login_perfil(bridge, isolated_db, "vendedor")
    inserir_produto(isolated_db, nome="Caneta")
    monkeypatch.setattr(ps, "LIMITE_IMAGENS_LOTE", 2)
    monkeypatch.setattr(ps, "TAMANHO_MAX_IMAGEM", 40)
    pasta = _pasta(bridge, tmp_path, {"caneta.png": PNG, "falsa.png": b"nao sou imagem", "grande.png": PNG + b"0" * 100})
    fail(bridge.imagens_lote_analisar(pasta), "INVALID_INPUT", "mais de 2 imagens")
    monkeypatch.setattr(ps, "LIMITE_IMAGENS_LOTE", 10)
    m = _por_arquivo(ok(bridge.imagens_lote_analisar(pasta)))
    assert m["caneta.png"]["status"] == "Associar"
    assert m["falsa.png"]["status"] == "Ignorado" and "não é uma imagem válida" in m["falsa.png"]["motivo"]
    assert m["grande.png"]["status"] == "Ignorado" and "10 MB" in m["grande.png"]["motivo"]
    assert ok(bridge.imagens_lote_confirmar(pasta))["associadas"] == 1


def test_so_produtos_da_loja(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "vendedor")
    alheio = inserir_produto(isolated_db, nome="Caneta", loja_id=criar_loja(isolated_db))
    pasta = _pasta(bridge, tmp_path, {"caneta.png": PNG})
    fail(bridge.imagens_lote_analisar(pasta), "INVALID_INPUT", "Não há produtos cadastrados")
    inserir_produto(isolated_db, nome="Outro")
    assert ok(bridge.imagens_lote_analisar(pasta))["correspondidos"] == 0
    fail(bridge.imagens_lote_confirmar(pasta), "INVALID_INPUT", "Nenhuma imagem correspondida")
    assert linha(isolated_db, "SELECT COALESCE(imagem,'') FROM produtos WHERE id = ?", (alheio,))[0][0] == ""


def test_falha_na_gravacao_desfaz_copias(bridge, isolated_db, tmp_path, monkeypatch):
    login_perfil(bridge, isolated_db, "vendedor")
    a = inserir_produto(isolated_db, nome="Caneta")
    pasta = _pasta(bridge, tmp_path, {"caneta.png": PNG})
    import services.produto_service as ps

    def _quebra(self, *_a, **_k):
        raise OSError("disco cheio")

    monkeypatch.setattr(ps.ProdutoService, "copiar_imagem", _quebra)
    fail(bridge.imagens_lote_confirmar(pasta), "INVALID_INPUT", "Erro ao importar imagens. Nada foi alterado.")
    assert linha(isolated_db, "SELECT COALESCE(imagem,'') FROM produtos WHERE id = ?", (a,))[0][0] == ""


def test_pasta_so_por_identificador(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "vendedor")
    inserir_produto(isolated_db, nome="Caneta")
    (tmp_path / "lote").mkdir()
    (tmp_path / "lote" / "caneta.png").write_bytes(PNG)
    arq = bridge._arquivos()._emitir(str(tmp_path / "lote" / "caneta.png"), "arquivo")["id"]
    for ruim in (str(tmp_path / "lote"), "C:\\Windows\\Temp", "../..", None, "", "arq_" + "w" * 30, arq):
        fail(bridge.imagens_lote_analisar(ruim), "PERMISSION_DENIED")
        fail(bridge.imagens_lote_confirmar(ruim), "PERMISSION_DENIED")
    assert not (tmp_path / "product_images").exists() or os.listdir(tmp_path / "product_images") == []
