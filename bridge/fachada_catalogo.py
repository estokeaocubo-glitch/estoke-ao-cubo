# -*- coding: utf-8 -*-
"""
Fachada da Frente A — catálogo/estoque (kits, inventário, compras, etiquetas, produção, trocas, cadastro de produtos).

Mixin de ``EstokeBridge`` (Marco 4). Só a frente dona edita este arquivo. Regras:
- cada método exposto leva ``@safe_call`` + ``@requer_permissao(chave)`` e só delega para a
  sub-ponte da frente (sem regra de negócio nem SQL aqui);
- as sub-pontes são criadas sob demanda com ``subponte(self, "_<nome>_ponte", Classe)``;
- nomes internos começam com ``_`` (o PyWebView não os expõe ao JS).
"""
from __future__ import annotations

from typing import Any

from bridge import requer_permissao, safe_call
from bridge.fachada_comum import subponte


class FachadaCatalogoMixin:
    """Métodos da Frente A expostos ao JS."""

    def _cat(self) -> Any:
        from bridge.catalogo_bridge import CatalogoBridge

        return subponte(self, "_catalogo_ponte", CatalogoBridge)

    def _est(self) -> Any:
        from bridge.estoque_bridge import EstoqueBridge

        return subponte(self, "_estoque_ponte", EstoqueBridge)

    # -- produtos (ADICIONAR / LISTA) --
    @safe_call
    @requer_permissao("adicionar")
    def produto_opcoes_cadastro(self) -> Any:
        return self._cat().produto_opcoes_cadastro()

    @safe_call
    @requer_permissao("adicionar")
    def produto_subcategorias(self, categoria: Any) -> Any:
        return self._cat().produto_subcategorias(categoria)

    @safe_call
    @requer_permissao("adicionar")
    def produto_sub_opcoes(self, categoria: Any, subcategoria: Any) -> Any:
        return self._cat().produto_sub_opcoes(categoria, subcategoria)

    @safe_call
    @requer_permissao("adicionar")
    def produto_buscar(self, filtros: Any = None) -> Any:
        return self._cat().produto_listar(filtros)

    @safe_call
    @requer_permissao("adicionar")
    def produto_criar(self, dados: Any, arquivo_id: Any = None) -> Any:
        return self._cat().produto_criar(dados, arquivo_id)

    @safe_call
    @requer_permissao("adicionar")
    def produto_adicionar_estoque(self, produto_id: Any, quantidade: Any) -> Any:
        return self._cat().produto_adicionar_estoque(produto_id, quantidade)

    @safe_call
    @requer_permissao("adicionar")
    def produto_calcular_margem(self, custo: Any, preco: Any, quantidade: Any = 0) -> Any:
        return self._cat().produto_calcular_margem(custo, preco, quantidade)

    @safe_call
    @requer_permissao("adicionar")
    def produto_sugerir_preco(self, dados: Any) -> Any:
        return self._cat().produto_sugerir_preco(dados)

    @safe_call
    @requer_permissao("editar")
    def produto_listar(self, filtros: Any = None) -> Any:
        return self._cat().produto_listar(filtros)

    @safe_call
    @requer_permissao("editar")
    def produto_miniaturas(self, ids: Any) -> Any:
        return self._cat().produto_miniaturas(ids)

    @safe_call
    @requer_permissao("editar")
    def produto_atualizar(self, produto_id: Any, dados: Any, arquivo_id: Any = None) -> Any:
        return self._cat().produto_atualizar(produto_id, dados, arquivo_id)

    @safe_call
    @requer_permissao("remover")
    def produto_remover(self, produto_id: Any) -> Any:
        return self._cat().produto_remover(produto_id)

    @safe_call
    @requer_permissao("editar")
    def tarefa_listar(self, filtros: Any = None) -> Any:
        return self._cat().tarefa_listar(filtros)

    @safe_call
    @requer_permissao("editar")
    def tarefa_atualizar(self, tarefa_id: Any, dados: Any) -> Any:
        return self._cat().tarefa_atualizar(tarefa_id, dados)

    @safe_call
    @requer_permissao("remover")
    def tarefa_remover(self, tarefa_id: Any) -> Any:
        return self._cat().tarefa_remover(tarefa_id)

    # -- kits e reposição --
    @safe_call
    @requer_permissao("kits")
    def kit_listar(self) -> Any:
        return self._est().kit_listar()

    @safe_call
    @requer_permissao("kits")
    def kit_salvar(self, dados: Any) -> Any:
        return self._est().kit_salvar(dados)

    @safe_call
    @requer_permissao("adicionar")
    def reposicao_listar(self) -> Any:
        return self._est().reposicao_listar()

    # -- categorias e fornecedores --
    @safe_call
    @requer_permissao("categorias")
    def categoria_arvore(self, tipo: Any = "produto") -> Any:
        return self._cat().categoria_arvore(tipo)

    @safe_call
    @requer_permissao("categorias")
    def categoria_salvar(self, dados: Any) -> Any:
        return self._cat().categoria_salvar(dados)

    @safe_call
    @requer_permissao("categorias")
    def categoria_remover(self, dados: Any) -> Any:
        return self._cat().categoria_remover(dados)

    @safe_call
    @requer_permissao("fornecedores")
    def fornecedor_listar(self) -> Any:
        return self._cat().fornecedor_listar()

    @safe_call
    @requer_permissao("fornecedores")
    def fornecedor_adicionar(self, dados: Any) -> Any:
        return self._cat().fornecedor_adicionar(dados)

    @safe_call
    @requer_permissao("fornecedores")
    def fornecedor_remover(self, fornecedor_id: Any) -> Any:
        return self._cat().fornecedor_remover(fornecedor_id)

    # -- trocas e devoluções (botão TROCAS usa a chave "vender") --
    @safe_call
    @requer_permissao("vender")
    def troca_painel(self) -> Any:
        return self._est().troca_painel()

    @safe_call
    @requer_permissao("vender")
    def troca_registrar(self, dados: Any) -> Any:
        return self._est().troca_registrar(dados)

    # -- insumos e fichas técnicas --
    @safe_call
    @requer_permissao("insumos")
    def insumo_painel(self) -> Any:
        return self._est().insumo_painel()

    @safe_call
    @requer_permissao("insumos")
    def insumo_baixar(self, dados: Any) -> Any:
        return self._est().insumo_baixar(dados)

    @safe_call
    @requer_permissao("insumos")
    def insumo_ficha_itens(self, ficha_id: Any) -> Any:
        return self._est().ficha_itens(ficha_id)

    @safe_call
    @requer_permissao("insumos")
    def insumo_ficha_criar(self, dados: Any) -> Any:
        return self._est().ficha_criar(dados)

    @safe_call
    @requer_permissao("insumos")
    def insumo_ficha_remover(self, ficha_id: Any) -> Any:
        return self._est().ficha_remover(ficha_id)

    # -- produção --
    @safe_call
    @requer_permissao("producao")
    def producao_painel(self) -> Any:
        return self._est().producao_painel()

    @safe_call
    @requer_permissao("producao")
    def producao_ficha_itens(self, ficha_id: Any) -> Any:
        return self._est().ficha_itens(ficha_id)

    @safe_call
    @requer_permissao("producao")
    def producao_registrar(self, dados: Any) -> Any:
        return self._est().producao_registrar(dados)

    # -- inventário --
    @safe_call
    @requer_permissao("editar")
    def inventario_sessoes(self) -> Any:
        return self._est().inventario_sessoes()

    @safe_call
    @requer_permissao("editar")
    def inventario_criar(self, observacoes: Any = "") -> Any:
        return self._est().inventario_criar(observacoes)

    @safe_call
    @requer_permissao("editar")
    def inventario_itens(self, sessao_id: Any) -> Any:
        return self._est().inventario_itens(sessao_id)

    @safe_call
    @requer_permissao("editar")
    def inventario_registrar(self, sessao_id: Any, entrada: Any, somar: Any = True) -> Any:
        return self._est().inventario_registrar(sessao_id, entrada, somar)

    @safe_call
    @requer_permissao("editar")
    def inventario_revelar(self, sessao_id: Any) -> Any:
        return self._est().inventario_revelar(sessao_id)

    @safe_call
    @requer_permissao("editar")
    def inventario_aplicar(self, sessao_id: Any, motivo: Any = "", grant_id: Any = None) -> Any:
        return self._est().inventario_aplicar(sessao_id, motivo, grant_id)

    @safe_call
    @requer_permissao("editar")
    def inventario_exportar_csv(self, sessao_id: Any, pasta_id: Any) -> Any:
        return self._est().inventario_exportar_csv(sessao_id, pasta_id)

    # -- compras --
    @safe_call
    @requer_permissao("adicionar")
    def compras_sugestao(self, dados: Any = None) -> Any:
        return self._est().compras_sugestao(dados)

    @safe_call
    @requer_permissao("adicionar")
    def compras_exportar_pdf(self, dados: Any, pasta_id: Any) -> Any:
        return self._est().compras_exportar_pdf(dados, pasta_id)

    @safe_call
    @requer_permissao("adicionar")
    def compras_pedidos(self, dados: Any = None) -> Any:
        return self._est().compras_pedidos(dados)

    # -- etiquetas --
    @safe_call
    @requer_permissao("etiquetas")
    def etiqueta_produtos(self, busca: Any = "") -> Any:
        return self._cat().etiqueta_produtos(busca)

    @safe_call
    @requer_permissao("etiquetas")
    def etiqueta_gerar(self, dados: Any, pasta_id: Any) -> Any:
        return self._cat().etiqueta_gerar(dados, pasta_id)

    # -- importações (ações da tela ADICIONAR) --
    @safe_call
    @requer_permissao("adicionar")
    def importar_csv_validar(self, arquivo_id: Any) -> Any:
        return self._cat().importar_csv_validar(arquivo_id)

    @safe_call
    @requer_permissao("adicionar")
    def importar_csv_confirmar(self, arquivo_id: Any) -> Any:
        return self._cat().importar_csv_confirmar(arquivo_id)

    @safe_call
    @requer_permissao("adicionar")
    def importar_nfe_analisar(self, arquivo_id: Any) -> Any:
        return self._cat().importar_nfe_analisar(arquivo_id)

    @safe_call
    @requer_permissao("adicionar")
    def importar_nfe_confirmar(self, arquivo_id: Any, dados: Any = None) -> Any:
        return self._cat().importar_nfe_confirmar(arquivo_id, dados)

    # -- imagens em lote (ADICIONAR) e QR do produto (LISTA) --
    @safe_call
    @requer_permissao("adicionar")
    def imagens_lote_analisar(self, pasta_id: Any) -> Any:
        return self._cat().imagens_lote_analisar(pasta_id)

    @safe_call
    @requer_permissao("adicionar")
    def imagens_lote_confirmar(self, pasta_id: Any) -> Any:
        return self._cat().imagens_lote_confirmar(pasta_id)

    @safe_call
    @requer_permissao("editar")
    def produto_qr(self, produto_id: Any) -> Any:
        return self._cat().produto_qr(produto_id)

    @safe_call
    @requer_permissao("editar")
    def produto_qr_salvar_png(self, produto_id: Any, pasta_id: Any) -> Any:
        return self._cat().produto_qr_salvar_png(produto_id, pasta_id)
