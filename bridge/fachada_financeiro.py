# -*- coding: utf-8 -*-
"""
Fachada da Frente B — financeiro/relatórios (saldo, gastos, contas a pagar, DRE, relatórios).

Mixin de ``EstokeBridge`` (Marco 4). Só a frente dona edita este arquivo. Regras:
- cada método exposto leva ``@safe_call`` + ``@publico``/``@requer_login``/``@requer_permissao(chave)``
  e só delega para a sub-ponte da frente (sem regra de negócio nem SQL aqui);
- a sub-ponte é criada sob demanda com ``subponte(self, "_<nome>_ponte", Classe)``;
- nomes internos começam com ``_`` (o PyWebView não os expõe ao JS).
"""
from __future__ import annotations

from typing import Any

from bridge import publico, requer_login, requer_permissao, safe_call
from bridge.fachada_comum import subponte


def _financeiro(self: Any) -> Any:
    from bridge.financeiro_bridge import FinanceiroBridge

    return subponte(self, "_financeiro_ponte", FinanceiroBridge)


def _relatorio(self: Any) -> Any:
    from bridge.relatorio_bridge import RelatorioBridge

    return subponte(self, "_relatorio_ponte", RelatorioBridge)


class FachadaFinanceiroMixin:
    """Métodos da Frente B expostos ao JS (gasto_*, saldo_*, conta_pagar_*, dre_*, relatorio_*)."""

    # -- gastos (permissão "gastos", a mesma de GASTOS/SALDO no legado) --------
    @safe_call
    @requer_permissao("gastos")
    def gasto_listar(self) -> Any:
        return _financeiro(self).gasto_listar()

    @safe_call
    @requer_permissao("gastos")
    def gasto_adicionar(self, valor: Any, data: Any, categoria: Any = "", descricao: Any = "", tipo: Any = "Variável") -> Any:
        return _financeiro(self).gasto_adicionar(valor, data, categoria, descricao, tipo)

    @safe_call
    @requer_permissao("gastos")
    def gasto_atualizar(self, gasto_id: Any, valor: Any, data: Any, categoria: Any = "", descricao: Any = "", tipo: Any = "Variável") -> Any:
        return _financeiro(self).gasto_atualizar(gasto_id, valor, data, categoria, descricao, tipo)

    @safe_call
    @requer_permissao("gastos")
    def gasto_remover(self, gasto_id: Any) -> Any:
        return _financeiro(self).gasto_remover(gasto_id)

    # -- saldo ---------------------------------------------------------------
    @safe_call
    @requer_permissao("gastos")
    def saldo_obter(self) -> Any:
        return _financeiro(self).saldo_obter()

    @safe_call
    @requer_permissao("gastos")
    def saldo_adicionar_entrada(self, valor: Any, descricao: Any = "") -> Any:
        return _financeiro(self).saldo_adicionar_entrada(valor, descricao)

    # -- contas a pagar (permissão "contas_pagar") -----------------------------
    @safe_call
    @requer_permissao("contas_pagar")
    def conta_pagar_listar(self, status: Any = "Pendente") -> Any:
        return _financeiro(self).conta_pagar_listar(status)

    @safe_call
    @requer_permissao("contas_pagar")
    def conta_pagar_criar(
        self,
        descricao: Any,
        valor: Any,
        data_vencimento: Any,
        fornecedor_id: Any = None,
        categoria: Any = "Outro",
        total_parcelas: Any = 1,
        observacao: Any = "",
    ) -> Any:
        return _financeiro(self).conta_pagar_criar(descricao, valor, data_vencimento, fornecedor_id, categoria, total_parcelas, observacao)

    @safe_call
    @requer_permissao("contas_pagar")
    def conta_pagar_pagar(self, conta_id: Any) -> Any:
        return _financeiro(self).conta_pagar_pagar(conta_id)

    @safe_call
    @requer_permissao("contas_pagar")
    def conta_pagar_cancelar(self, conta_id: Any) -> Any:
        return _financeiro(self).conta_pagar_cancelar(conta_id)

    # -- DRE, fluxo de caixa e comissões (permissão "ver_relatorio", como o login de admin do legado) --
    @safe_call
    @requer_permissao("ver_relatorio")
    def dre_obter(self, periodo: Any = "mes") -> Any:
        return _financeiro(self).dre_obter(periodo)

    @safe_call
    @requer_permissao("ver_relatorio")
    def dre_fluxo_caixa(self, dias: Any = 90) -> Any:
        return _financeiro(self).dre_fluxo_caixa(dias)

    @safe_call
    @requer_permissao("ver_relatorio")
    def dre_comissoes(self, periodo: Any = "mes") -> Any:
        return _financeiro(self).dre_comissoes(periodo)

    # -- RELATÓRIO (topbar; permissão "ver_relatorio") --------------------------------
    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_dashboard(self) -> Any:
        return _relatorio(self).dashboard()

    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_vendas(self, periodo: Any = "mes") -> Any:
        return _relatorio(self).vendas(periodo)

    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_lucro_ranking(self) -> Any:
        return _relatorio(self).lucro_ranking()

    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_fiados(self, status: Any = "Pendente") -> Any:
        return _relatorio(self).fiados(status)

    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_fiado_quitar(self, conta_id: Any) -> Any:
        return _relatorio(self).fiado_quitar(conta_id)

    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_fiado_cobranca(self, conta_id: Any, telefone: Any = "") -> Any:
        return _relatorio(self).fiado_cobranca(conta_id, telefone)

    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_historico(self, periodo: Any = "Histórico Completo", tipo: Any = "Tudo") -> Any:
        return _relatorio(self).historico(periodo, tipo)

    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_historico_exportar(self, pasta_id: Any, periodo: Any = "Histórico Completo", tipo: Any = "Tudo") -> Any:
        return _relatorio(self).historico_exportar(pasta_id, periodo, tipo)

    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_pacote_contador(self, pasta_id: Any, competencia: Any = "") -> Any:
        return _relatorio(self).pacote_contador(pasta_id, competencia)

    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_fechamentos(self, periodo: Any = "30") -> Any:
        return _relatorio(self).fechamentos(periodo)

    @safe_call
    @requer_permissao("ver_relatorio")
    def relatorio_fechamento_pdf(self, caixa_id: Any, pasta_id: Any) -> Any:
        return _relatorio(self).fechamento_pdf(caixa_id, pasta_id)
