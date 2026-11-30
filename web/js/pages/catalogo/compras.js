// Tela COMPRAS ("sugestao_compras_dialog"): sugestão por giro (30/60/90 dias), PDF na pasta escolhida e
// texto do pedido por fornecedor. O envio por WhatsApp NÃO é feito aqui (pedido da frente): só se gera/copia o texto.
import { h, clear, toast, call, on, cabecalho, campo, entrada, alerta, mostrar, msgErro, vazio, tabela, fmtNum, fmtQtd, escolherArquivo, modal, fecharModais, icone } from "./ui.js";

const JANELAS = [30, 60, 90];
let est = null; // { raiz, janela, ui, seq, dados, cancelar[] }

export function renderCompras(content) {
  const raiz = h("div", { class: "page pg-catalogo-compras" });
  clear(content);
  content.append(raiz);
  est = { raiz, janela: 30, ui: null, seq: 0, dados: null, cancelar: [] };
  est.cancelar.push(on("catalogo_changed", (ev) => est?.raiz.isConnected && ["produto", "inventario", "producao"].includes(ev?.entidade) && calcular()));
  montar();
  calcular();
}

export function desmontarCompras() {
  est?.cancelar.forEach((f) => f());
  fecharModais();
  est = null;
}

function parametros() {
  return { janela_dias: est.janela, dias_cobertura: est.ui.cobertura.value.trim(), lead_time_dias: est.ui.lead.value.trim() };
}

function montar() {
  const cobertura = entrada({ id: "pg-cmp-cobertura", inputmode: "numeric", value: "15" });
  const lead = entrada({ id: "pg-cmp-lead", inputmode: "numeric", value: "7" });
  const seg = h("div", { class: "pg-catalogo-seg", role: "group", "aria-label": "Janela de análise" });
  for (const j of JANELAS) {
    seg.append(h("button", { class: "btn", type: "button", dataset: { janela: String(j) }, "aria-pressed": j === est.janela ? "true" : "false", onClick: () => {
      est.janela = j;
      seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.janela === String(j) ? "true" : "false"));
      calcular();
    } }, `${j} dias`));
  }
  const recalcular = h("button", { class: "btn", type: "button", id: "pg-cmp-recalcular" }, "Recalcular");
  recalcular.addEventListener("click", () => calcular());
  const resumo = h("p", { class: "page-sub tabular-nums", id: "pg-cmp-resumo", "aria-live": "polite" });
  const corpo = h("div", { id: "pg-cmp-tabela" });
  const erro = alerta();
  const pdf = h("button", { class: "btn", type: "button", id: "pg-cmp-pdf" }, icone("arquivo", 18), "Exportar PDF");
  const pedidos = h("button", { class: "btn btn-primary", type: "button", id: "pg-cmp-pedidos" }, icone("carrinho", 18), "Gerar pedido por fornecedor");
  pdf.addEventListener("click", () => exportarPdf());
  pedidos.addEventListener("click", () => gerarPedidos());
  est.ui = { cobertura, lead, resumo, corpo, erro, pdf, pedidos };
  est.raiz.append(
    cabecalho({ titulo: "Sugestão Inteligente de Compras (Giro 30/60/90d)", sub: "Quanto comprar de cada produto com base no giro de vendas, no prazo do fornecedor e no estoque mínimo.", icon: "carrinho" }),
    h("section", { class: "card glass-content stack", "aria-label": "Parâmetros" },
      h("div", { class: "pg-catalogo-linha" }, h("div", { class: "field" }, h("span", { class: "label" }, "Janela de análise"), seg),
        campo("Cobertura (dias)", cobertura), campo("Lead time (dias)", lead), recalcular)),
    h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Produtos para comprar"), corpo, resumo, erro, h("div", { class: "row-end" }, pdf, pedidos))
  );
}

async function calcular() {
  if (!est) return;
  const n = ++est.seq;
  const res = await call("compras_sugestao", parametros());
  if (!est || n !== est.seq) return;
  if (!res.ok) {
    est.dados = null;
    mostrar(est.ui.erro, msgErro(res, "Erro ao calcular a sugestão."));
    return pintar();
  }
  mostrar(est.ui.erro, "");
  est.dados = res.data;
  pintar();
}

function pintar() {
  const { corpo, resumo, pdf, pedidos } = est.ui;
  const d = est.dados;
  clear(corpo);
  pdf.disabled = pedidos.disabled = !d || !d.itens.length;
  if (!d || !d.itens.length) {
    resumo.textContent = "0 produto(s) com necessidade de compra.";
    return corpo.append(vazio(d ? "Não há itens com necessidade de compra no momento." : "Sem dados."));
  }
  const classe = { "CRÍTICA": "alta", ALTA: "media", NORMAL: "baixa" };
  corpo.append(
    tabela(
      [
        { rotulo: "Prioridade", render: (i) => h("span", { class: `pg-catalogo-prio pg-catalogo-prio-${classe[i.prioridade] || "baixa"}` }, i.prioridade) },
        { rotulo: "Produto", render: (i) => i.nome },
        { rotulo: "Fornecedor", render: (i) => i.fornecedor_nome },
        { rotulo: "Atual", num: true, render: (i) => fmtQtd(i.estoque_atual) },
        { rotulo: "Mín.", num: true, render: (i) => fmtQtd(i.estoque_minimo) },
        { rotulo: "Giro/dia", num: true, render: (i) => fmtNum(i.giro_diario) },
        { rotulo: "Lead (d)", num: true, render: (i) => String(i.lead_time_dias) },
        { rotulo: "Comprar", num: true, render: (i) => h("strong", {}, fmtQtd(i.qtd_sugerida)) },
        { rotulo: "Custo est. (R$)", num: true, render: (i) => fmtNum(i.custo_estimado) },
      ],
      d.itens,
      { rotulo: "Sugestão de compras", aoLinha: (tr, i) => (tr.dataset.produtoId = String(i.produto_id)) }
    )
  );
  const r = d.resumo;
  resumo.textContent = `${r.produtos} produto(s) · ${fmtQtd(r.unidades)} un · Custo estimado: R$ ${fmtNum(r.custo_total)} (giro dos últimos ${d.janela_dias} dias)`;
}

async function exportarPdf() {
  mostrar(est.ui.erro, "");
  if (!est.dados?.itens.length) return mostrar(est.ui.erro, "Não há itens com necessidade de compra no momento.");
  const pasta = await escolherArquivo("pasta");
  if (!pasta || !est) return;
  est.ui.pdf.disabled = true;
  const res = await call("compras_exportar_pdf", parametros(), pasta.id);
  if (!est) return;
  est.ui.pdf.disabled = false;
  if (!res.ok) return mostrar(est.ui.erro, `Falha ao gerar PDF: ${msgErro(res)}`);
  toast(res.data.mensagem, "success");
}

async function copiar(texto) {
  try {
    await navigator.clipboard.writeText(texto);
    toast("Texto do pedido copiado.", "success");
  } catch {
    toast("Não foi possível copiar. Selecione o texto e copie manualmente.", "warning");
  }
}

async function gerarPedidos() {
  mostrar(est.ui.erro, "");
  est.ui.pedidos.disabled = true;
  const res = await call("compras_pedidos", parametros());
  if (!est) return;
  est.ui.pedidos.disabled = false;
  if (!res.ok) return mostrar(est.ui.erro, msgErro(res));
  const blocos = res.data.pedidos.map((p) => h("section", { class: "pg-catalogo-sub", dataset: { fornecedor: p.fornecedor_nome } },
    h("div", { class: "row-between" },
      h("strong", {}, p.fornecedor_nome),
      h("span", { class: `badge ${p.tem_telefone ? "badge-success" : "badge-warning"}` }, p.tem_telefone ? `WhatsApp ${p.fornecedor_telefone}` : "Sem telefone cadastrado")),
    h("p", { class: "page-sub tabular-nums" }, `${p.itens} item(ns) · ${fmtQtd(p.unidades)} un · R$ ${fmtNum(p.custo_total)}`),
    h("pre", { class: "pg-catalogo-detalhes" }, p.texto),
    h("div", { class: "row-end" }, h("button", { class: "btn", type: "button", dataset: { copiar: p.fornecedor_nome }, onClick: () => copiar(p.texto) }, "Copiar texto"))));
  modal({
    titulo: "Pedido por fornecedor",
    largura: "720px",
    corpo: h("div", { class: "stack" },
      h("p", { class: "page-sub" }, "O envio automático por WhatsApp ainda não está ligado nesta versão. Copie o texto e envie ao fornecedor."), blocos),
  });
}
