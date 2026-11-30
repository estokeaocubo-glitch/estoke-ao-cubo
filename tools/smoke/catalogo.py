# -*- coding: utf-8 -*-
"""
Smoke da Frente A (catálogo/estoque) no preview (web/dev/preview.html + mock-bridge).

``rodar(port, shot_dir, h)`` é chamado por ``tools/harness_smoke.py --mode frentes`` (``h`` = o módulo do
harness). Para cada tela: abre no preview, exercita a ação principal, exige console limpo e grava
``pg_catalogo_<tela>_1366x768_<tema>.png`` em light e dark.

Rotas: o menu do mock já traz as ações reais (kit_manager, lista_reposicao, categorias_manager, ...), então
todas as telas da sidebar abrem pela rota real ``/m/<slug>`` e as da topbar por ``/t/<slug>``, o mesmo caminho do
main.js. Cada abertura confere que o item ativo da sidebar/topbar (``aria-current="page"``) é o da tela.
"""
from __future__ import annotations

import json
import pathlib
import time

TEMAS = ("light", "dark")


def _url(base: str, tema: str, rota: str) -> str:
    return f"{base}?perfil=admin&theme={tema}&route={rota}&caixa=aberto&clean=1"


def _definir(c, seletor: str, valor: str) -> None:
    """Define o valor de um campo e dispara input/change/blur como o teclado faria."""
    c.eval_js(
        f"(() => {{ const el = document.querySelector({json.dumps(seletor)}); el.value = {json.dumps(valor)}; "
        "el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); "
        "el.dispatchEvent(new Event('blur')); })()"
    )


def _clicar(c, seletor: str) -> None:
    c.eval_js(f"document.querySelector({json.dumps(seletor)}).click()")


def _ativo(c, href: str) -> None:
    """O item marcado (aria-current) na sidebar/topbar tem de ser o da tela, nunca o "Início"."""
    atual = c.eval_js("(() => { const e = document.querySelector('.nav-item[aria-current=\"page\"], .tb-btn[aria-current=\"page\"]'); return e ? e.dataset.href : ''; })()")
    assert atual == href, f"Item ativo esperado {href!r}, veio {atual!r}"


def _abrir(h, c, base: str, tema: str, rota: str, seletor: str) -> None:
    """Abre a tela pela rota real (/m/<slug> da sidebar ou /t/<slug> da topbar) e confere o item ativo."""
    h._navegar(c, _url(base, tema, rota), seletor)
    _ativo(c, "#" + rota)


def _capturar(h, c, tema: str, shot_dir: pathlib.Path, tela: str) -> None:
    c.eval_js("(() => { const t = document.querySelector('#toasts'); if (t) t.innerHTML = ''; })()")
    h._fixar_tema_e_capturar(c, tema, shot_dir / f"pg_catalogo_{tela}_1366x768_{tema}.png", f"catalogo {tela}")


def _fechar_topo(c) -> None:
    """Fecha só o modal do topo da pilha (o último aberto)."""
    c.eval_js("(() => { const b = document.querySelectorAll(\".pg-catalogo-modal button[aria-label='Fechar']\"); b[b.length - 1].click(); })()")


def _sem_erros(c, rotulo: str) -> None:
    assert c.console_errors == [], f"Erros no console ({rotulo}): {c.console_errors}"


def _texto(c, seletor: str) -> str:
    return c.eval_js(f"(document.querySelector({json.dumps(seletor)}) || {{}}).innerText || ''") or ""


def _esperar_texto(h, c, texto: str) -> None:
    h.wait_text(c, texto)


# ---------------------------------------------------------------- telas
def _adicionar(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/t/adicionar", "#pg-add-nome")
    h.wait_selector(c, "[data-prod-id]")
    # produto existente: sem seleção, quantidade inválida, depois seleciona e repõe estoque (mensagens do legado)
    _clicar(c, "#pg-add-estoque")
    _esperar_texto(h, c, "Selecione um produto da lista.")
    _definir(c, "#pg-add-busca", "zzzz-inexistente")
    time.sleep(0.6)
    _esperar_texto(h, c, "Nenhum produto encontrado com esses filtros.")
    _definir(c, "#pg-add-busca", "")
    time.sleep(0.6)
    h.wait_selector(c, "[data-prod-id]")
    _clicar(c, "[data-prod-id='2']")
    _definir(c, "#pg-add-qtd", "0")
    _clicar(c, "#pg-add-estoque")
    _esperar_texto(h, c, "Informe uma quantidade válida.")
    _definir(c, "#pg-add-qtd", "5")
    _clicar(c, "#pg-add-estoque")
    _esperar_texto(h, c, "+5 unidades adicionadas a 'Tecido Malha 1m'! Novo estoque: 8")
    # precificação: margem padrão 20 e modal "Cálculo Realizado" com custo base e fórmula
    assert c.eval_js("document.querySelector('#pg-add-margem').value") == "20", "margem padrão deve ser 20"
    _definir(c, "#pg-add-compra", "80,00")
    _clicar(c, "#pg-add-ia")
    _esperar_texto(h, c, "Cálculo Realizado")
    _esperar_texto(h, c, "Custo Base: R$ 80,00")
    _esperar_texto(h, c, "Fórmula:")
    _clicar(c, ".pg-catalogo-modal button[aria-label='Fechar']")
    # produto novo: validação (nome vazio) e cadastro
    _clicar(c, "#pg-add-confirmar")
    _esperar_texto(h, c, "Nome é obrigatório")
    _definir(c, "#pg-add-nome", "Bolsa de Lona")
    _definir(c, "#pg-add-nqtd", "7")
    _definir(c, "#pg-add-compra", "20,00")
    _definir(c, "#pg-add-venda", "39,90")
    h.wait_selector(c, "#pg-add-lucro:not(:empty)")
    _esperar_texto(h, c, "Markup:")
    _clicar(c, "#pg-add-confirmar")
    _esperar_texto(h, c, "Produto cadastrado com sucesso!")
    _capturar(h, c, tema, shot_dir, "adicionar")


def _lista(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/t/lista", "[data-prod-id]")
    _esperar_texto(h, c, "4 itens")
    h.wait_selector(c, "[data-prod-id='1'] img")
    assert c.eval_js("(() => { const i = document.querySelector(\"[data-prod-id='1'] img\"); return i.complete && i.naturalWidth > 0 && i.getBoundingClientRect().width === 40 && i.getBoundingClientRect().height === 40; })()"), "miniatura 40x40 não carregou"
    assert c.eval_js("getComputedStyle([...document.querySelectorAll('th')].find((e) => e.textContent === 'Ações')).textAlign") == "right", "cabeçalho Ações deve alinhar à direita"
    _definir(c, "#pg-lista-busca", "camiseta")
    time.sleep(0.6)
    _esperar_texto(h, c, "1 item")
    _definir(c, "#pg-lista-busca", "")
    time.sleep(0.6)
    _clicar(c, "[data-prod-id='1'] [data-acao='editar']")
    h.wait_selector(c, "#pg-ed-salvar")
    _clicar(c, "#pg-ed-sugerir")
    _esperar_texto(h, c, "Cálculo Realizado")
    _esperar_texto(h, c, "Custo Base:")
    _fechar_topo(c)
    _definir(c, "#pg-ed-qtd", "30")
    _clicar(c, "#pg-ed-salvar")
    _esperar_texto(h, c, "Produto atualizado!")
    # D3: aba Gastos (API da Frente B) com edição pelo modal
    c.eval_js("document.querySelector(\"[data-aba='gasto']\").click()")
    h.wait_selector(c, "[data-gasto-id]")
    _clicar(c, "[data-gasto-id] [data-acao='editar']")
    h.wait_selector(c, "#pg-eg-salvar")
    _definir(c, "#pg-eg-descricao", "Gasto editado pelo smoke")
    _clicar(c, "#pg-eg-salvar")
    _esperar_texto(h, c, "Gasto atualizado!")
    _esperar_texto(h, c, "Gasto editado pelo smoke")
    _capturar(h, c, tema, shot_dir, "lista_gastos")
    c.eval_js("document.querySelector(\"[data-aba='tarefa']\").click()")
    h.wait_selector(c, "[data-tarefa-id]")
    _clicar(c, "[data-tarefa-id='3'] [data-acao='remover']")
    h.wait_selector(c, "[data-confirmar]")
    _clicar(c, "[data-confirmar]")
    _esperar_texto(h, c, "Item removido!")
    _capturar(h, c, tema, shot_dir, "lista")


def _kits(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/m/kits", "#pg-kit-nome")
    h.wait_selector(c, "[data-kit-id]")
    _clicar(c, "#pg-kit-salvar")
    _esperar_texto(h, c, "Defina um nome para o kit.")
    _clicar(c, "[data-prod-id='1'] button")
    h.wait_selector(c, "#pg-kit-qtd-ok")
    _definir(c, "#pg-kit-qtd", "2")
    _clicar(c, "#pg-kit-qtd-ok")
    _esperar_texto(h, c, "2un - Camiseta Básica")
    _definir(c, "#pg-kit-nome", "Kit Verão")
    _definir(c, "#pg-kit-preco", "89,90")
    _clicar(c, "#pg-kit-salvar")
    _esperar_texto(h, c, "Kit criado com sucesso!")
    h.wait_text(c, "Kit Verão")
    _capturar(h, c, tema, shot_dir, "kits")


def _reposicao(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/m/reposicao", "#pg-repo-copiar")
    h.wait_selector(c, "[data-prod-id]")
    _esperar_texto(h, c, "repor 2")
    _clicar(c, "#pg-repo-atualizar")
    h.wait_selector(c, "[data-prod-id]")
    _capturar(h, c, tema, shot_dir, "reposicao")
    _clicar(c, "#pg-repo-compras")
    h.wait_selector(c, "#pg-cmp-recalcular")
    _ativo(c, "#/m/compras")


def _categorias(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/m/categorias", "#pg-cat-nova")
    h.wait_selector(c, "[data-cat='Material']")
    _clicar(c, "#pg-cat-add")
    _esperar_texto(h, c, "Digite um nome para a categoria.")
    _definir(c, "#pg-cat-nova", "Material")
    _clicar(c, "#pg-cat-add")
    _esperar_texto(h, c, "Categoria 'Material' já existe.")
    _definir(c, "#pg-cat-nova", "Brinde")
    _clicar(c, "#pg-cat-add")
    _esperar_texto(h, c, "Categoria 'Brinde' adicionada!")
    h.wait_selector(c, "[data-cat='Brinde']")
    _clicar(c, "[data-cat='Brinde'] [data-acao='subcategoria']")
    h.wait_selector(c, "#pg-cat-nome")
    _definir(c, "#pg-cat-nome", "Linho")
    _clicar(c, "#pg-cat-nome-ok")
    h.wait_selector(c, "[data-cat='Brinde'] [data-sub='Linho']")
    _clicar(c, "[data-cat='Material'] [data-sub='Malha'] [data-acao='tamanho']")
    h.wait_selector(c, "#pg-cat-nome")
    _definir(c, "#pg-cat-nome", "xg")
    _clicar(c, "#pg-cat-nome-ok")
    _esperar_texto(h, c, "XG")
    _capturar(h, c, tema, shot_dir, "categorias")


def _fornecedores(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/m/fornecedores", "#pg-forn-add")
    h.wait_selector(c, "[data-forn-id]")
    _clicar(c, "#pg-forn-add")
    _esperar_texto(h, c, "Preencha todos os campos.")
    _definir(c, "#pg-forn-nome", "Distribuidora Norte")
    _definir(c, "#pg-forn-contato", "(21) 98888-1111")
    _definir(c, "#pg-forn-produto_fornecido", "Aviamentos")
    _clicar(c, "#pg-forn-add")
    _esperar_texto(h, c, "Item adicionado!")
    _esperar_texto(h, c, "Distribuidora Norte - (21) 98888-1111 - Aviamentos")
    _clicar(c, "[data-forn-id='1'] [data-acao='remover']")
    h.wait_selector(c, "[data-confirmar]")
    _clicar(c, "[data-confirmar]")
    _esperar_texto(h, c, "Item removido!")
    _capturar(h, c, tema, shot_dir, "fornecedores")


def _trocas(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/m/trocas", "#pg-troca-confirmar")
    h.wait_selector(c, "#pg-troca-dev option")
    _definir(c, "#pg-troca-qtd-dev", "0")
    _clicar(c, "#pg-troca-confirmar")
    _esperar_texto(h, c, "Quantidade devolvida inválida.")
    _definir(c, "#pg-troca-qtd-dev", "1")
    _definir(c, "#pg-troca-dev", "1")
    _definir(c, "#pg-troca-novo", "4")
    _definir(c, "#pg-troca-qtd-nova", "99")
    _clicar(c, "#pg-troca-confirmar")
    _esperar_texto(h, c, "Estoque insuficiente do produto novo. Disponível: 12")
    _definir(c, "#pg-troca-qtd-nova", "2")
    _definir(c, "#pg-troca-dif", "-5,50")
    _definir(c, "#pg-troca-obs", "Tamanho errado")
    _clicar(c, "#pg-troca-confirmar")
    _esperar_texto(h, c, "Troca registrada com sucesso!")
    _esperar_texto(h, c, "Tamanho errado")
    _capturar(h, c, tema, shot_dir, "trocas")


def _insumos(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/m/insumos", "[data-insumo-id]")
    _esperar_texto(h, c, "BAIXO")
    _clicar(c, "[data-aba='baixa']")
    h.wait_selector(c, "#pg-ins-baixar")
    _clicar(c, "#pg-ins-baixar")
    _esperar_texto(h, c, "Quantidade inválida.")
    _definir(c, "#pg-ins-insumo", "202")
    _definir(c, "#pg-ins-qtd", "2,5")
    _clicar(c, "#pg-ins-baixar")
    _esperar_texto(h, c, "Baixa de 2.5 de 'Açúcar' registrada.")
    _esperar_texto(h, c, "-2,5 · Uso diário")
    _clicar(c, "[data-aba='fichas']")
    h.wait_selector(c, "[data-ficha-id='1']")
    _clicar(c, "[data-ficha-id='1'] [data-acao='ver']")
    _esperar_texto(h, c, "Fermento")
    _clicar(c, ".pg-catalogo-modal button[aria-label='Fechar']")
    _clicar(c, "#pg-ins-nova-ficha")
    h.wait_selector(c, "#pg-ficha-salvar")
    _clicar(c, "#pg-ficha-salvar")
    _esperar_texto(h, c, "Nome da ficha é obrigatório.")
    _definir(c, "#pg-ficha-nome", "Receita Bolo")
    _definir(c, "#pg-ficha-rend", "5")
    c.eval_js("(() => { const l = document.querySelector('.pg-catalogo-ficha-linha'); const q = l.querySelector('input'); q.value = '1'; q.dispatchEvent(new Event('input', {bubbles: true})); })()")
    _clicar(c, "#pg-ficha-salvar")
    _esperar_texto(h, c, "Ficha 'Receita Bolo' criada!")
    h.wait_text(c, "Receita Bolo")
    _capturar(h, c, tema, shot_dir, "insumos")


def _producao(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/m/producao", "#pg-prod-produzir")
    h.wait_selector(c, "#pg-prod-insumos li")
    _clicar(c, "#pg-prod-produzir")
    _esperar_texto(h, c, "Quantidade inválida.")
    _definir(c, "#pg-prod-qtd", "500")
    _clicar(c, "#pg-prod-produzir")
    _esperar_texto(h, c, "Insumo 'Açúcar' insuficiente.")
    _definir(c, "#pg-prod-qtd", "50")
    _definir(c, "#pg-prod-obs", "Lote da manhã")
    _clicar(c, "#pg-prod-produzir")
    _esperar_texto(h, c, "50 unidades de 'Caneca Personalizada' produzidas com sucesso!")
    _esperar_texto(h, c, "Lote da manhã")
    _capturar(h, c, tema, shot_dir, "producao")


def _inventario(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/m/inventario", "#pg-inv-scan")
    h.wait_selector(c, "#pg-inv-sessao option[value]")
    _definir(c, "#pg-inv-scan", "999")
    _clicar(c, "#pg-inv-registrar")
    _esperar_texto(h, c, "Produto não encontrado para '999'.")
    _definir(c, "#pg-inv-scan", "30*7891000100103")
    _clicar(c, "#pg-inv-registrar")
    _esperar_texto(h, c, "Camiseta Básica -> Contado: 30")
    _esperar_texto(h, c, "Cego")
    _clicar(c, "#pg-inv-exportar")
    _esperar_texto(h, c, "Clique em 'Revelar Divergências' antes de exportar o relatório completo.")
    _clicar(c, "#pg-inv-revelar")
    _esperar_texto(h, c, "Divergentes: 1")
    _clicar(c, "#pg-inv-exportar")
    _esperar_texto(h, c, "Relatório salvo na pasta escolhida: inventario_")
    _capturar(h, c, tema, shot_dir, "inventario")
    _clicar(c, "#pg-inv-aplicar")
    h.wait_selector(c, "#pg-inv-motivo-ok")
    _clicar(c, "#pg-inv-motivo-ok")
    _esperar_texto(h, c, "Motivo do ajuste é obrigatório.")
    _definir(c, "#pg-inv-motivo", "Contagem anual")
    _clicar(c, "#pg-inv-motivo-ok")
    _esperar_texto(h, c, "Ajuste concluído com sucesso! 1 item(ns) atualizado(s) no estoque.")


def _compras(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/m/compras", "#pg-cmp-recalcular")
    h.wait_selector(c, "#pg-cmp-tabela [data-produto-id]")
    _esperar_texto(h, c, "CRÍTICA")
    _clicar(c, "[data-janela='90']")
    _esperar_texto(h, c, "giro dos últimos 90 dias")
    _definir(c, "#pg-cmp-cobertura", "abc")
    _clicar(c, "#pg-cmp-recalcular")
    _esperar_texto(h, c, "produto(s)")
    _clicar(c, "#pg-cmp-pdf")
    _esperar_texto(h, c, "Relatório de compras salvo na pasta escolhida: sugestao_compras_")
    _capturar(h, c, tema, shot_dir, "compras")
    _clicar(c, "#pg-cmp-pedidos")
    h.wait_selector(c, "[data-copiar]")
    _esperar_texto(h, c, "O envio automático por WhatsApp ainda não está ligado nesta versão.")


def _etiquetas(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/m/etiquetas", "#pg-etq-gerar")
    h.wait_selector(c, "#pg-etq-tabela [data-prod-id]")
    _clicar(c, "#pg-etq-gerar")
    _esperar_texto(h, c, "Selecione ao menos um produto.")
    _clicar(c, "[data-prod-id='1']")
    _clicar(c, "[data-prod-id='4']")
    _esperar_texto(h, c, "2 produto(s) selecionado(s).")
    _definir(c, "#pg-etq-copias", "2")
    c.eval_js("document.querySelector('#pg-etq-qr').click()")
    _clicar(c, "#pg-etq-gerar")
    _esperar_texto(h, c, "4 etiqueta(s) gerada(s) na pasta escolhida.")
    _capturar(h, c, tema, shot_dir, "etiquetas")


def _importar_csv(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/t/adicionar", "#pg-add-imp-csv")
    _clicar(c, "#pg-add-imp-csv")
    h.wait_selector(c, "#pg-imp-procurar")
    _clicar(c, "#pg-imp-procurar")
    _esperar_texto(h, c, "Concluído com 2 inconsistência(s)")
    _esperar_texto(h, c, "Linha 5 | Produto: Borracha")
    _esperar_texto(h, c, "Importar apenas 3 válidos (desconsiderar erros)")
    _capturar(h, c, tema, shot_dir, "importar_csv")
    _clicar(c, "#pg-imp-confirmar")
    _esperar_texto(h, c, "3 produtos importados com sucesso.")


def _importar_nfe(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/t/adicionar", "#pg-add-imp-nfe")
    _clicar(c, "#pg-add-imp-nfe")
    h.wait_selector(c, "#pg-nfe-procurar")
    _clicar(c, "#pg-nfe-procurar")
    _esperar_texto(h, c, "Fornecedor X")
    _esperar_texto(h, c, "Lançar 1 duplicata(s) em Contas a Pagar")
    _clicar(c, "[data-item-idx='1']")
    h.wait_selector(c, "#pg-nfe-aplicar")
    _definir(c, "#pg-nfe-vinculo", "4")
    _clicar(c, "#pg-nfe-aplicar")
    _esperar_texto(h, c, "Caneca Personalizada")
    _capturar(h, c, tema, shot_dir, "importar_nfe")
    _clicar(c, "#pg-nfe-confirmar")
    _esperar_texto(h, c, "Produtos vinculados/atualizados")


def _imagens_lote(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/t/adicionar", "#pg-add-imp-img")
    _clicar(c, "#pg-add-imp-img")
    h.wait_selector(c, "#pg-img-procurar")
    _clicar(c, "#pg-img-procurar")
    _esperar_texto(h, c, "5 imagem(ns) encontrada(s); 3 com produto correspondente.")
    _esperar_texto(h, c, "Código de Barras")
    _esperar_texto(h, c, "O arquivo não é uma imagem válida.")
    _esperar_texto(h, c, "Associar 3 Imagens")
    _capturar(h, c, tema, shot_dir, "imagens_lote")
    _clicar(c, "#pg-img-confirmar")
    _esperar_texto(h, c, "3 imagens associadas aos produtos com sucesso!")


def _qr_produto(h, c, base, tema, shot_dir):
    _abrir(h, c, base, tema, "/t/lista", "[data-prod-id]")
    _clicar(c, "[data-prod-id='1'] [data-acao='qr']")
    h.wait_selector(c, "#pg-qr-area svg")
    ruim = c.eval_js("document.querySelectorAll('#pg-qr-area [style], #pg-qr-area script, #pg-qr-area [onload]').length")
    assert ruim == 0, "SVG do QR com style/script/evento"
    _capturar(h, c, tema, shot_dir, "qr_produto")
    _clicar(c, "#pg-qr-salvar")
    _esperar_texto(h, c, "QR Code salvo na pasta escolhida: qrcode_")


# @@TELAS@@

TELAS = (
    ("adicionar", _adicionar),
    ("lista", _lista),
    ("kits", _kits),
    ("reposicao", _reposicao),
    ("categorias", _categorias),
    ("fornecedores", _fornecedores),
    ("trocas", _trocas),
    ("insumos", _insumos),
    ("producao", _producao),
    ("inventario", _inventario),
    ("compras", _compras),
    ("etiquetas", _etiquetas),
    ("importar_csv", _importar_csv),
    ("importar_nfe", _importar_nfe),
    ("imagens_lote", _imagens_lote),
    ("qr_produto", _qr_produto),
    # @@REGISTRO@@
)


def rodar(port: int, shot_dir: pathlib.Path, h) -> None:
    base = f"http://127.0.0.1:{port}/dev/preview.html"
    for nome, funcao in TELAS:
        for tema in TEMAS:
            p, wurl, _ = h.start_chrome("about:blank", 1366, 768)  # a única carga é a do _navegar
            c = h.CDPClient(wurl)
            try:
                c.call("Runtime.enable")
                c.call("Page.enable")
                c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
                funcao(h, c, base, tema, shot_dir)
                _sem_erros(c, f"{nome} {tema}")
            finally:
                h.close_chrome(c, p)
        print(f"SMOKE_CATALOGO_OK {nome}", flush=True)
