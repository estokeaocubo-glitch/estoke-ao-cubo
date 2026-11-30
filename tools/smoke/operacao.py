# -*- coding: utf-8 -*-
"""Smoke da Frente C (operação/config/IA): cada tela abre no preview, exercita a ação principal,
não deve gerar erro de console e é fotografada em 1366x768 nos temas light e dark.

``rodar(port, shot_dir, h)`` é chamado por ``tools/harness_smoke.py --mode frentes``; ``h`` é o módulo do harness.
"""
from __future__ import annotations

import json
import pathlib
import time
from typing import Callable

TEMAS = ("light", "dark")


def _url(port: int, tema: str, rota: str, nicho: str = "variados", perfil: str = "admin") -> str:
    return (
        f"http://127.0.0.1:{port}/dev/preview.html?perfil={perfil}&theme={tema}&nicho={nicho}"
        f"&route={rota}&caixa=aberto&clean=1"
    )


def _js(c, expr: str):
    return c.eval_js(expr)


def _clicar(c, seletor: str) -> None:
    c.eval_js(f"document.querySelector({json.dumps(seletor)}).click()")


def _preencher(c, seletor: str, valor: str) -> None:
    c.eval_js(
        f"(() => {{ const e = document.querySelector({json.dumps(seletor)}); e.value = {json.dumps(valor)}; "
        f"e.dispatchEvent(new Event('input', {{bubbles: true}})); e.dispatchEvent(new Event('change', {{bubbles: true}})); }})()"
    )


def _enviar(c, seletor_form: str) -> None:
    c.eval_js(f"document.querySelector({json.dumps(seletor_form)}).requestSubmit()")


def _esperar(c, expr: str, timeout: float = 8.0) -> None:
    """Espera uma expressão JS verdadeira (útil quando o CSS muda a caixa do texto visível)."""
    fim = time.monotonic() + timeout
    while time.monotonic() < fim:
        if c.eval_js(expr):
            return
        time.sleep(0.1)
    raise AssertionError(f"Condição não atingida: {expr}")


def _texto_em(c, seletor: str, trecho: str) -> None:
    _esperar(c, f"(document.querySelector({json.dumps(seletor)})?.textContent || '').includes({json.dumps(trecho)})")


def _foto(c, h, shot_dir: pathlib.Path, tela: str, tema: str) -> None:
    c.eval_js("(() => { const t = document.querySelector('#toasts'); if (t) t.innerHTML = ''; })()")
    h._fixar_tema_e_capturar(c, tema, shot_dir / f"pg_operacao_{tela}_1366x768_{tema}.png", f"operacao {tela}")


def _ativo(c, rota: str) -> None:
    """O item marcado (aria-current) na sidebar/topbar tem de ser o da tela, nunca o "Início"."""
    seletor = ".nav-item[aria-current=\"page\"], .tb-btn[aria-current=\"page\"]"
    _esperar(c, f"!!document.querySelector('{seletor}')")
    atual = c.eval_js(f"(() => {{ const e = document.querySelector('{seletor}'); return e ? e.dataset.href : ''; }})()")
    assert atual == "#" + rota, f"Item ativo esperado {'#' + rota!r}, veio {atual!r}"


def _abrir(c, h, port: int, tema: str, rota: str, seletor: str, **kw) -> None:
    c.call("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
    try:
        h._navegar(c, _url(port, tema, rota, **kw), seletor)
    except AssertionError:
        # diagnóstico: mostra o que a tela exibiu e os erros de console antes de falhar
        corpo = c.eval_js("(document.querySelector('#content') || document.body).innerText.slice(0, 300)")
        raise AssertionError(f"{rota}: seletor {seletor} ausente. Conteúdo: {corpo!r}. Console: {c.console_errors}") from None
    _ativo(c, rota)
    time.sleep(0.3)


# --------------------------------------------------------------------------- clientes
def _clientes(c, h, port, shot_dir, tema):
    _abrir(c, h, port, tema, "/m/clientes", "#cli-nome")
    h.wait_text(c, "Maria Silva")
    _preencher(c, "#cli-nome", "Cliente Smoke")
    _preencher(c, "#cli-contato", "11 90000-0000")
    _enviar(c, "form.card")
    h.wait_text(c, "Cliente Smoke")
    _ativo(c, "/m/clientes")
    _foto(c, h, shot_dir, "clientes", tema)  # aba Clientes
    _clicar(c, "#tab-cli-historico")
    h.wait_selector(c, "#cli-hist-sel")
    _js(c, "document.querySelector('#cli-hist-sel').value = '1'")
    _clicar(c, "#cli-hist-ver")
    _texto_em(c, "#cli-hist-total", "Total gasto: R$ 92,00 | 2 compras")
    _foto(c, h, shot_dir, "clientes_historico", tema)
    _clicar(c, "#tab-cli-fidelidade")
    h.wait_text(c, "100 pontos = R$ 10")
    _ativo(c, "/m/clientes")
    _foto(c, h, shot_dir, "clientes_fidelidade", tema)  # aba Fidelidade


# --------------------------------------------------------------------------- vendedores
def _vendedores(c, h, port, shot_dir, tema):
    _abrir(c, h, port, tema, "/m/vendedores", "#vend-nome")
    h.wait_text(c, "Ana Souza")
    _preencher(c, "#vend-nome", "Vendedor Smoke")
    _preencher(c, "#vend-com", "4")
    _enviar(c, "form.card")
    h.wait_text(c, "Vendedor Smoke")
    _foto(c, h, shot_dir, "vendedores", tema)
    _clicar(c, "#tab-vend-desempenho")
    h.wait_text(c, "Ana Souza")
    _texto_em(c, ".pg-operacao-fid-card", "12 vendas")


# --------------------------------------------------------------------------- anota tudo
def _anota_tudo(c, h, port, shot_dir, tema):
    _abrir(c, h, port, tema, "/m/anota-tudo", "#anot-titulo")
    h.wait_text(c, "Repor estoque de café")
    _preencher(c, "#anot-titulo", "Nota do smoke")
    _preencher(c, "#anot-descricao", "Descrição longa o bastante para passar.")
    _enviar(c, "form.card")
    h.wait_text(c, "Nota do smoke")
    _preencher(c, "input[type=search]", "smoke")
    _esperar(c, "document.querySelectorAll('#anot-lista article').length === 1")
    _foto(c, h, shot_dir, "anota_tudo", tema)


# --------------------------------------------------------------------------- mesas
def _mesas(c, h, port, shot_dir, tema):
    _abrir(c, h, port, tema, "/m/mesas", "#mesa-qtd", nicho="restaurante")
    _esperar(c, "document.querySelectorAll('.pg-operacao-mesa').length === 3")
    _preencher(c, "#mesa-qtd", "2")
    _js(c, "document.querySelector('#mesa-area').value = 'Varanda'")
    _enviar(c, "form.card")
    _esperar(c, "document.querySelectorAll('.pg-operacao-mesa').length === 5")
    _foto(c, h, shot_dir, "mesas", tema)
    _clicar(c, "[data-mesa-id='2'] .btn-primary")  # abrir comanda em mesa livre: vai para o editor em /m/comandas
    _esperar(c, "!!document.querySelector('#cmd-cardapio')")
    h.wait_text(c, "Comanda #2")
    _ativo(c, "/m/comandas")


# --------------------------------------------------------------------------- comandas
def _comandas(c, h, port, shot_dir, tema):
    _abrir(c, h, port, tema, "/m/comandas", "#cmd-abertas", nicho="restaurante")
    h.wait_text(c, "Comanda #1")
    _clicar(c, "[data-comanda-id='1'] .btn-primary")  # editar
    _esperar(c, "!!document.querySelector('#cmd-itens')")
    _texto_em(c, "#cmd-total", "R$ 54.50")
    # Obs, Qtd e "+" na mesma linha e sem recuo do ul
    _esperar(c, """(() => { const li = document.querySelector("[data-produto-id='2']"); if (!li) return false;
      const tops = [...li.querySelectorAll('input, button')].map((e) => { const r = e.getBoundingClientRect(); return r.top + r.height / 2; });
      const ul = document.querySelector('#cmd-cardapio');
      return tops.length === 3 && Math.max(...tops) - Math.min(...tops) < 3 && getComputedStyle(ul).paddingLeft === '0px'; })()""")
    _clicar(c, "[data-produto-id='2'] .btn-primary")  # adiciona Biscoito Integral
    _texto_em(c, "#cmd-total", "R$ 64.50")
    _foto(c, h, shot_dir, "comandas", tema)
    # D5: fechar abre o modal de pagamento; Misto com taxa de 10% (64.50 + 6.45 = 70.95)
    _clicar(c, "#cmd-fechar")
    _esperar(c, "!!document.querySelector('#cmd-fechar-total')")
    _texto_em(c, "#cmd-fechar-total", "R$ 64,50")
    c.eval_js("""(() => { const f = document.querySelector('#cmd-forma'); f.value = 'Misto'; f.dispatchEvent(new Event('change'));
      const t = document.querySelector('#cmd-taxa'); t.checked = true; t.dispatchEvent(new Event('change'));
      const d = document.querySelector('#cmd-misto-dinheiro'); d.value = '50,00'; d.dispatchEvent(new Event('input'));
      const p = document.querySelector('#cmd-misto-pix'); p.value = '20,95'; p.dispatchEvent(new Event('input')); })()""")
    _texto_em(c, "#cmd-fechar-total", "R$ 70,95")
    _foto(c, h, shot_dir, "comandas_fechar", tema)
    _clicar(c, "#cmd-fechar-confirmar")
    _esperar(c, "!document.querySelector('#cmd-fechar-total') || !!document.querySelector('.pg-operacao-modal .alert-danger:not([hidden])')")
    erro = c.eval_js("(document.querySelector('.pg-operacao-modal .alert-danger:not([hidden])') || {}).textContent || ''")
    assert not erro, f"Fechar comanda falhou no preview: {erro}"
    # volta para a lista (sem abertas, a aba mostra o estado vazio) e a comanda aparece no histórico
    _esperar(c, "!!document.querySelector('#tab-cmd-historico') && !document.querySelector('#cmd-itens')")
    _clicar(c, "#tab-cmd-historico")
    _esperar(c, "!!document.querySelector('#cmd-historico')")


# --------------------------------------------------------------------------- cozinha
def _cozinha(c, h, port, shot_dir, tema):
    _abrir(c, h, port, tema, "/m/cozinha", "#coz-colunas", nicho="restaurante")
    _esperar(c, "document.querySelectorAll('#coz-colunas [data-item-id]').length >= 2")
    _clicar(c, "[data-coluna='Recebido'] [data-item-id] .btn-primary")  # Recebido -> Preparando
    _esperar(c, "document.querySelectorAll('[data-coluna=\"Preparando\"] [data-item-id]').length === 2")
    _foto(c, h, shot_dir, "cozinha", tema)


# --------------------------------------------------------------------------- estabelecimento
def _estabelecimento(c, h, port, shot_dir, tema):
    _abrir(c, h, port, tema, "/m/estabelecimento", "#est-area")
    h.wait_text(c, "Organizar vitrine")
    _preencher(c, "#est-area", "Cozinha")
    _preencher(c, "#est-tarefa", "Limpar coifa do smoke")
    _enviar(c, "form.card")
    h.wait_text(c, "Limpar coifa do smoke")
    _clicar(c, "[data-tarefa-id='3'] .btn:not(.btn-danger)")  # Pendente -> Em Progresso
    _esperar(c, "(document.querySelector('[data-tarefa-id=\"3\"] .pg-operacao-status')?.textContent || '') === 'Em Progresso'")
    _foto(c, h, shot_dir, "estabelecimento", tema)


# --------------------------------------------------------------------------- lojas e usuários
def _lojas_usuarios(c, h, port, shot_dir, tema):
    _abrir(c, h, port, tema, "/m/lojas-usuarios", "#lu-form-loja")
    h.wait_text(c, "Matriz Centro")
    _preencher(c, "#lu-loja-nome", "Filial Smoke")
    _enviar(c, "#lu-form-loja")
    h.wait_text(c, "Filial Smoke")
    _foto(c, h, shot_dir, "lojas_usuarios", tema)
    _clicar(c, "#lu-novo")
    h.wait_selector(c, "#lu-form-usuario")
    _preencher(c, "#lu-u-nome", "Usuário Smoke")
    _preencher(c, "#lu-u-login", "smoke_" + tema)
    _preencher(c, "#lu-u-senha", "Senha@Forte2026")
    _enviar(c, "#lu-form-usuario")
    h.wait_text(c, "Usuário Smoke")
    _esperar(c, "!document.body.innerText.includes('Senha@Forte2026')")  # a senha nunca aparece na tela


# --------------------------------------------------------------------------- config
def _config(c, h, port, shot_dir, tema):
    _abrir(c, h, port, tema, "/m/config", "#imp-form")
    _esperar(c, "document.querySelector('#imp-tipo').value === 'windows'")
    _clicar(c, "#imp-testar")
    h.wait_text(c, "Envio concluído")
    _enviar(c, "#imp-form")
    h.wait_text(c, "Configurações salvas!")
    _foto(c, h, shot_dir, "config", tema)
    # backup: restaurar exige a 2ª confirmação (digitar RESTAURAR); o app reinicia sozinho (F8a)
    _clicar(c, "#cfg-backup")
    h.wait_selector(c, "#bk-lista")
    _clicar(c, "#bk-lista tbody tr .btn-danger")
    _clicar(c, "#op-confirmar-ok")
    h.wait_selector(c, "#bk-palavra")
    _preencher(c, "#bk-palavra", "RESTAURAR")
    _clicar(c, "#bk-restaurar-ok")
    h.wait_text(c, "Reiniciando…")
    # nota: segredo só como "configurado" e campo para substituir
    _clicar(c, "#cfg-nota")
    h.wait_selector(c, "#nota-form")
    h.wait_text(c, "Configurado: sim")
    _preencher(c, "#nota-csc", "CSC-NOVO")
    _enviar(c, "#nota-form")
    _esperar(c, "!document.body.innerText.includes('CSC-NOVO') && !document.querySelector('#nota-csc')?.value")
    _clicar(c, "#cfg-calculo")
    h.wait_selector(c, "#calc-form")
    _preencher(c, "#calc-custo", "50")
    _preencher(c, "#calc-venda", "80")
    _enviar(c, "#calc-form")
    _texto_em(c, "#calc-resultado", "Lucro: R$ 30,00")
    _clicar(c, "#cfg-lojas")  # Lojas e Usuários dentro da própria Config
    h.wait_selector(c, "#lu-form-loja")
    h.wait_text(c, "Matriz Centro")


# --------------------------------------------------------------------------- chat ia
def _chat_ia(c, h, port, shot_dir, tema):
    _abrir(c, h, port, tema, "/m/chat-ia", "#chat-pergunta")
    h.wait_text(c, "Sou seu assistente inteligente")
    _preencher(c, "#chat-pergunta", "Resumo do dia")
    _enviar(c, "#chat-form")
    h.wait_text(c, "Resumo do dia: 12 vendas")
    _preencher(c, "#chat-pergunta", "Registre um gasto de 50 em Material")
    _enviar(c, "#chat-form")
    h.wait_text(c, "Gasto registrado em Material.")  # resposta com a marca de acao no banco
    _foto(c, h, shot_dir, "chat_ia", tema)
    # cancelamento: a resposta e descartada e o campo volta a aceitar perguntas
    _preencher(c, "#chat-pergunta", "pergunta qualquer")
    _enviar(c, "#chat-form")
    _esperar(c, "!document.querySelector('#chat-cancelar').hidden")
    _clicar(c, "#chat-cancelar")
    h.wait_text(c, "Resposta descartada")
    _esperar(c, "!document.querySelector('#chat-enviar').disabled")
    # a chave da API digitada no chat nunca fica visivel
    _preencher(c, "#chat-pergunta", "Chave para ia: CHAVE-SECRETA-123")
    _enviar(c, "#chat-form")
    h.wait_text(c, "Chave para IA: ")
    _esperar(c, "!document.body.innerText.includes('CHAVE-SECRETA-123')")


CENARIOS: list[tuple[str, Callable]] = [
    ("mesas", _mesas),
    ("comandas", _comandas),
    ("cozinha", _cozinha),
    ("estabelecimento", _estabelecimento),
    ("lojas_usuarios", _lojas_usuarios),
    ("config", _config),
    ("chat_ia", _chat_ia),
    ("anota_tudo", _anota_tudo),
    ("clientes", _clientes),
    ("vendedores", _vendedores),
]


def rodar(port: int, shot_dir: pathlib.Path, h) -> None:
    shot_dir = pathlib.Path(shot_dir)
    proc, ws_url, _ = h.start_chrome("about:blank", 1366, 768)  # a única carga é a do _navegar
    c = h.CDPClient(ws_url)
    try:
        c.call("Runtime.enable")
        c.call("Page.enable")
        for nome, cenario in CENARIOS:
            for tema in TEMAS:
                c.console_errors.clear()
                cenario(c, h, port, shot_dir, tema)
                assert c.console_errors == [], f"Erros no console em {nome} ({tema}): {c.console_errors}"
            print(f"SMOKE_OPERACAO_OK {nome}", flush=True)
    finally:
        h.close_chrome(c, proc)
