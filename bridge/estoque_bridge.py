# -*- coding: utf-8 -*-
"""
Sub-ponte de estoque (Frente A, Marco 4): kits, reposição, trocas, insumos, produção, inventário e compras.

Sessão (operador/loja) SEMPRE de ``BridgeSession``; só valida entrada e delega para ``services/*``.
Sem SQL e sem regra de negócio.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge


def _dict_obrigatorio(valor: Any) -> dict:
    if not isinstance(valor, dict):
        raise ValueError("Parâmetro 'dados' inválido.")
    return valor


class EstoqueBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

    def _ctx(self) -> tuple[dict, int]:
        sessao = self._root._session
        user = sessao.require_user()
        return user, int(sessao.loja_ativa_id or user.get("loja_id") or 1)

    def _emitir(self, entidade: str, acao: str) -> None:
        self._root._events.emit("catalogo_changed", {"entidade": entidade, "acao": acao})

    def _estoque(self):
        from services.estoque_service import EstoqueService

        return EstoqueService(self._root._db)

    # --- kits -------------------------------------------------------------
    def kit_listar(self) -> dict:
        _, loja = self._ctx()
        from services.produto_service import ProdutoService

        produtos = ProdutoService(self._root._db).listar(loja, limite=2000)["itens"]
        return {
            "kits": self._estoque().kits_da_loja(loja),
            "produtos": [{k: p[k] for k in ("id", "nome", "preco", "preco_compra", "quantidade")} for p in produtos],
        }

    def kit_salvar(self, dados: Any) -> dict:
        _, loja = self._ctx()
        if not isinstance(dados, dict):
            raise ValueError("Parâmetro 'dados' inválido.")
        res = self._estoque().salvar_kit(dados.get("nome"), dados.get("preco_venda"), dados.get("itens"), loja)
        self._emitir("kit", "criado")
        return res

    # --- reposição --------------------------------------------------------
    def reposicao_listar(self) -> dict:
        _, loja = self._ctx()
        return self._estoque().reposicao_da_loja(loja)

    # --- trocas e devoluções (trocas_dialog) ---
    def troca_painel(self) -> dict:
        from services.troca_service import TrocaService

        _, loja = self._ctx()
        return TrocaService(self._root._db).painel(loja)

    def troca_registrar(self, dados: Any) -> dict:
        from services.troca_service import TrocaService

        _, loja = self._ctx()
        if not isinstance(dados, dict):
            raise ValueError("Parâmetro 'dados' inválido.")
        res = TrocaService(self._root._db).registrar_da_loja(dados, loja)
        self._emitir("troca", "registrada")
        return res

    # --- insumos, fichas técnicas e produção (insumos_manager / producao_dialog) ---
    def _producao(self):
        from services.producao_service import ProducaoService

        return ProducaoService(self._root._db)

    def insumo_painel(self) -> dict:
        _, loja = self._ctx()
        return self._producao().painel_insumos(loja)

    def insumo_baixar(self, dados: Any) -> dict:
        _, loja = self._ctx()
        d = _dict_obrigatorio(dados)
        res = self._producao().baixar_insumo_da_loja(d.get("insumo_id"), d.get("quantidade"), d.get("motivo"), loja)
        self._emitir("insumo", "baixa")
        return res

    def ficha_itens(self, ficha_id: Any) -> dict:
        _, loja = self._ctx()
        return self._producao().itens_da_ficha(ficha_id, loja)

    def ficha_criar(self, dados: Any) -> dict:
        _, loja = self._ctx()
        res = self._producao().criar_ficha_da_loja(_dict_obrigatorio(dados), loja)
        self._emitir("ficha", "criada")
        return res

    def ficha_remover(self, ficha_id: Any) -> dict:
        _, loja = self._ctx()
        res = self._producao().remover_ficha_da_loja(ficha_id, loja)
        self._emitir("ficha", "removida")
        return res

    def producao_painel(self) -> dict:
        _, loja = self._ctx()
        return self._producao().painel_producao(loja)

    def producao_registrar(self, dados: Any) -> dict:
        _, loja = self._ctx()
        d = _dict_obrigatorio(dados)
        res = self._producao().produzir_da_loja(d.get("ficha_id"), d.get("quantidade"), d.get("observacao"), loja)
        self._emitir("producao", "registrada")
        return res
