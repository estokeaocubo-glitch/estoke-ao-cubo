# -*- coding: utf-8 -*-
"""
Fachada da Frente C — operação/config/IA (mesas, comandas, cozinha, anota tudo, clientes, vendedores, sistema e IA).

Mixin de ``EstokeBridge`` (Marco 4). Só a frente dona edita este arquivo. Regras:
- cada método exposto leva ``@safe_call`` + ``@publico``/``@requer_login``/``@requer_permissao(chave)``
  e só delega para a sub-ponte da frente (sem regra de negócio nem SQL aqui);
- a sub-ponte é criada sob demanda com ``subponte(self, "_<nome>_ponte", Classe)``;
- nomes internos começam com ``_`` (o PyWebView não os expõe ao JS).
"""
from __future__ import annotations

from typing import Any

from bridge import publico, requer_login, requer_permissao, safe_call  # noqa: F401
from bridge.fachada_comum import subponte  # noqa: F401


class FachadaOperacaoMixin:
    """Métodos da Frente C expostos ao JS (cadastros, restaurante, sistema e IA)."""

    # -- criação sob demanda das sub-pontes (nomes com "_" não são expostos) --
    def _op_cadastro(self):
        from bridge.cadastro_bridge import CadastroBridge

        return subponte(self, "_cadastro_ponte", CadastroBridge)

    # -- clientes (chave "clientes") --
    @safe_call
    @requer_permissao("clientes")
    def cliente_listar(self) -> dict:
        return self._op_cadastro().cliente_listar()

    @safe_call
    @requer_permissao("clientes")
    def cliente_criar(self, payload: Any) -> dict:
        return self._op_cadastro().cliente_criar(payload)

    @safe_call
    @requer_permissao("clientes")
    def cliente_atualizar(self, cliente_id: Any, payload: Any) -> dict:
        return self._op_cadastro().cliente_atualizar(cliente_id, payload)

    @safe_call
    @requer_permissao("clientes")
    def cliente_remover(self, cliente_id: Any) -> dict:
        return self._op_cadastro().cliente_remover(cliente_id)

    @safe_call
    @requer_permissao("clientes")
    def cliente_historico(self, cliente_id: Any) -> dict:
        return self._op_cadastro().cliente_historico(cliente_id)

    @safe_call
    @requer_permissao("clientes")
    def cliente_fidelidade(self) -> dict:
        return self._op_cadastro().cliente_fidelidade()

    # -- vendedores (chave "vendedores") --
    @safe_call
    @requer_permissao("vendedores")
    def vendedor_listar(self) -> dict:
        return self._op_cadastro().vendedor_listar()

    @safe_call
    @requer_permissao("vendedores")
    def vendedor_criar(self, payload: Any) -> dict:
        return self._op_cadastro().vendedor_criar(payload)

    @safe_call
    @requer_permissao("vendedores")
    def vendedor_desativar(self, vendedor_id: Any) -> dict:
        return self._op_cadastro().vendedor_desativar(vendedor_id)

    @safe_call
    @requer_permissao("vendedores")
    def vendedor_desempenho(self, dias: Any = 30) -> dict:
        return self._op_cadastro().vendedor_desempenho(dias)

    # -- anota tudo (chave "vender", a mesma do botão ANOTA TUDO) --
    @safe_call
    @requer_permissao("vender")
    def anotacao_listar(self) -> dict:
        return self._op_cadastro().anotacao_listar()

    @safe_call
    @requer_permissao("vender")
    def anotacao_criar(self, payload: Any) -> dict:
        return self._op_cadastro().anotacao_criar(payload)

    @safe_call
    @requer_permissao("vender")
    def anotacao_editar(self, anotacao_id: Any, payload: Any, versao: Any) -> dict:
        return self._op_cadastro().anotacao_editar(anotacao_id, payload, versao)

    @safe_call
    @requer_permissao("vender")
    def anotacao_excluir(self, anotacao_id: Any) -> dict:
        return self._op_cadastro().anotacao_excluir(anotacao_id)

    # -- restaurante: mesas (chave "mesas") --
    def _op_restaurante(self):
        from bridge.restaurante_bridge import RestauranteBridge

        return subponte(self, "_restaurante_ponte", RestauranteBridge)

    @safe_call
    @requer_permissao("mesas")
    def mesa_listar(self) -> dict:
        return self._op_restaurante().mesa_listar()

    @safe_call
    @requer_permissao("mesas")
    def mesa_criar(self, payload: Any) -> dict:
        return self._op_restaurante().mesa_criar(payload)

    @safe_call
    @requer_permissao("mesas")
    def mesa_remover(self, mesa_id: Any) -> dict:
        return self._op_restaurante().mesa_remover(mesa_id)

    @safe_call
    @requer_permissao("mesas")
    def mesa_abrir_comanda(self, mesa_id: Any) -> dict:
        return self._op_restaurante().mesa_abrir_comanda(mesa_id)

    # -- restaurante: comandas e cozinha (chave "mesas", a mesma do legado) --
    @safe_call
    @requer_permissao("mesas")
    def comanda_listar(self) -> dict:
        return self._op_restaurante().comanda_listar()

    @safe_call
    @requer_permissao("mesas")
    def comanda_nova(self, tipo: Any) -> dict:
        return self._op_restaurante().comanda_nova(tipo)

    @safe_call
    @requer_permissao("mesas")
    def comanda_obter(self, comanda_id: Any) -> dict:
        return self._op_restaurante().comanda_obter(comanda_id)

    @safe_call
    @requer_permissao("mesas")
    def comanda_item_adicionar(self, comanda_id: Any, payload: Any) -> dict:
        return self._op_restaurante().comanda_item_adicionar(comanda_id, payload)

    @safe_call
    @requer_permissao("mesas")
    def comanda_item_avancar(self, comanda_id: Any, item_id: Any) -> dict:
        return self._op_restaurante().comanda_item_avancar(comanda_id, item_id)

    @safe_call
    @requer_permissao("mesas")
    def comanda_item_remover(self, comanda_id: Any, item_id: Any) -> dict:
        return self._op_restaurante().comanda_item_remover(comanda_id, item_id)

    @safe_call
    @requer_permissao("mesas")
    def comanda_fechar(self, comanda_id: Any, payload: Any = None) -> dict:
        return self._op_restaurante().comanda_fechar(comanda_id, payload)

    @safe_call
    @requer_permissao("mesas")
    def cozinha_listar(self) -> dict:
        return self._op_restaurante().cozinha_listar()

    @safe_call
    @requer_permissao("mesas")
    def cozinha_avancar(self, item_id: Any) -> dict:
        return self._op_restaurante().cozinha_avancar(item_id)

    # -- estabelecimento: tarefas operacionais (chave "ver_config": o legado não tem botão no menu) --
    @safe_call
    @requer_permissao("ver_config")
    def estabelecimento_listar(self) -> dict:
        return self._op_cadastro().estabelecimento_listar()

    @safe_call
    @requer_permissao("ver_config")
    def estabelecimento_criar(self, payload: Any) -> dict:
        return self._op_cadastro().estabelecimento_criar(payload)

    @safe_call
    @requer_permissao("ver_config")
    def estabelecimento_avancar(self, tarefa_id: Any) -> dict:
        return self._op_cadastro().estabelecimento_avancar(tarefa_id)

    @safe_call
    @requer_permissao("ver_config")
    def estabelecimento_remover(self, tarefa_id: Any) -> dict:
        return self._op_cadastro().estabelecimento_remover(tarefa_id)

    # -- sistema: lojas, usuários e Configurações (chave "ver_config", a mesma do botão CONFIG) --
    def _op_sistema(self):
        from bridge.sistema_bridge import SistemaBridge

        return subponte(self, "_sistema_ponte", SistemaBridge)

    @safe_call
    @requer_permissao("ver_config")
    def loja_listar(self) -> dict:
        return self._op_sistema().loja_listar()

    @safe_call
    @requer_permissao("ver_config")
    def loja_criar(self, payload: Any) -> dict:
        return self._op_sistema().loja_criar(payload)

    @safe_call
    @requer_permissao("ver_config")
    def loja_remover(self, loja: Any) -> dict:
        return self._op_sistema().loja_remover(loja)

    @safe_call
    @requer_permissao("ver_config")
    def usuario_listar(self) -> dict:
        return self._op_sistema().usuario_listar()

    @safe_call
    @requer_permissao("ver_config")
    def usuario_criar(self, payload: Any) -> dict:
        return self._op_sistema().usuario_criar(payload)

    @safe_call
    @requer_permissao("ver_config")
    def usuario_desativar(self, usuario: Any) -> dict:
        return self._op_sistema().usuario_desativar(usuario)

    @safe_call
    @requer_permissao("ver_config")
    def usuario_alterar_senha(self, usuario: Any, nova_senha: Any) -> dict:
        return self._op_sistema().usuario_alterar_senha(usuario, nova_senha)

    @safe_call
    @requer_permissao("ver_config")
    def config_impressora_obter(self) -> dict:
        return self._op_sistema().config_impressora_obter()

    @safe_call
    @requer_permissao("ver_config")
    def config_impressora_salvar(self, payload: Any) -> dict:
        return self._op_sistema().config_impressora_salvar(payload)

    @safe_call
    @requer_permissao("ver_config")
    def config_impressora_testar(self) -> dict:
        return self._op_sistema().config_impressora_testar()

    @safe_call
    @requer_permissao("ver_config")
    def config_backup_listar(self) -> dict:
        return self._op_sistema().config_backup_listar()

    @safe_call
    @requer_permissao("ver_config")
    def config_backup_criar(self) -> dict:
        return self._op_sistema().config_backup_criar()

    @safe_call
    @requer_permissao("ver_config")
    def config_backup_exportar(self, pasta: Any) -> dict:
        return self._op_sistema().config_backup_exportar(pasta)

    @safe_call
    @requer_permissao("ver_config")
    def config_backup_restaurar(self, nome: Any, confirmacao: Any) -> dict:
        return self._op_sistema().config_backup_restaurar(nome, confirmacao)

    @safe_call
    @requer_permissao("ver_config")
    def config_relatorio_exportar(self, tipo: Any, periodo: Any, pasta: Any = None) -> dict:
        return self._op_sistema().config_relatorio_exportar(tipo, periodo, pasta)

    @safe_call
    @requer_permissao("ver_config")
    def config_nota_obter(self) -> dict:
        return self._op_sistema().config_nota_obter()

    @safe_call
    @requer_permissao("ver_config")
    def config_nota_salvar(self, payload: Any) -> dict:
        return self._op_sistema().config_nota_salvar(payload)

    @safe_call
    @requer_permissao("ver_config")
    def config_nota_logo(self, arquivo: Any) -> dict:
        return self._op_sistema().config_nota_logo(arquivo)

    @safe_call
    @requer_permissao("ver_config")
    def config_nota_preview(self, payload: Any) -> dict:
        return self._op_sistema().config_nota_preview(payload)

    @safe_call
    @requer_permissao("ver_config")
    def config_calc_margem(self, custo: Any, venda: Any) -> dict:
        return self._op_sistema().config_calc_margem(custo, venda)

    @safe_call
    @requer_permissao("ver_config")
    def config_nicho_obter(self) -> dict:
        return self._op_sistema().config_nicho_obter()

    @safe_call
    @requer_permissao("ver_config")
    def config_nicho_salvar(self, tipo: Any) -> dict:
        return self._op_sistema().config_nicho_salvar(tipo)

    @safe_call
    @requer_permissao("ver_config")
    def config_admin_obter(self) -> dict:
        return self._op_sistema().config_admin_obter()

    @safe_call
    @requer_permissao("ver_config")
    def config_admin_salvar(self, payload: Any) -> dict:
        return self._op_sistema().config_admin_salvar(payload)

    # -- chat IA (chave "chat_ia": a mesma do botão CHAT IA) --
    @safe_call
    @requer_permissao("chat_ia")
    def chat_ia_enviar(self, payload: Any) -> dict:
        return self._op_sistema().chat_ia_enviar(payload)

    @safe_call
    @requer_permissao("chat_ia")
    def chat_ia_cancelar(self, job_id: Any) -> dict:
        return self._op_sistema().chat_ia_cancelar(job_id)

