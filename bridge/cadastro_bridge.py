# -*- coding: utf-8 -*-
"""
Sub-ponte de cadastros da Frente C (Marco 4): clientes, vendedores, anotações (Anota Tudo),
tarefas do estabelecimento, lojas e usuários.

Regras:
- sem SQL nem regra de negócio (tudo nos services); aqui só entram os dados da sessão,
  a conversão para DTO e a emissão de eventos;
- operador e loja vêm sempre de ``self._root._session`` (nunca do JS);
- dinheiro sai como texto decimal; hash de senha nunca sai da ponte.
"""
from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any

from bridge import BridgeError
from services.pdv_calculo import fmt_dec

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.cadastro")

PRIORIDADES_TAREFA = ("Baixa", "Média", "Alta")
REGRA_FIDELIDADE = "A cada R$ 10 em compras = 1 ponto. 100 pontos = R$ 10 de desconto."


def _limpo(valor: Any) -> Any:
    """Troca NaN/None vindos do pandas por None (JSON seguro)."""
    if isinstance(valor, float) and math.isnan(valor):
        return None
    return valor


def _txt(valor: Any) -> str:
    valor = _limpo(valor)
    return "" if valor is None else str(valor).strip()


def _inteiro(valor: Any, campo: str) -> int:
    """Identificador numérico vindo do JS; recusa bool, float e texto não numérico."""
    if isinstance(valor, bool) or isinstance(valor, float):
        raise ValueError(f"'{campo}' inválido.")
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        raise ValueError(f"'{campo}' inválido.") from None


def _comissao(valor: Any) -> Any:
    """Comissão (%) chega como texto; float/bool são recusados como no resto da ponte."""
    if isinstance(valor, (bool, float)):
        raise ValueError("Comissão deve ser enviada como texto (ex.: \"5.00\").")
    texto = str(valor if valor is not None else "").strip().replace(",", ".")
    if texto:
        try:
            if float(texto) < 0:
                raise ValueError("Comissão não pode ser negativa.")
        except ValueError as exc:
            if "negativa" in str(exc):
                raise
            raise ValueError("Comissão inválida.") from None
    return texto


def _dados(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Dados inválidos.")
    return payload


class CadastroBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

    # -- acesso a services/sessão ------------------------------------------------
    def _cad(self) -> Any:
        from services.cadastro_service import CadastroService

        return CadastroService(self._root._db)

    def _loja_id(self) -> int:
        session = self._root._session
        user = session.require_user()
        return int(session.loja_ativa_id or user.get("loja_id") or 1)

    def _emitir(self, dominio: str, acao: str) -> None:
        self._root._events.emit("cadastro_changed", {"dominio": dominio, "acao": acao})

    # -- clientes ------------------------------------------------------------------
    @staticmethod
    def _cliente_dto(r: dict) -> dict:
        return {
            "id": int(r.get("id") or 0),
            "nome": _txt(r.get("nome")),
            "contato": _txt(r.get("contato")),
            "observacoes": _txt(r.get("observacoes")),
            "cpf_cnpj": _txt(r.get("cpf_cnpj")),
            "compras": int(_limpo(r.get("compras_recorrentes")) or 0),
        }

    def cliente_listar(self) -> dict:
        self._root._session.require_user()
        return {"clientes": [self._cliente_dto(r) for r in self._cad().listar_clientes()]}

    def cliente_criar(self, payload: Any) -> dict:
        self._root._session.require_user()
        d = _dados(payload)
        novo_id = self._cad().adicionar_cliente(
            d.get("nome"), d.get("contato"), d.get("observacoes"), d.get("cpf_cnpj") or ""
        )
        self._emitir("cliente", "criado")
        return {"id": int(novo_id), "mensagem": "Cliente adicionado."}

    def cliente_atualizar(self, cliente_id: Any, payload: Any) -> dict:
        self._root._session.require_user()
        d = _dados(payload)
        cid = _inteiro(cliente_id, "cliente_id")
        svc = self._cad()
        svc.obter_cliente(cid)
        svc.atualizar_cliente(cid, d.get("nome"), d.get("contato"), d.get("observacoes"), d.get("cpf_cnpj") or "")
        self._emitir("cliente", "atualizado")
        return {"id": cid, "mensagem": "Cliente atualizado."}

    def cliente_remover(self, cliente_id: Any) -> dict:
        self._root._session.require_user()
        cid = _inteiro(cliente_id, "cliente_id")
        svc = self._cad()
        svc.obter_cliente(cid)
        svc.remover_cliente(cid)
        self._emitir("cliente", "removido")
        return {"id": cid, "mensagem": "Cliente removido."}

    def cliente_historico(self, cliente_id: Any) -> dict:
        self._root._session.require_user()
        res = self._cad().historico_cliente(_inteiro(cliente_id, "cliente_id"))
        itens = [
            {
                "data": _txt(v.get("data_venda")),
                "produto": _txt(v.get("produto_nome")) or "N/A",
                "quantidade": int(_limpo(v.get("quantidade")) or 0),
                "valor": fmt_dec(_limpo(v.get("valor_total"))),
                "lucro": fmt_dec(_limpo(v.get("lucro"))),
                "pagamento": _txt(v.get("forma_pagamento")) or "N/A",
            }
            for v in res["vendas"]
        ]
        return {
            "cliente": self._cliente_dto(res["cliente"]),
            "itens": itens,
            "total_gasto": fmt_dec(res["total_gasto"]),
            "num_compras": int(res["num_compras"]),
        }

    def cliente_fidelidade(self) -> dict:
        self._root._session.require_user()
        itens = [
            {
                "id": int(r.get("id") or 0),
                "nome": _txt(r.get("nome")),
                "pontos": int(_limpo(r.get("pontos")) or 0),
                "total_acumulado": fmt_dec(_limpo(r.get("total_acumulado"))),
                "compras": int(_limpo(r.get("compras_recorrentes")) or 0),
            }
            for r in self._cad().listar_fidelidade_clientes()
        ]
        return {"itens": itens, "regra": REGRA_FIDELIDADE}

    # -- vendedores ----------------------------------------------------------------
    @staticmethod
    def _vendedor_dto(r: dict) -> dict:
        return {
            "id": int(r.get("id") or 0),
            "nome": _txt(r.get("nome")),
            "horario_inicio": _txt(r.get("horario_inicio")),
            "horario_fim": _txt(r.get("horario_fim")),
            "comissao": fmt_dec(_limpo(r.get("comissao"))),
        }

    def vendedor_listar(self) -> dict:
        loja = self._loja_id()
        svc = self._cad()
        return {
            "vendedores": [self._vendedor_dto(r) for r in svc.listar_vendedores(loja_id=loja)],
            "no_turno": svc.vendedor_no_turno(loja_id=loja),
        }

    def vendedor_criar(self, payload: Any) -> dict:
        d = _dados(payload)
        loja = self._loja_id()
        self._cad().adicionar_vendedor(
            d.get("nome"), d.get("horario_inicio"), d.get("horario_fim"), _comissao(d.get("comissao")), loja_id=loja
        )
        self._emitir("vendedor", "criado")
        return {"mensagem": "Vendedor adicionado."}

    def vendedor_desativar(self, vendedor_id: Any) -> dict:
        vid = _inteiro(vendedor_id, "vendedor_id")
        loja = self._loja_id()
        svc = self._cad()
        if vid not in {int(r.get("id") or 0) for r in svc.listar_vendedores(loja_id=loja)}:
            raise ValueError("Vendedor não encontrado.")
        svc.remover_vendedor(vid)
        self._emitir("vendedor", "desativado")
        return {"id": vid, "mensagem": "Vendedor desativado."}

    def vendedor_desempenho(self, dias: Any = 30) -> dict:
        self._root._session.require_user()
        qtd = _inteiro(dias, "dias")
        if not 1 <= qtd <= 365:
            raise ValueError("Período deve ficar entre 1 e 365 dias.")
        itens = [
            {
                "vendedor": r["vendedor"],
                "num_vendas": r["num_vendas"],
                "total_vendido": fmt_dec(r["total_vendido"]),
                "total_lucro": fmt_dec(r["total_lucro"]),
                "comissao_pct": fmt_dec(r["comissao_pct"]),
                "comissao_valor": fmt_dec(r["comissao_valor"]),
            }
            for r in self._cad().desempenho_vendedores(qtd, loja_id=self._loja_id())
        ]
        return {"dias": qtd, "itens": itens}

    # -- anotações (Anota Tudo) ------------------------------------------------------
    @staticmethod
    def _sonhos(root: Any) -> Any:
        from services.dreams_service import SonhosService

        return SonhosService(root._db)

    @staticmethod
    def _anotacao_dto(r: dict, uid: int) -> dict:
        return {
            "id": int(r["id"]),
            "titulo": _txt(r.get("titulo")),
            "descricao": _txt(r.get("descricao")),
            "categoria": _txt(r.get("categoria")) or "Geral",
            "data_registro": _txt(r.get("data_registro")),
            "version": int(r.get("version") or 1),
            "minha": int(r.get("usuario_id") or 0) == uid,
        }

    def anotacao_listar(self) -> dict:
        uid = int(self._root._session.require_user().get("id") or 0)
        return {"anotacoes": [self._anotacao_dto(r, uid) for r in self._sonhos(self._root).listar_sonhos()]}

    @staticmethod
    def _dados_anotacao(payload: Any, uid: int) -> dict:
        import datetime

        d = _dados(payload)
        return {
            "usuario_id": uid,
            "titulo": _txt(d.get("titulo")),
            "descricao": _txt(d.get("descricao")),
            "categoria": _txt(d.get("categoria")) or "Geral",
            "data_registro": datetime.date.today().isoformat(),
        }

    @staticmethod
    def _traduzir_sonho(exc: Exception) -> Exception:
        from services.dreams_service import DreamConcurrencyError, DreamValidationError

        if isinstance(exc, DreamConcurrencyError):
            return BridgeError(
                "CONFLICT",
                "Erro de Concorrência: A anotação foi alterada por outro usuário enquanto você a visualizava.\n"
                "Por favor, recarregue e tente novamente.",
            )
        if isinstance(exc, DreamValidationError):
            return ValueError(str(exc))
        return exc

    def anotacao_criar(self, payload: Any) -> dict:
        uid = int(self._root._session.require_user().get("id") or 0)
        dados = self._dados_anotacao(payload, uid)
        try:
            novo = self._sonhos(self._root).adicionar_sonho(dados)
        except Exception as exc:
            raise self._traduzir_sonho(exc) from None
        self._emitir("anotacao", "criada")
        return {"id": int(novo), "mensagem": "Anotação criada!"}

    def anotacao_editar(self, anotacao_id: Any, payload: Any, versao: Any) -> dict:
        uid = int(self._root._session.require_user().get("id") or 0)
        aid = _inteiro(anotacao_id, "anotacao_id")
        dados = self._dados_anotacao(payload, uid)
        try:
            self._sonhos(self._root).editar_sonho(aid, dados, _inteiro(versao, "versao"), uid)
        except Exception as exc:
            raise self._traduzir_sonho(exc) from None
        self._emitir("anotacao", "atualizada")
        return {"id": aid, "mensagem": "Anotação atualizada!"}

    def anotacao_excluir(self, anotacao_id: Any) -> dict:
        uid = int(self._root._session.require_user().get("id") or 0)
        aid = _inteiro(anotacao_id, "anotacao_id")
        try:
            self._sonhos(self._root).remover_sonho(aid, uid)
        except Exception as exc:
            raise self._traduzir_sonho(exc) from None
        self._emitir("anotacao", "excluida")
        return {"id": aid, "mensagem": "Anotação excluída!"}

    # -- estabelecimento (tarefas operacionais) -----------------------------------
    def estabelecimento_listar(self) -> dict:
        tarefas = [
            {
                "id": int(r["id"]),
                "area_local": _txt(r.get("area_local")),
                "tarefa": _txt(r.get("tarefa")),
                "prioridade": _txt(r.get("prioridade")),
                "status": _txt(r.get("status")),
            }
            for r in self._cad().listar_tarefas_estabelecimento(loja_id=self._loja_id())
        ]
        return {"tarefas": tarefas, "prioridades": list(PRIORIDADES_TAREFA)}

    def estabelecimento_criar(self, payload: Any) -> dict:
        d = _dados(payload)
        prioridade = _txt(d.get("prioridade")) or "Média"
        if prioridade not in PRIORIDADES_TAREFA:
            raise ValueError(f"Prioridade inválida. Use: {', '.join(PRIORIDADES_TAREFA)}.")
        self._cad().adicionar_tarefa_estabelecimento(d.get("area_local"), d.get("tarefa"), prioridade, loja_id=self._loja_id())
        self._emitir("tarefa", "criada")
        self._root._events.emit("metas_changed", {"acao": "criada"})
        return {"mensagem": "Tarefa adicionada!"}

    def estabelecimento_avancar(self, tarefa_id: Any) -> dict:
        tid = _inteiro(tarefa_id, "tarefa_id")
        status = self._cad().avancar_status_tarefa(tid, self._loja_id())
        self._emitir("tarefa", "status")
        self._root._events.emit("metas_changed", {"acao": "status", "id": tid})
        return {"id": tid, "status": status}

    def estabelecimento_remover(self, tarefa_id: Any) -> dict:
        tid = self._cad().remover_tarefa_da_loja(_inteiro(tarefa_id, "tarefa_id"), self._loja_id())
        self._emitir("tarefa", "removida")
        self._root._events.emit("metas_changed", {"acao": "removida", "id": tid})
        return {"id": tid, "mensagem": "Tarefa removida."}
