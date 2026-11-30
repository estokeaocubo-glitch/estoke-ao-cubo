# -*- coding: utf-8 -*-
"""Tela ETIQUETAS (etiquetas_dialog): lista da loja, geração PNG/PDF na pasta escolhida, limites e caminho cru recusado."""
from __future__ import annotations

import label_generator

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, login_perfil, ok

PNG = b"\x89PNG\r\n\x1a\n"


def _pasta(bridge, tmp_path) -> str:
    destino = tmp_path / "etiquetas"
    destino.mkdir(exist_ok=True)
    return bridge._arquivos()._emitir(str(destino), "pasta")["id"]


def _arquivos(tmp_path):
    return sorted(p.name for p in (tmp_path / "etiquetas").iterdir())


def test_permissoes(bridge, isolated_db):
    chamadas = [lambda: bridge.etiqueta_produtos(), lambda: bridge.etiqueta_gerar({}, "x")]
    for c in chamadas:
        fail(c(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "caixa")  # caixa não tem "etiquetas"
    for c in chamadas:
        fail(c(), "PERMISSION_DENIED")


def test_lista_so_da_loja_e_preco_texto(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "vendedor")  # vendedor tem etiquetas
    inserir_produto(isolated_db, nome="Caneta", preco=2.5, codigo_barras="789111")
    inserir_produto(isolated_db, nome="Alheio", loja_id=criar_loja(isolated_db))
    r = ok(bridge.etiqueta_produtos())
    assert r["disponivel"] is True and r["aviso"] == ""
    assert [(p["nome"], p["preco"], p["codigo_barras"]) for p in r["produtos"]] == [("Caneta", "2.50", "789111")]
    assert [p["nome"] for p in ok(bridge.etiqueta_produtos("789"))["produtos"]] == ["Caneta"]
    assert ok(bridge.etiqueta_produtos("%"))["produtos"] == []  # curinga do LIKE é escapado


def test_gerar_png_com_copias_sem_sobrescrever(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    a = inserir_produto(isolated_db, nome="Caneta", preco=2.5, codigo_barras="789111222333")
    b = inserir_produto(isolated_db, nome="Lápis", preco=1.0)
    pasta = _pasta(bridge, tmp_path)
    res = ok(bridge.etiqueta_gerar({"produto_ids": [a, b], "copias": "2", "mostrar_preco": True, "mostrar_codigo": True, "mostrar_qr": True}, pasta))
    assert res["gerados"] == 4 and res["total_arquivos"] == 4 and res["mensagem"] == "4 etiqueta(s) gerada(s) na pasta escolhida."
    nomes = _arquivos(tmp_path)
    assert len(set(nomes)) == 4 and all(n.endswith(".png") for n in nomes)
    assert all("\\" not in n and "/" not in n for n in res["arquivos"])
    for n in nomes:
        assert (tmp_path / "etiquetas" / n).read_bytes().startswith(PNG)


def test_gerar_pdf(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    a = inserir_produto(isolated_db, nome="Caneta")
    res = ok(bridge.etiqueta_gerar({"produto_ids": [a], "copias": 3, "formato": "pdf"}, _pasta(bridge, tmp_path)))
    assert res["gerados"] == 3 and res["total_arquivos"] == 1
    assert (tmp_path / "etiquetas" / _arquivos(tmp_path)[0]).read_bytes().startswith(b"%PDF")


def test_validacoes(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    a = inserir_produto(isolated_db, nome="Caneta")
    alheio = inserir_produto(isolated_db, nome="Alheio", loja_id=criar_loja(isolated_db))
    pasta = _pasta(bridge, tmp_path)
    fail(bridge.etiqueta_gerar("x", pasta), "INVALID_INPUT", "Parâmetro 'dados' inválido.")
    for ids in ([], None, "1", [True], ["x"], [0, -1]):
        fail(bridge.etiqueta_gerar({"produto_ids": ids}, pasta), "INVALID_INPUT", "Selecione ao menos um produto.")
    fail(bridge.etiqueta_gerar({"produto_ids": [a], "copias": 51}, pasta), "INVALID_INPUT", "Cópias por produto: use de 1 a 50.")
    fail(bridge.etiqueta_gerar({"produto_ids": [a], "formato": "exe"}, pasta), "INVALID_INPUT", "Formato inválido.")
    fail(bridge.etiqueta_gerar({"produto_ids": list(range(1, 202))}, pasta), "INVALID_INPUT", "no máximo 200 produtos")
    fail(bridge.etiqueta_gerar({"produto_ids": list(range(1, 101)), "copias": 6}, pasta), "INVALID_INPUT", "Limite de 500 etiquetas")
    fail(bridge.etiqueta_gerar({"produto_ids": [alheio, 9999]}, pasta), "INVALID_INPUT", "Nenhuma etiqueta gerada.")  # outra loja/inexistente
    assert ok(bridge.etiqueta_gerar({"produto_ids": [a], "copias": "abc"}, pasta))["gerados"] == 1  # cópias inválidas viram 1 (legado)
    assert ok(bridge.etiqueta_gerar({"produto_ids": [a], "copias": 0}, pasta))["gerados"] == 1
    assert len(_arquivos(tmp_path)) == 2


def test_sem_bibliotecas_de_imagem(bridge, isolated_db, tmp_path, monkeypatch):
    login_perfil(bridge, isolated_db, "gerente")
    a = inserir_produto(isolated_db, nome="Caneta")
    monkeypatch.setattr(label_generator, "PIL_AVAILABLE", False)
    msg = "Bibliotecas de imagem não disponíveis.\nInstale: pip install pillow python-barcode qrcode"
    fail(bridge.etiqueta_gerar({"produto_ids": [a]}, _pasta(bridge, tmp_path)), "INVALID_INPUT", msg)
    r = ok(bridge.etiqueta_produtos())
    assert r["disponivel"] is False and r["aviso"] == msg


def test_pasta_so_por_identificador(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    a = inserir_produto(isolated_db, nome="Caneta")
    for ruim in (str(tmp_path), "C:\\Windows\\Temp", "../..", None, "", "arq_" + "w" * 30):
        fail(bridge.etiqueta_gerar({"produto_ids": [a]}, ruim), "PERMISSION_DENIED")
    arq = bridge._arquivos()._emitir(str(tmp_path / "x.png"), "arquivo")["id"]
    fail(bridge.etiqueta_gerar({"produto_ids": [a]}, arq), "PERMISSION_DENIED")
    fail(bridge.etiqueta_gerar({"produto_ids": [a], "pasta": str(tmp_path), "output_dir": str(tmp_path)}, "x"), "PERMISSION_DENIED")
    assert list(tmp_path.rglob("*.png")) == []
