# -*- coding: utf-8 -*-
"""
Sub-ponte de relatórios (Marco 4, Frente B): KPIs, vendas, lucro/ranking, fiados, histórico,
pacote do contador e fechamentos de caixa.

Regras:
- A loja vem exclusivamente da ``BridgeSession``; o JS nunca a informa.
- Pasta de destino chega como identificador do seletor (``selecionar_pasta``) e é trocada por
  ``self._root._arquivos().resolver(id, "pasta")``; caminho cru é recusado e só o NOME do arquivo
  gravado volta para a tela. Sem SQL aqui: a regra mora nos services.
- Nada de rede: a cobrança de fiado só devolve o texto/payload (envio pelo WhatsApp é pedido da frente).
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge


class RelatorioBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

    # -- contexto da sessão --------------------------------------------------
    def _loja(self) -> int:
        session = self._root._session
        user = session.require_user()
        return int(session.loja_ativa_id or user.get("loja_id") or 1)

    def _pasta(self, pasta_id: Any) -> str:
        self._root._session.require_user()
        return self._root._arquivos().resolver(pasta_id, "pasta")  # só identificador do seletor; caminho cru é recusado

    def _relatorio(self):
        from services.relatorio_service import RelatorioTelaService

        return RelatorioTelaService(self._root._db)

    def _fechamentos(self):
        from services.relatorio_caixa import FechamentosCaixaService

        return FechamentosCaixaService(self._root._db)

    # -- abas do relatório ------------------------------------------------------
    def dashboard(self) -> dict:
        return self._relatorio().dashboard(self._loja())

    def vendas(self, periodo: Any = "mes") -> dict:
        return self._relatorio().vendas(periodo, self._loja())

    def lucro_ranking(self) -> dict:
        return self._relatorio().lucro_ranking(self._loja())

    def fiados(self, status: Any = "Pendente") -> dict:
        self._loja()
        return self._relatorio().fiados(status)

    def fiado_quitar(self, conta_id: Any) -> dict:
        loja = self._loja()
        res = self._relatorio().quitar_fiado(conta_id)
        self._root._events.emit("financeiro_changed", {"area": "fiados", "acao": "quitado", "loja_id": loja})
        return res

    def fiado_cobranca(self, conta_id: Any, telefone: Any = "") -> dict:
        self._loja()
        return self._relatorio().cobranca_fiado(conta_id, telefone)

    def historico(self, periodo: Any = "Histórico Completo", tipo: Any = "Tudo") -> dict:
        self._loja()
        return self._relatorio().historico(periodo, tipo)

    # -- arquivos (sempre pelo seletor de pasta) --------------------------------
    def historico_exportar(self, pasta_id: Any, periodo: Any = "Histórico Completo", tipo: Any = "Tudo") -> dict:
        self._loja()
        return self._relatorio().exportar_historico(periodo, tipo, self._pasta(pasta_id))

    def pacote_contador(self, pasta_id: Any, competencia: Any = "") -> dict:
        loja = self._loja()  # pedido B4: o ZIP só leva os dados da loja da sessão
        return self._relatorio().pacote_contador(competencia, self._pasta(pasta_id), loja_id=loja)

    # -- fechamentos de caixa ----------------------------------------------------
    def fechamentos(self, periodo: Any = "30") -> dict:
        return self._fechamentos().listar(periodo, self._loja())

    def fechamento_pdf(self, caixa_id: Any, pasta_id: Any) -> dict:
        loja = self._loja()
        return self._fechamentos().gerar_pdf(caixa_id, loja, self._pasta(pasta_id))
