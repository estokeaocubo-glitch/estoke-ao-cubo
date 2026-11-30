// DRE (topbar "t:dre"): demonstrativo por período, fluxo de caixa futuro (30/60/90) e comissões.
import { h, clear } from "../../dom.js";
import { call, on } from "../../bridge-client.js";
import { lineChart } from "../../charts.js";
import { formatBRL } from "../../money.js";
import { abas, cabecalho, estadoVazio, falhaCarregar, formatarData } from "./comum.js";

const PERIODOS_DRE = [["mes", "Mês Atual"], ["trimestre", "Trimestre"], ["ano", "Ano"]];
const PERIODOS_COM = [["semana", "Semana"], ["mes", "Mês"], ["ano", "Ano"]];
const HORIZONTES = [["30", "30 dias"], ["60", "60 dias"], ["90", "90 dias"]];
const ROTULO_PERIODO = { mes: "Mês Atual", trimestre: "Trimestre Atual", ano: "Ano Atual" };

let tela = null; // { root, aba, dre, fluxo, com, per:{dre,fluxo,com}, graficos[] }

export function renderDre(content) {
  const root = h("div", { class: "page pg-financeiro-pagina" });
  clear(content);
  content.append(root);
  tela = { root, aba: "dre", per: { dre: "mes", fluxo: "90", com: "mes" }, graficos: [], off: null };
  // Recarrega a aba aberta quando outra tela altera dados financeiros.
  tela.off = on("financeiro_changed", () => {
    if (tela && tela.root.isConnected) carregar();
  });
  return carregar();
}

export function desmontarDre() {
  if (tela?.off) tela.off();
  destruirGraficos();
  tela = null;
}

function destruirGraficos() {
  if (!tela) return;
  for (const g of tela.graficos) g.destroy();
  tela.graficos = [];
}

async function carregar() {
  const alvo = tela;
  if (!alvo) return;
  const { aba, per } = alvo;
  const [metodo, arg] = aba === "dre" ? ["dre_obter", per.dre] : aba === "fluxo" ? ["dre_fluxo_caixa", per.fluxo] : ["dre_comissoes", per.com];
  const res = await call(metodo, arg);
  if (tela !== alvo || !alvo.root.isConnected) return;
  if (!res.ok) return falhaCarregar(alvo.root, res, "Não foi possível carregar os dados financeiros.");
  alvo[aba === "comissoes" ? "com" : aba] = res.data; // a aba "comissoes" guarda os dados em `com`
  desenhar();
}

function desenhar() {
  const { root, aba } = tela;
  destruirGraficos();
  clear(root);
  root.append(
    cabecalho({
      titulo: "DRE e Fluxo de Caixa",
      sub: "Demonstrativo de resultado, projeção de caixa e comissões da loja.",
      icon: "chart",
      direita: abas({
        itens: [["dre", "DRE"], ["fluxo", "Fluxo de Caixa Futuro"], ["comissoes", "Comissões"]],
        atual: aba,
        prefixo: "pgf-dre-aba",
        rotulo: "Seções do DRE",
        onTroca: (id) => {
          tela.aba = id;
          carregar();
        },
      }),
    })
  );
  const painel = h("div", { role: "tabpanel", "aria-labelledby": `pgf-dre-aba-${aba}`, class: "stack" });
  root.append(painel);
  if (aba === "dre") painelDre(painel);
  else if (aba === "fluxo") painelFluxo(painel);
  else painelComissoes(painel);
}

function seletor(opcoes, atual, rotulo, onEscolha) {
  return h(
    "div",
    { class: "seg", role: "group", "aria-label": rotulo },
    opcoes.map(([v, t]) => h("button", { type: "button", "aria-pressed": v === atual ? "true" : "false", dataset: { valor: v }, onClick: () => onEscolha(v) }, t))
  );
}

// ---------------------------------------------------------------- DRE
function linha(texto, valor, { forte = false, recuo = false, cor = "", sinal = "" } = {}) {
  const classes = ["pg-financeiro-dre-linha"];
  if (forte) classes.push("pg-financeiro-dre-forte");
  if (recuo) classes.push("pg-financeiro-dre-recuo");
  return h("div", { class: classes.join(" ") }, h("span", {}, texto), valor === null ? null : h("span", { class: `tabular-nums ${cor}`.trim() }, `${sinal}${formatBRL(valor)}`));
}

function corResultado(v) {
  return Number(v) < 0 ? "val-neg" : "val-pos";
}

function painelDre(painel) {
  const d = tela.dre;
  painel.append(
    seletor(PERIODOS_DRE, tela.per.dre, "Período do DRE", (v) => {
      tela.per.dre = v;
      carregar();
    }),
    h(
      "section",
      { class: "card glass-content pg-financeiro-dre", "aria-label": "Demonstrativo de Resultado do Exercício" },
      h("p", { class: "page-sub" }, `Período: ${ROTULO_PERIODO[d.periodo] || "Período"} (${formatarData(d.inicio)} a ${formatarData(d.fim)})`),
      linha("RECEITA BRUTA", d.receita_bruta, { forte: true }),
      linha("Vendas de Produtos", d.receita_vendas, { recuo: true }),
      linha("Serviços Prestados", d.receita_servicos, { recuo: true }),
      linha("(-) Deduções / Descontos", d.deducoes, { sinal: "- " }),
      linha("RECEITA LÍQUIDA", d.receita_liquida, { forte: true }),
      linha("(-) CMV (Custo das Mercadorias)", d.cmv, { sinal: "- " }),
      linha("(-) Custo dos Serviços", d.custo_servicos, { sinal: "- " }),
      linha("LUCRO BRUTO", d.lucro_bruto, { forte: true, cor: corResultado(d.lucro_bruto) }),
      h("div", { class: "pg-financeiro-dre-linha pg-financeiro-dre-recuo" }, h("span", {}, `Margem Bruta: ${Number(d.margem_bruta).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`)),
      linha("(-) Despesas Fixas", d.despesas_fixas, { sinal: "- " }),
      linha("(-) Despesas Variáveis", d.despesas_variaveis, { sinal: "- " }),
      linha("RESULTADO OPERACIONAL", d.resultado_operacional, { forte: true, cor: corResultado(d.resultado_operacional) }),
      linha("RESULTADO LÍQUIDO", d.resultado_liquido, { forte: true, cor: corResultado(d.resultado_liquido) }),
      h("div", { class: "pg-financeiro-dre-linha pg-financeiro-dre-recuo" }, h("span", {}, `Margem Líquida: ${Number(d.margem_liquida).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`))
    )
  );
}

// ---------------------------------------------------------------- Fluxo
const dataCurta = (iso) => formatarData(iso).slice(0, 5);

function painelFluxo(painel) {
  const f = tela.fluxo;
  painel.append(
    seletor(HORIZONTES, tela.per.fluxo, "Horizonte da projeção", (v) => {
      tela.per.fluxo = v;
      carregar();
    }),
    h(
      "div",
      { class: "grid-2" },
      h("section", { class: "card glass-content kpi" }, h("div", { class: "card-title" }, "Saldo atual"), h("div", { class: `kpi-valor ${corResultado(f.saldo_atual)}` }, formatBRL(f.saldo_atual))),
      h("section", { class: "card glass-content kpi" }, h("div", { class: "card-title" }, "Média diária de vendas"), h("div", { class: "kpi-valor" }, formatBRL(f.media_diaria_vendas)))
    )
  );
  if (!f.projecao.length) {
    painel.append(h("section", { class: "card glass-content" }, estadoVazio("Sem lançamentos futuros", "Nenhuma conta, gasto fixo ou venda projetada neste horizonte.")));
    return;
  }
  const hostGrafico = h("div", {});
  painel.append(h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Saldo projetado"), hostGrafico));
  tela.graficos.push(
    lineChart(hostGrafico, {
      altura: 220,
      rotulo: "Saldo projetado ao longo do horizonte",
      rotulos: f.projecao.map((i) => dataCurta(i.data)),
      rotulosLongos: f.projecao.map((i) => `${formatarData(i.data)} · ${i.descricao}`),
      series: [{ nome: "Saldo projetado", valores: f.projecao.map((i) => Number(i.saldo_acumulado)), cor: "--chart-1" }],
    })
  );
  painel.append(
    h(
      "section",
      { class: "card glass-content table-wrap" },
      h(
        "table",
        { class: "data-table" },
        h("thead", {}, h("tr", {}, ["Data", "Tipo", "Descrição"].map((t) => h("th", { scope: "col" }, t)), h("th", { scope: "col", class: "num" }, "Valor"), h("th", { scope: "col", class: "num" }, "Saldo projetado"))),
        h(
          "tbody",
          {},
          f.projecao.map((i) =>
            h(
              "tr",
              {},
              h("td", {}, formatarData(i.data)),
              h("td", {}, i.tipo_rotulo),
              h("td", {}, i.descricao),
              h("td", { class: `num ${Number(i.valor) < 0 ? "val-neg" : "val-pos"}` }, `${Number(i.valor) > 0 ? "+" : ""}${formatBRL(i.valor)}`),
              h("td", { class: "num" }, formatBRL(i.saldo_acumulado))
            )
          )
        )
      )
    )
  );
}

// ---------------------------------------------------------------- Comissões
function tabelaComissao(titulo, linhas, colunas) {
  if (!linhas.length) return h("section", { class: "card glass-content" }, h("div", { class: "card-title" }, titulo), estadoVazio("Sem registros", "Nenhuma comissão neste período."));
  return h(
    "section",
    { class: "card glass-content table-wrap" },
    h("div", { class: "card-title" }, titulo),
    h(
      "table",
      { class: "data-table" },
      h("thead", {}, h("tr", {}, colunas.map(([t, , num]) => h("th", { scope: "col", class: num ? "num" : "" }, t)))),
      h("tbody", {}, linhas.map((r) => h("tr", {}, colunas.map(([, f, num]) => h("td", { class: num ? "num" : "" }, f(r))))))
    )
  );
}

function painelComissoes(painel) {
  const c = tela.com;
  const pct = (v) => `${Number(v).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 6 })}%`;
  painel.append(
    seletor(PERIODOS_COM, tela.per.com, "Período das comissões", (v) => {
      tela.per.com = v;
      carregar();
    }),
    tabelaComissao("Comissões de Vendas", c.vendas, [
      ["Vendedor", (r) => r.vendedor],
      ["Taxa", (r) => pct(r.taxa_comissao), true],
      ["Vendas", (r) => String(r.num_vendas), true],
      ["Faturamento", (r) => formatBRL(r.faturamento), true],
      ["Lucro", (r) => formatBRL(r.lucro), true],
      ["Comissão", (r) => formatBRL(r.comissao), true],
    ]),
    tabelaComissao("Comissões de Serviços", c.servicos, [
      ["Vendedor", (r) => r.vendedor],
      ["Taxa", (r) => pct(r.taxa_comissao), true],
      ["Serviços", (r) => String(r.num_servicos), true],
      ["Faturamento", (r) => formatBRL(r.faturamento), true],
      ["Comissão", (r) => formatBRL(r.comissao), true],
    ]),
    h(
      "section",
      { class: "card glass-content row-between tabular-nums", id: "pgf-com-totais" },
      h("span", {}, `Vendas: ${formatBRL(c.total_vendas)}`),
      h("span", {}, `Serviços: ${formatBRL(c.total_servicos)}`),
      h("strong", {}, `Total Geral: ${formatBRL(c.total)}`)
    )
  );
}
