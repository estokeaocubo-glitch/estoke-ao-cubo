# -*- coding: utf-8 -*-
"""Importar CSV/PDF e importar NF-e XML (ações da tela ADICIONAR): validação, confirmação, loja da sessão e arquivo só por id."""
from __future__ import annotations

import pathlib

from tests.frente_a.conftest import criar_loja, fail, inserir_produto, linha, login_perfil, ok

CSV = (
    "nome,quantidade,preco,categoria,codigo_barras,imagem\n"
    "Caneta,10,2.50,Papelaria,789111,{img}\n"
    ",5,1.00,X,,\n"
    "Lápis,abc,1,Y,,\n"
    "Borracha,3,-1,Z,,\n"
    "Régua,4,inf,W,,\n"
)

XML = """<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe35260111222333000181550010000001231000000010">
<ide><nNF>123</nNF></ide>
<emit><xNome>Fornecedor X</xNome><CNPJ>11222333000181</CNPJ><enderEmit><fone>1133334444</fone></enderEmit></emit>
<det nItem="1"><prod><cProd>A1</cProd><cEAN>789111</cEAN><xProd>Caneta</xProd><uCom>UN</uCom><qCom>10.0000</qCom><vUnCom>2.0000</vUnCom></prod></det>
<det nItem="2"><prod><cProd>B2</cProd><cEAN>SEM GTIN</cEAN><xProd>Produto Novo</xProd><uCom>UN</uCom><qCom>5.0000</qCom><vUnCom>4.0000</vUnCom></prod></det>
<cobr><dup><nDup>001</nDup><dVenc>2026-12-30</dVenc><vDup>40.00</vDup></dup></cobr>
</infNFe></NFe></nfeProc>
"""


def _id(bridge, caminho: pathlib.Path, tipo="arquivo") -> str:
    return bridge._arquivos()._emitir(str(caminho), tipo)["id"]


def _csv(tmp_path, conteudo: str, nome="produtos.csv") -> pathlib.Path:
    p = tmp_path / nome
    p.write_text(conteudo, encoding="utf-8")
    return p


def _xml(tmp_path, conteudo: str = XML, nome="nfe.xml") -> pathlib.Path:
    p = tmp_path / nome
    p.write_text(conteudo, encoding="utf-8")
    return p


def test_permissoes(bridge, isolated_db):
    chamadas = [lambda: bridge.importar_csv_validar("x"), lambda: bridge.importar_csv_confirmar("x"),
                lambda: bridge.importar_nfe_analisar("x"), lambda: bridge.importar_nfe_confirmar("x", {})]
    for c in chamadas:
        fail(c(), "NOT_AUTHENTICATED")
    login_perfil(bridge, isolated_db, "caixa")  # caixa não tem "adicionar"
    for c in chamadas:
        fail(c(), "PERMISSION_DENIED")


# ------------------------------------------------------------------ CSV
def test_csv_validar_mostra_erros_e_previa(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    arq = _id(bridge, _csv(tmp_path, CSV.format(img="")))
    r = ok(bridge.importar_csv_validar(arq))
    assert r["total_linhas"] == 5 and r["total_validos"] == 1 and r["pode_importar"] is True
    por_linha = {e["linha"]: e["erro"] for e in r["erros"]}
    assert por_linha[3] == "Nome do produto está em branco ou nulo."
    assert por_linha[4] == "Quantidade 'abc' é inválida."
    assert por_linha[5] == "Preço '-1.0' não pode ser negativo."
    assert por_linha[6] == "Quantidade ou preço fora do limite aceito."  # 'inf' passaria no legado
    assert r["preview"] == [{"nome": "Caneta", "preco": "2.50", "quantidade": 10}]
    assert linha(isolated_db, "SELECT COUNT(*) FROM produtos")[0][0] == 0  # validar nunca grava


def test_csv_confirmar_grava_na_loja_da_sessao_e_ignora_imagem(bridge, isolated_db, tmp_path):
    outra = criar_loja(isolated_db)
    login_perfil(bridge, isolated_db, "gerente", loja_id=outra)
    segredo = tmp_path / "segredo.png"
    segredo.write_bytes(b"x")
    arq = _id(bridge, _csv(tmp_path, CSV.format(img=str(segredo))))
    r = ok(bridge.importar_csv_confirmar(arq))
    assert r == {"importados": 1, "mensagem": "1 produtos importados com sucesso."}
    nome, qtd, preco, loja, imagem = linha(isolated_db, "SELECT nome, quantidade, preco, loja_id, imagem FROM produtos")[0]
    assert (nome, qtd, preco, loja, imagem) == ("Caneta", 10, 2.5, outra, "")  # loja da sessão; imagem do CSV nunca é copiada
    assert linha(isolated_db, "SELECT COUNT(*) FROM historico WHERE acao='Importar Arquivo'")[0][0] == 1


def test_csv_sem_itens_validos_colunas_e_trial(bridge, isolated_db, tmp_path, monkeypatch):
    login_perfil(bridge, isolated_db, "gerente")
    fail(bridge.importar_csv_confirmar(_id(bridge, _csv(tmp_path, "nome,quantidade,preco\n,1,1\n", "a.csv"))), "INVALID_INPUT", "Nenhum item válido para importar")
    fail(bridge.importar_csv_validar(_id(bridge, _csv(tmp_path, "nome,preco\nA,1\n", "b.csv"))), "INVALID_INPUT", "Colunas obrigatórias não encontradas")
    boa = _id(bridge, _csv(tmp_path, "nome,quantidade,preco\nA,1,1\nB,2,2\n", "c.csv"))
    monkeypatch.setattr(isolated_db, "is_trial_mode", lambda: True)
    for i in range(9):
        inserir_produto(isolated_db, nome=f"P{i}")
    fail(bridge.importar_csv_confirmar(boa), "INVALID_INPUT", "Limite do modo trial atingido (10 produtos).")
    assert linha(isolated_db, "SELECT COUNT(*) FROM produtos")[0][0] == 9


def test_csv_arquivo_so_por_identificador_e_tipo(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    caminho = _csv(tmp_path, CSV.format(img=""))
    for ruim in (str(caminho), "C:\\Windows\\win.ini", "..\\..", None, "", "arq_" + "k" * 30):
        fail(bridge.importar_csv_validar(ruim), "PERMISSION_DENIED")
        fail(bridge.importar_csv_confirmar(ruim), "PERMISSION_DENIED")
    fail(bridge.importar_csv_validar(_id(bridge, tmp_path, "pasta")), "PERMISSION_DENIED")  # pasta não vale como arquivo
    fail(bridge.importar_csv_validar(_id(bridge, _csv(tmp_path, "x", "dados.txt"))), "INVALID_INPUT", "Arquivo inválido. Escolha um arquivo .csv ou .pdf.")
    fail(bridge.importar_csv_validar(_id(bridge, tmp_path / "nao_existe.csv")), "INVALID_INPUT", "Arquivo inválido.")
    assert linha(isolated_db, "SELECT COUNT(*) FROM produtos")[0][0] == 0


# ------------------------------------------------------------------ NF-e
def _cenario_nfe(db, loja_id=1):
    caneta = inserir_produto(db, nome="Caneta", qtd=5, preco=10.0, custo=1.0, codigo_barras="789111", loja_id=loja_id)
    inserir_produto(db, nome="Caneta Alheia", qtd=1, codigo_barras="789111", loja_id=criar_loja(db, "Loja 3"))
    return caneta


def test_nfe_recusa_doctype_e_entity_antes_do_parse(bridge, isolated_db, tmp_path, monkeypatch):
    login_perfil(bridge, isolated_db, "gerente")
    _cenario_nfe(isolated_db)
    chamado = []
    monkeypatch.setattr(isolated_db, "parse_nfe_xml", lambda *a, **k: chamado.append(1) or (False, "não deveria parsear"))
    corpos = {
        "doctype": XML.replace("<nfeProc", '<!DOCTYPE nfeProc [<!ENTITY x "y">]>\n<nfeProc', 1),
        "externa": XML.replace("<nfeProc", '<!DOCTYPE a [<!ENTITY e SYSTEM "file:///C:/Windows/win.ini">]>\n<nfeProc', 1),
        "minusculas": XML.replace("<nfeProc", "<!doctype nfeProc>\n<nfeProc", 1),
        "so_entity": XML.replace("<nfeProc", '<!ENTITY a "b">\n<nfeProc', 1),
    }
    for nome, corpo in corpos.items():
        arq = _id(bridge, _xml(tmp_path, corpo, nome=f"{nome}.xml"))
        for chamada in (lambda: bridge.importar_nfe_analisar(arq), lambda: bridge.importar_nfe_confirmar(arq, {})):
            fail(chamada(), "INVALID_INPUT", "DOCTYPE/ENTITY")
    # UTF-16 também é barrado (sem depender de ASCII puro)
    u16 = tmp_path / "u16.xml"
    u16.write_bytes(corpos["doctype"].encode("utf-16"))
    fail(bridge.importar_nfe_analisar(_id(bridge, u16)), "INVALID_INPUT", "DOCTYPE/ENTITY")
    assert chamado == []  # nenhuma recusa chegou ao parse
    assert linha(isolated_db, "SELECT COUNT(*) FROM nfe_importadas")[0][0] == 0


def test_nfe_analisar_vincula_so_na_loja(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    caneta = _cenario_nfe(isolated_db)
    r = ok(bridge.importar_nfe_analisar(_id(bridge, _xml(tmp_path))))
    assert (r["numero_nfe"], r["fornecedor"]["nome"], r["valor_total"], r["ja_importada"]) == ("123", "Fornecedor X", "40.00", "")
    i0, i1 = r["itens"]
    assert (i0["descricao"], i0["produto_id"], i0["match_type"], i0["quantidade"], i0["valor_unitario"]) == ("Caneta", caneta, "ean", 10, "2.00")
    assert (i1["descricao"], i1["produto_id"], i1["match_type"], i1["codigo"]) == ("Produto Novo", None, "novo", "B2")
    assert [c["nome"] for c in r["catalogo"]] == ["Caneta"]  # produto de outra loja não aparece
    assert r["duplicatas"] == [{"numero": "001", "vencimento": "2026-12-30", "valor": "40.00"}]
    assert "xml_conteudo" not in str(r)


def test_nfe_confirmar_grava_na_loja_e_nao_duplica(bridge, isolated_db, tmp_path):
    outra = criar_loja(isolated_db)
    login_perfil(bridge, isolated_db, "gerente", loja_id=outra)
    caneta = inserir_produto(isolated_db, nome="Caneta", qtd=5, preco=10.0, custo=1.0, codigo_barras="789111", loja_id=outra)
    arq = _id(bridge, _xml(tmp_path))
    r = ok(bridge.importar_nfe_confirmar(arq, {"margem_pct": "50"}))
    assert (r["produtos_criados"], r["produtos_atualizados"], r["contas_lancadas"], r["valor_total"]) == (1, 1, 1, "40.00")
    assert r["mensagem"] == "NF-e #123 importada com sucesso!"
    assert linha(isolated_db, "SELECT quantidade, preco, preco_compra FROM produtos WHERE id=?", (caneta,))[0] == (15, 10.0, 2.0)  # preço maior que o custo é mantido
    novo = linha(isolated_db, "SELECT quantidade, preco, loja_id, categoria, fornecedor_id FROM produtos WHERE nome='Produto Novo'")[0]
    assert novo[:4] == (5, 6.0, outra, "Geral") and novo[4] is not None  # margem 50% sobre 4,00; loja da sessão
    assert linha(isolated_db, "SELECT valor, loja_id FROM contas_pagar")[0] == (40.0, outra)
    assert linha(isolated_db, "SELECT numero_nfe, usuario_id FROM nfe_importadas")[0][0] == "123"
    fail(bridge.importar_nfe_confirmar(arq, {}), "INVALID_INPUT", "Esta NF-e já foi importada em")
    assert linha(isolated_db, "SELECT quantidade FROM produtos WHERE id=?", (caneta,))[0][0] == 15  # segunda tentativa não soma de novo


def test_nfe_vinculo_manual_duplicatas_e_margem_invalida(bridge, isolated_db, tmp_path):
    login_perfil(bridge, isolated_db, "gerente")
    existente = inserir_produto(isolated_db, nome="Outro Nome", qtd=0, preco=1.0)
    alheio = inserir_produto(isolated_db, nome="Alheio", loja_id=criar_loja(isolated_db))
    arq = _id(bridge, _xml(tmp_path))
    fail(bridge.importar_nfe_confirmar(arq, {"mapeamentos": {"1": alheio}}), "INVALID_INPUT", "Produto vinculado não encontrado.")
    fail(bridge.importar_nfe_confirmar(arq, {"mapeamentos": "x"}), "INVALID_INPUT", "Vínculos da NF-e inválidos.")
    fail(bridge.importar_nfe_confirmar(arq, {"mapeamentos": {"a": 1}}), "INVALID_INPUT", "Vínculos da NF-e inválidos.")
    assert linha(isolated_db, "SELECT COUNT(*) FROM nfe_importadas")[0][0] == 0
    r = ok(bridge.importar_nfe_confirmar(arq, {"mapeamentos": {"1": existente}, "lancar_duplicatas": False, "margem_pct": "abc"}))
    assert (r["produtos_criados"], r["produtos_atualizados"], r["contas_lancadas"]) == (1 - 1 + 1, 1, 0)  # item 0 cria (sem Caneta na loja), item 1 vincula
    assert linha(isolated_db, "SELECT quantidade, preco FROM produtos WHERE id=?", (existente,))[0] == (5, 5.4)  # margem inválida -> 35% sobre 4,00
    assert linha(isolated_db, "SELECT COUNT(*) FROM contas_pagar")[0][0] == 0


def test_nfe_xml_invalido_trial_e_arquivo_por_id(bridge, isolated_db, tmp_path, monkeypatch):
    login_perfil(bridge, isolated_db, "gerente")
    fail(bridge.importar_nfe_analisar(_id(bridge, _xml(tmp_path, "<a><b></a>", "ruim.xml"))), "INVALID_INPUT", "Falha ao analisar NF-e XML")
    fail(bridge.importar_nfe_analisar(_id(bridge, _xml(tmp_path, "<a/>", "vazio.xml"))), "INVALID_INPUT", "<infNFe> não encontrada")
    fail(bridge.importar_nfe_analisar(_id(bridge, _csv(tmp_path, "x", "n.txt"))), "INVALID_INPUT", "Arquivo inválido. Escolha um arquivo .xml de NF-e.")
    arq = _id(bridge, _xml(tmp_path))
    monkeypatch.setattr(isolated_db, "is_trial_mode", lambda: True)
    for i in range(10):
        inserir_produto(isolated_db, nome=f"P{i}")
    fail(bridge.importar_nfe_confirmar(arq, {}), "INVALID_INPUT", "Limite do modo trial atingido (10 produtos).")
    assert linha(isolated_db, "SELECT COUNT(*) FROM nfe_importadas")[0][0] == 0
    for ruim in (str(tmp_path / "nfe.xml"), "C:\\Windows\\x.xml", None, "", "arq_" + "q" * 30):
        fail(bridge.importar_nfe_analisar(ruim), "PERMISSION_DENIED")
        fail(bridge.importar_nfe_confirmar(ruim, {}), "PERMISSION_DENIED")
