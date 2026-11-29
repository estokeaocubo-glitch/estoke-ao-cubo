# -*- coding: utf-8 -*-
"""
Bridge do PDV (#/t/vender — Marco 3 Parte 2).

Regras:
- Operador e loja_id vêm exclusivamente da ``BridgeSession``.
- Dinheiro e quantidades trafegam como texto decimal / ``Decimal``, nunca ``float`` do JS.
- Operações lentas (TEF Point e balança serial) executam no ``JobRunner`` com ``job_progress``.
- ``pdv_iniciar_checkout()`` emite ``checkout_id`` de uso único/idempotente com TTL de 15 min.
- Grants de desconto são amarrados a ``{hash_carrinho, subtotal, desconto}`` calculados no Python.

Bloco r2 (Commit 1): a ponte cuida só de sessão, permissão/grants, ``checkout_id``, envelope de
retorno e eventos. Cálculo, SQL e integrações moram em ``services/pdv_*`` e ``services/venda_service``;
a resolução das dependências fica em ``bridge/pdv_dependencias.py``.
"""
from __future__ import annotations

import logging
import secrets
import threading
import uuid
from typing import TYPE_CHECKING, Any, Optional

from bridge import BridgeError
from bridge.pdv_dependencias import PdvDependenciasMixin
from services.pdv_calculo import (  # noqa: F401  (FORMAS_PAGAMENTO_PDV reexportado)
    FORMAS_PAGAMENTO_PDV, calcular_resumo_itens, calcular_totais, decodificar_frame_base64, grant_desconto_confere,
    limite_desconto_pct, normalizar_itens, parse_decimal, parse_indice_item, parse_parcelas, quantizar_peso_kg,
)
from services.pdv_tef_service import normalizar_poll_interval, timeout_tef_config

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.pdv")

CHECKOUT_TTL_SEGUNDOS = 900.0  # 15 minutos
MAX_FRAME_BARCODE_BYTES = 204_800  # ~200 KB
TEF_ACTIVE_MSG = "Há um pagamento em andamento na maquininha. Cancele ou aguarde."


class PdvBridge(PdvDependenciasMixin):
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root
        self._lock = threading.RLock()
        self._checkouts: dict[str, dict[str, Any]] = {}
        self._tef_ativos: dict[str, dict[str, Any]] = {}
        self._tef_iniciando: set[int] = set()
        self._ultimo_cupom: Optional[dict[str, Any]] = None

    # --- Controle de sessão / caixa / TEF ativo / checkout ---
    def _usuario_e_loja(self) -> tuple[Any, dict, int, int]:
        session = self._root._session
        user = session.require_user()
        return session, user, int(user.get("id") or 1), int(session.loja_ativa_id or user.get("loja_id") or 1)

    def tem_tef_ativo(self) -> bool:
        with self._lock:
            if self._tef_iniciando:
                return True
            return any(not bool(t.get("done")) for t in self._tef_ativos.values())

    def limpar_estado_sessao(self) -> None:
        """Limpa checkouts efêmeros e último cupom da memória ao sair ou trocar de loja."""
        with self._lock:
            self._checkouts.clear()
            self._ultimo_cupom = None

    def _limpar_checkouts_expirados(self, agora: float) -> None:
        expirados = [
            cid
            for cid, ch in self._checkouts.items()
            if not ch.get("processando") and agora > float(ch.get("expira_em") or 0.0)
        ]
        for cid in expirados:
            self._checkouts.pop(cid, None)

    def _obter_checkout_valido(self, checkout_id: Any, user: dict, loja_id: int) -> dict[str, Any]:
        cid = str(checkout_id or "").strip()
        if not cid:
            raise ValueError("Checkout inválido. Inicie um novo checkout.")
        agora = float(self._root._session._clock())
        with self._lock:
            self._limpar_checkouts_expirados(agora)
            ch = self._checkouts.get(cid)
            if ch is None:
                raise ValueError("Checkout inválido ou expirado.")
            if int(ch["usuario_id"]) != int(user.get("id") or 1) or int(ch["loja_id"]) != int(loja_id):
                raise PermissionError("Checkout pertence a outra sessão ou loja.")
            if not ch.get("processando") and agora > float(ch.get("expira_em") or 0.0):
                self._checkouts.pop(cid, None)
                raise ValueError("Checkout expirado. Inicie um novo checkout.")
            return ch

    def _limite_desconto_pct(self):
        return limite_desconto_pct(self._root._db.get_config_nota() or {})

    def _timeout_tef_config(self) -> float:
        """Lê o timeout do TEF na configuração e limita estritamente entre 5s e 180s."""
        return timeout_tef_config(self._root._db.get_config_nota() or {})

    def _isento_supervisor(self, user: dict) -> bool:
        from bridge import PERFIS_MULTI_LOJA

        return str(user.get("perfil") or "") in PERFIS_MULTI_LOJA

    # --- Auxiliares e catálogo ---
    def pdv_carregar_auxiliares(self) -> dict:
        from services.auth_service import AuthService

        _session, user, uid, loja_id = self._usuario_e_loja()
        return self._catalogo().carregar_auxiliares(
            uid, loja_id,
            pode_abrir_caixa=lambda: AuthService(self._root._db, self._root._config).tem_permissao(user, "caixa"),
            mp_service_getter=self._mp_service, fiscal_disponivel=self._fiscal_disponivel,
            tef_timeout=self._timeout_tef_config, ultimo_cupom_disponivel=lambda: self._ultimo_cupom is not None,
            isento_supervisor=lambda: self._isento_supervisor(user),
        )

    def pdv_buscar_produtos(self, termo: str = "", limite: Any = 50) -> dict:
        _session, _user, _uid, loja_id = self._usuario_e_loja()
        return self._catalogo().buscar_produtos(termo, limite, loja_id)

    def pdv_calcular_totais(self, itens: Any, desconto: Any = "0.00", tipo_desconto: str = "R$", pagamentos: Any = None) -> dict:
        self._root._session.require_user()
        itens_norm = normalizar_itens(itens)
        res = calcular_resumo_itens(
            itens_norm, desconto_raw=desconto, tipo_desconto=tipo_desconto, limite_desc_pct=self._limite_desconto_pct()
        )
        return calcular_totais(res, pagamentos)

    def pdv_remover_item(self, itens: Any, indice: Any, grant_id: Any = None, checkout_id: Any = None) -> dict:
        """Remove item do carrinho exigindo autorização de supervisor (salvo gerente/admin)."""
        session, user, _uid, loja_id = self._usuario_e_loja()
        itens_norm = normalizar_itens(itens)
        idx = parse_indice_item(indice, len(itens_norm))
        alvo = itens_norm[idx]
        resumo_antes = calcular_resumo_itens(
            itens_norm, desconto_raw="0.00", tipo_desconto="R$", limite_desc_pct=self._limite_desconto_pct()
        )
        checkout_ou_hash = str(checkout_id or "").strip() or resumo_antes["hash_carrinho"]
        auth_info = session.consumir_grant(
            "remover_item",
            grant_id=grant_id,
            contexto={"checkout_ou_hash": checkout_ou_hash, "item_id": int(alvo["id"]), "qtd": str(alvo["qtd_d"])},
        )
        self._catalogo().registrar_remocao_item(user, alvo, checkout_ou_hash, auth_info, loja_id)
        nova_lista = [it for i, it in enumerate(itens) if i != idx]
        return {
            "itens": nova_lista,
            "removido": {"id": int(alvo["id"]), "nome": alvo["nome"], "qtd": str(alvo["qtd_d"])},
            "autorizado_por": auth_info,
        }

    # --- Checkout idempotente, TEF Point em JobRunner e PIX SVG ---
    def _preparar_e_validar_venda(
        self, ch: dict[str, Any], payload: dict[str, Any], user: dict[str, Any], loja_id: int, *,
        exigir_pagamentos: bool, vincular_grant_ao_checkout: bool,
    ) -> dict[str, Any]:
        """Valida a venda no serviço; a ponte só confere/consome o grant de desconto do supervisor."""
        session = self._root._session

        def _autorizar_desconto(resumo: dict[str, Any]) -> None:
            # Grant amarrado ao hash + subtotal + desconto (e persistido no checkout durante TEF)
            with self._lock:
                grant_vinculado = dict(ch.get("grant_desconto") or {}) if ch.get("grant_desconto") else None
            if grant_vinculado:
                if not grant_desconto_confere(grant_vinculado, resumo):
                    raise PermissionError("Carrinho ou desconto alterado após autorização de supervisor.")
                return
            auth_info = session.consumir_grant(
                "desconto",
                grant_id=payload.get("grant_desconto_id"),
                contexto={"hash_carrinho": resumo["hash_carrinho"], "subtotal": resumo["subtotal"], "desconto": resumo["desconto_total"]},
            )
            if vincular_grant_ao_checkout:
                with self._lock:
                    ch["grant_desconto"] = {
                        "hash_carrinho": resumo["hash_carrinho"],
                        "subtotal": resumo["subtotal"],
                        "desconto_d": resumo["desconto_total_d"],
                        "auth_info": auth_info,
                    }

        return self._vendas().preparar(
            payload, int(user.get("id") or 1), loja_id, limite_desc_pct_getter=self._limite_desconto_pct,
            exigir_pagamentos=exigir_pagamentos, autorizar_desconto=_autorizar_desconto,
        )

    def pdv_iniciar_checkout(self) -> dict:
        session, _user, uid, loja_id = self._usuario_e_loja()
        agora = float(session._clock())
        cid = secrets.token_urlsafe(16)
        tx_id = uuid.uuid4().hex[:12]
        with self._lock:
            self._limpar_checkouts_expirados(agora)
            self._checkouts[cid] = {
                "checkout_id": cid, "transacao_id": tx_id, "usuario_id": uid, "loja_id": loja_id,
                "criado_em": agora, "expira_em": agora + CHECKOUT_TTL_SEGUNDOS, "finalizado": False,
                "invalidado": False, "processando": False, "resultado": None, "tef_aprovados": [],
                "grant_desconto": None,
            }
        return {"checkout_id": cid, "expira_em_segundos": int(CHECKOUT_TTL_SEGUNDOS)}

    def pdv_iniciar_tef_point(
        self, checkout_id: Any, valor: Any, tipo_cartao: str = "credit_card", parcelas: Any = 1,
        poll_interval: Any = 1.0, timeout_seconds: Any = None, dados_venda: Any = None,
    ) -> dict:
        del timeout_seconds  # Timeout vem exclusivamente da configuração do servidor (5..180s)
        session, user, uid, loja_id = self._usuario_e_loja()
        ch = self._obter_checkout_valido(checkout_id, user, loja_id)
        if ch.get("invalidado"):
            raise ValueError("Checkout invalidado após estorno. Inicie um novo checkout.")
        if ch.get("finalizado"):
            raise ValueError("Este checkout já foi finalizado.")
        val_d = parse_decimal(valor, "valor", permitir_zero=False)
        parc_i = parse_parcelas(parcelas)
        if dados_venda is not None:
            if not isinstance(dados_venda, dict):
                raise ValueError("Dados da venda inválidos para cobrança TEF.")
            self._preparar_e_validar_venda(ch, dados_venda, user, loja_id, exigir_pagamentos=False, vincular_grant_ao_checkout=True)
        elif not self._catalogo().caixa_aberto_da_loja(uid, loja_id):
            raise ValueError("Abra o caixa para vender.")

        tef = self._tef()
        device_id, mp_srv = tef.validar_configuracao_point()
        tipo_pt = "debit_card" if "deb" in str(tipo_cartao or "").lower() else "credit_card"
        tx_id = f"{ch['transacao_id']}-{len(ch['tef_aprovados']) + 1}"
        poll_s = normalizar_poll_interval(poll_interval)
        timeout_s = self._timeout_tef_config()
        tef_state: dict[str, Any] = {
            "checkout_id": ch["checkout_id"], "device_id": device_id, "intent_id": "",
            "cancel_evt": threading.Event(), "done": False, "job_id": None,
        }

        def _executar(ctx) -> dict:
            return tef.executar_cobranca_point(
                ctx, ch=ch, tef_state=tef_state, mp_srv=mp_srv, device_id=device_id, val_d=val_d,
                tipo_pt=tipo_pt, parcelas=parc_i, tx_id=tx_id, timeout_s=timeout_s, poll_s=poll_s,
                clock_getter=lambda: session._clock, uid=uid, loja_id=loja_id,
            )

        job_id = tef.iniciar_job_point(self._root._jobs.iniciar, _executar, tef_state, self._tef_ativos, self._tef_iniciando)
        return {"job_id": job_id, "checkout_id": ch["checkout_id"]}

    def pdv_cancelar_tef_point(self, job_id: Any) -> dict:
        self._root._session.require_user()
        jid = str(job_id or "").strip()
        if not jid:
            raise ValueError("Informe o identificador da cobrança na maquininha.")
        with self._lock:
            tef = self._tef_ativos.get(jid)
        if not tef or tef.get("done"):
            return {"job_id": jid, "cancelamento_solicitado": False}
        tef["cancel_evt"].set()
        self._tef().cancelar_intencao_imediata(tef)
        return {"job_id": jid, "cancelamento_solicitado": True}

    def pdv_gerar_pix_pdv(self, checkout_id: Any, valor: Any, cliente_nome: str = "Consumidor Final") -> dict:
        _session, user, _uid, loja_id = self._usuario_e_loja()
        ch = self._obter_checkout_valido(checkout_id, user, loja_id)
        val_d = parse_decimal(valor, "valor", permitir_zero=False)
        return {"checkout_id": ch["checkout_id"], **self._pix().gerar_pix(ch["transacao_id"], val_d, cliente_nome)}

    # --- Finalização da venda (com idempotência, estorno TEF, NFC-e e cupom) ---
    def pdv_finalizar_venda(self, payload: Any) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("Payload da venda inválido.")
        session, user, uid, loja_id = self._usuario_e_loja()
        ch = self._obter_checkout_valido(payload.get("checkout_id"), user, loja_id)

        with self._lock:
            if ch.get("invalidado"):
                raise ValueError("Checkout invalidado após estorno. Inicie um novo checkout.")
            if ch.get("finalizado") and ch.get("resultado") is not None:
                res_idem = dict(ch["resultado"])
                res_idem["idempotente"] = True
                return res_idem
            if ch.get("processando"):
                raise BridgeError("CHECKOUT_IN_PROGRESS", "Este checkout já está em processamento.")
            if any(not t.get("done") and t.get("checkout_id") == ch["checkout_id"] for t in self._tef_ativos.values()):
                raise BridgeError("TEF_ACTIVE", TEF_ACTIVE_MSG)
            ch["processando"] = True
            tx_id = ch["transacao_id"]
            tef_aprovados = list(ch.get("tef_aprovados") or [])

        try:
            vendas = self._vendas()
            try:
                prep = self._preparar_e_validar_venda(ch, payload, user, loja_id, exigir_pagamentos=True, vincular_grant_ao_checkout=False)
                res_venda = vendas.registrar(prep, payload, uid, loja_id, tx_id, tef_aprovados)
            except Exception as exc_falha:
                if tef_aprovados:
                    with self._lock:
                        ch["tef_aprovados"] = []
                        ch["invalidado"] = True
                    err_msg = self._tef().estornar_tef_aprovados(tef_aprovados, tx_id, str(exc_falha), uid, loja_id=loja_id)
                    raise ValueError(err_msg) from None
                raise

            with self._lock:
                ch["tef_aprovados"] = []

            def _registrar_cupom(cupom: dict[str, Any]) -> None:
                with self._lock:
                    self._ultimo_cupom = cupom

            pos = vendas.pos_venda(
                res_venda, prep, payload, uid, tx_id, tef_aprovados,
                fiscal_disponivel=self._fiscal_disponivel, registrar_cupom=_registrar_cupom,
            )
            resultado = vendas.resultado_finalizacao(ch["checkout_id"], tx_id, prep, pos, tef_aprovados, loja_id)
            agora_fim = float(session._clock())
            with self._lock:
                ch["finalizado"] = True
                ch["expira_em"] = agora_fim + CHECKOUT_TTL_SEGUNDOS
                ch["resultado"] = dict(resultado)

            total = str(prep["total_d"])
            self._root._events.emit("venda_finalizada", {"transacao_id": tx_id, "total": total, "loja_id": loja_id})
            self._root._events.emit("caixa_changed", {"acao": "venda", "loja_id": loja_id})
            return resultado
        finally:
            with self._lock:
                ch["processando"] = False

    # --- Rascunho e vendas suspensas ---
    def pdv_salvar_rascunho(self, payload: Any) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("Dados de rascunho inválidos.")
        _session, _user, uid, _loja = self._usuario_e_loja()
        return self._rascunhos().salvar_rascunho(uid, payload)

    def pdv_limpar_rascunho(self) -> dict:
        user = self._root._session.require_user()
        self._rascunhos().limpar_rascunho(int(user.get("id") or 1))
        return {"limpo": True}

    def pdv_suspender_venda(self, payload: Any) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("Dados da venda suspensa inválidos.")
        _session, _user, uid, loja_id = self._usuario_e_loja()
        return self._rascunhos().suspender(payload, uid, loja_id)

    def pdv_listar_suspensas(self) -> dict:
        _session, _user, _uid, loja_id = self._usuario_e_loja()
        return {"suspensas": self._rascunhos().listar_suspensas(loja_id), "loja_id": loja_id}

    def pdv_retomar_suspensa(self, suspensa_id: Any) -> dict:
        _session, _user, uid, loja_id = self._usuario_e_loja()
        return self._rascunhos().retomar(suspensa_id, uid, loja_id)

    def pdv_excluir_suspensa(self, suspensa_id: Any, motivo: str = "") -> dict:
        _session, _user, uid, loja_id = self._usuario_e_loja()
        return self._rascunhos().excluir(suspensa_id, motivo, uid, loja_id)

    # --- Periféricos, reimpressão e cancelamento com grant ---
    def pdv_ler_peso_balanca(self, porta: Optional[str] = None, timeout: Any = 0.6) -> dict:
        self._root._session.require_user()
        hw = self._hardware_service()
        t_out = float(timeout or 0.6)

        def _ler(ctx) -> dict:
            ctx.emit_progress({"estado": "lendo", "mensagem": "Consultando balança serial..."})
            return {"peso_kg": quantizar_peso_kg(hw.ler_peso_balanca(porta=porta, timeout=t_out))}

        return {"job_id": self._root._jobs.iniciar("pdv_balanca", _ler, pass_context=True)}

    def pdv_decodificar_barcode_imagem(self, frame_b64: Any) -> dict:
        self._root._session.require_user()
        raw_bytes = decodificar_frame_base64(frame_b64, MAX_FRAME_BARCODE_BYTES)
        codigo, _ = self._hardware_service().decodificar_frame(raw_bytes)
        return {"codigo": str(codigo) if codigo else None}

    def pdv_reimprimir_ultimo_cupom(self) -> dict:
        user = self._root._session.require_user()
        with self._lock:
            ultimo = dict(self._ultimo_cupom) if self._ultimo_cupom else None
        if not ultimo or not ultimo.get("text"):
            raise ValueError("Nenhum cupom recente disponível nesta sessão para reimprimir.")
        try:
            res = self._impressao_service(user).reimprimir_ultimo_cupom(ultimo_cupom=ultimo)
            return {"ok": True, "origem": res.get("origem"), "venda_id": res.get("venda_id"), "mensagem": res.get("mensagem")}
        except LookupError as exc:
            raise ValueError(str(exc)) from None

    def pdv_cancelar_venda(self, transacao_id: Any, motivo: str, grant_id: Any = None) -> dict:
        session, _user, uid, loja_id = self._usuario_e_loja()
        tx = str(transacao_id or "").strip()
        if not tx:
            raise ValueError("Informe o código da transação.")
        mot = str(motivo or "").strip()
        if not mot:
            raise ValueError("Informe o motivo do cancelamento.")
        vendas = self._vendas()
        vendas.obter_venda_da_loja(tx, loja_id)
        session.consumir_grant("cancelar_venda", grant_id=grant_id, contexto={"transacao_id": tx})
        out = vendas.cancelar_com_nfce(tx, mot, uid)
        self._root._events.emit("caixa_changed", {"acao": "cancelamento", "loja_id": loja_id})
        return out
