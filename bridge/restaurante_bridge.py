# -*- coding: utf-8 -*-
"""
Sub-ponte do restaurante da Frente C (Marco 4): mesas, comandas e cozinha.

Regras: sem SQL nem regra de negócio (tudo no ``RestauranteService``); operador e loja vêm sempre
de ``self._root._session``; dinheiro sai como texto decimal. Fechar comanda (D5) usa o RestauranteService com os serviços
fiscal/Outbox do PDV, com NFC-e pós-venda.
"""
from __future__ import annotations

import logging
import math
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from bridge import BridgeError
from services.pdv_calculo import fmt_dec

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.restaurante")

AREAS_MESA = ("Salão", "Varanda", "Área Externa", "VIP", "Balcão")


FORMAS_FECHAMENTO = ("Dinheiro", "PIX", "Cartão Débito", "Cartão Crédito", "Fiado", "Misto")
COLUNAS_COZINHA = ("Recebido", "Preparando", "Pronto")
_PROXIMO = {"Recebido": "Preparando", "Preparando": "Pronto", "Pronto": "Entregue"}


def _proximo(status: str) -> str:
    return _PROXIMO.get(status, "")


def _limpo(valor: Any) -> Any:
    if isinstance(valor, float) and math.isnan(valor):
        return None
    return valor


def _txt(valor: Any) -> str:
    valor = _limpo(valor)
    return "" if valor is None else str(valor).strip()


def _inteiro(valor: Any, campo: str) -> int:
    if isinstance(valor, (bool, float)):
        raise ValueError(f"'{campo}' inválido.")
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        raise ValueError(f"'{campo}' inválido.") from None


def _dados(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Dados inválidos.")
    return payload


class RestauranteBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

    def _rest(self) -> Any:
        from services.restaurante_service import RestauranteService

        return RestauranteService(self._root._db)

    def _loja_id(self) -> int:
        session = self._root._session
        user = session.require_user()
        return int(session.loja_ativa_id or user.get("loja_id") or 1)

    def _emitir(self, dominio: str, acao: str) -> None:
        self._root._events.emit("restaurante_changed", {"dominio": dominio, "acao": acao, "loja_id": self._loja_id()})

    # -- mesas ---------------------------------------------------------------------
    def mesa_listar(self) -> dict:
        loja = self._loja_id()
        rest = self._rest()
        mesas = []
        for m in rest.listar_mesas(loja_id=loja):
            status = _txt(m.get("status")) or "livre"
            comanda = rest.get_comanda_por_mesa(int(m["id"])) if status == "ocupada" else None
            mesas.append(
                {
                    "id": int(m["id"]),
                    "numero": int(m.get("numero") or 0),
                    "capacidade": int(_limpo(m.get("capacidade")) or 0),
                    "status": status,
                    "area": _txt(m.get("area")) or "Salão",
                    "comanda_id": int(comanda["id"]) if comanda else None,
                }
            )
        return {"mesas": mesas, "areas": list(AREAS_MESA)}

    def mesa_criar(self, payload: Any) -> dict:
        d = _dados(payload)
        area = _txt(d.get("area")) or "Salão"
        if area not in AREAS_MESA:
            raise ValueError(f"Área inválida. Use: {', '.join(AREAS_MESA)}.")
        criadas = self._rest().criar_mesas(d.get("quantidade"), d.get("capacidade"), area, loja_id=self._loja_id())
        self._emitir("mesa", "criada")
        return {"criadas": criadas, "mensagem": f"{criadas} mesa(s) criada(s)."}

    def mesa_remover(self, mesa_id: Any) -> dict:
        mid = _inteiro(mesa_id, "mesa_id")
        self._rest().remover_mesa_da_loja(mid, self._loja_id())
        self._emitir("mesa", "removida")
        return {"id": mid, "mensagem": "Mesa removida."}

    def mesa_abrir_comanda(self, mesa_id: Any) -> dict:
        res = self._rest().abrir_comanda_da_mesa(_inteiro(mesa_id, "mesa_id"), self._loja_id())
        self._emitir("comanda", "aberta" if res["nova"] else "consultada")
        return res

    # -- comandas ------------------------------------------------------------------
    @staticmethod
    def _comanda_resumo(c: dict, mesa_numero: Any = None) -> dict:
        mesa = _limpo(mesa_numero if mesa_numero is not None else c.get("mesa_numero"))
        return {
            "id": int(c["id"]),
            "tipo": _txt(c.get("tipo_atendimento")) or "mesa",
            "mesa_numero": int(mesa) if mesa is not None else None,
            "cliente": _txt(c.get("cliente")) or "Consumidor Final",
            "garcom": _txt(c.get("garcom")),
            "abertura": _txt(c.get("data_abertura"))[:16].replace("T", " "),
            "status": _txt(c.get("status")),
            "total": fmt_dec(_limpo(c.get("total"))),
        }

    def comanda_listar(self) -> dict:
        loja = self._loja_id()
        rest = self._rest()
        return {
            "abertas": [self._comanda_resumo(c) for c in rest.listar_comandas_abertas(loja_id=loja)],
            # o legado pede 30 DIAS de histórico (o segundo argumento é `dias`)
            "historico": [self._comanda_resumo(c) for c in rest.listar_comandas_historico(30, loja_id=loja)],
        }

    def comanda_nova(self, tipo: Any) -> dict:
        cid = self._rest().abrir_comanda_sem_mesa(tipo, self._loja_id())
        self._emitir("comanda", "aberta")
        return {"comanda_id": cid}

    def comanda_obter(self, comanda_id: Any) -> dict:
        loja = self._loja_id()
        rest = self._rest()
        c = rest.comanda_aberta_da_loja(comanda_id, loja)
        mesa_numero = None
        if c.get("mesa_id"):
            mesa_numero = next((m["numero"] for m in rest.listar_mesas(loja_id=loja) if m["id"] == c["mesa_id"]), None)
        itens = [
            {
                "id": int(i["id"]),
                "produto_nome": _txt(i.get("produto_nome")),
                "quantidade": int(i.get("quantidade") or 0),
                "subtotal": fmt_dec(Decimal(str(i.get("quantidade") or 0)) * Decimal(str(i.get("preco_unitario") or 0))),
                "observacao": _txt(i.get("observacao")),
                "status": _txt(i.get("status")),
                "proximo_status": _proximo(_txt(i.get("status"))),
            }
            for i in rest.listar_itens_comanda(int(c["id"]))
        ]
        cardapio = [
            {"id": int(p["id"]), "nome": _txt(p.get("nome")), "preco": fmt_dec(_limpo(p.get("preco"))), "estoque": _limpo(p.get("quantidade")), "categoria": _txt(p.get("categoria"))}
            for p in rest.listar_produtos_vendaveis()
        ]
        return {"comanda": self._comanda_resumo(c, mesa_numero), "itens": itens, "cardapio": cardapio}

    def comanda_item_adicionar(self, comanda_id: Any, payload: Any) -> dict:
        d = _dados(payload)
        self._rest().adicionar_produto_na_comanda(comanda_id, d.get("produto_id"), d.get("quantidade"), d.get("observacao"), self._loja_id())
        self._emitir("comanda", "item_adicionado")
        return self.comanda_obter(comanda_id)

    def comanda_item_avancar(self, comanda_id: Any, item_id: Any) -> dict:
        self._rest().avancar_item_da_comanda(comanda_id, item_id, self._loja_id())
        self._emitir("comanda", "item_status")
        return self.comanda_obter(comanda_id)

    def comanda_item_remover(self, comanda_id: Any, item_id: Any) -> dict:
        self._rest().remover_item_da_comanda(comanda_id, item_id, self._loja_id())
        self._emitir("comanda", "item_removido")
        return self.comanda_obter(comanda_id)

    def comanda_fechar(self, comanda_id: Any, payload: Any = None) -> dict:
        """D5: fecha a comanda com pagamento pelo mesmo serviço fiscal/Outbox do PDV (NFC-e pós-venda)."""
        loja = self._loja_id()
        c = self._rest().comanda_aberta_da_loja(comanda_id, loja)
        d = _dados(payload)
        forma = _txt(d.get("forma_pagamento"))
        if forma not in FORMAS_FECHAMENTO:
            raise ValueError("Forma de pagamento inválida para fechar a comanda.")
        pagamentos = d.get("pagamentos") if forma == "Misto" else None
        if pagamentos is not None and not isinstance(pagamentos, dict):
            raise ValueError("Pagamentos por forma inválidos.")
        for v in (pagamentos or {}).values():
            if isinstance(v, (float, bool)):
                raise ValueError("Valores de pagamento devem ser texto decimal.")
        desconto = d.get("desconto") or "0"
        if isinstance(desconto, (float, bool)):
            raise ValueError("Desconto deve ser texto decimal.")
        pdv = self._root._pdv  # serviços fiscal/Outbox resolvidos como no PDV (mocks injetáveis nos testes)
        res = self._rest().fechar_comanda(
            comanda_id=int(c["id"]), forma_pagamento=forma, aplicar_taxa_10=d.get("aplicar_taxa_10") is True,
            desconto=desconto, observacao=_txt(d.get("observacao"))[:200], loja_id=loja, pagamentos=pagamentos,
            emitir_nfce=d.get("emitir_nfce") is True, fiscal_service=pdv._fiscal_service(),
            outbox_service=pdv._outbox_service(), consumidor_cpf_cnpj=_txt(d.get("cpf_cnpj"))[:18],
        )
        self._emitir("comanda", "fechada")
        self._root._events.emit("caixa_changed", {"acao": "venda", "loja_id": loja})
        nfce = res.get("nfce") or None
        return {
            "comanda_id": int(c["id"]), "mensagem": _txt(res.get("mensagem")),
            "subtotal": fmt_dec(res.get("subtotal")), "taxa_servico": fmt_dec(res.get("taxa_servico")),
            "desconto": fmt_dec(res.get("desconto")), "total_final": fmt_dec(res.get("total_final")),
            "forma_pagamento": forma, "transacao_id": _txt(res.get("transacao_id")),
            "nfce": {k: _txt(nfce.get(k)) for k in ("status", "numero", "mensagem_sefaz")} if isinstance(nfce, dict) else None,
        }

    # -- cozinha -------------------------------------------------------------------
    def cozinha_listar(self) -> dict:
        itens = []
        for i in self._rest().itens_cozinha_pendentes(loja_id=self._loja_id()):
            status = _txt(i.get("status"))
            mesa = _limpo(i.get("mesa_numero"))
            itens.append(
                {
                    "id": int(i["id"]),
                    "status": status,
                    "local": f"Mesa {int(mesa)}" if mesa is not None else _txt(i.get("tipo_atendimento")).capitalize(),
                    "quantidade": int(i.get("quantidade") or 0),
                    "produto_nome": _txt(i.get("produto_nome")),
                    "observacao": _txt(i.get("observacao")),
                    "hora": _txt(i.get("data_hora"))[11:16],
                    "proximo_status": _proximo(status),
                }
            )
        return {"itens": itens, "colunas": list(COLUNAS_COZINHA)}

    def cozinha_avancar(self, item_id: Any) -> dict:
        novo = self._rest().avancar_item_da_cozinha(item_id, self._loja_id())
        self._emitir("cozinha", "item_status")
        return {"id": int(item_id), "status": novo}
