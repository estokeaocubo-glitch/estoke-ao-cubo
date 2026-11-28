# -*- coding: utf-8 -*-
"""
Bridge de Caixa (#/m/caixa — Marco 3): abertura, fechamento cego, suprimentos,
sangria e abertura manual de gaveta com grants de supervisor.

Regras:
- Operador e loja_id vêm exclusivamente da ``BridgeSession``.
- Valores monetários chegam como texto decimal (``Decimal``), nunca ``float``.
- Enquanto o caixa está aberto, ``caixa_obter_estado`` não devolve saldos esperados.
"""
from __future__ import annotations

import decimal
import logging
from typing import TYPE_CHECKING, Any

from bridge import BridgeError

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.caixa")

_Q2 = decimal.Decimal("0.01")


def _parse_decimal(val: Any, campo: str, *, permitir_zero: bool = True) -> decimal.Decimal:
    if isinstance(val, bool) or isinstance(val, float):
        raise ValueError(f"'{campo}' deve ser enviado como texto decimal, nunca float/booleano.")
    bruto = str(val if val is not None else "").strip().replace("R$", "").strip()
    if "," in bruto:
        # Formato pt-BR: "1.234,56" -> "1234.56"
        bruto = bruto.replace(".", "").replace(",", ".")
    if not bruto:
        if permitir_zero:
            return decimal.Decimal("0.00")
        raise ValueError(f"Informe '{campo}'.")
    try:
        dec = decimal.Decimal(bruto)
    except decimal.InvalidOperation as exc:
        raise ValueError(f"Valor inválido para '{campo}'.") from exc
    if not dec.is_finite():
        raise ValueError(f"Valor inválido para '{campo}'.")
    if permitir_zero:
        if dec < decimal.Decimal("0"):
            raise ValueError(f"'{campo}' não pode ser negativo.")
    else:
        if dec <= decimal.Decimal("0"):
            raise ValueError(f"'{campo}' deve ser maior que zero.")
    return dec.quantize(_Q2, rounding=decimal.ROUND_HALF_UP)


def _fmt_dec(val: Any) -> str:
    try:
        dec = decimal.Decimal(str(val if val is not None else 0))
        if not dec.is_finite():
            return "0.00"
        return str(dec.quantize(_Q2, rounding=decimal.ROUND_HALF_UP))
    except (decimal.InvalidOperation, ValueError, TypeError):
        return "0.00"


class CaixaBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

    def _caixa_service(self, user: dict):
        from services.caixa_service import CaixaService

        return CaixaService(self._root._db, operador=user)

    def _impressao_service(self, user: dict):
        from printer import get_printer
        from services.impressao_service import ImpressaoService

        return ImpressaoService(self._root._db, printer_factory=get_printer, operador=user)

    @staticmethod
    def _isento_supervisor(user: dict) -> bool:
        from bridge import PERFIS_MULTI_LOJA

        return str(user.get("perfil") or "") in PERFIS_MULTI_LOJA

    def _caixa_aberto_da_loja(self, user: dict, loja_id: int) -> dict | None:
        uid = int(user.get("id") or 1)
        cx = self._root._db.caixa_aberto(usuario_id=uid, loja_id=loja_id)
        if not cx:
            return None
        return {
            "id": int(cx["id"]),
            "data_abertura": str(cx.get("data_abertura") or ""),
            "valor_abertura": _fmt_dec(cx.get("valor_abertura")),
            "observacao": str(cx.get("observacao") or ""),
            "usuario_id": int(cx.get("usuario_id") or uid),
            "operador_nome": str(user.get("nome") or "Operador"),
            "loja_id": int(cx.get("loja_id") or loja_id),
        }

    # ------------------------------------------------------------------
    def caixa_obter_estado(self) -> dict:
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)

        caixa_seguro = self._caixa_aberto_da_loja(user, loja_id)
        movs = {"sangrias": [], "suprimentos": []}
        if caixa_seguro is not None:
            raw_movs = self._caixa_service(user).listar_movimentacoes_turno(caixa_seguro["id"])
            for tipo in ("sangrias", "suprimentos"):
                movs[tipo] = [
                    {
                        "id": int(r.get("id") or 0),
                        "data_hora": str(r.get("data_hora") or ""),
                        "valor": _fmt_dec(r.get("valor")),
                        "motivo": str(r.get("motivo") or ""),
                        "observacao": str(r.get("observacao") or ""),
                    }
                    for r in (raw_movs.get(tipo) or [])
                ]

        hist_bruto = self._caixa_service(user).historico_caixa(60)
        historico = []
        for h in hist_bruto:
            row_loja = h.get("loja_id")
            if row_loja is not None and int(row_loja) != loja_id:
                continue
            historico.append(
                {
                    "id": int(h.get("id") or 0),
                    "data_abertura": str(h.get("data_abertura") or ""),
                    "data_fechamento": str(h.get("data_fechamento") or ""),
                    "valor_abertura": _fmt_dec(h.get("valor_abertura")),
                    "valor_fechamento": _fmt_dec(h.get("valor_fechamento")),
                    "total_vendas": _fmt_dec(h.get("total_vendas")),
                    "total_dinheiro": _fmt_dec(h.get("total_dinheiro")),
                    "total_pix": _fmt_dec(h.get("total_pix")),
                    "total_cartao": _fmt_dec(h.get("total_cartao")),
                    "diferenca": _fmt_dec(h.get("diferenca")),
                }
            )

        return {
            "aberto": caixa_seguro is not None,
            "caixa": caixa_seguro,
            "movimentacoes": movs,
            "historico": historico,
            "isento_supervisor": self._isento_supervisor(user),
            "loja_id": loja_id,
        }

    def caixa_abrir(self, valor_inicial: Any, observacao: str = "") -> dict:
        session = self._root._session
        user = session.require_user()
        uid = int(user.get("id") or 1)
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        val_d = _parse_decimal(valor_inicial, "valor_inicial", permitir_zero=True)
        obs = str(observacao or "").strip()

        ok, msg = self._caixa_service(user).abrir_caixa(float(val_d), obs, usuario_id=uid, loja_id=loja_id)
        if not ok:
            raise ValueError(str(msg))
        self._root._events.emit("caixa_changed", {"acao": "aberto", "loja_id": loja_id})
        return {"mensagem": str(msg), "caixa": self._caixa_aberto_da_loja(user, loja_id)}

    def caixa_fechar(
        self,
        valor_dinheiro: Any = None,
        valor_pix: Any = None,
        valor_cartao: Any = None,
        observacao: str = "",
    ) -> dict:
        session = self._root._session
        user = session.require_user()
        uid = int(user.get("id") or 1)
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)

        for bruto in (valor_dinheiro, valor_pix, valor_cartao):
            if bruto is None or (isinstance(bruto, str) and bruto.strip() == ""):
                raise ValueError("Informe o valor contado (digite 0 se não houver)")

        din_d = _parse_decimal(valor_dinheiro, "valor_dinheiro", permitir_zero=True)
        pix_d = _parse_decimal(valor_pix, "valor_pix", permitir_zero=True)
        cart_d = _parse_decimal(valor_cartao, "valor_cartao", permitir_zero=True)
        obs = str(observacao or "").strip()

        svc = self._caixa_service(user)
        ok, res = svc.fechar_caixa(
            float(din_d),
            obs,
            usuario_id=uid,
            conferido_pix=float(pix_d),
            conferido_cartao=float(cart_d),
        )
        if not ok:
            raise ValueError(str(res))
        self._root._events.emit("caixa_changed", {"acao": "fechado", "loja_id": loja_id})
        return {
            "caixa_id": int(res.get("id") or 0),
            "valor_abertura": _fmt_dec(res.get("valor_abertura")),
            "total_vendas": _fmt_dec(res.get("total_vendas")),
            "total_suprimentos": _fmt_dec(res.get("total_suprimentos")),
            "total_sangrias": _fmt_dec(res.get("total_sangrias")),
            "esperado_dinheiro": _fmt_dec(res.get("esperado")),
            "informado_dinheiro": _fmt_dec(res.get("informado")),
            "diferenca_dinheiro": _fmt_dec(res.get("diferenca")),
            "esperado_pix": _fmt_dec(res.get("total_pix")),
            "conferido_pix": _fmt_dec(res.get("conferido_pix")),
            "diferenca_pix": _fmt_dec(res.get("diferenca_pix")),
            "esperado_cartao": _fmt_dec(res.get("total_cartao")),
            "conferido_cartao": _fmt_dec(res.get("conferido_cartao")),
            "diferenca_cartao": _fmt_dec(res.get("diferenca_cartao")),
            "resumo_texto": svc.formatar_resumo_fechamento(res),
        }

    def caixa_registrar_suprimento(
        self,
        valor: Any,
        motivo: str = "Reforço de troco",
        observacao: str = "",
    ) -> dict:
        session = self._root._session
        user = session.require_user()
        uid = int(user.get("id") or 1)
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        caixa = self._caixa_aberto_da_loja(user, loja_id)
        if not caixa:
            raise BridgeError("NO_OPEN_REGISTER", "Nenhum caixa aberto.")

        val_d = _parse_decimal(valor, "valor", permitir_zero=False)
        mot = str(motivo or "Reforço de troco").strip() or "Reforço de troco"
        obs = str(observacao or "").strip()

        ok, msg = self._caixa_service(user).registrar_suprimento(
            float(val_d), mot, caixa_id=caixa["id"], usuario_id=uid, observacao=obs
        )
        if not ok:
            raise ValueError(str(msg))
        self._root._events.emit("caixa_changed", {"acao": "suprimento", "loja_id": loja_id})
        return {"mensagem": str(msg), "valor": str(val_d)}

    def caixa_registrar_sangria(
        self,
        valor: Any,
        motivo: str,
        observacao: str = "",
        grant_id: Any = None,
    ) -> dict:
        session = self._root._session
        user = session.require_user()
        uid = int(user.get("id") or 1)
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        caixa = self._caixa_aberto_da_loja(user, loja_id)
        if not caixa:
            raise BridgeError("NO_OPEN_REGISTER", "Nenhum caixa aberto.")

        val_d = _parse_decimal(valor, "valor", permitir_zero=False)
        mot = str(motivo or "").strip()
        if not mot:
            raise ValueError("Informe o motivo da sangria.")
        obs = str(observacao or "").strip()

        auth_info = session.consumir_grant("sangria", grant_id=grant_id, contexto={"valor": str(val_d)})
        ok, msg = self._caixa_service(user).registrar_sangria(
            float(val_d),
            mot,
            autorizacao=auth_info,
            caixa_id=caixa["id"],
            usuario_id=uid,
            observacao=obs,
            operador=user,
        )
        if not ok:
            raise ValueError(str(msg))
        self._root._events.emit("caixa_changed", {"acao": "sangria", "loja_id": loja_id})
        return {"mensagem": str(msg), "valor": str(val_d)}

    def caixa_abrir_gaveta(self, grant_id: Any = None) -> dict:
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        caixa = self._caixa_aberto_da_loja(user, loja_id)
        if not caixa:
            raise BridgeError("NO_OPEN_REGISTER", "Nenhum caixa aberto.")

        auth_info = session.consumir_grant("gaveta", grant_id=grant_id)
        res = self._impressao_service(user).abrir_gaveta(
            autorizacao=auth_info, caixa_id=caixa["id"], operador=user
        )
        return {
            "enviado": bool(res.get("enviado")),
            "caixa_id": int(caixa["id"]),
            "supervisor_nome": str(res.get("supervisor_nome") or ""),
        }
