# -*- coding: utf-8 -*-
"""
Bridge do Dashboard (Marco 2): KPIs, gráficos, metas e alertas da loja ativa.

Regras:

- Tudo é **somente leitura**, exceto o CRUD de metas, que delega para ``database.py``.
- Dinheiro é somado e arredondado em ``Decimal`` (ROUND_HALF_UP) e trafega como string.
- Toda consulta é filtrada pela loja ativa da sessão (``loja_id = ? OR loja_id IS NULL``,
  a mesma convenção de ``RelatorioService.dados_dashboard``).
- As regras de faturamento espelham ``RelatorioService.dados_dashboard``: vendas não
  canceladas pelo valor líquido (``valor_total - desconto``) e serviços em status terminal
  pela data de conclusão (``servicos.data_conclusao``, migração v10).

As consultas por loja (SQL de leitura) ficam em ``services/dashboard_service.py``; esta ponte
só resolve sessão e loja, valida a entrada e emite eventos. Levar as séries para
``RelatorioService`` continua sendo a dívida registrada em ``docs/PLANO_MIGRACAO_UI_V2.md``.
"""
from __future__ import annotations

import datetime as _dt
import logging
import threading
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Any, Optional

from bridge import BridgeError
from services.dashboard_service import (
    CENTAVOS, LIMITE_LISTA_ALERTA, DashboardService, _Janela, _dec, _variacao_pct,
)

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.dashboard")

PERIODOS = ("hoje", "7d", "30d", "mes", "ano")
PERIODO_PADRAO = "30d"
STATUS_META_PENDENTE = "Pendente"
STATUS_META_CONCLUIDA = "Concluída"
TITULO_META_MAX = 120
DIAS_ALERTA_VALIDADE = 7

TICK_INTERVALO_S = 60.0
ATRASO_ALERTA_INICIAL_S = 2.0


def _validar_periodo(periodo: Any) -> str:
    p = str(periodo or PERIODO_PADRAO).strip().lower()
    if p not in PERIODOS:
        raise BridgeError("INVALID_PERIOD", f"Período inválido. Use: {', '.join(PERIODOS)}.")
    return p


def _validar_id(valor: Any, nome: str = "id") -> int:
    try:
        n = int(valor)
    except (TypeError, ValueError):
        raise BridgeError("INVALID_ARGUMENT", f"Parâmetro {nome} inválido.") from None
    if n <= 0:
        raise BridgeError("INVALID_ARGUMENT", f"Parâmetro {nome} inválido.")
    return n


class DashboardBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root
        self._monitor_lock = threading.Lock()
        self._monitor_thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._update_info: Optional[dict] = None

    # ------------------------------------------------------------------
    # Contexto
    # ------------------------------------------------------------------
    def _contexto(self) -> tuple[dict, int]:
        user = self._root._session.require_user()
        loja_id = self._root._session.loja_ativa_id or int(user.get("loja_id") or 1)
        return user, int(loja_id)

    def _hoje(self) -> _dt.date:
        return _dt.date.today()

    def _servico(self) -> DashboardService:
        return DashboardService(self._root._db)

    # ------------------------------------------------------------------
    # API pública (via EstokeBridge)
    # ------------------------------------------------------------------
    def get_resumo(self, periodo: Any = PERIODO_PADRAO) -> dict:
        user, loja_id = self._contexto()
        p = _validar_periodo(periodo)
        jan = _Janela(p, self._hoje())
        svc = self._servico()
        ini_ant, fim_ant = jan.anterior()

        v = svc.totais_vendas(loja_id, jan.inicio, jan.fim)
        s = svc.totais_servicos(loja_id, jan.inicio, jan.fim)
        gastos = svc.total_gastos(loja_id, jan.inicio, jan.fim)
        v_ant = svc.totais_vendas(loja_id, ini_ant, fim_ant)
        s_ant = svc.totais_servicos(loja_id, ini_ant, fim_ant)

        faturamento = v["faturamento"] + s["faturamento"]
        faturamento_ant = v_ant["faturamento"] + s_ant["faturamento"]
        lucro_bruto = v["lucro"] + s["lucro"]
        ticket = (
            (v["faturamento"] / v["qtd"]).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
            if v["qtd"] > 0
            else Decimal("0.00")
        )

        # KPIs "de hoje" do v1 (mesma fonte do dashboard clássico) para conferência.
        from services.relatorio_service import RelatorioService

        try:
            v1 = RelatorioService(self._root._db).dados_dashboard(loja_id=loja_id)
        except Exception:
            logger.debug("dados_dashboard indisponível.", exc_info=True)
            v1 = {}

        return {
            "periodo": p,
            "inicio": jan.inicio.isoformat(),
            "fim": jan.fim.isoformat(),
            "loja_id": loja_id,
            "faturamento": faturamento,
            "faturamento_vendas": v["faturamento"],
            "faturamento_servicos": s["faturamento"],
            "faturamento_anterior": faturamento_ant,
            "variacao_pct": _variacao_pct(faturamento, faturamento_ant),
            "lucro_bruto": lucro_bruto,
            "gastos": gastos,
            "resultado": lucro_bruto - gastos,
            "qtd_vendas": v["qtd"],
            "qtd_vendas_anterior": v_ant["qtd"],
            "servicos_concluidos": s["qtd"],
            "ticket_medio": ticket,
            "faturamento_hoje_v1": _dec(v1.get("faturamento_hoje")),
            "fiado_pendente": _dec(v1.get("fiado_pendente")),
            "caixa": svc.status_caixa(user, loja_id),
            "outbox_nfce": svc.outbox_nfce(),
            "vazio": faturamento == 0 and gastos == 0 and v["qtd"] == 0 and s["qtd"] == 0,
        }

    def get_graficos(self, periodo: Any = PERIODO_PADRAO) -> dict:
        _user, loja_id = self._contexto()
        p = _validar_periodo(periodo)
        return self._servico().graficos(p, loja_id, _Janela(p, self._hoje()))

    # -- metas -----------------------------------------------------------
    def list_metas(self) -> list[dict]:
        self._root._session.require_user()
        df = self._root._db.listar_metas()
        registros = df.to_dict(orient="records") if hasattr(df, "to_dict") else list(df or [])
        metas = []
        for r in registros:
            status = str(r.get("status") or STATUS_META_PENDENTE)
            prazo = r.get("prazo")
            metas.append(
                {
                    "id": int(r["id"]),
                    "titulo": str(r.get("titulo") or ""),
                    "descricao": str(r.get("descricao") or ""),
                    "status": status,
                    "prazo": str(prazo) if prazo not in (None, "") and prazo == prazo else None,
                    "concluida": status == STATUS_META_CONCLUIDA,
                }
            )
        metas.sort(key=lambda m: (m["concluida"], m["prazo"] or "9999-12-31", m["id"]))
        return metas

    def _meta(self, meta_id: int) -> Optional[dict]:
        return next((m for m in self.list_metas() if m["id"] == meta_id), None)

    def create_meta(self, titulo: Any, prazo: Any = None, descricao: Any = "") -> dict:
        self._root._session.require_user()
        t = " ".join(str(titulo or "").split())
        if not t:
            raise BridgeError("INVALID_ARGUMENT", "Informe o título da meta.")
        if len(t) > TITULO_META_MAX:
            raise BridgeError("INVALID_ARGUMENT", f"O título pode ter até {TITULO_META_MAX} caracteres.")
        prazo_iso = None
        if prazo not in (None, ""):
            try:
                prazo_iso = _dt.date.fromisoformat(str(prazo)[:10]).isoformat()
            except ValueError:
                raise BridgeError("INVALID_ARGUMENT", "Prazo inválido (use AAAA-MM-DD).") from None
        self._root._db.adicionar_meta(t, str(descricao or "").strip(), STATUS_META_PENDENTE, prazo_iso)
        nova = max((m for m in self.list_metas() if m["titulo"] == t), key=lambda m: m["id"], default=None)
        self._root._events.emit("metas_changed", {"acao": "criada"})
        return nova or {}

    def toggle_meta(self, meta_id: Any) -> dict:
        self._root._session.require_user()
        mid = _validar_id(meta_id, "meta_id")
        meta = self._meta(mid)
        if meta is None:
            raise BridgeError("NOT_FOUND", "Meta não encontrada.")
        novo = STATUS_META_PENDENTE if meta["concluida"] else STATUS_META_CONCLUIDA
        self._root._db.atualizar_status_meta(mid, novo)
        self._root._events.emit("metas_changed", {"acao": "status", "id": mid})
        return self._meta(mid) or {}

    def delete_meta(self, meta_id: Any) -> dict:
        self._root._session.require_user()
        mid = _validar_id(meta_id, "meta_id")
        if self._meta(mid) is None:
            raise BridgeError("NOT_FOUND", "Meta não encontrada.")
        self._root._db.remover_meta(mid)
        self._root._events.emit("metas_changed", {"acao": "removida", "id": mid})
        return {"id": mid, "removida": True}

    # -- alertas ---------------------------------------------------------
    def get_alertas(self) -> dict:
        _user, loja_id = self._contexto()
        db = self._root._db
        svc = self._servico()
        hoje_iso = self._hoje().isoformat()
        ids_loja = svc.ids_produtos_loja(loja_id)

        validade: list[dict] = []
        try:
            df = db.verificar_produtos_vencendo(dias_alerta=DIAS_ALERTA_VALIDADE)
            for r in (df.to_dict(orient="records") if df is not None else []):
                if int(r["id"]) not in ids_loja:
                    continue
                data_val = str(r.get("data_validade") or "")[:10]
                try:
                    dias = (_dt.date.fromisoformat(data_val) - self._hoje()).days
                except ValueError:
                    dias = None
                validade.append(
                    {
                        "id": int(r["id"]),
                        "nome": str(r.get("nome") or ""),
                        "quantidade": r.get("quantidade"),
                        "data_validade": data_val,
                        "dias": dias,
                        "vencido": data_val < hoje_iso,
                    }
                )
        except Exception:
            logger.debug("Falha ao consultar validade.", exc_info=True)

        estoque: list[dict] = []
        try:
            df = db.produtos_abaixo_estoque_minimo()
            for r in (df.to_dict(orient="records") if df is not None else []):
                if int(r["id"]) not in ids_loja:
                    continue
                estoque.append(
                    {
                        "id": int(r["id"]),
                        "nome": str(r.get("nome") or ""),
                        "quantidade": r.get("quantidade"),
                        "estoque_minimo": r.get("estoque_minimo"),
                    }
                )
        except Exception:
            logger.debug("Falha ao consultar estoque mínimo.", exc_info=True)

        estornos = svc.estornos_tef_pendentes(loja_id)
        return {
            "loja_id": loja_id,
            "validade": validade[:LIMITE_LISTA_ALERTA],
            "validade_total": len(validade),
            "vencidos_total": sum(1 for x in validade if x["vencido"]),
            "estoque_baixo": estoque[:LIMITE_LISTA_ALERTA],
            "estoque_baixo_total": len(estoque),
            "outbox_nfce": svc.outbox_nfce(),
            "estorno_pendente": estornos,
            "estorno_pendente_total": len(estornos),
            "update": dict(self._update_info) if self._update_info else None,
        }

    # ------------------------------------------------------------------
    # Eventos de fundo (não expostos ao JS)
    # ------------------------------------------------------------------
    def _emitir_alertas_iniciais(self) -> Optional[dict]:
        """Resumo não-bloqueante pós-login: só emite se houver algo a avisar."""
        try:
            alertas = self.get_alertas()
        except BridgeError:
            return None
        resumo = {
            "validade": alertas["validade_total"],
            "vencidos": alertas["vencidos_total"],
            "estoque_baixo": alertas["estoque_baixo_total"],
            "outbox_nfce": alertas["outbox_nfce"]["total"],
        }
        if alertas["estorno_pendente_total"] > 0:
            resumo["estorno_pendente"] = alertas["estorno_pendente_total"]
        if any(resumo.values()):
            self._root._events.emit("dashboard:alertas_iniciais", resumo)
        return resumo

    def _verificar_update(self) -> Optional[dict]:
        try:
            info = self._root._app.check_updates_status()
        except Exception:
            logger.debug("Falha ao verificar atualização.", exc_info=True)
            return None
        self._update_info = info
        if info.get("available"):
            self._root._events.emit(
                "update:disponivel",
                {"version": info.get("version"), "current_version": info.get("current_version")},
            )
        return info

    def _emitir_tick(self) -> None:
        self._root._events.emit("dashboard:tick", {"ts": _dt.datetime.now().isoformat(timespec="seconds")})

    def _on_login(self) -> None:
        """Inicia (uma vez) o monitor de fundo, só com janela real ligada."""
        if self._root._window is None:
            return
        with self._monitor_lock:
            if self._monitor_thread is not None:
                return
            self._monitor_thread = threading.Thread(
                target=self._monitor_loop, name="EstokeDashboardMonitor", daemon=True
            )
            self._monitor_thread.start()

    def _monitor_loop(self) -> None:
        if self._stop.wait(ATRASO_ALERTA_INICIAL_S):
            return
        self._emitir_alertas_iniciais()
        self._verificar_update()
        while not self._stop.wait(TICK_INTERVALO_S):
            if self._root._session.user is None:
                continue
            self._emitir_tick()

    def _shutdown(self) -> None:
        self._stop.set()
        thread = self._monitor_thread
        if thread is not None:
            thread.join(timeout=1.0)
