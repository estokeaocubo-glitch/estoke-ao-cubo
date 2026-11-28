# -*- coding: utf-8 -*-
"""
Bridge de Ordens de Serviço (#/t/servico — Marco 3).

Regras:
- Campos/rótulos/fluxo de status vêm dinamicamente de ``NichoService.get_os_config``.
- ``loja_id`` vem exclusivamente de ``BridgeSession``.
- Valores monetários chegam como texto decimal (``Decimal``), nunca ``float``.
- A nota gerada ao cliente e a mensagem WhatsApp NUNCA incluem o custo interno.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from bridge.caixa_bridge import _fmt_dec, _parse_decimal

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.servico")

FORMAS_PAGAMENTO_OS = ("Dinheiro", "PIX", "Cartão Débito", "Cartão Crédito", "Transferência", "Fiado")
_TITULOS_LIMPOS_OS = {
    "restaurante": "Pedidos",
    "padaria_acougue": "Encomendas",
    "loja_roupa": "Ajustes e Costuras",
    "artesanato": "Encomendas",
}


class ServicoBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

    def _nicho_service(self):
        from services.nicho_service import NichoService

        return NichoService(self._root._config)

    def _servico_service(self):
        from services.servico_service import ServicoService

        return ServicoService(self._root._db)

    def _nicho_atual(self) -> str:
        return self._root._config.get_business_type() or "variados"

    def _buscar_os_da_loja(self, servico_id: Any, loja_id: int) -> dict:
        try:
            sid = int(servico_id)
        except (TypeError, ValueError):
            raise ValueError("ID de serviço inválido.") from None
        if sid <= 0:
            raise ValueError("ID de serviço inválido.")
        with self._root._db._lock:
            cur = self._root._db.conn.cursor()
            cur.execute(
                """SELECT id, data, cliente, descricao, valor, custo, forma_pagamento,
                          observacao, vendedor, status_os, contato_cliente, equipamento,
                          data_conclusao, loja_id
                   FROM servicos WHERE id = ?""",
                (sid,),
            )
            row = cur.fetchone()
        if not row:
            raise ValueError(f"Serviço #{sid} não encontrado.")
        row_loja = row[13]
        if row_loja is not None and int(row_loja) != int(loja_id):
            raise PermissionError("Serviço pertence a outra loja.")
        return {
            "id": int(row[0]),
            "data": str(row[1] or ""),
            "cliente": str(row[2] or "Consumidor Final"),
            "descricao": str(row[3] or ""),
            "valor": _fmt_dec(row[4]),
            "custo": _fmt_dec(row[5]),
            "forma_pagamento": str(row[6] or "Dinheiro"),
            "observacao": str(row[7] or ""),
            "vendedor": str(row[8] or ""),
            "status_os": str(row[9] or "Concluído"),
            "contato_cliente": str(row[10] or ""),
            "equipamento": str(row[11] or ""),
            "data_conclusao": str(row[12]) if row[12] else None,
        }

    # ------------------------------------------------------------------
    def servico_carregar_config_e_auxiliares(self) -> dict:
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        nicho = self._nicho_atual()
        os_config = dict(self._nicho_service().get_os_config(nicho))
        os_config["titulo_limpo"] = _TITULOS_LIMPOS_OS.get(nicho, "Ordens de Serviço")
        os_config["status_inicial_padrao"] = "Concluído"  # Paridade com main.py:7263 e 7388

        db = self._root._db
        clientes = [{"nome": "Consumidor Final", "contato": ""}]
        try:
            df_c = db.listar_clientes()
            if df_c is not None and not df_c.empty:
                for _, r in df_c.iterrows():
                    nome = str(r.get("nome") or "").strip()
                    if nome and nome != "Consumidor Final":
                        clientes.append({"nome": nome, "contato": str(r.get("contato") or "").strip()})
        except Exception:
            logger.debug("Falha ao listar clientes na OS.", exc_info=True)

        vendedores = [""]
        try:
            df_v = db.listar_vendedores(loja_id=loja_id)
            if df_v is not None and not df_v.empty:
                vendedores.extend(str(x) for x in df_v["nome"].tolist() if str(x or "").strip())
        except Exception:
            logger.debug("Falha ao listar vendedores na OS.", exc_info=True)

        try:
            turno = str(db.vendedor_no_turno(loja_id=loja_id) or "")
        except Exception:
            turno = ""

        return {
            "nicho": nicho,
            "os_config": os_config,
            "clientes": clientes,
            "vendedores": vendedores,
            "vendedor_turno": turno,
            "formas_pagamento": list(FORMAS_PAGAMENTO_OS),
            "loja_id": loja_id,
        }

    def servico_listar(self, dias: Any = 90, status: str = "", busca: str = "") -> dict:
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        try:
            dias_i = max(1, min(3650, int(dias or 90)))
        except (TypeError, ValueError):
            raise ValueError("Período inválido.") from None

        status_f = str(status or "").strip()
        busca_f = str(busca or "").strip().lower()
        df = self._root._db.listar_servicos(dias=dias_i)
        itens: list[dict] = []
        if df is not None and not df.empty:
            for _, r in df.iterrows():
                row_loja = r.get("loja_id")
                if row_loja is not None and row_loja == row_loja and int(row_loja) != loja_id:
                    continue
                st_os = str(r.get("status_os") or "Concluído")
                if status_f and st_os != status_f:
                    continue
                cliente = str(r.get("cliente") or "Consumidor Final")
                desc = str(r.get("descricao") or "")
                equip = str(r.get("equipamento") or "")
                if busca_f and busca_f not in f"{cliente} {desc} {equip} {r.get('id')}".lower():
                    continue
                itens.append(
                    {
                        "id": int(r["id"]),
                        "data": str(r.get("data") or ""),
                        "cliente": cliente,
                        "contato_cliente": str(r.get("contato_cliente") or ""),
                        "descricao": desc,
                        "valor": _fmt_dec(r.get("valor")),
                        "custo": _fmt_dec(r.get("custo")),
                        "forma_pagamento": str(r.get("forma_pagamento") or "Dinheiro"),
                        "observacao": str(r.get("observacao") or ""),
                        "vendedor": str(r.get("vendedor") or ""),
                        "status_os": st_os,
                        "equipamento": equip,
                    }
                )
        return {"servicos": itens, "loja_id": loja_id}

    def servico_registrar(self, payload: Any) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("Dados da Ordem de Serviço inválidos.")
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)

        val_d = _parse_decimal(payload.get("valor"), "valor", permitir_zero=False)
        custo_raw = payload.get("custo", "0.00")
        custo_d = _parse_decimal(custo_raw if str(custo_raw or "").strip() else "0.00", "custo", permitir_zero=True)

        os_cfg = self._nicho_service().get_os_config(self._nicho_atual())
        statuses_validos = os_cfg.get("statuses") or ["Concluído"]
        status_os = str(payload.get("status_os") or "").strip() or "Concluído"
        if status_os not in statuses_validos and status_os != "Concluído":
            raise ValueError(f"Status inválido para este segmento: {status_os}")

        forma = str(payload.get("forma_pagamento") or "Dinheiro").strip() or "Dinheiro"
        if forma not in FORMAS_PAGAMENTO_OS:
            raise ValueError(f"Forma de pagamento inválida: {forma}")

        reg = self._servico_service().registrar_os(
            cliente=str(payload.get("cliente") or "Consumidor Final").strip() or "Consumidor Final",
            descricao=str(payload.get("descricao") or ""),
            valor=float(val_d),
            custo=float(custo_d),
            forma_pagamento=forma,
            observacao=str(payload.get("observacao") or ""),
            vendedor=str(payload.get("vendedor") or ""),
            status_os=status_os,
            contato_cliente=str(payload.get("contato_cliente") or ""),
            equipamento=str(payload.get("equipamento") or ""),
            loja_id=loja_id,
        )
        self._root._events.emit("servicos_changed", {"acao": "criada", "servico_id": reg["servico_id"], "loja_id": loja_id})
        return {
            "servico_id": int(reg["servico_id"]),
            "valor": str(val_d),
            "custo": str(custo_d),
            "lucro": str((val_d - custo_d)),
            "status_os": reg["status_os"],
        }

    def servico_avancar_status(self, servico_id: Any) -> dict:
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        os_row = self._buscar_os_da_loja(servico_id, loja_id)
        statuses = self._nicho_service().get_os_config(self._nicho_atual()).get("statuses") or []
        novo_status = self._servico_service().avancar_status(os_row["id"], os_row["status_os"], statuses)
        self._root._events.emit("servicos_changed", {"acao": "status", "servico_id": os_row["id"], "status_os": novo_status})
        return {"servico_id": os_row["id"], "status_os": novo_status}

    def servico_gerar_nota(self, servico_id: Any) -> dict:
        session = self._root._session
        user = session.require_user()
        loja_id = int(session.loja_ativa_id or user.get("loja_id") or 1)
        os_row = self._buscar_os_da_loja(servico_id, loja_id)

        svc = self._servico_service()
        # Nota gerada para o cliente nunca recebe nem expõe custo interno
        nota = svc.gerar_nota_os(
            servico_id=os_row["id"],
            descricao=os_row["descricao"],
            valor=float(os_row["valor"]),
            cliente=os_row["cliente"],
            contato=os_row["contato_cliente"],
            forma_pagamento=os_row["forma_pagamento"],
            observacao=os_row["observacao"],
            abrir_arquivo=False,
        )
        wpp = svc.montar_mensagem_whatsapp_os(
            wpp_content=nota.get("wpp_content"),
            text_content=nota.get("text_content"),
            servico_id=os_row["id"],
            descricao=os_row["descricao"],
            valor=float(os_row["valor"]),
            cliente=os_row["cliente"],
        )
        return {
            "servico_id": os_row["id"],
            "text_content": str(nota.get("text_content") or ""),
            "wpp_content": str(wpp or ""),
        }
