// Aba "Dashboard & IA": KPIs, previsão de gastos, alertas de estoque/validade e pacote do contador (ZIP).
import { h, toast } from "../../dom.js";
import { call } from "../../bridge-client.js";
import { formatBRL } from "../../money.js";
import { estadoVazio, escolherPasta, falhaCarregar, formatarData, hojeISO } from "./comum.js";

function kpi(titulo, valor, extra, id) {
  return h(
    "section",
    { class: "card glass-content kpi" },
    h("div", { class: "card-title" }, titulo),
    h("div", { class: "kpi-valor tabular-nums", id }, valor),
    extra ? h("div", { class: "page-sub" }, extra) : null
  );
}

function listaAlertas(titulo, itens, linha, vazio) {
  return h(
    "section",
    { class: "card glass-content stack" },
    h("div", { class: "card-title" }, titulo),
    itens.length ? h("ul", { class: "pg-financeiro-alertas" }, itens.map((i) => h("li", {}, linha(i)))) : estadoVazio(vazio, "Nada a fazer por aqui.")
  );
}

export async function painelDashboard(painel, ctx) {
  const res = await call("relatorio_dashboard");
  if (!ctx.ativo()) return;
  if (!res.ok) return falhaCarregar(painel, res, "Não foi possível carregar o dashboard.");
  const d = res.data;
  const variacao = Number(d.variacao_mensal_pct);
  painel.append(
    h(
      "div",
      { class: "grid-3" },
      kpi("Faturamento Hoje", formatBRL(d.faturamento_hoje), `${d.qtd_vendas_hoje} venda(s)`, "pgf-rel-fat-hoje"),
      kpi("Previsão Gastos (Próx. Mês)", formatBRL(d.previsao_gastos.valor), d.previsao_gastos.detalhes, "pgf-rel-previsao"),
      kpi("Lucro do Mês", formatBRL(d.lucro_mes), `Faturamento: ${formatBRL(d.faturamento_mes)}`, "pgf-rel-lucro-mes"),
      kpi("Fiados Pendentes", formatBRL(d.fiado_pendente), "Todas as lojas", "pgf-rel-fiado"),
      kpi(
        "Mês Atual vs Anterior",
        formatBRL(d.faturamento_mes),
        `Anterior: ${formatBRL(d.faturamento_mes_anterior)} (${variacao >= 0 ? "+" : ""}${variacao.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%)`,
        "pgf-rel-comparativo"
      )
    ),
    h(
      "div",
      { class: "grid-2" },
      listaAlertas("Estoque baixo", d.alertas_estoque, (i) => `${i.nome}: ${i.quantidade} un. (mínimo ${i.estoque_minimo})`, "Estoque em dia"),
      listaAlertas(
        "Validade próxima (7 dias)",
        d.alertas_validade,
        (i) => [i.nome, ` · ${i.quantidade} un. · `, h("span", { class: i.vencido ? "badge pg-financeiro-badge-perigo" : "badge badge-warning" }, i.vencido ? `Vencido em ${formatarData(i.data_validade)}` : `Vence em ${formatarData(i.data_validade)}`)],
        "Nenhum produto vencendo"
      )
    ),
    cartaoContador()
  );
}

function cartaoContador() {
  const status = h("p", { class: "page-sub", id: "pgf-rel-contador-status", role: "status", "aria-live": "polite" }, "");
  const inpComp = h("input", { class: "input", id: "pgf-rel-competencia", type: "text", maxlength: "7", placeholder: "AAAA-MM", value: hojeISO().slice(0, 7), autocomplete: "off" });
  const btn = h("button", { class: "btn btn-primary", type: "button", id: "pgf-rel-contador-gerar" }, "Gerar Pacote Mensal do Contador (ZIP)");
  btn.addEventListener("click", async () => {
    const pasta = await escolherPasta();
    if (!pasta) return;
    btn.disabled = true;
    status.textContent = "Gerando o pacote do contador...";
    const res = await call("relatorio_pacote_contador", pasta.id, inpComp.value.trim());
    btn.disabled = false;
    if (!res.ok) {
      status.textContent = "";
      toast(res.error?.message || "Não foi possível gerar o pacote do contador.", "danger");
      return;
    }
    const d = res.data;
    status.textContent = `Pacote gerado: ${d.arquivo} (pasta ${pasta.nome}) · Competência ${d.competencia} · Vendas: ${d.qtd_vendas} · Entradas: ${d.qtd_entradas} · Gastos: ${d.qtd_gastos} · XMLs NF-e: ${d.qtd_xmls}`;
    toast("Pacote do Contador Gerado", "success");
  });
  return h(
    "section",
    { class: "card glass-content stack" },
    h("div", { class: "card-title" }, "Pacote do contador"),
    h("div", { class: "field pg-financeiro-competencia" }, h("label", { for: "pgf-rel-competencia" }, "Competência (AAAA-MM)"), inpComp),
    h("div", {}, btn),
    status
  );
}
