// Aba "Fechamentos de caixa": histórico dos caixas fechados da loja e PDF do fechamento (pasta escolhida no seletor).
import { h, clear, toast } from "../../dom.js";
import { call } from "../../bridge-client.js";
import { formatBRL } from "../../money.js";
import { estadoVazio, escolherPasta, falhaCarregar, formatarDataHora, seletor, tabela, valorColorido } from "./comum.js";

const PERIODOS = [["30", "30 dias"], ["90", "90 dias"], ["365", "1 ano"], ["todos", "Todos"]];
let periodoAtual = "30";

async function gerarPdf(item) {
  const pasta = await escolherPasta();
  if (!pasta) return;
  const res = await call("relatorio_fechamento_pdf", item.id, pasta.id);
  if (!res.ok) return toast(res.error?.message || "Não foi possível gerar o PDF.", "danger");
  toast(`${res.data.mensagem} ${res.data.arquivo} na pasta ${pasta.nome}.`, "success", 6000);
}

export async function painelFechamentos(painel, ctx) {
  const res = await call("relatorio_fechamentos", periodoAtual);
  if (!ctx.ativo()) return;
  if (!res.ok) return falhaCarregar(painel, res, "Não foi possível carregar os fechamentos de caixa.");
  const d = res.data;
  painel.append(
    seletor(PERIODOS, periodoAtual, "Período dos fechamentos", (v) => {
      periodoAtual = v;
      clear(painel);
      painelFechamentos(painel, ctx);
    }),
    h(
      "div",
      { class: "grid-3" },
      h("section", { class: "card glass-content kpi" }, h("div", { class: "card-title" }, "Fechamentos"), h("div", { class: "kpi-valor tabular-nums", id: "pgf-rel-fech-qtd" }, String(d.itens.length))),
      h("section", { class: "card glass-content kpi" }, h("div", { class: "card-title" }, "Vendas nos caixas"), h("div", { class: "kpi-valor tabular-nums" }, formatBRL(d.total_vendas))),
      h("section", { class: "card glass-content kpi" }, h("div", { class: "card-title" }, "Diferença acumulada"), h("div", { class: "kpi-valor" }, valorColorido(d.total_diferenca)), h("div", { class: "page-sub" }, `${d.qtd_divergentes} caixa(s) com divergência`))
    )
  );
  if (!d.itens.length) {
    painel.append(h("section", { class: "card glass-content" }, estadoVazio("Sem fechamentos", "Nenhum caixa fechado neste período.")));
    return;
  }
  painel.append(
    h(
      "section",
      { class: "card glass-content stack" },
      tabela(
        [
          ["Caixa", (c) => `#${c.id}`],
          ["Abertura", (c) => formatarDataHora(c.data_abertura)],
          ["Fechamento", (c) => formatarDataHora(c.data_fechamento)],
          ["Operador", (c) => c.operador || "—"],
          ["Vendas", (c) => formatBRL(c.total_vendas), true],
          ["Dinheiro", (c) => formatBRL(c.total_dinheiro), true],
          ["PIX", (c) => formatBRL(c.total_pix), true],
          ["Cartão", (c) => formatBRL(c.total_cartao), true],
          ["Esperado", (c) => formatBRL(c.esperado), true],
          ["Informado", (c) => formatBRL(c.informado), true],
          ["Diferença", (c) => valorColorido(c.diferenca), true],
          ["PDF", (c) => h("button", { class: "btn btn-sm", type: "button", dataset: { pdf: String(c.id) }, "aria-label": `Gerar PDF do caixa ${c.id}`, onClick: () => gerarPdf(c) }, "PDF")],
        ],
        d.itens,
        { caption: "Fechamentos de caixa", id: "pgf-rel-fech-tabela", classe: "pg-financeiro-tabela-compacta" }
      ),
      d.truncado ? h("p", { class: "page-sub" }, "Mostrando os 200 fechamentos mais recentes.") : null
    )
  );
}
