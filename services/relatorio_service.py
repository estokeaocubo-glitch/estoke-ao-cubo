"""
Serviço de relatórios, séries do dashboard, previsão IA, gestão/cobrança PIX de fiados,
verificação de auditoria SHA-256 e acionamento do pacote mensal do contador.
"""
from __future__ import annotations

import csv
import datetime
import logging
import os
import re
from decimal import Decimal
from typing import Any

import ai_module
import pandas as pd
from printer import gerar_payload_pix
from services.financeiro_service import dinheiro

logger = logging.getLogger("EstokeAoCubo.services.relatorio")


class RelatorioService:
    """
    Lógica de negócio e agregação de séries/KPIs para relatórios e dashboard.
    Nunca constrói figuras Matplotlib nem importa bibliotecas de UI.
    """

    def __init__(
        self,
        db: Any,
        ai_predictor: Any | None = None,
        mp_service: Any | None = None,
        outbox_service: Any | None = None,
    ):
        self.db = db
        self.ai_predictor = ai_predictor
        self.mp_service = mp_service
        self.outbox_service = outbox_service

    # ------------------------------------------------------------------
    # Dashboard & Previsão IA
    # ------------------------------------------------------------------

    def previsao_vendas(self, treinar: bool = True) -> dict[str, Any]:
        """
        Executa a previsão do próximo mês delegando ao ExpensePredictor do ai_module.
        (Mantém nome do contrato de domínio 'previsao_vendas' preservando o cálculo atual).
        """
        predictor = (
            self.ai_predictor
            if self.ai_predictor is not None
            else ai_module.ExpensePredictor(self.db)
        )
        try:
            treinado = bool(predictor.train()) if treinar else True
            valor = float(predictor.predict_next_month() or 0.0)
            return {
                "treinado": treinado,
                "valor": valor,
                "texto": f"R$ {valor:.2f}",
                "detalhes": "Baseado no histórico de gastos (IA)",
            }
        except Exception as exc:
            logger.warning("Falha ao calcular previsão IA: %s", exc)
            return {
                "treinado": False,
                "valor": 0.0,
                "texto": "R$ 0.00",
                "detalhes": "Dados insuficientes para previsão.",
            }

    def dados_dashboard(self, loja_id: int | None = None) -> dict[str, Any]:
        """
        Retorna todas as séries e KPIs puros do dashboard principal e da aba
        'Dashboard & IA' de relatórios (sem construir figuras gráficas).

        KPI 'Faturamento Hoje': como a tabela entradas não possui coluna de origem/tipo,
        o faturamento líquido diário soma vendas (exceto canceladas) + serviços concluídos
        do dia em Decimal, e a contagem vem diretamente da tabela vendas (exceto canceladas).
        """
        from decimal import Decimal, ROUND_HALF_UP

        # 1. Série do gráfico de pizza: Top 5 produtos por quantidade + 'Outros'
        df_produtos = self.db.listar_produtos()
        if df_produtos is not None and not df_produtos.empty:
            df_top = df_produtos.nlargest(5, "quantidade")
            labels = df_top["nome"].tolist()
            sizes = [int(x) for x in df_top["quantidade"].tolist()]
            outros = int(df_produtos["quantidade"].sum() - df_top["quantidade"].sum())
            if outros > 0:
                labels.append("Outros")
                sizes.append(outros)
        else:
            labels = ["Sem Dados"]
            sizes = [1]

        # 2. Série do gráfico de barras: Gastos agrupados por categoria
        df_gastos = self.db.listar_gastos(loja_id=loja_id)
        if df_gastos is not None and not df_gastos.empty:
            gastos_por_cat = df_gastos.groupby("categoria")["valor"].sum()
            cats = gastos_por_cat.index.tolist()
            vals = [float(x) for x in gastos_por_cat.values.tolist()]
        else:
            cats = ["Sem Gastos"]
            vals = [0]

        # 3. KPIs de hoje: vendas não canceladas (valor líquido) + serviços concluídos
        today_str = self._hoje_iso()
        sales_today = 0.0
        count_sales_today = 0
        loja_clause = " AND (loja_id = ? OR loja_id IS NULL)" if loja_id is not None else ""
        params_hoje = (today_str, loja_id) if loja_id is not None else (today_str,)
        try:
            with self.db._lock:
                cursor = self.db.conn.cursor()
                cursor.execute(
                    f"""SELECT COALESCE(SUM(valor_total - COALESCE(desconto, 0)), 0),
                               COUNT(DISTINCT COALESCE(NULLIF(transacao_id, ''), 'id:' || id))
                        FROM vendas
                        WHERE status != 'Cancelada' AND date(data_venda) = date(?){loja_clause}""",
                    params_hoje,
                )
                row_v = cursor.fetchone()
                vendas_hoje_d = Decimal(str((row_v[0] if row_v else 0) or 0))
                count_sales_today = int((row_v[1] if row_v else 0) or 0)

                loja_clause_s = " AND (s.loja_id = ? OR s.loja_id IS NULL)" if loja_id is not None else ""
                cursor.execute(
                    f"""SELECT COALESCE(SUM(s.valor), 0)
                        FROM servicos s
                        WHERE COALESCE(s.status, 'Concluído') != 'Cancelado'
                          AND COALESCE(s.status_os, 'Concluído') IN ('Concluído', 'Entregue', 'Finalizado', '')
                          AND date(COALESCE(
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
                              )) = date(?){loja_clause_s}""",
                    params_hoje,
                )
                row_s = cursor.fetchone()
                servicos_hoje_d = Decimal(str((row_s[0] if row_s else 0) or 0))

                sales_today = float(
                    (vendas_hoje_d + servicos_hoje_d).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                )
        except Exception as exc:
            logger.warning("Erro ao consultar KPIs diários do dashboard: %s", exc)

        # 4. Lucro do mês, fiados pendentes e comparativo mensal
        try:
            lucro_mes, fat_mes = self.db.lucro_por_periodo("mes")
            lucro_mes = float(lucro_mes)
            fat_mes = float(fat_mes)
        except Exception:
            lucro_mes, fat_mes = 0.0, 0.0

        try:
            fiado_pend = float(self.db.total_fiado_pendente())
        except Exception:
            fiado_pend = 0.0

        try:
            comp = self.db.comparativo_mensal()
            fat_atual = float(comp["atual"]["faturamento"])
            fat_ant = float(comp["anterior"]["faturamento"])
            variacao_pct = ((fat_atual - fat_ant) / fat_ant * 100.0) if fat_ant > 0 else 0.0
        except Exception:
            comp = {"atual": {"faturamento": 0.0}, "anterior": {"faturamento": 0.0}}
            fat_atual = fat_ant = variacao_pct = 0.0

        # 5. Alertas de estoque mínimo e validade próxima
        alertas_estoque: list[dict[str, Any]] = []
        try:
            df_baixo = self.db.produtos_abaixo_estoque_minimo()
            if df_baixo is not None and not df_baixo.empty:
                alertas_estoque = [
                    {"nome": r["nome"], "quantidade": r["quantidade"]}
                    for _, r in df_baixo.iterrows()
                ]
        except Exception:
            pass

        alertas_validade: list[dict[str, Any]] = []
        try:
            df_venc = self.db.verificar_produtos_vencendo(dias_alerta=7)
            if df_venc is not None and not df_venc.empty:
                for _, r in df_venc.iterrows():
                    venc_date = str(r["data_validade"])
                    alertas_validade.append(
                        {
                            "nome": r["nome"],
                            "quantidade": r["quantidade"],
                            "data_validade": venc_date,
                            "vencido": venc_date < today_str,
                        }
                    )
        except Exception:
            pass

        return {
            "estoque_pizza": {"labels": labels, "sizes": sizes},
            "gastos_barras": {"categorias": cats, "valores": vals},
            "faturamento_hoje": sales_today,
            "qtd_vendas_hoje": count_sales_today,
            "lucro_mes": lucro_mes,
            "faturamento_mes": fat_mes,
            "fiado_pendente": fiado_pend,
            "comparativo_mensal": comp,
            "faturamento_mes_atual": fat_atual,
            "faturamento_mes_anterior": fat_ant,
            "variacao_mensal_pct": variacao_pct,
            "alertas_estoque": alertas_estoque,
            "alertas_validade": alertas_validade,
        }

    def _hoje_iso(self) -> str:
        """Obtém a data ISO atual respeitando o módulo datetime do database (facilita testes determinísticos)."""
        db_mod_dt = getattr(getattr(self.db, "__class__", None), "__module__", None)
        if db_mod_dt:
            import sys
            mod = sys.modules.get(db_mod_dt)
            dt_ref = getattr(mod, "datetime", None)
            if dt_ref is not None and hasattr(dt_ref, "date"):
                return dt_ref.date.today().isoformat()
        return datetime.date.today().isoformat()

    # ------------------------------------------------------------------
    # Consultas de Vendas, Lucro, Ranking e Curva ABC
    # ------------------------------------------------------------------

    def listar_vendas_relatorio(self, periodo: str = "mes") -> list[dict[str, Any]]:
        """Lista vendas do período enriquecidas com o nome do produto."""
        df_v = self.db.listar_vendas(periodo)
        if df_v is None or df_v.empty:
            return []
        df_p = self.db.listar_produtos()
        prod_names = (
            dict(zip(df_p["id"], df_p["nome"]))
            if df_p is not None and not df_p.empty
            else {}
        )
        itens: list[dict[str, Any]] = []
        for _, r in df_v.iterrows():
            itens.append(
                {
                    "id": r.get("id"),
                    "data_venda": str(r.get("data_venda", ""))[:16],
                    "produto_nome": prod_names.get(r.get("produto_id"), "Kit/Outro"),
                    "quantidade": r.get("quantidade"),
                    "valor_total": float(r.get("valor_total", 0) or 0.0),
                    "lucro": float(r.get("lucro", 0) or 0.0),
                    "forma_pagamento": r.get("forma_pagamento", "N/A"),
                    "cliente": r.get("cliente", "N/A"),
                    "status": r.get("status", "N/A"),
                }
            )
        return itens

    def vendas_por_forma_pagamento(self, periodo: str = "mes") -> list[dict[str, Any]]:
        """Retorna resumo de vendas por forma de pagamento."""
        df = self.db.vendas_por_forma_pagamento(periodo)
        if df is None or df.empty:
            return []
        return [
            {
                "forma": r["forma"],
                "total": float(r["total"]),
                "qtd": int(r["qtd"]),
            }
            for _, r in df.iterrows()
        ]

    def dados_lucro_e_ranking(self, dias_grafico: int = 30, limite_top: int = 10) -> dict[str, Any]:
        """Retorna KPIs de lucro, rankings, Curva ABC e série temporal diária (sem figuras)."""
        lucros_periodo: dict[str, dict[str, float]] = {}
        for per in ("hoje", "semana", "mes", "ano"):
            try:
                lucro_v, fat_v = self.db.lucro_por_periodo(per)
                lucros_periodo[per] = {"lucro": float(lucro_v), "faturamento": float(fat_v)}
            except Exception:
                lucros_periodo[per] = {"lucro": 0.0, "faturamento": 0.0}

        df_rank = self.db.ranking_produtos_vendidos("mes", limite_top)
        ranking_vendidos = (
            df_rank.to_dict(orient="records")
            if df_rank is not None and not df_rank.empty
            else []
        )

        df_lt = self.db.ranking_produtos_por_lucro("mes", limite_top)
        ranking_lucro_tamanho = (
            df_lt.to_dict(orient="records")
            if df_lt is not None and not df_lt.empty
            else []
        )

        df_abc = self.db.curva_abc("mes")
        if df_abc is not None and not df_abc.empty:
            abc_itens = df_abc.to_dict(orient="records")
            abc_contagem = {
                cls: int(len(df_abc[df_abc["classe"] == cls]))
                for cls in ("A", "B", "C")
            }
        else:
            abc_itens = []
            abc_contagem = {"A": 0, "B": 0, "C": 0}

        df_dias = self.db.vendas_por_dia(dias_grafico)
        if df_dias is not None and not df_dias.empty:
            serie_diaria = {
                "dias": [str(d) for d in df_dias["dia"].tolist()],
                "faturamento": [float(v) for v in df_dias["faturamento"].tolist()],
                "lucro": [float(v) for v in df_dias["lucro"].tolist()],
            }
        else:
            serie_diaria = {"dias": [], "faturamento": [], "lucro": []}

        return {
            "lucros_periodo": lucros_periodo,
            "ranking_vendidos": ranking_vendidos,
            "ranking_lucro_tamanho": ranking_lucro_tamanho,
            "curva_abc": {"itens": abc_itens, "contagem": abc_contagem},
            "serie_diaria": serie_diaria,
        }

    # ------------------------------------------------------------------
    # Fiados e Cobrança PIX (WhatsApp / Mercado Pago)
    # ------------------------------------------------------------------

    def listar_fiados(
        self, status: str | None = None, cliente_id: int | None = None
    ) -> dict[str, Any]:
        """Lista contas a receber (fiados) e o total pendente geral."""
        status_param = None if status in (None, "", "Todos") else status
        df_f = self.db.listar_fiados(status=status_param, cliente_id=cliente_id)
        itens = (
            df_f.to_dict(orient="records")
            if df_f is not None and not df_f.empty
            else []
        )
        try:
            total_pendente = float(self.db.total_fiado_pendente())
        except Exception:
            total_pendente = 0.0
        return {"total_pendente": total_pendente, "itens": itens}

    def quitar_fiado(self, conta_id: int) -> None:
        """Quita uma conta de fiado pelo ID."""
        self.db.quitar_fiado(int(conta_id))

    def obter_telefone_cliente(self, cliente_nome: str) -> str:
        """Busca o contato cadastrado de um cliente pelo nome."""
        if not cliente_nome:
            return ""
        try:
            df_cli = self.db.listar_clientes()
            if df_cli is not None and not df_cli.empty:
                m_cli = df_cli[df_cli["nome"] == cliente_nome]
                if not m_cli.empty:
                    return str(m_cli.iloc[0].get("contato", "") or "").strip()
        except Exception:
            pass
        return ""

    def gerar_cobranca_fiado_pix(
        self,
        conta_id: int,
        telefone: str | None = None,
        *,
        usar_mercadopago: bool | None = None,
        enfileirar_whatsapp: bool = True,
    ) -> dict[str, Any]:
        """
        Gera a cobrança PIX (dinâmica via Mercado Pago quando configurado/solicitado,
        com fallback seguro para PIX Copia e Cola estático da loja) e opcionalmente
        enfileira a mensagem de cobrança na Outbox WhatsApp.
        """
        df_todos = self.db.listar_fiados(status=None)
        registro: dict[str, Any] | None = None
        if df_todos is not None and not df_todos.empty:
            match = df_todos[df_todos["id"] == int(conta_id)]
            if not match.empty:
                registro = match.iloc[0].to_dict()

        if registro is None:
            raise ValueError(f"Conta de fiado #{conta_id} não encontrada.")

        status_conta = str(registro.get("status", ""))
        if status_conta == "Pago":
            raise ValueError("Esta conta já consta como paga.")

        cli_nome = str(registro.get("cliente_nome") or "Cliente")
        valor_num = float(registro.get("valor") or 0.0)
        dt_venda = str(registro.get("data_venda") or "")
        dt_venc = str(registro.get("data_vencimento") or "N/A")

        contato = (telefone if telefone is not None else self.obter_telefone_cliente(cli_nome)).strip()
        if enfileirar_whatsapp:
            digitos = "".join(ch for ch in contato if ch.isdigit())
            if len(digitos) < 8:
                raise ValueError("Número de telefone inválido ou incompleto.")

        config_nota = self.db.get_config_nota()
        nome_emp = config_nota.get("empresa_nome") or "Nossa Loja"
        chave_pix = (config_nota.get("chave_pix") or "").strip()

        payload_pix = ""
        origem_pix = "nenhum"
        payment_id: str | None = None
        qr_code_base64 = ""

        habilitar_mp = (
            usar_mercadopago
            if usar_mercadopago is not None
            else (self.mp_service is not None)
        )
        if habilitar_mp and self.mp_service is not None and self.mp_service.esta_configurado():
            res_mp = self.mp_service.criar_cobranca_pix(
                valor=valor_num,
                descricao=f"Cobrança Fiado Conta #{conta_id}",
                cliente_nome=cli_nome,
                id_venda=f"fiado-{conta_id}",
            )
            if res_mp.get("sucesso") and res_mp.get("qr_code"):
                payload_pix = str(res_mp["qr_code"])
                payment_id = res_mp.get("payment_id")
                qr_code_base64 = str(res_mp.get("qr_code_base64") or "")
                origem_pix = "mercadopago"

        msg_cobranca = (
            f"Olá, *{cli_nome}*! Tudo bem? 😊\n\n"
            f"Passando para lembrar do lançamento em aberto na *{nome_emp}*:\n"
            f"• *Referência:* Conta #{conta_id} (Data: {dt_venda})\n"
            f"• *Vencimento:* {dt_venc}\n"
            f"• *Valor:* R$ {valor_num:.2f}\n"
        )

        if payload_pix and origem_pix == "mercadopago":
            if chave_pix:
                msg_cobranca += f"\n💠 *Chave PIX:* {chave_pix}\n"
            msg_cobranca += f"\n📋 *PIX Copia e Cola:*\n{payload_pix}\n"
        elif chave_pix:
            try:
                payload_pix = gerar_payload_pix(
                    chave=chave_pix,
                    valor=valor_num,
                    nome_recebedor=nome_emp,
                    cidade_recebedor="BRASIL",
                )
                origem_pix = "chave_estatica"
                msg_cobranca += (
                    f"\n💠 *Chave PIX:* {chave_pix}\n"
                    f"📋 *PIX Copia e Cola:*\n{payload_pix}\n"
                )
            except Exception:
                origem_pix = "chave_estatica_sem_emv"
                msg_cobranca += f"\n💠 *Chave PIX:* {chave_pix}\n"

        msg_cobranca += (
            "\nQualquer dúvida ou se já tiver realizado o pagamento, "
            "é só nos responder por aqui. Muito obrigado!"
        )

        enfileirado = False
        outbox_info = ""
        if enfileirar_whatsapp and self.outbox_service is not None:
            _, item_id = self.outbox_service.enfileirar(
                "whatsapp",
                {
                    "telefone": contato,
                    "mensagem": msg_cobranca,
                    "metadata": {"origem": "cobranca_fiado"},
                },
            )
            enfileirado = True
            outbox_info = f"Enfileirado na Outbox (ID #{item_id})"

        return {
            "conta_id": int(conta_id),
            "cliente_nome": cli_nome,
            "telefone": contato,
            "valor": valor_num,
            "origem_pix": origem_pix,
            "payload_pix": payload_pix,
            "payment_id": payment_id,
            "qr_code_base64": qr_code_base64,
            "mensagem": msg_cobranca,
            "enfileirado": enfileirado,
            "outbox_info": outbox_info,
        }

    # ------------------------------------------------------------------
    # Auditoria SHA-256, Histórico e Pacote do Contador
    # ------------------------------------------------------------------

    def verificar_auditoria(self) -> dict[str, Any]:
        """Verifica a integridade da cadeia SHA-256 da tabela historico."""
        integro, ids_adulterados = self.db.verificar_integridade_auditoria()
        return {
            "integro": bool(integro),
            "ids_adulterados": list(ids_adulterados),
        }

    def listar_historico(
        self, periodo: str = "Histórico Completo", tipo: str = "Tudo"
    ) -> list[dict[str, Any]]:
        """Consulta e filtra registros da trilha historico preservando a semântica atual."""
        query = "SELECT * FROM historico"
        params: list[Any] = []
        conditions: list[str] = []

        today = datetime.date.fromisoformat(self._hoje_iso())
        if periodo == "Hoje":
            conditions.append("data_hora LIKE ?")
            params.append(f"{today.isoformat()}%")
        elif periodo == "Últimos 7 dias":
            limit_date = today - datetime.timedelta(days=7)
            conditions.append("data_hora >= ?")
            params.append(limit_date.isoformat())
        elif periodo == "Últimos 30 dias":
            limit_date = today - datetime.timedelta(days=30)
            conditions.append("data_hora >= ?")
            params.append(limit_date.isoformat())

        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY id DESC"

        with self.db._lock:
            df = pd.read_sql_query(query, self.db.conn, params=params)
        if df is None or df.empty:
            return []

        registros: list[dict[str, Any]] = []
        for _, row in df.iterrows():
            if tipo != "Tudo":
                matches = False
                acao_lower = str(row["acao"]).lower()
                if tipo == "Venda" and ("venda" in acao_lower or "saída" in acao_lower):
                    matches = True
                elif tipo == "Estoque" and (
                    "produto" in acao_lower or "estoque" in acao_lower or "kit" in acao_lower
                ):
                    matches = True
                elif tipo == "Financeiro" and (
                    "gasto" in acao_lower or "saldo" in acao_lower or "pagamento" in acao_lower
                ):
                    matches = True
                elif tipo == "Sistema" and ("login" in acao_lower or "config" in acao_lower):
                    matches = True
                if not matches:
                    continue

            registros.append(
                {
                    "id": row["id"],
                    "data_hora": row["data_hora"],
                    "acao": row["acao"],
                    "detalhe": row["detalhe"],
                }
            )
        return registros

    def exportar_historico_csv(
        self,
        destino_csv_path: str,
        periodo: str = "Histórico Completo",
        tipo: str = "Tudo",
    ) -> int:
        """Exporta para CSV apenas os registros do histórico correspondentes aos filtros ativos."""
        registros = self.listar_historico(periodo=periodo, tipo=tipo)
        df = pd.DataFrame(registros, columns=["id", "data_hora", "acao", "detalhe"])
        df.to_csv(destino_csv_path, index=False)
        return len(registros)

    def gerar_pacote_contador(
        self, mes_ano: str | None = None, destino_zip_path: str | None = None, loja_id: int | None = None
    ) -> tuple[bool, dict[str, Any] | str]:
        """Delega ao Database.exportar_pacote_contador (com ``loja_id`` filtra a loja; pedido B4)."""
        return self.db.exportar_pacote_contador(
            mes_ano=mes_ano, destino_zip_path=destino_zip_path, loja_id=loja_id
        )


# ======================================================================================
# SPA (Marco 4, Frente B): tela RELATÓRIO. Sem estado em self (só ``db``), loja sempre da sessão,
# dinheiro como texto decimal e nenhuma rede. As consultas do Database que ignoram ``loja_id``
# (lucro_por_periodo, rankings, curva ABC, vendas_por_dia, comparativo, estoque mínimo) são
# refeitas aqui com SQL filtrado pela loja; fiados e histórico têm loja_id (migração v13, F8a)
# e filtram pela loja da sessão; clientes continua global (decisão L6, pedido B3).
# ======================================================================================

PERIODOS_VENDAS = ("hoje", "semana", "mes", "ano", "todos")
PERIODOS_HISTORICO = ("Histórico Completo", "Hoje", "Últimos 7 dias", "Últimos 30 dias")
TIPOS_HISTORICO = ("Tudo", "Venda", "Estoque", "Financeiro", "Sistema")
STATUS_FIADO = ("Pendente", "Pago", "Todos")
LIMITE_LINHAS = 500
_FILTRO_LOJA = "(loja_id = ? OR loja_id IS NULL)"
_NAO_CANCELADA = "status != 'Cancelada'"


def _inicio(periodo: str) -> str | None:
    """Primeiro dia (ISO) do período; ``None`` para "todos". Semana começa na segunda."""
    hoje = datetime.date.today()
    if periodo == "hoje":
        return hoje.isoformat()
    if periodo == "semana":
        return (hoje - datetime.timedelta(days=hoje.weekday())).isoformat()
    if periodo == "mes":
        return hoje.replace(day=1).isoformat()
    if periodo == "ano":
        return hoje.replace(month=1, day=1).isoformat()
    return None


def _periodo_vendas(periodo: Any) -> str:
    per = str(periodo or "mes").strip()
    if per not in PERIODOS_VENDAS:
        raise ValueError("Período inválido (hoje, semana, mes, ano ou todos).")
    return per


def _celula_csv(valor: Any) -> str:
    """Neutraliza fórmulas de planilha (=, +, -, @) em textos que vieram do usuário."""
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto


def arquivo_inedito(pasta: str, base: str, extensao: str) -> str:
    """Caminho de um arquivo que ainda não existe em ``pasta`` (acrescenta _2, _3... se preciso)."""
    if not os.path.isdir(pasta):
        raise ValueError("A pasta de destino não está disponível. Escolha a pasta de novo.")
    n = 1
    while True:
        nome = f"{base}{'' if n == 1 else f'_{n}'}.{extensao}"
        caminho = os.path.join(pasta, nome)
        if not os.path.exists(caminho):
            return caminho
        n += 1


class RelatorioTelaService:
    def __init__(self, db: Any):
        self.db = db

    def _linhas(self, sql: str, params: tuple = ()) -> list[tuple]:
        with self.db._lock:
            return self.db.conn.execute(sql, params).fetchall()

    # ------------------------------------------------------------------ Dashboard
    def dashboard(self, loja_id: int) -> dict[str, Any]:
        loja = int(loja_id)
        hoje = RelatorioService(self.db).dados_dashboard(loja_id=loja)  # só para o faturamento de hoje (vendas + serviços)
        inicio_mes = _inicio("mes") or ""
        atual = datetime.date.fromisoformat(inicio_mes)
        anterior = (atual - datetime.timedelta(days=1)).replace(day=1)
        lin = self._linhas(
            f"SELECT COALESCE(SUM(valor_total), 0), COALESCE(SUM(lucro), 0) FROM vendas WHERE {_NAO_CANCELADA} AND data_venda >= ? AND {_FILTRO_LOJA}",
            (inicio_mes, loja),
        )[0]
        fat_mes, lucro_mes = Decimal(str(lin[0])), Decimal(str(lin[1]))
        fat_ant = Decimal(
            str(
                self._linhas(
                    f"SELECT COALESCE(SUM(valor_total), 0) FROM vendas WHERE {_NAO_CANCELADA} AND data_venda >= ? AND data_venda < ? AND {_FILTRO_LOJA}",
                    (anterior.isoformat(), inicio_mes, loja),
                )[0][0]
            )
        )
        variacao = ((fat_mes - fat_ant) / fat_ant * 100) if fat_ant > 0 else Decimal("0")
        fiado = self._linhas(
            "SELECT COALESCE(SUM(valor), 0) FROM contas_receber WHERE status = 'Pendente' AND loja_id = ?", (loja,)
        )[0][0]
        estoque = self._linhas(
            f"SELECT nome, quantidade, COALESCE(estoque_minimo, 0) FROM produtos WHERE quantidade <= estoque_minimo AND quantidade >= 0 AND {_FILTRO_LOJA} ORDER BY quantidade ASC LIMIT 50",
            (loja,),
        )
        limite = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
        validade = self._linhas(
            f"SELECT nome, quantidade, data_validade FROM produtos WHERE data_validade IS NOT NULL AND data_validade != '' AND data_validade <= ? AND {_FILTRO_LOJA} ORDER BY data_validade ASC LIMIT 50",
            (limite, loja),
        )
        hoje_iso = datetime.date.today().isoformat()
        return {
            "faturamento_hoje": dinheiro(hoje.get("faturamento_hoje")),
            "qtd_vendas_hoje": int(hoje.get("qtd_vendas_hoje") or 0),
            "lucro_mes": dinheiro(lucro_mes),
            "faturamento_mes": dinheiro(fat_mes),
            "faturamento_mes_anterior": dinheiro(fat_ant),
            "variacao_mensal_pct": dinheiro(variacao),
            "fiado_pendente": dinheiro(fiado),
            "previsao_gastos": self._previsao_gastos(loja),
            "alertas_estoque": [{"nome": str(n), "quantidade": int(q or 0), "estoque_minimo": int(m or 0)} for n, q, m in estoque],
            "alertas_validade": [
                {"nome": str(n), "quantidade": int(q or 0), "data_validade": str(v)[:10], "vencido": str(v)[:10] < hoje_iso}
                for n, q, v in validade
            ],
        }

    def _previsao_gastos(self, loja: int) -> dict[str, Any]:
        """Média dos gastos mensais da loja nos últimos 3 meses fechados (offline e por loja, sem treinar IA)."""
        primeiro = datetime.date.today().replace(day=1)
        inicio = (primeiro - datetime.timedelta(days=90)).replace(day=1)
        meses = self._linhas(
            f"SELECT substr(data, 1, 7), SUM(valor) FROM gastos WHERE data >= ? AND data < ? AND {_FILTRO_LOJA} GROUP BY 1",
            (inicio.isoformat(), primeiro.isoformat(), loja),
        )
        if not meses:
            return {"valor": "0.00", "detalhes": "Dados insuficientes para previsão."}
        media = sum((Decimal(str(v or 0)) for _, v in meses), Decimal("0")) / len(meses)
        return {"valor": dinheiro(media), "detalhes": f"Média dos últimos {len(meses)} mês(es) com gastos."}

    # ------------------------------------------------------------------ Vendas
    def vendas(self, periodo: Any, loja_id: int) -> dict[str, Any]:
        per = _periodo_vendas(periodo)
        loja = int(loja_id)
        inicio = _inicio(per)
        base = f"(v.loja_id = ? OR v.loja_id IS NULL){' AND v.data_venda >= ?' if inicio else ''}"
        filtro = f"v.status != 'Cancelada' AND {base}"  # totais/KPIs seguem sem canceladas
        params: tuple = (loja, inicio) if inicio else (loja,)
        # A lista inclui as canceladas (coluna Status = "Cancelada"), como o legado.
        lin = self._linhas(
            f"""SELECT v.id, v.data_venda, COALESCE(p.nome, 'Kit/Outro'), v.quantidade, v.valor_total, COALESCE(v.lucro, 0),
                       COALESCE(v.forma_pagamento, 'N/A'), COALESCE(v.cliente, 'N/A'), COALESCE(v.status, 'N/A'), COALESCE(v.transacao_id, '')
                FROM vendas v LEFT JOIN produtos p ON v.produto_id = p.id
                WHERE {base} ORDER BY v.data_venda DESC, v.id DESC LIMIT ?""",
            params + (LIMITE_LINHAS + 1,),
        )
        tot = self._linhas(
            f"SELECT COALESCE(SUM(v.valor_total), 0), COALESCE(SUM(v.lucro), 0), COUNT(DISTINCT COALESCE(NULLIF(v.transacao_id, ''), 'id:' || v.id)) FROM vendas v WHERE {filtro}",
            params,
        )[0]
        inicio_mes = _inicio("mes") or ""
        formas = self._linhas(
            f"""SELECT COALESCE(forma_pagamento, 'Dinheiro'), SUM(valor_total),
                       COUNT(DISTINCT COALESCE(NULLIF(transacao_id, ''), 'id:' || id))
                FROM vendas WHERE {_NAO_CANCELADA} AND data_venda >= ? AND {_FILTRO_LOJA}
                GROUP BY 1 ORDER BY 2 DESC""",
            (inicio_mes, loja),
        )
        return {
            "periodo": per,
            "itens": [
                {
                    "id": int(i), "data_venda": str(d or "")[:16], "produto_nome": str(n), "quantidade": q,
                    "valor_total": dinheiro(vt), "lucro": dinheiro(lu), "forma_pagamento": str(fp), "cliente": str(cl),
                    "status": str(st), "transacao_id": str(tx), "cancelavel": str(st) == "Concluída" and bool(tx),
                }
                for i, d, n, q, vt, lu, fp, cl, st, tx in lin[:LIMITE_LINHAS]
            ],
            "truncado": len(lin) > LIMITE_LINHAS,
            "total_valor": dinheiro(tot[0]),
            "total_lucro": dinheiro(tot[1]),
            "qtd_vendas": int(tot[2] or 0),
            "formas_pagamento_mes": [{"forma": str(f), "total": dinheiro(t), "qtd": int(q or 0)} for f, t, q in formas],
        }

    # ------------------------------------------------------------------ Lucro e ranking
    def lucro_ranking(self, loja_id: int) -> dict[str, Any]:
        loja = int(loja_id)
        lucros: dict[str, dict[str, str]] = {}
        for per in ("hoje", "semana", "mes", "ano"):
            lin = self._linhas(
                f"SELECT COALESCE(SUM(lucro), 0), COALESCE(SUM(valor_total), 0) FROM vendas WHERE {_NAO_CANCELADA} AND data_venda >= ? AND {_FILTRO_LOJA}",
                (_inicio(per), loja),
            )[0]
            lucros[per] = {"lucro": dinheiro(lin[0]), "faturamento": dinheiro(lin[1])}
        mes = _inicio("mes") or ""
        base = "FROM vendas v LEFT JOIN produtos p ON v.produto_id = p.id"
        vendidos = self._linhas(
            f"""SELECT COALESCE(p.nome, 'Kit/Outro'), SUM(v.quantidade), SUM(v.valor_total), SUM(v.lucro) {base}
                WHERE v.status != 'Cancelada' AND v.data_venda >= ? AND (v.loja_id = ? OR v.loja_id IS NULL)
                GROUP BY v.produto_id ORDER BY 2 DESC LIMIT 10""",
            (mes, loja),
        )
        por_lucro = self._linhas(
            f"""SELECT COALESCE(p.nome, 'Kit/Outro'), COALESCE(p.tamanho, ''), SUM(v.quantidade), SUM(v.valor_total), SUM(v.lucro) {base}
                WHERE v.status = 'Concluída' AND v.data_venda >= ? AND (v.loja_id = ? OR v.loja_id IS NULL)
                GROUP BY v.produto_id ORDER BY 5 DESC LIMIT 10""",
            (mes, loja),
        )
        abc_lin = self._linhas(
            f"""SELECT COALESCE(p.nome, 'Kit/Outro'), SUM(v.quantidade), SUM(v.valor_total), SUM(v.lucro) {base}
                WHERE v.status != 'Cancelada' AND v.data_venda >= ? AND (v.loja_id = ? OR v.loja_id IS NULL)
                GROUP BY v.produto_id ORDER BY 3 DESC""",
            (mes, loja),
        )
        total_fat = sum((Decimal(str(r[2] or 0)) for r in abc_lin), Decimal("0"))
        abc: list[dict[str, Any]] = []
        acum = Decimal("0")
        contagem = {"A": 0, "B": 0, "C": 0}
        for nome, qtd, fat, lucro in abc_lin:
            pct = (Decimal(str(fat or 0)) / total_fat * 100).quantize(Decimal("0.01")) if total_fat > 0 else Decimal("0")
            acum += pct
            # mesmas faixas do Database.curva_abc: A até 80%, B até 95%, C acima (tudo C sem faturamento)
            classe = ("A" if acum <= 80 else "B" if acum <= 95 else "C") if total_fat > 0 else "C"
            contagem[classe] += 1
            abc.append({"nome": str(nome), "quantidade": qtd, "faturamento": dinheiro(fat), "lucro": dinheiro(lucro), "pct": dinheiro(pct), "pct_acum": dinheiro(acum), "classe": classe})
        inicio_serie = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
        serie = self._linhas(
            f"SELECT DATE(data_venda), COALESCE(SUM(valor_total), 0), COALESCE(SUM(lucro), 0) FROM vendas WHERE {_NAO_CANCELADA} AND data_venda >= ? AND {_FILTRO_LOJA} GROUP BY 1 ORDER BY 1",
            (inicio_serie, loja),
        )
        return {
            "lucros_periodo": lucros,
            "ranking_vendidos": [{"nome": str(n), "quantidade": q, "faturamento": dinheiro(f), "lucro": dinheiro(lu)} for n, q, f, lu in vendidos],
            "ranking_lucro": [{"nome": str(n), "tamanho": str(t), "quantidade": q, "faturamento": dinheiro(f), "lucro": dinheiro(lu)} for n, t, q, f, lu in por_lucro],
            "curva_abc": {"itens": abc, "contagem": contagem},
            "serie_diaria": [{"dia": str(d), "faturamento": dinheiro(f), "lucro": dinheiro(lu)} for d, f, lu in serie],
        }

    # ------------------------------------------------------------------ Fiados
    def fiados(self, status: Any, loja_id: int) -> dict[str, Any]:
        st = str(status or "Pendente").strip()
        if st not in STATUS_FIADO:
            raise ValueError("Status inválido (Pendente, Pago ou Todos).")
        loja = int(loja_id)
        filtro, params = (" WHERE cr.loja_id = ?", (loja,)) if st == "Todos" else (" WHERE cr.loja_id = ? AND cr.status = ?", (loja, st))
        lin = self._linhas(
            f"""SELECT cr.id, COALESCE(c.nome, 'Cliente'), COALESCE(c.contato, ''), cr.valor, cr.data_venda, COALESCE(cr.data_vencimento, ''), cr.status
                FROM contas_receber cr LEFT JOIN clientes c ON cr.cliente_id = c.id{filtro} ORDER BY cr.id DESC LIMIT ?""",
            params + (LIMITE_LINHAS + 1,),
        )
        pendente = self._linhas(
            "SELECT COALESCE(SUM(valor), 0) FROM contas_receber WHERE status = 'Pendente' AND loja_id = ?", (loja,)
        )[0][0]
        return {
            "status": st,
            "total_pendente": dinheiro(pendente),
            "itens": [
                {"id": int(i), "cliente": str(c), "telefone": str(t or "").strip(), "valor": dinheiro(v), "data_venda": str(dv or "")[:10], "vencimento": str(dvc)[:10], "status": str(s)}
                for i, c, t, v, dv, dvc, s in lin[:LIMITE_LINHAS]
            ],
            "truncado": len(lin) > LIMITE_LINHAS,
        }

    def _conta(self, conta_id: Any, loja_id: int) -> tuple:
        if isinstance(conta_id, (bool, float)) or not str(conta_id or "").strip().isdigit():
            raise ValueError("Selecione uma conta.")
        lin = self._linhas(
            "SELECT cr.id, COALESCE(c.nome, 'Cliente'), COALESCE(c.contato, ''), cr.status FROM contas_receber cr LEFT JOIN clientes c ON cr.cliente_id = c.id WHERE cr.id = ? AND cr.loja_id = ?",
            (int(str(conta_id).strip()), int(loja_id)),
        )
        if not lin:
            raise ValueError("Conta não encontrada.")
        return lin[0]

    def quitar_fiado(self, conta_id: Any, loja_id: int) -> dict[str, Any]:
        conta = self._conta(conta_id, loja_id)
        if str(conta[3]) == "Pago":
            raise ValueError("Esta conta já consta como paga.")
        self.db.quitar_fiado(int(conta[0]))
        return {"mensagem": "Conta quitada!", "conta_id": int(conta[0])}

    def cobranca_fiado(self, conta_id: Any, telefone: Any, loja_id: int) -> dict[str, Any]:
        """Só monta o texto (e o PIX copia e cola da chave da loja); o envio por WhatsApp não acontece aqui."""
        conta = self._conta(conta_id, loja_id)
        if str(conta[3]) == "Pago":
            raise ValueError("Esta conta já consta como paga.")
        digitos = "".join(ch for ch in str(telefone or conta[2] or "") if ch.isdigit())
        if not digitos:
            raise ValueError(f"Cliente '{conta[1]}' não possui telefone cadastrado.\nDigite o WhatsApp com DDD (ex: 11999999999):")
        if len(digitos) < 8:
            raise ValueError("Número de telefone inválido ou incompleto.")
        res = RelatorioService(self.db).gerar_cobranca_fiado_pix(
            int(conta[0]), digitos, usar_mercadopago=False, enfileirar_whatsapp=False
        )
        return {
            "conta_id": int(conta[0]),
            "cliente": str(res["cliente_nome"]),
            "telefone": digitos,
            "telefone_whatsapp": digitos if digitos.startswith("55") or len(digitos) > 11 else "55" + digitos,
            "valor": dinheiro(res["valor"]),
            "mensagem": str(res["mensagem"]),
            "payload_pix": str(res["payload_pix"] or ""),
            "origem_pix": str(res["origem_pix"]),
        }

    # ------------------------------------------------------------------ Histórico e arquivos
    def historico(self, periodo: Any, tipo: Any, loja_id: int, limite: int | None = LIMITE_LINHAS) -> dict[str, Any]:
        per = str(periodo or "Histórico Completo").strip()
        tp = str(tipo or "Tudo").strip()
        if per not in PERIODOS_HISTORICO:
            raise ValueError("Período inválido.")
        if tp not in TIPOS_HISTORICO:
            raise ValueError("Tipo inválido.")
        hoje = datetime.date.today()
        filtro, params = " WHERE loja_id = ?", (int(loja_id),)
        if per == "Hoje":
            filtro, params = filtro + " AND data_hora LIKE ?", params + (f"{hoje.isoformat()}%",)
        elif per in ("Últimos 7 dias", "Últimos 30 dias"):
            dias = 7 if per == "Últimos 7 dias" else 30
            filtro, params = filtro + " AND data_hora >= ?", params + ((hoje - datetime.timedelta(days=dias)).isoformat(),)
        palavras = {
            "Venda": ("venda", "saída"),
            "Estoque": ("produto", "estoque", "kit"),
            "Financeiro": ("gasto", "saldo", "pagamento"),
            "Sistema": ("login", "config"),
        }.get(tp)
        itens = []
        for i, dh, acao, det in self._linhas(f"SELECT id, data_hora, acao, COALESCE(detalhe, '') FROM historico{filtro} ORDER BY id DESC", params):
            if palavras and not any(p in str(acao).lower() for p in palavras):
                continue
            itens.append({"id": int(i), "data_hora": str(dh or ""), "acao": str(acao), "detalhe": str(det)})
        total = len(itens)
        return {"periodo": per, "tipo": tp, "total": total, "truncado": limite is not None and total > limite, "itens": itens if limite is None else itens[:limite]}

    def exportar_historico(self, periodo: Any, tipo: Any, pasta: str, loja_id: int) -> dict[str, Any]:
        dados = self.historico(periodo, tipo, loja_id, limite=None)
        caminho = arquivo_inedito(pasta, "historico_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"), "csv")
        with open(caminho, "x", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";", lineterminator="\r\n")
            w.writerow(["id", "data_hora", "acao", "detalhe"])
            for r in dados["itens"]:
                w.writerow([r["id"], r["data_hora"], _celula_csv(r["acao"]), _celula_csv(r["detalhe"])])
        return {"arquivo": os.path.basename(caminho), "linhas": dados["total"], "mensagem": "Relatório exportado!"}

    def pacote_contador(self, competencia: Any, pasta: str, loja_id: int | None = None) -> dict[str, Any]:
        comp = str(competencia or "").strip() or datetime.date.today().strftime("%Y-%m")
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", comp):
            raise ValueError("Competência inválida. Use AAAA-MM (ex: 2026-03).")
        caminho = arquivo_inedito(pasta, f"pacote_contador_{comp}", "zip")
        ok, res = RelatorioService(self.db).gerar_pacote_contador(mes_ano=comp, destino_zip_path=caminho, loja_id=loja_id)
        if not ok or not isinstance(res, dict):
            raise ValueError(str(res) or "Não foi possível gerar o pacote do contador.")
        return {
            "arquivo": os.path.basename(caminho),
            "competencia": comp,
            "qtd_vendas": int(res.get("qtd_vendas") or 0),
            "qtd_entradas": int(res.get("qtd_entradas") or 0),
            "qtd_gastos": int(res.get("qtd_gastos") or 0),
            "qtd_xmls": int(res.get("qtd_xmls") or 0),
            "mensagem": "Arquivo ZIP gerado com sucesso.",
        }
