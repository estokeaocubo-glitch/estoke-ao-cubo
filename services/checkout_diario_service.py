# -*- coding: utf-8 -*-
"""
Diário append-only das etapas do checkout do PDV (schema v12) e recuperação no boot.

- ``CheckoutDiarioService`` não guarda estado em ``self`` além do ``db`` (é instanciado por
  chamada pela ponte); todo SQL roda sob ``db._lock`` e NUNCA há HTTP sob esse lock.
- ``PROCESSO_ID`` é o singleton explícito do processo: identifica quem escreveu cada linha, de
  modo que a recuperação só toque checkouts de processos anteriores (nunca checkouts vivos).
- O diário nunca derruba uma venda: ``registrar_etapa`` loga e segue em qualquer falha.
- ``enfileirar_estorno_pendente`` é o ÚNICO ponto que enfileira ``mp_estorno_pendente``.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, Callable, Optional

logger = logging.getLogger("EstokeAoCubo.checkout_diario")

# Singleton explícito do processo (gerado uma vez, no import).
PROCESSO_ID = uuid.uuid4().hex
# Marca das linhas escritas pela recuperação: diferente do PROCESSO_ID puro para que uma
# retentativa no mesmo processo ainda enxergue checkouts tratados só em parte.
MARCA_RECUPERACAO = f"recuperacao:{PROCESSO_ID}"

ETAPAS = (
    "criado", "pre_validado", "tef_iniciado", "tef_aprovado",
    "tef_recusado", "gravado", "estornado", "invalidado",
)
ETAPAS_TERMINAIS = ("gravado", "estornado", "invalidado")
TIPO_OUTBOX_RECUPERACAO = "checkout_recuperacao"
JANELA_RECUPERACAO_DIAS = 30  # só reavalia checkouts criados nesta janela


def _agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def chave_idempotencia_estorno(payment_id: Any) -> str:
    """Chave única X-Idempotency-Key do estorno de um pagamento (igual no estorno imediato e na Outbox)."""
    return f"estorno:{str(payment_id or '').strip()}"


def estornar_pagamento_idempotente(mp_srv: Any, payment_id: Any, valor: Optional[float] = None) -> dict[str, Any]:
    """Estorna no MP de forma idempotente: consulta antes; se já 'refunded', não estorna de novo.

    Se a consulta falhar (rede/erro), segue com o estorno usando a mesma chave (o MP deduplica).
    Devolve o resultado do MP; ``ja_estornado=True`` quando a consulta mostrou o pagamento estornado.
    """
    pid = str(payment_id or "").strip()
    if hasattr(mp_srv, "consultar_pagamento"):
        try:
            st = mp_srv.consultar_pagamento(pid)
            if isinstance(st, dict) and st.get("sucesso") and str(st.get("status") or "").lower() == "refunded":
                return {"sucesso": True, "payment_id": pid, "status": "refunded", "ja_estornado": True}
        except Exception:
            logger.warning("Consulta prévia ao estorno falhou (%s); seguindo com chave idempotente.", pid, exc_info=True)
    return mp_srv.estornar_pagamento(payment_id=pid, valor=valor, idempotency_key=chave_idempotencia_estorno(pid))


def enfileirar_estorno_pendente(
    outbox: Any,
    payment_id: str,
    *,
    transacao_id: str = "",
    intent_id: str = "",
    mp_key: str = "",
    nsu: str = "",
    valor: Optional[float] = None,
    loja_id: Optional[int] = None,
    checkout_id: str = "",
) -> tuple[bool, int]:
    """Único lugar que enfileira ``mp_estorno_pendente`` (chave idempotente por payment_id)."""
    pid = str(payment_id or "").strip()
    chave_mp = pid or str(mp_key or intent_id or "").strip()
    payload = {
        "transacao_id": transacao_id,
        "payment_id": pid,
        "intent_id": intent_id,
        "mp_key": str(mp_key or chave_mp),
        "nsu": nsu,
        "valor": valor,
        "loja_id": loja_id,
        "checkout_id": checkout_id,
    }
    return outbox.enfileirar(
        "mp_estorno_pendente", payload, chave_idempotencia=f"mp_estorno:{chave_mp}", max_tentativas=8
    )


class CheckoutDiarioService:
    """Acesso ao diário ``checkout_diario``; sem estado além do ``db``."""

    def __init__(self, db: Any) -> None:
        self.db = db

    # ------------------------------------------------------------------ gravação
    def registrar_etapa(self, checkout_id: Any, etapa: str, **campos: Any) -> bool:
        """Acrescenta uma linha ao diário. Nunca levanta: devolve False e loga em caso de falha."""
        try:
            cid = str(checkout_id or "").strip()
            if not cid:
                return False
            if etapa not in ETAPAS:
                logger.warning("Etapa de checkout inválida ignorada: %r", etapa)
                return False
            valor = campos.get("valor")
            tx = str(campos.get("transacao_id") or "").strip() or None
            with self.db._lock:
                self.db.conn.execute(
                    """
                    INSERT INTO checkout_diario (
                        checkout_id, transacao_id, etapa, intencao_id, payment_id, device_id, valor,
                        hash_carrinho, operador_id, loja_id, processo_id, detalhe, criado_em
                    ) VALUES (
                        ?, COALESCE(?, (SELECT transacao_id FROM checkout_diario
                                        WHERE checkout_id = ? AND transacao_id IS NOT NULL ORDER BY id LIMIT 1)),
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                    """,
                    (
                        cid, tx, cid, etapa,
                        str(campos.get("intencao_id") or "") or None,
                        str(campos.get("payment_id") or "") or None,
                        str(campos.get("device_id") or "") or None,
                        None if valor is None else str(valor),
                        str(campos.get("hash_carrinho") or "") or None,
                        campos.get("operador_id"), campos.get("loja_id"),
                        str(campos.get("processo_id") or PROCESSO_ID),
                        str(campos.get("detalhe") or "") or None,
                        _agora(),
                    ),
                )
                self.db.conn.commit()
            return True
        except Exception:
            logger.warning("Falha ao gravar etapa '%s' do checkout no diário.", etapa, exc_info=True)
            return False

    def novo_checkout(self, checkout_id: str, tx_id: str, uid: int, loja_id: int, agora: float, ttl: float) -> dict[str, Any]:
        """Monta o dict de estado do checkout (memória da ponte) e grava a etapa 'criado'."""
        self.registrar_etapa(checkout_id, "criado", transacao_id=tx_id, operador_id=uid, loja_id=loja_id)
        return {
            "checkout_id": checkout_id, "transacao_id": tx_id, "usuario_id": uid, "loja_id": loja_id,
            "criado_em": agora, "expira_em": agora + ttl, "finalizado": False,
            "invalidado": False, "processando": False, "resultado": None, "tef_aprovados": [],
            "grant_desconto": None,
        }

    # ------------------------------------------------------------------ consultas
    def linhas_checkout(self, checkout_id: str) -> list[dict[str, Any]]:
        with self.db._lock:
            cur = self.db.conn.execute(
                "SELECT * FROM checkout_diario WHERE checkout_id = ? ORDER BY id", (checkout_id,)
            )
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def candidatos_recuperacao(self, processo_atual: Optional[str] = None) -> list[str]:
        """Checkouts recentes, de processos anteriores, sem 'gravado' e sem nenhuma linha do processo atual."""
        proc = processo_atual or PROCESSO_ID
        limite = (datetime.now() - timedelta(days=JANELA_RECUPERACAO_DIAS)).strftime("%Y-%m-%d %H:%M:%S")
        with self.db._lock:
            rows = self.db.conn.execute(
                """
                SELECT checkout_id FROM checkout_diario
                WHERE criado_em >= ?
                  AND checkout_id NOT IN (SELECT checkout_id FROM checkout_diario WHERE processo_id = ?)
                  AND checkout_id NOT IN (SELECT checkout_id FROM checkout_diario WHERE etapa = 'gravado')
                GROUP BY checkout_id ORDER BY MIN(id)
                """,
                (limite, proc),
            ).fetchall()
        return [str(r[0]) for r in rows]

    def venda_ja_gravada(self, transacao_id: str) -> bool:
        """Há venda gravada para a transação (ou subtransações TEF 'tx-N')? Protege contra estorno indevido."""
        tx = str(transacao_id or "").strip()
        if not tx:
            return False
        try:
            with self.db._lock:
                row = self.db.conn.execute(
                    "SELECT 1 FROM vendas WHERE transacao_id = ? OR transacao_id LIKE ? LIMIT 1", (tx, f"{tx}-%")
                ).fetchone()
            return row is not None
        except Exception:
            logger.warning("Falha ao verificar venda gravada da transação %s.", tx, exc_info=True)
            return False

    # ------------------------------------------------------------------ recuperação
    def _registrar_recuperacao(self, checkout_id: Any, etapa: str, **campos: Any) -> bool:
        """Grava etapa da recuperação com ``MARCA_RECUPERACAO`` (não conta como checkout vivo)."""
        return self.registrar_etapa(checkout_id, etapa, processo_id=MARCA_RECUPERACAO, **campos)

    def recuperar(self, mp_service_getter: Callable[[], Any], outbox: Any) -> tuple[bool, str, bool]:
        """Reconcilia checkouts de processos anteriores. Retorna ``(ok, msg, permanente)`` da Outbox."""
        falhas: list[str] = []
        tratados = 0
        for cid in self.candidatos_recuperacao():
            try:
                if self._recuperar_checkout(cid, mp_service_getter, outbox):
                    tratados += 1
            except Exception as exc:  # um checkout com problema não bloqueia os demais
                logger.warning("Falha ao recuperar checkout %s.", cid, exc_info=True)
                falhas.append(f"{cid}: {exc}")
        if falhas:
            return False, f"Recuperação de checkout incompleta ({len(falhas)} pendente(s)): {'; '.join(falhas)[:300]}", False
        return True, f"{tratados} checkout(s) recuperado(s).", False

    def _recuperar_checkout(self, cid: str, mp_service_getter: Callable[[], Any], outbox: Any) -> bool:
        """Trata um checkout; devolve True se houve alguma ação. Levanta se algo deve ser retentado."""
        linhas = self.linhas_checkout(cid)
        if not linhas:
            return False
        ultimo = linhas[-1]
        tx = next((l["transacao_id"] for l in linhas if l.get("transacao_id")), "") or ""
        loja = next((l["loja_id"] for l in linhas if l.get("loja_id") is not None), None)

        aprovados = {l["payment_id"]: l for l in linhas if l["etapa"] == "tef_aprovado" and l.get("payment_id")}
        estornados = {l["payment_id"] for l in linhas if l["etapa"] == "estornado" and l.get("payment_id")}
        com_desfecho = {l["intencao_id"] for l in linhas if l["etapa"] in ("tef_aprovado", "tef_recusado") and l.get("intencao_id")}
        abertas: dict[str, str] = {}  # intencao_id -> device_id
        for l in linhas:
            if l["etapa"] == "tef_iniciado" and l.get("intencao_id") and l["intencao_id"] not in com_desfecho:
                abertas[l["intencao_id"]] = l.get("device_id") or ""
        pendentes = {p: r for p, r in aprovados.items() if p not in estornados}

        if ultimo["etapa"] in ETAPAS_TERMINAIS and not pendentes and not abertas:
            return False  # já encerrado

        # Salvaguarda: crash entre a gravação da venda e a etapa 'gravado' -> não estornar venda existente.
        if (pendentes or abertas) and self.venda_ja_gravada(tx):
            self._registrar_recuperacao(cid, "gravado", transacao_id=tx, loja_id=loja, detalhe="reconciliado_boot")
            return True

        falhou: list[str] = []
        detalhe = "abandonado"
        agiu = False
        escreveu = False

        # (b) intenções sem desfecho: consulta e age conforme o estado atual (rede fora do db._lock).
        for intencao_id, device_id in abertas.items():
            mp = mp_service_getter()
            st = mp.consultar_intencao_point(intencao_id)
            if not isinstance(st, dict) or st.get("sucesso") is False:
                falhou.append(f"consulta da intenção {intencao_id}: {(st or {}).get('erro') if isinstance(st, dict) else 'resposta inválida'}")
                continue
            agiu = True
            if not st.get("finalizado"):
                res = mp.cancelar_intencao_point(device_id, intencao_id)
                if not (isinstance(res, dict) and res.get("sucesso") and res.get("cancelado")):
                    falhou.append(f"cancelamento da intenção {intencao_id}: {(res or {}).get('erro') if isinstance(res, dict) else 'falha'}")
                    continue
                self._registrar_recuperacao(cid, "tef_recusado", intencao_id=intencao_id, device_id=device_id, detalhe="recuperacao_boot_cancelada")
                escreveu = True
                detalhe = "recuperacao_boot_intencao_cancelada"
            elif st.get("aprovado") and str(st.get("payment_id") or "").strip():
                pid = str(st["payment_id"]).strip()
                valor = st.get("valor")
                self._registrar_recuperacao(
                    cid, "tef_aprovado", intencao_id=intencao_id, payment_id=pid, device_id=device_id,
                    valor=valor, detalhe="recuperacao_boot",
                )
                escreveu = True
                pendentes[pid] = {"payment_id": pid, "intencao_id": intencao_id, "valor": valor}
                detalhe = "recuperacao_boot_estorno"
            elif st.get("aprovado"):
                falhou.append(f"intenção {intencao_id} aprovada sem payment_id")
            else:
                self._registrar_recuperacao(cid, "tef_recusado", intencao_id=intencao_id, device_id=device_id, detalhe="recuperacao_boot_sem_aprovacao")
                escreveu = True
                detalhe = "recuperacao_boot_intencao_encerrada"

        # (a) pagamentos aprovados sem estorno/gravação: enfileira estorno (dedup por payment_id).
        for pid, reg in pendentes.items():
            try:
                valor_f: Optional[float] = float(reg.get("valor")) if reg.get("valor") not in (None, "") else None
            except (TypeError, ValueError):
                valor_f = None
            enfileirar_estorno_pendente(
                outbox, pid, transacao_id=tx, intent_id=str(reg.get("intencao_id") or ""), mp_key=pid, nsu=pid,
                valor=valor_f, loja_id=loja, checkout_id=cid,
            )
            agiu = True
            detalhe = "recuperacao_boot_estorno"

        if falhou:
            raise RuntimeError("; ".join(falhou))

        if not agiu:
            sem_intencao = ultimo["etapa"] == "tef_iniciado" and not ultimo.get("intencao_id")
            detalhe = "sem_intencao" if sem_intencao else "abandonado"
        # Só fecha com 'invalidado' se houve linha nova nesta execução ou se ainda não estava invalidado
        # (evita acrescentar uma linha por boot enquanto o estorno da Outbox não conclui).
        if escreveu or ultimo["etapa"] != "invalidado":
            self._registrar_recuperacao(cid, "invalidado", transacao_id=tx, loja_id=loja, detalhe=detalhe)
        return True


def criar_handler_recuperacao(db: Any, mp_service_getter: Callable[[], Any], outbox: Any) -> Callable[[dict[str, Any]], tuple[bool, str, bool]]:
    """Handler da Outbox para o tipo ``checkout_recuperacao`` (contrato ``(ok, msg, permanente)``)."""

    def _handler(_payload: dict[str, Any]) -> tuple[bool, str, bool]:
        return CheckoutDiarioService(db).recuperar(mp_service_getter, outbox)

    return _handler
