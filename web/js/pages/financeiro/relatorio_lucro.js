// Aba "Lucro & Ranking": lucro por período, top 10 (quantidade e lucro), curva ABC e faturamento diário (30 dias).
import { h } from "../../dom.js";
import { call } from "../../bridge-client.js";
import { lineChart } from "../../charts.js";
import { formatBRL } from "../../money.js";
import { estadoVazio, falhaCarregar, formatarData, tabela } from "./comum.js";

const PERIODOS = [["hoje", "Hoje"], ["semana", "Semana"], ["mes", "Mês"], ["ano", "Ano"]];
const pct = (v) => `${Number(v).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 2 })}%`;

function cartaoTabela(titulo, colunas, linhas, vazio) {
  return h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, titulo), linhas.length ? tabela(colunas, linhas, { caption: titulo }) : estadoVazio(vazio, "Sem dados neste período."));
}

export async function painelLucro(painel, ctx) {
  const res = await call("relatorio_lucro_ranking");
  if (!ctx.ativo()) return;
  if (!res.ok) return falhaCarregar(painel, res, "Não foi possível carregar o lucro e o ranking.");
  const d = res.data;
  const posicao = (lista) => lista.map((r, i) => ({ ...r, pos: i + 1 }));
  painel.append(
    h(
      "div",
      { class: "pg-financeiro-grid-4" },
      PERIODOS.map(([id, nome]) =>
        h(
          "section",
          { class: "card glass-content kpi", id: `pgf-rel-lucro-${id}` },
          h("div", { class: "card-title" }, `Lucro ${nome}`),
          h("div", { class: "kpi-valor tabular-nums" }, formatBRL(d.lucros_periodo[id].lucro)),
          h("div", { class: "page-sub" }, `Faturamento: ${formatBRL(d.lucros_periodo[id].faturamento)}`)
        )
      )
    ),
    cartaoTabela(
      "Top 10 Produtos Mais Vendidos (Mês)",
      [["#", (r) => String(r.pos), true], ["Produto", (r) => r.nome], ["Qtd", (r) => String(r.quantidade), true], ["Faturamento", (r) => formatBRL(r.faturamento), true], ["Lucro", (r) => formatBRL(r.lucro), true]],
      posicao(d.ranking_vendidos),
      "Sem vendas no mês"
    ),
    cartaoTabela(
      "Top 10 Lucro por Produto / Tamanho (Mês)",
      [["#", (r) => String(r.pos), true], ["Produto", (r) => r.nome], ["Tamanho", (r) => r.tamanho || "—"], ["Qtd", (r) => String(r.quantidade), true], ["Faturamento", (r) => formatBRL(r.faturamento), true], ["Lucro", (r) => formatBRL(r.lucro), true]],
      posicao(d.ranking_lucro),
      "Sem vendas no mês"
    ),
    h(
      "section",
      { class: "card glass-content stack" },
      h("div", { class: "card-title" }, "Curva ABC (Pareto) — Mês"),
      h("p", { class: "page-sub", id: "pgf-rel-abc-resumo" }, `Classe A: ${d.curva_abc.contagem.A} · Classe B: ${d.curva_abc.contagem.B} · Classe C: ${d.curva_abc.contagem.C}`),
      d.curva_abc.itens.length
        ? tabela(
            [
              ["Produto", (r) => r.nome],
              ["Faturamento", (r) => formatBRL(r.faturamento), true],
              ["%", (r) => pct(r.pct), true],
              ["% acum.", (r) => pct(r.pct_acum), true],
              ["Classe", (r) => h("span", { class: `badge pg-financeiro-abc-${r.classe.toLowerCase()}` }, r.classe)],
            ],
            d.curva_abc.itens,
            { caption: "Curva ABC do mês" }
          )
        : estadoVazio("Sem vendas no mês", "A curva ABC precisa de vendas no período.")
    )
  );
  const host = h("div", {});
  painel.append(
    h(
      "section",
      { class: "card glass-content stack" },
      h("div", { class: "card-title" }, "Faturamento Diário (Últimos 30 dias)"),
      d.serie_diaria.length ? host : estadoVazio("Sem vendas", "Nenhuma venda nos últimos 30 dias.")
    )
  );
  if (d.serie_diaria.length) {
    ctx.graficos.push(
      lineChart(host, {
        altura: 220,
        rotulo: "Faturamento e lucro diários dos últimos 30 dias",
        rotulos: d.serie_diaria.map((s) => formatarData(s.dia).slice(0, 5)),
        rotulosLongos: d.serie_diaria.map((s) => formatarData(s.dia)),
        series: [
          { nome: "Faturamento", valores: d.serie_diaria.map((s) => Number(s.faturamento)), cor: "--chart-1" },
          { nome: "Lucro", valores: d.serie_diaria.map((s) => Number(s.lucro)), cor: "--chart-2" },
        ],
      })
    );
  }
}
