"""
Serviço de trocas e devoluções.

Contrato de serviço (F1b Lote 7):
- Python puro, sem dependências de UI (tkinter/customtkinter).
- Dependência injetada no construtor (db).
- Retorna dados de domínio e lança ValueError com a mensagem exibida pela UI.
- Diferença em dinheiro em Decimal (ROUND_HALF_UP, 2 casas); o banco continua gravando REAL.
- O lançamento financeiro da diferença vai para a loja ativa (None = loja padrão).
"""
import logging
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

logger = logging.getLogger('EstokeAoCubo.services.troca')

_CENTAVOS = Decimal("0.01")

TIPOS_VALIDOS = ("troca", "devolucao")


def parse_diferenca(valor) -> Decimal:
    """Diferença de valor da troca; vazio/inválido vira 0 (como a tela fazia)."""
    try:
        d = Decimal(str(valor if valor is not None else "0").strip().replace(",", ".") or "0")
    except (InvalidOperation, ValueError):
        return Decimal("0.00")
    if not d.is_finite():
        return Decimal("0.00")
    return d.quantize(_CENTAVOS, rounding=ROUND_HALF_UP)


class TrocaService:
    """Lógica de negócios de trocas e devoluções."""

    def __init__(self, db):
        self.db = db

    def registrar(self, cliente, produto_devolvido_id, qtd_devolvida, tipo="troca",
                  produto_novo_id=None, qtd_nova=None, diferenca="0", observacao="",
                  loja_id=None) -> str:
        """Registra troca/devolução. Retorna a mensagem de sucesso."""
        if produto_devolvido_id is None:
            raise ValueError("Selecione o produto devolvido.")
        try:
            qtd_dev = int(str(qtd_devolvida).strip())
        except (ValueError, TypeError):
            raise ValueError("Quantidade devolvida inválida.")
        if qtd_dev <= 0:
            raise ValueError("Quantidade devolvida inválida.")

        if tipo == "troca" and produto_novo_id is not None:
            try:
                qtd_n = int(str(qtd_nova).strip())
            except (ValueError, TypeError):
                qtd_n = 1
            novo_id = produto_novo_id
        else:
            novo_id, qtd_n = None, 0

        dif = parse_diferenca(diferenca)
        ok, msg = self.db.registrar_troca(
            cliente, produto_devolvido_id, qtd_dev, novo_id, qtd_n,
            float(dif), tipo, str(observacao or "").strip(), loja_id=loja_id,
        )
        if not ok:
            raise ValueError(msg)
        return msg

    def listar_trocas(self, dias=90, loja_id=None):
        """Lista trocas/devoluções dos últimos N dias, opcionalmente filtradas por loja."""
        return self.db.listar_trocas(dias=int(dias), loja_id=loja_id)


    # ==================== Frente A (SPA): trocas por loja ====================

    def painel(self, loja_id) -> dict:
        """Produtos e clientes para o formulário e o histórico dos últimos 90 dias da loja."""
        from services.cadastro_service import CadastroService

        with self.db._lock:
            produtos = self.db.conn.execute(
                "SELECT id, nome, quantidade FROM produtos WHERE loja_id = ? OR loja_id IS NULL ORDER BY nome COLLATE NOCASE",
                (int(loja_id),),
            ).fetchall()
            clientes = CadastroService(self.db).listar_clientes()
            df = self.listar_trocas(90, loja_id=int(loja_id))
        historico = []
        if df is not None and not df.empty:
            for r in df.astype(object).where(df.notna(), None).to_dict("records"):
                r["diferenca_valor"] = f"{parse_diferenca(r.get('diferenca_valor'))}"
                historico.append(r)
        return {
            "produtos": [{"id": p[0], "nome": p[1], "quantidade": p[2]} for p in produtos],
            "clientes": ["Consumidor Final"] + [c["nome"] for c in clientes if c.get("nome")],
            "trocas": historico,
        }

    def registrar_da_loja(self, dados, loja_id) -> dict:
        tipo = str(dados.get("tipo") or "troca").strip()
        if tipo not in TIPOS_VALIDOS:
            raise ValueError("Tipo inválido.")
        dif = dados.get("diferenca_valor", "0")
        if isinstance(dif, (float, bool)):
            raise ValueError("'diferenca_valor' deve ser enviado como texto decimal.")

        def existente(valor):
            if valor in (None, ""):
                return None
            try:
                pid = int(str(valor).strip())
            except (TypeError, ValueError):
                raise ValueError("Produto não encontrado.") from None
            achou = self.db.conn.execute(
                "SELECT 1 FROM produtos WHERE id = ? AND (loja_id = ? OR loja_id IS NULL)", (pid, int(loja_id))
            ).fetchone()
            if not achou:
                raise ValueError("Produto não encontrado.")
            return pid

        with self.db._lock:
            devolvido, novo = existente(dados.get("produto_devolvido_id")), existente(dados.get("produto_novo_id"))
            msg = self.registrar(
                str(dados.get("cliente") or "").strip() or "Consumidor Final", devolvido, dados.get("qtd_devolvida"),
                tipo=tipo, produto_novo_id=novo, qtd_nova=dados.get("qtd_nova"), diferenca=dif,
                observacao=dados.get("observacao"), loja_id=int(loja_id),
            )
        return {"mensagem": msg}
