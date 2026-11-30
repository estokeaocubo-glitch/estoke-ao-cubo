// Aba "Histórico": trilha de auditoria com filtros de tipo/período e exportação em CSV (pasta escolhida no seletor).
import { h, clear, toast } from "../../dom.js";
import { call } from "../../bridge-client.js";
import { estadoVazio, escolherPasta, falhaCarregar, formatarDataHora, tabela } from "./comum.js";

const TIPOS = ["Tudo", "Venda", "Estoque", "Financeiro", "Sistema"];
const PERIODOS = ["Histórico Completo", "Hoje", "Últimos 7 dias", "Últimos 30 dias"];
const filtro = { tipo: "Tudo", periodo: "Histórico Completo" };

function opcoes(lista, atual) {
  return lista.map((t) => h("option", { value: t, selected: t === atual }, t));
}

export async function painelHistorico(painel, ctx) {
  const res = await call("relatorio_historico", filtro.periodo, filtro.tipo);
  if (!ctx.ativo()) return;
  if (!res.ok) return falhaCarregar(painel, res, "Não foi possível carregar o histórico.");
  const d = res.data;
  const selTipo = h("select", { class: "select", id: "pgf-rel-hist-tipo" }, opcoes(TIPOS, filtro.tipo));
  const selPeriodo = h("select", { class: "select", id: "pgf-rel-hist-periodo" }, opcoes(PERIODOS, filtro.periodo));
  const aplicar = () => {
    filtro.tipo = selTipo.value;
    filtro.periodo = selPeriodo.value;
    clear(painel);
    return painelHistorico(painel, ctx);
  };
  const btnExportar = h("button", { class: "btn", type: "button", id: "pgf-rel-hist-exportar" }, "Exportar CSV");
  btnExportar.addEventListener("click", async () => {
    const pasta = await escolherPasta();
    if (!pasta) return;
    btnExportar.disabled = true;
    const r = await call("relatorio_historico_exportar", pasta.id, filtro.periodo, filtro.tipo);
    btnExportar.disabled = false;
    if (!r.ok) return toast(r.error?.message || "Não foi possível exportar o histórico.", "danger");
    toast(`${r.data.mensagem} ${r.data.arquivo} (${r.data.linhas} registro(s)) na pasta ${pasta.nome}.`, "success", 6000);
  });
  painel.append(
    h(
      "section",
      { class: "card glass-content pg-financeiro-filtros" },
      h("div", { class: "field" }, h("label", { for: "pgf-rel-hist-tipo" }, "Tipo"), selTipo),
      h("div", { class: "field" }, h("label", { for: "pgf-rel-hist-periodo" }, "Período"), selPeriodo),
      h("button", { class: "btn btn-primary", type: "button", id: "pgf-rel-hist-aplicar", onClick: aplicar }, "Aplicar Filtros"),
      btnExportar
    )
  );
  if (!d.itens.length) {
    painel.append(h("section", { class: "card glass-content" }, estadoVazio("Sem registros", "Nenhum registro para estes filtros.")));
    return;
  }
  painel.append(
    h(
      "section",
      { class: "card glass-content stack" },
      tabela([["ID", (r) => String(r.id)], ["Data/Hora", (r) => formatarDataHora(r.data_hora)], ["Ação", (r) => r.acao], ["Detalhes", (r) => r.detalhe]], d.itens, { caption: "Histórico do sistema", id: "pgf-rel-hist-tabela" }),
      h("p", { class: "page-sub" }, d.truncado ? `Mostrando os 500 registros mais recentes de ${d.total}. A exportação leva todos.` : `${d.total} registro(s).`)
    )
  );
}
