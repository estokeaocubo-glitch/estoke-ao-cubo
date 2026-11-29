# -*- coding: utf-8 -*-
"""
TEF Point (Mercado Pago) do PDV: polling da intenção, reconciliação pós-cancelamento,
estorno automático de cobranças aprovadas e enfileiramento de pendências na Outbox.

Extraído de ``bridge/pdv_bridge.py`` (bloco r2, Commit 1) sem mudança de comportamento.
O serviço não conhece a ponte: recebe getters dos serviços externos, o ``lock`` que
protege o estado do checkout e um callback ``emit(nome_evento, payload)``.
"""
from __future__ import annotations

import decimal
import logging
import math
from typing import Any, Callable, Optional

from services.checkout_diario_service import CheckoutDiarioService, enfileirar_estorno_pendente

logger = logging.getLogger("EstokeAoCubo.bridge.pdv")


def timeout_tef_config(cfg: dict | None) -> float:
    """Lê o timeout do TEF na configuração e limita estritamente entre 5s e 180s."""
    raw = (cfg or {}).get("tef_timeout_seconds", 120.0)
    if raw is None or isinstance(raw, bool):
        return 120.0
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return 120.0
    if not math.isfinite(val):
        return 120.0
    return min(180.0, max(5.0, val))


def normalizar_poll_interval(poll_interval: Any) -> float:
    try:
        val = float(poll_interval if poll_interval is not None else 1.0)
    except (TypeError, ValueError):
        return 1.0
    if not math.isfinite(val):
        return 1.0
    return min(5.0, max(0.02, val))


class PdvTefService:
    def __init__(
        self,
        db: Any,
        *,
        mp_service_getter: Callable[[], Any],
        outbox_service_getter: Callable[[], Any],
        emit: Callable[[str, dict], None],
        lock: Any,
    ) -> None:
        self.db = db
        self._mp_service = mp_service_getter
        self._outbox_service = outbox_service_getter
        self._emit = emit
        self._lock = lock

    def validar_configuracao_point(self) -> tuple[str, Any]:
        """Retorna ``(device_id, mp_service)`` ou levanta se a Point/MP não estiver configurada."""
        cfg = self.db.get_config_nota() or {}
        device_id = str(cfg.get("mp_point_device_id") or "").strip()
        if not device_id:
            raise ValueError("Maquininha Point não configurada nesta loja.")
        mp_srv = self._mp_service()
        if not mp_srv.esta_configurado():
            raise ValueError("Mercado Pago não configurado nesta loja.")
        return device_id, mp_srv

    @staticmethod
    def _registro_aprovado(st: dict, ch: dict, valor: float, intent_id: str, device_id: str) -> dict[str, Any]:
        pid = str(st.get("payment_id") or "").strip()
        nsu = str(st.get("nsu") or pid or intent_id).strip()
        return {
            "payment_id": pid,
            "nsu": nsu,
            "tipo": "point",
            "external_reference": ch["transacao_id"],
            "checkout_id": ch.get("checkout_id") or "",
            "status": "approved",
            "valor": valor,
            "point_intent_id": intent_id,
            "device_id": device_id,
            "payload": st,
        }

    def _reconciliar_apos_cancelamento(
        self, mp_srv: Any, ch: dict, device_id: str, intent_id: str, val_d: decimal.Decimal, motivo: str, uid: int, loja_id: int
    ) -> dict:
        try:
            res_canc = mp_srv.cancelar_intencao_point(device_id, intent_id)
        except Exception as exc_c:
            logger.warning("Exceção ao cancelar intenção Point %s: %s", intent_id, exc_c)
            res_canc = {"sucesso": False, "cancelado": False, "erro": str(exc_c)}

        if not (isinstance(res_canc, dict) and res_canc.get("sucesso") and res_canc.get("cancelado")):
            try:
                st_ult = mp_srv.consultar_intencao_point(intent_id)
            except Exception:
                logger.warning("Falha na consulta final da intenção %s pós-cancelamento.", intent_id, exc_info=True)
                st_ult = {}
            if isinstance(st_ult, dict) and st_ult.get("finalizado") and st_ult.get("aprovado"):
                pg_ult = self._registro_aprovado(st_ult, ch, float(st_ult.get("valor") or val_d), intent_id, device_id)
                CheckoutDiarioService(self.db).registrar_etapa(
                    ch["checkout_id"], "tef_aprovado", intencao_id=intent_id, payment_id=pg_ult["payment_id"],
                    device_id=device_id, valor=pg_ult["valor"], operador_id=uid, loja_id=loja_id,
                    detalhe="aprovada_durante_cancelamento",
                )
                with self._lock:
                    ch["invalidado"] = True
                    ch["tef_aprovados"] = []
                msg_est = self.estornar_tef_aprovados(
                    [pg_ult], ch["transacao_id"], f"{motivo} (aprovada durante cancelamento)", uid, loja_id=loja_id
                )
                return {
                    "aprovado": False,
                    "cancelado": True,
                    "estornado_tardio": True,
                    "intent_id": intent_id,
                    "mensagem": msg_est,
                }
        CheckoutDiarioService(self.db).registrar_etapa(
            ch["checkout_id"], "tef_recusado", intencao_id=intent_id, device_id=device_id, loja_id=loja_id,
            detalhe="cancelado",
        )
        return {"aprovado": False, "cancelado": True, "intent_id": intent_id, "mensagem": motivo}

    def executar_cobranca_point(
        self,
        ctx: Any,
        *,
        ch: dict[str, Any],
        tef_state: dict[str, Any],
        mp_srv: Any,
        device_id: str,
        val_d: decimal.Decimal,
        tipo_pt: str,
        parcelas: int,
        tx_id: str,
        timeout_s: float,
        poll_s: float,
        clock_getter: Callable[[], Callable[[], float]],
        uid: int,
        loja_id: int,
    ) -> dict:
        """Corpo do job ``pdv_tef_point``: cria a intenção, faz polling e reconcilia cancelamentos."""
        cancel_evt = tef_state["cancel_evt"]
        cid = ch["checkout_id"]
        diario = CheckoutDiarioService(self.db)

        def _cancelar(intent_id: str, motivo: str, **extra: Any) -> dict:
            out = self._reconciliar_apos_cancelamento(mp_srv, ch, device_id, intent_id, val_d, motivo, uid, loja_id)
            out.update(extra)
            ctx.emit_progress({"checkout_id": cid, "estado": "cancelado", "intent_id": intent_id, "mensagem": out["mensagem"]})
            return out

        if cancel_evt.is_set() or ctx.cancel_event.is_set():
            ctx.emit_progress({"checkout_id": cid, "estado": "cancelado", "mensagem": "Cobrança cancelada."})
            return {"aprovado": False, "cancelado": True, "mensagem": "Cobrança cancelada."}

        ctx.emit_progress(
            {
                "checkout_id": cid,
                "estado": "aguardando",
                "mensagem": f"Enviando R$ {val_d:.2f} para a maquininha...",
                "valor": str(val_d),
            }
        )
        # Diário ANTES de criar a intenção: se o app cair aqui, a recuperação sabe que houve tentativa.
        diario.registrar_etapa(
            cid, "tef_iniciado", device_id=device_id, valor=str(val_d), operador_id=uid, loja_id=loja_id
        )
        criada = mp_srv.criar_intencao_point(
            device_id=device_id,
            valor=float(val_d),
            tipo_cartao=tipo_pt,
            parcelas=parcelas,
            id_venda=tx_id,
            descricao=f"PDV Estoke #{ch['transacao_id']}",
        )
        if not criada.get("sucesso") or not criada.get("intent_id"):
            erro_msg = str(criada.get("erro") or "Falha ao enviar cobrança para a maquininha.")
            diario.registrar_etapa(
                cid, "tef_recusado", device_id=device_id, valor=str(val_d), loja_id=loja_id, detalhe=erro_msg[:200]
            )
            ctx.emit_progress({"checkout_id": cid, "estado": "recusado", "mensagem": erro_msg})
            return {"aprovado": False, "recusado": True, "mensagem": erro_msg}

        intent_id = str(criada["intent_id"])
        tef_state["intent_id"] = intent_id
        diario.registrar_etapa(
            cid, "tef_iniciado", intencao_id=intent_id, device_id=device_id, valor=str(val_d),
            operador_id=uid, loja_id=loja_id, detalhe="intencao_criada",
        )
        ctx.emit_progress(
            {
                "checkout_id": cid,
                "estado": "processando",
                "intent_id": intent_id,
                "mensagem": "Aguardando cartão na maquininha...",
                "valor": str(val_d),
            }
        )

        clock = clock_getter()  # resolvido aqui (após criar a intenção), como antes
        inicio = float(clock())
        while True:
            if cancel_evt.is_set() or ctx.cancel_event.is_set():
                return _cancelar(intent_id, "Cobrança cancelada na maquininha.")

            if float(clock()) - inicio >= timeout_s:
                return _cancelar(intent_id, f"Tempo limite ({int(timeout_s)}s) excedido na maquininha.", timeout=True)

            st = mp_srv.consultar_intencao_point(intent_id)
            if st.get("finalizado"):
                if st.get("aprovado"):
                    reg = self._registro_aprovado(st, ch, float(val_d), intent_id, device_id)
                    pid, nsu = reg["payment_id"], reg["nsu"]
                    diario.registrar_etapa(
                        cid, "tef_aprovado", intencao_id=intent_id, payment_id=pid, device_id=device_id,
                        valor=str(val_d), operador_id=uid, loja_id=loja_id,
                    )
                    with self._lock:
                        ch["tef_aprovados"].append(reg)
                    ctx.emit_progress(
                        {
                            "checkout_id": cid,
                            "estado": "aprovado",
                            "intent_id": intent_id,
                            "payment_id": pid,
                            "nsu": nsu,
                            "valor": str(val_d),
                            "mensagem": "Pagamento aprovado na maquininha.",
                        }
                    )
                    return {"aprovado": True, "intent_id": intent_id, "payment_id": pid, "nsu": nsu, "valor": str(val_d)}
                canc = bool(st.get("cancelado"))
                msg_falha = str(st.get("erro") or "Pagamento recusado na maquininha.")
                diario.registrar_etapa(
                    cid, "tef_recusado", intencao_id=intent_id, device_id=device_id, valor=str(val_d),
                    loja_id=loja_id, detalhe=("cancelado" if canc else "recusado"),
                )
                ctx.emit_progress(
                    {
                        "checkout_id": cid,
                        "estado": "cancelado" if canc else "recusado",
                        "intent_id": intent_id,
                        "mensagem": msg_falha,
                    }
                )
                return {
                    "aprovado": False,
                    "recusado": not canc,
                    "cancelado": canc,
                    "intent_id": intent_id,
                    "mensagem": msg_falha,
                }

            ctx.emit_progress(
                {
                    "checkout_id": cid,
                    "estado": "processando",
                    "intent_id": intent_id,
                    "mensagem": f"Maquininha: {st.get('state') or 'AGUARDANDO'}",
                }
            )
            if cancel_evt.wait(timeout=poll_s) or ctx.cancel_event.is_set():
                return _cancelar(intent_id, "Cobrança cancelada na maquininha.")

    def cancelar_intencao_imediata(self, tef: dict[str, Any]) -> None:
        """DELETE imediato da intenção Point (falhas só são logadas)."""
        intent_id = str(tef.get("intent_id") or "").strip()
        device_id = str(tef.get("device_id") or "").strip()
        if intent_id and device_id:
            try:
                self._mp_service().cancelar_intencao_point(device_id, intent_id)
            except Exception:
                logger.debug("Falha ao enviar DELETE imediato de cancelamento Point.", exc_info=True)

    def estornar_tef_aprovados(
        self,
        tef_aprovados: list[dict[str, Any]],
        tx_id: str,
        erro_banco: str,
        user_id: int,
        loja_id: Optional[int] = None,
    ) -> str:
        db = self.db
        mp_srv = self._mp_service()
        estornados = []
        pendencias = []
        pend_evento: list[dict[str, Any]] = []
        diario = CheckoutDiarioService(db)
        checkouts_invalidados: list[str] = []

        for idx, pg in enumerate(tef_aprovados):
            pid = str(pg.get("payment_id") or "").strip()
            intent_id = str(pg.get("point_intent_id") or pg.get("intent_id") or "").strip()
            nsu = str(pg.get("nsu") or pid or intent_id or "SEM_NSU").strip()
            valor_f = float(pg.get("valor") or 0.0)
            device_id = str(pg.get("device_id") or "").strip()
            mp_key = pid or intent_id or f"sem_id:{tx_id}:{idx}"
            cid_diario = str(pg.get("checkout_id") or "").strip()
            if cid_diario and cid_diario not in checkouts_invalidados:
                checkouts_invalidados.append(cid_diario)

            res_est = {"sucesso": False, "erro": "payment_id ausente para estorno."}
            if pid and mp_srv is not None and hasattr(mp_srv, "estornar_pagamento"):
                try:
                    res_est = mp_srv.estornar_pagamento(
                        payment_id=pid,
                        valor=valor_f,
                        idempotency_key=f"estorno-{tx_id}-{pid}",
                    )
                except Exception as exc:
                    res_est = {"sucesso": False, "erro": str(exc)}

            if res_est.get("sucesso"):
                estornados.append(f"NSU {nsu} (R$ {valor_f:.2f})")
                diario.registrar_etapa(
                    cid_diario, "estornado", intencao_id=intent_id, payment_id=pid, device_id=device_id,
                    valor=valor_f, loja_id=loja_id, detalhe="estorno_apos_falha",
                )
                if hasattr(db, "registrar_pagamento_mp"):
                    try:
                        db.registrar_pagamento_mp(
                            payment_id=mp_key,
                            tipo="point",
                            external_reference=tx_id,
                            status="refunded",
                            status_detail="auto_refund_db_error",
                            valor=valor_f,
                            point_intent_id=intent_id,
                            device_id=device_id,
                            payload={"refund": res_est, "erro_banco": erro_banco, "loja_id": loja_id, "nsu": nsu},
                        )
                    except Exception:
                        logger.warning("Falha ao atualizar pagamentos_mp após estorno %s.", mp_key, exc_info=True)
                try:
                    db.registrar_alteracao(
                        "Estorno TEF Automático",
                        f"Venda #{tx_id} não gravada ({erro_banco}). TEF estornado: NSU {nsu} | R$ {valor_f:.2f}",
                        usuario_id=user_id,
                        entidade="pagamentos_mp",
                        entidade_id=mp_key or tx_id,
                        depois={"nsu": nsu, "payment_id": pid, "intent_id": intent_id, "valor": valor_f, "estornado": True},
                    )
                except Exception:
                    logger.warning("Falha ao registrar auditoria de estorno TEF automático %s.", tx_id, exc_info=True)
            else:
                erro_est = str(res_est.get("erro") or "Falha no gateway")
                pendencias.append(f"NSU {nsu} (R$ {valor_f:.2f}): {erro_est}")
                pend_evento.append(
                    {"nsu": nsu, "valor": f"{valor_f:.2f}", "payment_id": pid, "intent_id": intent_id, "erro": erro_est}
                )
                logger.critical(
                    "PENDÊNCIA DE ESTORNO TEF MANUAL — venda=%s | payment_id=%s | intent_id=%s | NSU=%s | R$ %.2f | erro_banco=%s | erro_estorno=%s",
                    tx_id,
                    pid,
                    intent_id,
                    nsu,
                    valor_f,
                    erro_banco,
                    erro_est,
                )
                if hasattr(db, "registrar_pagamento_mp"):
                    try:
                        db.registrar_pagamento_mp(
                            payment_id=mp_key,
                            tipo="point",
                            external_reference=tx_id,
                            status="estorno_pendente",
                            status_detail=erro_est[:120],
                            valor=valor_f,
                            point_intent_id=intent_id,
                            device_id=device_id,
                            payload={
                                "erro_banco": erro_banco,
                                "erro_estorno": erro_est,
                                "loja_id": loja_id,
                                "nsu": nsu,
                                "payment_id": pid,
                                "intent_id": intent_id,
                            },
                        )
                    except Exception:
                        logger.error("Falha ao gravar estorno_pendente em pagamentos_mp (%s).", mp_key, exc_info=True)
                try:
                    enfileirar_estorno_pendente(
                        self._outbox_service(), pid, transacao_id=tx_id, intent_id=intent_id, mp_key=mp_key,
                        nsu=nsu, valor=valor_f, loja_id=loja_id, checkout_id=cid_diario,
                    )
                except Exception:
                    logger.error("Falha ao enfileirar mp_estorno_pendente na Outbox (%s).", mp_key, exc_info=True)
                try:
                    db.registrar_alteracao(
                        "Pendência Estorno TEF",
                        f"ESTORNO MANUAL OBRIGATÓRIO: Venda #{tx_id} falhou e estorno falhou. NSU {nsu} | R$ {valor_f:.2f}",
                        usuario_id=user_id,
                        entidade="pagamentos_mp",
                        entidade_id=mp_key or tx_id,
                        depois={"nsu": nsu, "payment_id": pid, "intent_id": intent_id, "valor": valor_f, "erro_estorno": erro_est},
                    )
                except Exception:
                    logger.error("Falha ao registrar auditoria de Pendência Estorno TEF %s.", tx_id, exc_info=True)

        for cid_inv in checkouts_invalidados:
            diario.registrar_etapa(cid_inv, "invalidado", loja_id=loja_id, detalhe="estorno_apos_falha")

        if pendencias:
            self._emit(
                "tef_estorno_pendente",
                {
                    "transacao_id": tx_id,
                    "loja_id": loja_id,
                    "pendencias": pend_evento,
                    "mensagem": "Estorno pendente — não refaça a cobrança; acompanhe em Alertas",
                },
            )
            return f"Erro ao gravar venda e falha no estorno TEF (estorno manual necessário): {'; '.join(pendencias)}"
        return f"Erro ao gravar venda ({erro_banco}). Cobrança TEF estornada automaticamente: {', '.join(estornados)}"

    def iniciar_job_point(
        self,
        iniciar_job: Callable[..., str],
        executar: Callable[[Any], dict],
        tef_state: dict[str, Any],
        tef_ativos: dict[str, dict[str, Any]],
        tef_iniciando: set[int],
    ) -> str:
        """Agenda a cobrança Point no ``JobRunner`` registrando-a como TEF ativo (estado da ponte, sob ``lock``)."""
        token_ini = id(tef_state["cancel_evt"])

        def _worker(ctx) -> dict:
            try:
                return executar(ctx)
            finally:
                with self._lock:
                    tef_state["done"] = True
                    tef_iniciando.discard(token_ini)
                    if tef_state.get("job_id"):
                        tef_ativos.pop(tef_state["job_id"], None)

        with self._lock:
            tef_iniciando.add(token_ini)
        try:
            job_id = iniciar_job("pdv_tef_point", _worker, pass_context=True)
        except Exception:
            with self._lock:
                tef_iniciando.discard(token_ini)
            raise
        with self._lock:
            tef_state["job_id"] = job_id
            if not tef_state["done"]:
                tef_ativos[job_id] = tef_state
            tef_iniciando.discard(token_ini)
        return job_id
