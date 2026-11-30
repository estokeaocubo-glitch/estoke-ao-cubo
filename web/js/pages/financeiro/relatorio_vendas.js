// Aba "Vendas": histórico por período, formas de pagamento do mês e cancelamento (fluxo do PDV: supervisor + estorno).
import { h, clear, toast } from "../../dom.js";
import { call } from "../../bridge-client.js";
import { barsChart } from "../../charts.js";
import { formatBRL } from "../../money.js";
import { solicitarSupervisor } from "../../components/supervisor-modal.js";
import { estadoVazio, falhaCarregar, formatarDataHora, pedirTexto, seletor, tabela } from "./comum.js";

const PERIODOS = [["hoje", "Hoje"], ["semana", "Semana"], ["mes", "Mês"], ["ano", "Ano"], ["todos", "Todos"]];
let periodoAtual = "mes";

/** Não reimplementa o estorno: o motivo é colhido aqui e a venda é cancelada por pdv_cancelar_venda com grant de supervisor. */
async function cancelar(venda, recarregar) {
  if (venda.status === "Cancelada") return toast("Esta venda já está cancelada.", "info");
  const motivo = await pedirTexto({
    titulo: `Cancelar e estornar venda #${venda.id}`,
    descricao: `${venda.produto_nome} · ${formatBRL(venda.valor_total)}. O estoque e o financeiro serão estornados.`,
    rotulo: "Motivo do cancelamento",
    confirmarTexto: "Pedir autorização",
  });
  if (!motivo) return;
  const grantId = await solicitarSupervisor({
    titulo: `Cancelar e estornar venda #${venda.id}`,
    descricao: "Informe as credenciais de um Gerente ou Administrador para autorizar o cancelamento.",
    acao: "cancelar_venda",
    contexto: { transacao_id: venda.transacao_id },
  });
  if (!grantId) return;
  const res = await call("pdv_cancelar_venda", venda.transacao_id, motivo, grantId);
  if (!res.ok) {
    toast(res.error?.message || "Erro ao Cancelar", "danger");
    return;
  }
  toast("Venda cancelada e estornada.", "success");
  recarregar();
}

export async function painelVendas(painel, ctx) {
  const res = await call("relatorio_vendas", periodoAtual);
  if (!ctx.ativo()) return;
  if (!res.ok) return falhaCarregar(painel, res, "Não foi possível carregar as vendas.");
  const d = res.data;
  const recarregar = () => {
    clear(painel);
    return painelVendas(painel, ctx);
  };
  painel.append(
    seletor(PERIODOS, periodoAtual, "Período das vendas", (v) => {
      periodoAtual = v;
      recarregar();
    }),
    h(
      "div",
      { class: "grid-3" },
      h("section", { class: "card glass-content kpi" }, h("div", { class: "card-title" }, "Vendas no período"), h("div", { class: "kpi-valor tabular-nums", id: "pgf-rel-vendas-qtd" }, String(d.qtd_vendas))),
      h("section", { class: "card glass-content kpi" }, h("div", { class: "card-title" }, "Faturamento"), h("div", { class: "kpi-valor tabular-nums" }, formatBRL(d.total_valor))),
      h("section", { class: "card glass-content kpi" }, h("div", { class: "card-title" }, "Lucro"), h("div", { class: "kpi-valor tabular-nums" }, formatBRL(d.total_lucro)))
    )
  );
  if (!d.itens.length) {
    painel.append(h("section", { class: "card glass-content" }, estadoVazio("Sem vendas", "Nenhuma venda neste período.")));
  } else {
    painel.append(
      h(
        "section",
        { class: "card glass-content stack" },
        tabela(
          [
            ["ID", (v) => String(v.id)],
            ["Data", (v) => formatarDataHora(v.data_venda)],
            ["Produto", (v) => v.produto_nome],
            ["Qtd", (v) => String(v.quantidade), true],
            ["Valor", (v) => formatBRL(v.valor_total), true],
            ["Lucro", (v) => formatBRL(v.lucro), true],
            ["Pagamento", (v) => v.forma_pagamento],
            ["Cliente", (v) => v.cliente],
            ["Status", (v) => v.status],
            [
              "Ação",
              (v) =>
                v.cancelavel
                  ? h("button", { class: "btn btn-danger", type: "button", dataset: { cancelar: String(v.id) }, "aria-label": `Cancelar venda ${v.id}`, onClick: () => cancelar(v, recarregar) }, "Cancelar")
                  : v.status === "Cancelada" && v.transacao_id
                    ? h("button", { class: "btn btn-sm", type: "button", dataset: { cancelada: String(v.id) }, "aria-label": `Venda ${v.id} já cancelada`, onClick: () => cancelar(v, recarregar) }, "Cancelada")
                    : "—",
            ],
          ],
          d.itens,
          { caption: "Vendas do período", id: "pgf-rel-vendas-tabela" }
        ),
        d.truncado ? h("p", { class: "page-sub" }, "Mostrando as 500 vendas mais recentes do período.") : null
      )
    );
  }
  const host = h("div", {});
  painel.append(
    h(
      "section",
      { class: "card glass-content stack" },
      h("div", { class: "card-title" }, "Vendas por Forma de Pagamento (Mês)"),
      d.formas_pagamento_mes.length ? host : estadoVazio("Sem vendas no mês", "Nenhuma forma de pagamento registrada.")
    )
  );
  if (d.formas_pagamento_mes.length) {
    ctx.graficos.push(barsChart(host, { itens: d.formas_pagamento_mes.map((f) => ({ rotulo: `${f.forma} (${f.qtd})`, valor: Number(f.total) })), rotulo: "Vendas do mês por forma de pagamento" }));
  }
}
