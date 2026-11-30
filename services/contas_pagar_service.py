# -*- coding: utf-8 -*-
"""
Contas a pagar da SPA (Marco 4, Frente B): listagem por loja, criação com parcelas, quitação e cancelamento.

Regras do legado preservadas (financeiro_view.open_contas_pagar_dialog): filtro Pendente/Pago/Todos,
mensagens de validação e quitação que lança o gasto na loja da conta. Acrescenta: só conta Pendente
pode ser paga/cancelada (evita gasto duplicado) e a conta precisa pertencer à loja da sessão.
"""
from __future__ import annotations

import datetime
from typing import Any

from services.financeiro_service import dinheiro, parse_valor

STATUS_FILTRO = ("Pendente", "Pago", "Todos")
MAX_PARCELAS = 60


class ContasPagarService:
    def __init__(self, db: Any):
        self.db = db

    def estado(self, status: Any, loja_id: int) -> dict[str, Any]:
        """Contas da loja (+ legadas sem loja) no filtro, total pendente geral e fornecedores."""
        filtro = str(status or "Pendente").strip() or "Pendente"
        if filtro not in STATUS_FILTRO:
            raise ValueError("Filtro de status inválido (Pendente, Pago ou Todos).")
        hoje = datetime.date.today().isoformat()
        params: list[Any] = [int(loja_id)]
        extra = ""
        if filtro != "Todos":
            extra = " AND cp.status = ?"
            params.append(filtro)
        with self.db._lock:
            linhas = self.db.conn.execute(
                "SELECT cp.id, cp.descricao, cp.valor, cp.data_vencimento, COALESCE(f.nome, 'Sem fornecedor'), "
                "cp.status, COALESCE(cp.parcela_atual, 1), COALESCE(cp.total_parcelas, 1), COALESCE(cp.categoria, 'Outro') "
                "FROM contas_pagar cp LEFT JOIN fornecedores f ON cp.fornecedor_id = f.id "
                "WHERE (cp.loja_id = ? OR cp.loja_id IS NULL)" + extra + " ORDER BY cp.data_vencimento ASC, cp.id ASC",
                params,
            ).fetchall()
            total = self.db.conn.execute(
                "SELECT COALESCE(SUM(valor), 0) FROM contas_pagar WHERE status = 'Pendente' "
                "AND (loja_id = ? OR loja_id IS NULL)",
                (int(loja_id),),
            ).fetchone()[0]
            fornecedores = self.db.conn.execute("SELECT id, nome FROM fornecedores ORDER BY nome").fetchall()
        return {
            "filtro": filtro,
            "hoje": hoje,
            "total_pendente": dinheiro(total),
            "contas": [
                {
                    "id": int(r[0]),
                    "descricao": str(r[1] or ""),
                    "valor": dinheiro(r[2]),
                    "data_vencimento": str(r[3] or ""),
                    "fornecedor_nome": str(r[4] or ""),
                    "status": str(r[5] or "Pendente"),
                    "parcela_texto": f"{int(r[6])}/{int(r[7])}",
                    "categoria": str(r[8]),
                    "vencida": str(r[5]) == "Pendente" and str(r[3] or "") < hoje,
                }
                for r in linhas
            ],
            "fornecedores": [{"id": int(r[0]), "nome": str(r[1] or "")} for r in fornecedores],
        }

    def criar(
        self,
        descricao: Any,
        valor: Any,
        data_vencimento: Any,
        fornecedor_id: Any,
        categoria: Any,
        total_parcelas: Any,
        observacao: Any,
        loja_id: int,
    ) -> dict[str, Any]:
        dec = parse_valor(valor, "Valor inválido.", "Valor inválido.")
        venc = str(data_vencimento or "").strip()
        try:
            datetime.date.fromisoformat(venc)
        except ValueError as exc:
            raise ValueError("Data de vencimento inválida (use AAAA-MM-DD).") from exc
        desc = str(descricao or "").strip()
        if not desc:
            raise ValueError("Preencha a descrição.")
        if isinstance(total_parcelas, (bool, float)):
            raise ValueError("Número de parcelas inválido (1 a 60).")
        try:
            parcelas = int(str(total_parcelas if total_parcelas not in (None, "") else 1).strip())
        except ValueError as exc:
            raise ValueError("Número de parcelas inválido (1 a 60).") from exc
        if not 1 <= parcelas <= MAX_PARCELAS:
            raise ValueError("Número de parcelas inválido (1 a 60).")
        forn: int | None = None
        if fornecedor_id not in (None, "", 0, "0"):
            try:
                forn = int(fornecedor_id)
            except (TypeError, ValueError) as exc:
                raise ValueError("Fornecedor inválido.") from exc
        cat = str(categoria or "").strip()[:60] or "Outro"
        obs = str(observacao or "").strip()[:200]
        with self.db._lock:
            if forn is not None and not self.db.conn.execute("SELECT 1 FROM fornecedores WHERE id = ?", (forn,)).fetchone():
                raise ValueError("Fornecedor inválido.")
            self.db.adicionar_conta_pagar(
                desc, float(dec), venc, forn, cat, total_parcelas=parcelas, observacao=obs, loja_id=int(loja_id)
            )
        return {"mensagem": "Conta registrada!", "valor": str(dec), "parcelas": parcelas}

    def _conta_pendente(self, conta_id: Any, loja_id: int) -> int:
        try:
            cid = int(conta_id)
        except (TypeError, ValueError) as exc:
            raise ValueError("Selecione uma conta.") from exc
        row = self.db.conn.execute(
            "SELECT status FROM contas_pagar WHERE id = ? AND (loja_id = ? OR loja_id IS NULL)", (cid, int(loja_id))
        ).fetchone()
        if not row:
            raise ValueError("Conta não encontrada.")
        if str(row[0]) != "Pendente":
            raise ValueError(f"Só contas pendentes podem ser alteradas (esta está {str(row[0]).lower()}).")
        return cid

    def pagar(self, conta_id: Any, loja_id: int) -> dict[str, Any]:
        with self.db._lock:
            cid = self._conta_pendente(conta_id, loja_id)
            self.db.pagar_conta(cid, loja_id=int(loja_id))
        return {"mensagem": "Conta quitada com sucesso!"}

    def cancelar(self, conta_id: Any, loja_id: int) -> dict[str, Any]:
        with self.db._lock:
            cid = self._conta_pendente(conta_id, loja_id)
            self.db.cancelar_conta_pagar(cid)
        return {"mensagem": "Conta cancelada."}
