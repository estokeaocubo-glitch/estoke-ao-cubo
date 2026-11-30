# -*- coding: utf-8 -*-
"""Ação "QR do produto" (LISTA): SVG gerado no Python, PNG gravado na pasta escolhida, loja e caminho cru recusado."""
from __future__ import annotations

import builtins
import xml.etree.ElementTree as ET

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, login_perfil, ok

PNG = b"\x89PNG\r\n\x1a\n"
NS = "{http://www.w3.org/2000/svg}"


def _pasta(bridge, tmp_path) -> str:
    destino = tmp_path / "qrs"
    destino.mkdir(exist_ok=True)
    return bridge._arquivos()._emitir(str(destino), "pasta")["id"]


def test_permissoes(bridge, isolated_db):
    for c in (lambda: bridge.produto_qr(1), lambda: bridge.produto_qr_salvar_png(1, "x")):
        fail(c(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "vendedor")  # vendedor não tem "editar"
    for c in (lambda: bridge.produto_qr(1), lambda: bridge.produto_qr_salvar_png(1, "x")):
        fail(c(), "PERMISSION_DENIED")


def test_svg_sem_style_nem_script(bridge, isolated_db):
    login_perfil(bridge, isolated_db, "gerente")
    pid = inserir_produto(isolated_db, nome="Caneta Azul", preco=2.5, codigo_barras="789111")
    r = ok(bridge.produto_qr(pid))
    assert (r["nome"], r["preco"], r["codigo_barras"]) == ("Caneta Azul", "2.50", "789111")
    svg = r["svg"]
    raiz = ET.fromstring(svg)  # XML bem formado
    assert raiz.tag == NS + "svg"
    assert {e.tag for e in raiz.iter()} <= {NS + "svg", NS + "rect", NS + "path"}
    for e in raiz.iter():
        assert not any(a.lower().startswith("on") or a == "style" for a in e.attrib)
    assert "style" not in svg.lower() and "script" not in svg.lower()
    assert 'fill="#000000"' in svg and 'fill="#ffffff"' in svg


def test_produto_de_outra_loja_ou_invalido(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    alheio = inserir_produto(isolated_db, nome="Alheio", loja_id=criar_loja(isolated_db))
    pasta = _pasta(bridge, tmp_path)
    fail(bridge.produto_qr(alheio), "INVALID_INPUT", "Produto não encontrado.")
    fail(bridge.produto_qr_salvar_png(alheio, pasta), "INVALID_INPUT", "Produto não encontrado.")
    for ruim in (None, True, "x", 9999):
        fail(bridge.produto_qr(ruim), "INVALID_INPUT")
    assert list((tmp_path / "qrs").iterdir()) == []


def test_salvar_png_na_pasta_sem_sobrescrever(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    pid = inserir_produto(isolated_db, nome="Caneta Azul", codigo_barras="789111")
    pasta = _pasta(bridge, tmp_path)
    r1 = ok(bridge.produto_qr_salvar_png(pid, pasta))
    r2 = ok(bridge.produto_qr_salvar_png(pid, pasta))
    assert r1["arquivo"] != r2["arquivo"] and "\\" not in r1["arquivo"] and "/" not in r1["arquivo"]
    assert r1["arquivo"].startswith("qrcode_") and r1["arquivo"].endswith(".png")
    assert str(tmp_path) not in r1["mensagem"]
    assert (tmp_path / "qrs" / r1["arquivo"]).read_bytes().startswith(PNG)


def test_sem_biblioteca_qrcode(bridge, isolated_db, tmp_path, monkeypatch):
    login_perfil(bridge, isolated_db, "gerente")
    pid = inserir_produto(isolated_db, nome="Caneta")
    real = builtins.__import__

    def _sem_qr(nome, *a, **k):
        if nome == "qrcode":
            raise ImportError("sem qrcode")
        return real(nome, *a, **k)

    monkeypatch.setattr(builtins, "__import__", _sem_qr)
    fail(bridge.produto_qr(pid), "INVALID_INPUT", "A biblioteca 'qrcode' não está instalada.")


def test_pasta_so_por_identificador(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    pid = inserir_produto(isolated_db, nome="Caneta")
    arq = bridge._arquivos()._emitir(str(tmp_path / "x.png"), "arquivo")["id"]
    for ruim in (str(tmp_path), "C:\\Windows\\Temp", "../..", None, "", "arq_" + "w" * 30, arq):
        fail(bridge.produto_qr_salvar_png(pid, ruim), "PERMISSION_DENIED")
    assert list(tmp_path.rglob("*.png")) == []
