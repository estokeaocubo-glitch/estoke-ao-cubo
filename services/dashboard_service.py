# -*- coding: utf-8 -*-
"""
Consultas de leitura do Dashboard v2 (KPIs, gráficos e alertas da loja ativa).

Saiu de ``bridge/dashboard_bridge.py`` no Commit 1b do bloco r2, sem mudar regra: as mesmas
consultas, o mesmo filtro por loja (``loja_id = ? OR loja_id IS NULL``) e o mesmo
arredondamento em ``Decimal`` (ROUND_HALF_UP). A ponte só cuida de sessão, validação e eventos.
"""
from __future__ import annotations

import datetime as _dt
import logging
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

# Mesmo nome de logger da ponte, para não mudar a filtragem de logs.
logger = logging.getLogger("EstokeAoCubo.bridge.dashboard")

CENTAVOS = Decimal("0.01")
STATUS_OUTBOX_ABERTOS = ("pendente", "processando", "falha_temporaria")
STATUS_OUTBOX_FALHA = ("falha",)
LIMITE_LISTA_ALERTA = 50
TOP_CATEGORIAS = 6

# Serviço concluído: mesmo critério de RelatorioService.dados_dashboard (data_conclusao v10,
# com fallback para o histórico de status e para a data de abertura das OS legadas).
_SQL_DATA_CONCLUSAO = """date(COALESCE(
    s.data_conclusao,
    (SELECT MIN(h.data_hora)
       FROM historico h
      WHERE h.acao = 'OS Status'
        AND h.detalhe IN (
            'Serviço #' || s.id || ' -> Concluído',
            'Serviço #' || s.id || ' -> Entregue',
            'Serviço #' || s.id || ' -> Finalizado'
        )),
    s.data
))"""
_SQL_SERVICO_CONCLUIDO = (
    "COALESCE(s.status, 'Concluído') != 'Cancelado' "
    "AND COALESCE(s.status_os, 'Concluído') IN ('Concluído', 'Entregue', 'Finalizado', '')"
)


def _dec(valor: Any) -> Decimal:
    """Converte valor vindo do SQLite (float/int/str/None) em Decimal com 2 casas."""
    if valor is None or valor == "":
        return Decimal("0.00")
    try:
        d = Decimal(str(valor))
    except Exception:
        return Decimal("0.00")
    if not d.is_finite():
        return Decimal("0.00")
    return d.quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def _variacao_pct(atual: Decimal, anterior: Decimal) -> Optional[str]:
    """Variação percentual com 1 casa; None quando não há base de comparação."""
    if anterior <= 0:
        return None
    pct = (atual - anterior) / anterior * Decimal(100)
    return str(pct.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


class _Janela:
    """Intervalo [inicio, fim] em datas e a granularidade da série temporal."""

    def __init__(self, periodo: str, hoje: _dt.date) -> None:
        self.periodo = periodo
        if periodo == "hoje":
            self.inicio, self.fim, self.passo = hoje, hoje, "hora"
        elif periodo == "7d":
            self.inicio, self.fim, self.passo = hoje - _dt.timedelta(days=6), hoje, "dia"
        elif periodo == "30d":
            self.inicio, self.fim, self.passo = hoje - _dt.timedelta(days=29), hoje, "dia"
        elif periodo == "mes":
            self.inicio, self.fim, self.passo = hoje.replace(day=1), hoje, "dia"
        else:  # ano
            self.inicio, self.fim, self.passo = hoje.replace(month=1, day=1), hoje, "mes"

    def anterior(self) -> tuple[_dt.date, _dt.date]:
        """Janela imediatamente anterior, com o mesmo número de dias."""
        dias = (self.fim - self.inicio).days + 1
        fim_ant = self.inicio - _dt.timedelta(days=1)
        return fim_ant - _dt.timedelta(days=dias - 1), fim_ant

    def rotulos(self) -> list[str]:
        if self.passo == "hora":
            return [f"{h:02d}" for h in range(24)]
        if self.passo == "mes":
            return [f"{self.inicio.year:04d}-{m:02d}" for m in range(1, self.fim.month + 1)]
        dias = (self.fim - self.inicio).days + 1
        return [(self.inicio + _dt.timedelta(days=i)).isoformat() for i in range(dias)]


class DashboardService:
    """Agregações por loja, somente leitura. Toda consulta passa por ``db._lock`` quando existe."""

    def __init__(self, db: Any) -> None:
        self.db = db

    def _query(self, sql: str, params: tuple = ()) -> list[tuple]:
        db = self.db
        lock = getattr(db, "_lock", None)
        if lock is None:
            cur = db.conn.cursor()
            cur.execute(sql, params)
            return cur.fetchall()
        with lock:
            cur = db.conn.cursor()
            cur.execute(sql, params)
            return cur.fetchall()

    # ------------------------------------------------------------------
    # Agregações por loja (somente leitura)
    # ------------------------------------------------------------------
    def totais_vendas(self, loja_id: int, ini: _dt.date, fim: _dt.date) -> dict:
        rows = self._query(
            """SELECT COALESCE(SUM(valor_total - COALESCE(desconto, 0)), 0),
                      COALESCE(SUM(lucro), 0),
                      COUNT(DISTINCT COALESCE(NULLIF(transacao_id, ''), 'v' || id))
                 FROM vendas
                WHERE status != 'Cancelada'
                  AND date(data_venda) BETWEEN date(?) AND date(?)
                  AND (loja_id = ? OR loja_id IS NULL)""",
            (ini.isoformat(), fim.isoformat(), loja_id),
        )
        fat, lucro, qtd = rows[0] if rows else (0, 0, 0)
        return {"faturamento": _dec(fat), "lucro": _dec(lucro), "qtd": int(qtd or 0)}

    def totais_servicos(self, loja_id: int, ini: _dt.date, fim: _dt.date) -> dict:
        rows = self._query(
            f"""SELECT COALESCE(SUM(s.valor), 0),
                       COALESCE(SUM(s.valor - COALESCE(s.custo, 0)), 0),
                       COUNT(*)
                  FROM servicos s
                 WHERE {_SQL_SERVICO_CONCLUIDO}
                   AND {_SQL_DATA_CONCLUSAO} BETWEEN date(?) AND date(?)
                   AND (s.loja_id = ? OR s.loja_id IS NULL)""",
            (ini.isoformat(), fim.isoformat(), loja_id),
        )
        valor, lucro, qtd = rows[0] if rows else (0, 0, 0)
        return {"faturamento": _dec(valor), "lucro": _dec(lucro), "qtd": int(qtd or 0)}

    def total_gastos(self, loja_id: int, ini: _dt.date, fim: _dt.date) -> Decimal:
        rows = self._query(
            """SELECT COALESCE(SUM(valor), 0) FROM gastos
                WHERE date(data) BETWEEN date(?) AND date(?)
                  AND (loja_id = ? OR loja_id IS NULL)""",
            (ini.isoformat(), fim.isoformat(), loja_id),
        )
        return _dec(rows[0][0] if rows else 0)

    def ids_produtos_loja(self, loja_id: int) -> set[int]:
        rows = self._query(
            "SELECT id FROM produtos WHERE loja_id = ? OR loja_id IS NULL", (loja_id,)
        )
        return {int(r[0]) for r in rows}

    def status_caixa(self, user: dict, loja_id: int) -> dict:
        from services.caixa_service import CaixaService

        try:
            resumo = CaixaService(self.db, user).resumo_caixa(
                usuario_id=user.get("id"), loja_id=loja_id
            )
        except Exception:
            logger.debug("Falha ao consultar o caixa.", exc_info=True)
            resumo = None
        if not resumo:
            return {"aberto": False}
        return {
            "aberto": True,
            "caixa_id": resumo.get("caixa_id") or resumo.get("id"),
            "data_abertura": resumo.get("data_abertura"),
        }

    def estornos_tef_pendentes(self, loja_id: int) -> list[dict]:
        """Lista pagamentos TEF com status 'estorno_pendente' filtrados pela loja ativa."""
        import json as _json

        try:
            rows = self._query(
                """SELECT payment_id, external_reference, valor, point_intent_id,
                          status_detail, payload_json, atualizado_em
                     FROM pagamentos_mp
                    WHERE status = 'estorno_pendente'
                    ORDER BY id DESC LIMIT ?""",
                (LIMITE_LISTA_ALERTA,),
            )
        except Exception:
            logger.debug("Falha ao consultar pagamentos_mp pendentes de estorno.", exc_info=True)
            return []

        pend: list[dict] = []
        for pid, ext_ref, valor, intent_id, detail, pjson, atualizado in rows:
            meta: dict[str, Any] = {}
            try:
                meta = _json.loads(pjson) if pjson else {}
            except Exception:
                meta = {}
            reg_loja = meta.get("loja_id")
            if reg_loja is not None and int(reg_loja) != int(loja_id):
                continue
            pend.append(
                {
                    "payment_id": str(pid or ""),
                    "transacao_id": str(ext_ref or ""),
                    "nsu": str(meta.get("nsu") or pid or intent_id or ""),
                    "valor": str(_dec(valor)),
                    "intent_id": str(intent_id or ""),
                    "erro": str(detail or meta.get("erro_estorno") or ""),
                    "atualizado_em": str(atualizado or ""),
                }
            )
        return pend

    def outbox_nfce(self) -> dict:
        from services.outbox_service import OutboxService

        svc = OutboxService(self.db, handlers={})
        pendentes = falhas = 0
        for status in STATUS_OUTBOX_ABERTOS + STATUS_OUTBOX_FALHA:
            try:
                itens = svc.listar_itens(status=status, limit=1000)
            except Exception:
                logger.debug("Falha ao listar outbox (%s).", status, exc_info=True)
                continue
            n = sum(1 for i in itens if str(i.get("tipo") or "").startswith("nfce"))
            if status in STATUS_OUTBOX_FALHA:
                falhas += n
            else:
                pendentes += n
        return {"pendentes": pendentes, "falhas": falhas, "total": pendentes + falhas}

    def graficos(self, p: str, loja_id: int, jan: "_Janela") -> dict:
        """Séries, pagamentos, categorias e gastos da janela (mesmas consultas de antes)."""
        ini, fim = jan.inicio.isoformat(), jan.fim.isoformat()

        if jan.passo == "hora":
            chave_v, chave_s = "strftime('%H', data_venda)", "strftime('%H', COALESCE(s.data_conclusao, s.data))"
        elif jan.passo == "mes":
            chave_v, chave_s = "strftime('%Y-%m', data_venda)", f"strftime('%Y-%m', {_SQL_DATA_CONCLUSAO})"
        else:
            chave_v, chave_s = "date(data_venda)", _SQL_DATA_CONCLUSAO

        rot = jan.rotulos()
        fat = {k: Decimal("0.00") for k in rot}
        luc = {k: Decimal("0.00") for k in rot}
        for chave, f, l in self._query(
            f"""SELECT {chave_v}, SUM(valor_total - COALESCE(desconto, 0)), SUM(lucro)
                  FROM vendas
                 WHERE status != 'Cancelada'
                   AND date(data_venda) BETWEEN date(?) AND date(?)
                   AND (loja_id = ? OR loja_id IS NULL)
                 GROUP BY 1""",
            (ini, fim, loja_id),
        ):
            if chave in fat:
                fat[chave] += _dec(f)
                luc[chave] += _dec(l)
        for chave, f, l in self._query(
            f"""SELECT {chave_s}, SUM(s.valor), SUM(s.valor - COALESCE(s.custo, 0))
                  FROM servicos s
                 WHERE {_SQL_SERVICO_CONCLUIDO}
                   AND {_SQL_DATA_CONCLUSAO} BETWEEN date(?) AND date(?)
                   AND (s.loja_id = ? OR s.loja_id IS NULL)
                 GROUP BY 1""",
            (ini, fim, loja_id),
        ):
            if chave in fat:
                fat[chave] += _dec(f)
                luc[chave] += _dec(l)

        pagamentos = [
            {"rotulo": str(forma or "Não informado"), "valor": _dec(total), "qtd": int(qtd or 0)}
            for forma, total, qtd in self._query(
                """SELECT COALESCE(NULLIF(forma_pagamento, ''), 'Dinheiro'),
                          SUM(valor_total - COALESCE(desconto, 0)),
                          COUNT(DISTINCT COALESCE(NULLIF(transacao_id, ''), 'v' || id))
                     FROM vendas
                    WHERE status != 'Cancelada'
                      AND date(data_venda) BETWEEN date(?) AND date(?)
                      AND (loja_id = ? OR loja_id IS NULL)
                    GROUP BY 1 ORDER BY 2 DESC""",
                (ini, fim, loja_id),
            )
            if _dec(total) > 0
        ]

        categorias_raw = [
            (str(cat or "Sem categoria"), _dec(total))
            for cat, total in self._query(
                """SELECT COALESCE(NULLIF(p.categoria, ''), 'Sem categoria'),
                          SUM(v.valor_total - COALESCE(v.desconto, 0))
                     FROM vendas v
                     LEFT JOIN produtos p ON p.id = v.produto_id
                    WHERE v.status != 'Cancelada'
                      AND date(v.data_venda) BETWEEN date(?) AND date(?)
                      AND (v.loja_id = ? OR v.loja_id IS NULL)
                    GROUP BY 1 ORDER BY 2 DESC""",
                (ini, fim, loja_id),
            )
        ]
        categorias_raw = [c for c in categorias_raw if c[1] > 0]
        categorias = [{"rotulo": r, "valor": v} for r, v in categorias_raw[:TOP_CATEGORIAS]]
        resto = sum((v for _, v in categorias_raw[TOP_CATEGORIAS:]), Decimal("0.00"))
        if resto > 0:
            categorias.append({"rotulo": "Outras", "valor": resto})

        gastos_cat = [
            {"rotulo": str(cat or "Sem categoria"), "valor": _dec(total)}
            for cat, total in self._query(
                """SELECT COALESCE(NULLIF(categoria, ''), 'Sem categoria'), SUM(valor)
                     FROM gastos
                    WHERE date(data) BETWEEN date(?) AND date(?)
                      AND (loja_id = ? OR loja_id IS NULL)
                    GROUP BY 1 ORDER BY 2 DESC""",
                (ini, fim, loja_id),
            )
            if _dec(total) > 0
        ]

        return {
            "periodo": p,
            "loja_id": loja_id,
            "passo": jan.passo,
            "serie": {
                "rotulos": rot,
                "faturamento": [fat[k] for k in rot],
                "lucro": [luc[k] for k in rot],
            },
            "pagamentos": pagamentos,
            "categorias": categorias,
            "gastos_categorias": gastos_cat,
            "vazio": all(x == 0 for x in fat.values()) and not gastos_cat,
        }
