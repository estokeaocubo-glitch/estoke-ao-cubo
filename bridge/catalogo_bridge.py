# -*- coding: utf-8 -*-
"""
Sub-ponte do catálogo (Frente A, Marco 4): produtos, tarefas, kits, categorias/fornecedores,
importações, etiquetas e imagens em lote.

Só valida entrada, resolve sessão (operador/loja SEMPRE de ``BridgeSession``, nunca do payload),
resolve identificadores de arquivo e delega para ``services/*``. Sem SQL e sem regra de negócio.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge


def _dict(valor: Any, nome: str = "dados") -> dict[str, Any]:
    if not isinstance(valor, dict):
        raise ValueError(f"Parâmetro '{nome}' inválido.")
    return valor


class CatalogoBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

    # --- sessão -----------------------------------------------------------
    def _ctx(self) -> tuple[dict, int]:
        sessao = self._root._session
        user = sessao.require_user()
        return user, int(sessao.loja_ativa_id or user.get("loja_id") or 1)

    def _emitir(self, entidade: str, acao: str) -> None:
        self._root._events.emit("catalogo_changed", {"entidade": entidade, "acao": acao})

    def _arquivo(self, arquivo_id: Any, tipo: str = "arquivo") -> str | None:
        """Troca o identificador opaco pelo caminho (o JS nunca envia caminho)."""
        if arquivo_id in (None, ""):
            return None
        return self._root._arquivos().resolver(arquivo_id, tipo)

    def _produtos(self):
        from services.produto_service import ProdutoService

        return ProdutoService(self._root._db)

    # --- produtos ---------------------------------------------------------
    def produto_opcoes_cadastro(self) -> dict:
        self._ctx()
        return self._produtos().opcoes_cadastro(self._root._config.get_business_type())

    def produto_subcategorias(self, categoria: Any) -> dict:
        self._ctx()
        return self._produtos().subcategorias(categoria)

    def produto_sub_opcoes(self, categoria: Any, subcategoria: Any) -> dict:
        self._ctx()
        return self._produtos().sub_opcoes(categoria, subcategoria)

    def produto_listar(self, filtros: Any = None) -> dict:
        _, loja = self._ctx()
        f = _dict(filtros or {}, "filtros")
        return self._produtos().listar(loja, f.get("categoria", ""), f.get("subcategoria", ""), f.get("busca", ""), f.get("limite") or 500)

    def produto_miniaturas(self, ids: Any) -> dict:
        _, loja = self._ctx()
        return self._produtos().miniaturas(ids, loja)

    def produto_criar(self, dados: Any, arquivo_id: Any = None) -> dict:
        _, loja = self._ctx()
        res = self._produtos().criar(_dict(dados), loja, self._arquivo(arquivo_id))
        self._emitir("produto", "criado")
        return res

    def produto_adicionar_estoque(self, produto_id: Any, quantidade: Any) -> dict:
        _, loja = self._ctx()
        res = self._produtos().adicionar_estoque(produto_id, quantidade, loja)
        self._emitir("produto", "estoque")
        return res

    def produto_atualizar(self, produto_id: Any, dados: Any, arquivo_id: Any = None) -> dict:
        _, loja = self._ctx()
        res = self._produtos().atualizar(produto_id, _dict(dados), loja, self._arquivo(arquivo_id))
        self._emitir("produto", "atualizado")
        return res

    def produto_remover(self, produto_id: Any) -> dict:
        _, loja = self._ctx()
        res = self._produtos().remover(produto_id, loja)
        self._emitir("produto", "removido")
        return res

    def produto_calcular_margem(self, custo: Any, preco: Any, quantidade: Any = 0) -> dict:
        self._ctx()
        return self._produtos().calcular_margem(custo, preco, quantidade)

    def produto_sugerir_preco(self, dados: Any) -> dict:
        self._ctx()
        d = _dict(dados)
        return self._produtos().sugerir_preco(
            d.get("custo_material"), d.get("horas_trabalho"), d.get("valor_hora"), d.get("margem_pct"), d.get("risco_pct", 0)
        )

    # --- tarefas do estabelecimento ---------------------------------------
    def tarefa_listar(self, filtros: Any = None) -> dict:
        _, loja = self._ctx()
        f = _dict(filtros or {}, "filtros")
        return self._produtos().listar_tarefas(loja, f.get("status", ""), f.get("busca", ""))

    def tarefa_atualizar(self, tarefa_id: Any, dados: Any) -> dict:
        _, loja = self._ctx()
        res = self._produtos().atualizar_tarefa(tarefa_id, _dict(dados), loja)
        self._emitir("tarefa", "atualizada")
        return res

    def tarefa_remover(self, tarefa_id: Any) -> dict:
        _, loja = self._ctx()
        res = self._produtos().remover_tarefa(tarefa_id, loja)
        self._emitir("tarefa", "removida")
        return res


    # --- categorias e fornecedores (categorias_manager / fornecedores_manager; cadastros globais, sem loja) ---
    def _produto_svc(self):
        from services.produto_service import ProdutoService

        return ProdutoService(self._root._db)

    def categoria_arvore(self, tipo: Any = "produto") -> dict:
        self._ctx()
        return self._produto_svc().arvore_categorias(tipo)

    def categoria_salvar(self, dados: Any) -> dict:
        self._ctx()
        d = _dict(dados)
        res = self._produto_svc().salvar_categoria(d.get("tipo"), d.get("nivel"), d.get("categoria"), d.get("subcategoria"), d.get("nome"))
        self._emitir("categoria", "criada")
        return res

    def categoria_remover(self, dados: Any) -> dict:
        self._ctx()
        d = _dict(dados)
        res = self._produto_svc().remover_categoria(d.get("tipo"), d.get("nivel"), d.get("categoria"), d.get("subcategoria"), d.get("nome"))
        self._emitir("categoria", "removida")
        return res

    def _estoque_svc(self):
        from services.estoque_service import EstoqueService

        return EstoqueService(self._root._db)

    def fornecedor_listar(self) -> dict:
        self._ctx()
        return {"fornecedores": self._estoque_svc().listar_fornecedores()}

    def fornecedor_adicionar(self, dados: Any) -> dict:
        self._ctx()
        d = _dict(dados)
        res = self._estoque_svc().adicionar_fornecedor(d.get("nome"), d.get("contato"), d.get("produto_fornecido"))
        self._emitir("fornecedor", "criado")
        return res

    def fornecedor_remover(self, fornecedor_id: Any) -> dict:
        self._ctx()
        res = self._estoque_svc().remover_fornecedor(fornecedor_id)
        self._emitir("fornecedor", "removido")
        return res

    # --- etiquetas (etiquetas_dialog) ---
    def _etiquetas(self):
        from services.etiqueta_service import EtiquetaService

        return EtiquetaService(self._root._db)

    def etiqueta_produtos(self, busca: Any = "") -> dict:
        _, loja = self._ctx()
        return self._etiquetas().produtos(loja, busca)

    def etiqueta_gerar(self, dados: Any, pasta_id: Any) -> dict:
        _, loja = self._ctx()
        pasta = self._root._arquivos().resolver(pasta_id, "pasta")  # só identificador do seletor; caminho cru é recusado
        return self._etiquetas().gerar(dados, loja, pasta)

    # --- importações (ações da tela ADICIONAR) ---
    def _importacao(self):
        from services.importacao_service import ImportacaoService

        return ImportacaoService(self._root._db)

    def _caminho(self, arquivo_id: Any) -> str:
        return self._root._arquivos().resolver(arquivo_id, "arquivo")  # só identificador do seletor

    def importar_csv_validar(self, arquivo_id: Any) -> dict:
        self._ctx()
        return self._importacao().validar_produtos(self._caminho(arquivo_id))

    def importar_csv_confirmar(self, arquivo_id: Any) -> dict:
        user, loja = self._ctx()
        res = self._importacao().importar_produtos(self._caminho(arquivo_id), loja, int(user.get("id") or 0))
        self._emitir("produto", "importado")
        return res

    def importar_nfe_analisar(self, arquivo_id: Any) -> dict:
        _, loja = self._ctx()
        return self._importacao().analisar_nfe(self._caminho(arquivo_id), loja)

    def importar_nfe_confirmar(self, arquivo_id: Any, dados: Any = None) -> dict:
        user, loja = self._ctx()
        res = self._importacao().importar_nfe(self._caminho(arquivo_id), dados, loja, int(user.get("id") or 0))
        self._emitir("produto", "importado")
        return res

    # --- imagens em lote (ação da tela ADICIONAR) ---
    def imagens_lote_analisar(self, pasta_id: Any) -> dict:
        _, loja = self._ctx()
        pasta = self._root._arquivos().resolver(pasta_id, "pasta")  # só identificador do seletor; caminho cru é recusado
        return self._produtos().imagens_lote_analisar(pasta, loja)

    def imagens_lote_confirmar(self, pasta_id: Any) -> dict:
        user, loja = self._ctx()
        pasta = self._root._arquivos().resolver(pasta_id, "pasta")
        res = self._produtos().imagens_lote_confirmar(pasta, loja, int(user.get("id") or 0) or None)
        self._emitir("produto", "atualizado")
        return res

    # --- QR do produto (ação da tela LISTA) ---
    def produto_qr(self, produto_id: Any) -> dict:
        _, loja = self._ctx()
        return self._etiquetas().qr_produto(produto_id, loja)

    def produto_qr_salvar_png(self, produto_id: Any, pasta_id: Any) -> dict:
        _, loja = self._ctx()
        pasta = self._root._arquivos().resolver(pasta_id, "pasta")  # caminho cru é recusado
        return self._etiquetas().qr_salvar_png(produto_id, loja, pasta)
