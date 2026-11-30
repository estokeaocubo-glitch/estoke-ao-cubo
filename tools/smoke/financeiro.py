# -*- coding: utf-8 -*-
"""
Smoke da Frente B (financeiro/relatórios) para ``tools/harness_smoke.py --mode frentes``.

Para cada tela: abre no preview (mock), exercita a ação principal, exige zero erro de console
e grava screenshots 1366x768 em light e dark (``pg_financeiro_<tela>_1366x768_<tema>.png``).
"""
from __future__ import annotations

import json
import pathlib
import time
from typing import Any, Callable

TEMAS = ("light", "dark")


def _preencher(c: Any, seletor: str, valor: str) -> None:
    """Escreve num input/textarea/select e dispara input/change/blur como o teclado faria."""
    c.eval_js(
        "(() => { const el = document.querySelector(%s); el.value = %s;"
        " el.dispatchEvent(new Event('input', {bubbles: true}));"
        " el.dispatchEvent(new Event('change', {bubbles: true}));"
        " el.dispatchEvent(new Event('blur')); })()" % (json.dumps(seletor), json.dumps(valor))
    )


def _clicar(c: Any, seletor: str) -> None:
    c.eval_js("document.querySelector(%s).click()" % json.dumps(seletor))


def _limpar_toasts(c: Any) -> None:
    c.eval_js("(() => { const t = document.querySelector('#toasts'); if (t) t.replaceChildren(); })()")


def _ativo(c: Any, href: str) -> None:
    """O item marcado (aria-current) na sidebar/topbar tem de ser o da tela, nunca o "Início"."""
    atual = c.eval_js("(() => { const e = document.querySelector('.nav-item[aria-current=\"page\"], .tb-btn[aria-current=\"page\"]'); return e ? e.dataset.href : ''; })()")
    assert atual == href, f"Item ativo esperado {href!r}, veio {atual!r}"


_FOTO: list[Callable[[str], None]] = []  # preenchido por rodar(): captura intermediária da aba aberta


def _foto(nome: str) -> None:
    """Screenshot da aba atual (nome vira pg_financeiro_<nome>_1366x768_<tema>.png) depois de o gráfico assentar."""
    time.sleep(0.5)
    if _FOTO:
        _FOTO[0](nome)


def _rolar_para(c: Any, trecho: str) -> None:
    """Leva ao topo da área visível o card cujo título contém o trecho (para fotografar o que fica abaixo da dobra)."""
    c.eval_js(
        "(() => { const t = [...document.querySelectorAll('.card-title')].find((e) => e.textContent.toUpperCase().includes(%s));"
        " if (t) t.scrollIntoView({block: 'start'}); })()" % json.dumps(trecho.upper())
    )


def _texto(c: Any) -> str:
    return c.eval_js("document.body.innerText || ''") or ""


# ---------------------------------------------------------------------------
# Roteiros por tela: (nome do screenshot, rota, seletor de "pronto", função da ação principal)
# ---------------------------------------------------------------------------
def _acao_gastos(c: Any, h: Any) -> None:
    h.wait_text(c, "Gestão de Gastos")
    _preencher(c, "#pgf-gasto-valor", "")
    _clicar(c, "#pgf-gasto-salvar")
    h.wait_text(c, "Valor inválido.")
    _preencher(c, "#pgf-gasto-valor", "123,45")
    _preencher(c, "#pgf-gasto-desc", "Smoke gasto")
    _clicar(c, "#pgf-gasto-salvar")
    h.wait_text(c, "Gasto registrado!")
    h.wait_text(c, "Smoke gasto")
    assert "R$ 123,45" in _texto(c), "gasto novo não apareceu na lista"
    # exclusão com confirmação
    _clicar(c, ".pg-financeiro-lista .btn-icon")
    h.wait_selector(c, ".modal [class*='btn']")
    h.wait_text(c, "Deletar gasto?")
    c.eval_js("document.querySelector('.modal .btn-danger').click()")
    h.wait_text(c, "Gasto removido.")
    _limpar_toasts(c)


def _acao_saldo(c: Any, h: Any) -> None:
    h.wait_text(c, "Gestão de Saldo")
    antes = c.eval_js("document.querySelector('#pgf-saldo-valor').textContent")
    _clicar(c, "#pgf-saldo-adicionar")
    h.wait_text(c, "Digite um valor.")
    _preencher(c, "#pgf-saldo-entrada", "1000,00")
    _preencher(c, "#pgf-saldo-desc", "Smoke entrada")
    _clicar(c, "#pgf-saldo-adicionar")
    h.wait_text(c, "Saldo adicionado!")
    h.wait_text(c, "Smoke entrada")
    depois = c.eval_js("document.querySelector('#pgf-saldo-valor').textContent")
    assert antes != depois, "saldo não mudou após a entrada"
    _limpar_toasts(c)


def _acao_contas_pagar(c: Any, h: Any) -> None:
    h.wait_text(c, "Total Pendente")
    _clicar(c, "#pgf-cp-aba-nova")
    h.wait_selector(c, "#pgf-cp-salvar")
    _clicar(c, "#pgf-cp-salvar")
    h.wait_text(c, "Preencha a descrição.")
    _preencher(c, "#pgf-cp-desc", "Smoke conta")
    _preencher(c, "#pgf-cp-valor", "200,00")
    _preencher(c, "#pgf-cp-parcelas", "2")
    _clicar(c, "#pgf-cp-salvar")
    h.wait_text(c, "Conta registrada!")
    h.wait_text(c, "Smoke conta")
    assert "1/2" in _texto(c) and "2/2" in _texto(c), "parcelas não listadas"
    c.eval_js("document.querySelector('input[name=pgf-cp-sel]').click()")
    h.wait_selector(c, "#pgf-cp-pagar:not([disabled])")
    _clicar(c, "#pgf-cp-pagar")
    h.wait_text(c, "Marcar esta conta como PAGA?")
    c.eval_js("document.querySelector('.modal .btn-primary').click()")
    h.wait_text(c, "Conta quitada com sucesso!")
    _limpar_toasts(c)


def _acao_dre(c: Any, h: Any) -> None:
    h.wait_text(c, "RESULTADO LÍQUIDO")
    c.eval_js("document.querySelector('.seg button[data-valor=ano]').click()")
    h.wait_text(c, "Ano Atual")
    _foto("dre_aba_dre")
    _clicar(c, "#pgf-dre-aba-fluxo")
    h.wait_text(c, "SALDO PROJETADO")  # .card-title usa text-transform: uppercase (innerText respeita)
    c.eval_js("document.querySelector('.seg button[data-valor=\"30\"]').click()")
    h.wait_text(c, "MÉDIA DIÁRIA DE VENDAS")
    assert c.eval_js("!!document.querySelector('canvas, svg.chart, .chart')"), "gráfico do fluxo de caixa ausente"
    _foto("dre_aba_fluxo")
    _clicar(c, "#pgf-dre-aba-comissoes")
    h.wait_text(c, "Total Geral")
    assert "vendedor removido" in _texto(c), "vendedor removido não sinalizado"
    c.eval_js("document.querySelector('.seg button[data-valor=semana]').click()")
    h.wait_text(c, "COMISSÕES DE SERVIÇOS")


def _acao_relatorio_dashboard(c: Any, h: Any) -> None:
    h.wait_text(c, "FATURAMENTO HOJE")
    h.wait_text(c, "PREVISÃO GASTOS (PRÓX. MÊS)")
    h.wait_text(c, "ESTOQUE BAIXO")
    h.wait_text(c, "Vencido em")
    _clicar(c, "#pgf-rel-contador-gerar")  # seletor de pasta do mock devolve um identificador opaco
    h.wait_text(c, "Pacote gerado: pacote_contador_")
    assert "arq_" not in _texto(c), "identificador do seletor vazou para a tela"
    _limpar_toasts(c)


def _abrir_aba(c: Any, h: Any, aba: str, esperado: str) -> None:
    _clicar(c, f"#pgf-rel-aba-{aba}")
    h.wait_text(c, esperado)


def _acao_relatorio(c: Any, h: Any) -> None:
    h.wait_text(c, "FATURAMENTO HOJE")
    # Vendas: cancelamento com motivo + supervisor (fluxo do PDV)
    _abrir_aba(c, h, "vendas", "VENDAS POR FORMA DE PAGAMENTO (MÊS)")
    assert c.eval_js("!document.querySelector('[data-cancelar=\"104\"]')"), "venda sem transação não pode ter botão de cancelar"
    _clicar(c, "[data-cancelar='101']")
    h.wait_text(c, "Cancelar e estornar venda #101")
    _clicar(c, ".modal button[type=submit]")
    h.wait_text(c, "Informe: motivo do cancelamento.")
    _preencher(c, "#pgf-texto-valor", "Cliente desistiu")
    _clicar(c, ".modal button[type=submit]")
    h.wait_selector(c, "#sup-login")
    _preencher(c, "#sup-login", "gerente")
    _preencher(c, "#sup-senha", "senha")
    _clicar(c, ".modal button[type=submit]")
    h.wait_text(c, "Venda cancelada e estornada.")
    assert c.eval_js("!document.querySelector('[data-cancelar=\"101\"]')"), "venda cancelada continuou cancelável"
    assert "Cancelada" in c.eval_js("document.querySelector('#pgf-rel-vendas-tabela').innerText"), "venda cancelada sumiu da lista"
    _clicar(c, "[data-cancelada='101']")
    h.wait_text(c, "Esta venda já está cancelada.")
    _limpar_toasts(c)
    c.eval_js("document.querySelector('.seg button[data-valor=hoje]').click()")
    h.wait_text(c, "VENDAS NO PERÍODO")
    _foto("relatorio_aba_vendas")
    _rolar_para(c, "Vendas por Forma de Pagamento")
    _foto("relatorio_aba_vendas_formas")
    # Lucro & Ranking
    _abrir_aba(c, h, "lucro", "CURVA ABC (PARETO) — MÊS")
    h.wait_text(c, "Classe A: 1")
    _foto("relatorio_aba_lucro_ranking")
    _rolar_para(c, "Curva ABC")
    _foto("relatorio_aba_lucro_ranking_abc")
    # Fiados: cobrança (telefone ausente -> mensagem da spec -> texto pronto) e quitar
    _abrir_aba(c, h, "fiados", "Total pendente")
    _foto("relatorio_aba_fiados")
    _clicar(c, "[data-cobrar='2']")
    h.wait_selector(c, "#pgf-rel-cobr-gerar")
    _preencher(c, "#pgf-rel-cobr-tel", "")
    _clicar(c, "#pgf-rel-cobr-gerar")
    h.wait_text(c, "não possui telefone cadastrado")
    _preencher(c, "#pgf-rel-cobr-tel", "11999998888")
    _clicar(c, "#pgf-rel-cobr-gerar")
    h.wait_selector(c, "#pgf-rel-cobr-pix")
    assert "João da Padaria" in c.eval_js("document.querySelector('#pgf-rel-cobr-msg').value"), "texto da cobrança sem o cliente"
    c.eval_js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))")
    h.wait_selector(c, "[data-quitar='1']")
    _clicar(c, "[data-quitar='1']")
    h.wait_text(c, "Marcar conta #1 como paga?")
    c.eval_js("document.querySelector('.modal .btn-primary').click()")
    h.wait_text(c, "Conta quitada!")
    _limpar_toasts(c)
    # Histórico: filtro por tipo e exportação
    _abrir_aba(c, h, "historico", "Aplicar Filtros")
    _preencher(c, "#pgf-rel-hist-tipo", "Venda")
    _clicar(c, "#pgf-rel-hist-aplicar")
    h.wait_text(c, "Venda #102 concluída")
    assert "Usuário Brian entrou" not in _texto(c), "filtro de tipo não removeu o login"
    _clicar(c, "#pgf-rel-hist-exportar")
    h.wait_text(c, "Relatório exportado!")
    _limpar_toasts(c)
    _foto("relatorio_aba_historico")
    # Fechamentos de caixa
    _abrir_aba(c, h, "fechamentos", "DIFERENÇA ACUMULADA")
    assert c.eval_js("(() => { const b = document.querySelector('[data-pdf]'); const w = document.querySelector('.pg-financeiro-tabela'); return b.getBoundingClientRect().right <= w.getBoundingClientRect().right + 1; })()"), "coluna PDF cortada"
    _foto("relatorio_aba_fechamentos")
    _clicar(c, "[data-pdf='12']")
    h.wait_text(c, "Relatório de fechamento gerado!")
    _limpar_toasts(c)


ROTEIROS: list[tuple[str, str, str, Callable[[Any, Any], None]]] = [
    ("gastos", "/m/gastos", "#pgf-gasto-valor", _acao_gastos),
    ("saldo", "/m/saldo", "#pgf-saldo-entrada", _acao_saldo),
    ("contas_pagar", "/m/contas-pagar", "#pgf-cp-total", _acao_contas_pagar),
    ("dre", "/t/dre", "#pgf-dre-aba-dre", _acao_dre),
    ("relatorio_dashboard", "/t/relatorio", "#pgf-rel-fat-hoje", _acao_relatorio_dashboard),
    ("relatorio", "/t/relatorio", "#pgf-rel-fat-hoje", _acao_relatorio),
]


def rodar(port: int, shot_dir: pathlib.Path, h: Any) -> None:
    """Executa todos os roteiros da frente com um Chrome novo; levanta AssertionError em qualquer falha."""
    base = f"http://127.0.0.1:{port}/dev/preview.html"
    p, wurl, _ = h.start_chrome(f"{base}?perfil=admin&theme=light&route=/inicio&caixa=aberto&clean=1", 1366, 768)
    c = h.CDPClient(wurl)
    try:
        c.call("Runtime.enable")
        c.call("Page.enable")
        c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
        for nome, rota, pronto, acao in ROTEIROS:
            for tema in TEMAS:
                h._navegar(c, f"{base}?perfil=admin&theme={tema}&route={rota}&caixa=aberto&clean=1", pronto)
                time.sleep(0.3)
                _ativo(c, "#" + rota)
                _FOTO.clear()
                _FOTO.append(
                    lambda sub, _t=tema, _r=rota: (
                        _ativo(c, "#" + _r),
                        h._fixar_tema_e_capturar(c, _t, shot_dir / f"pg_financeiro_{sub}_1366x768_{_t}.png", sub),
                    )
                )
                acao(c, h)
                assert c.console_errors == [], f"Erros no console em {nome} ({tema}): {c.console_errors}"
                h._fixar_tema_e_capturar(c, tema, shot_dir / f"pg_financeiro_{nome}_1366x768_{tema}.png", nome)
    finally:
        h.close_chrome(c, p)
