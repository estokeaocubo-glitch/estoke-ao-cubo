// Tela TROCAS ("trocas_dialog"): registra troca/devolução (ajusta estoque e a diferença financeira) e mostra o histórico de 90 dias.
import { h, clear, toast, call, on, cabecalho, campo, entrada, dinheiro, selecao, abas, alerta, mostrar, msgErro, vazio, fmtNum, fmtQtd, fmtData, lerDinheiro, tabela } from "./ui.js";

let est = null;

export function renderTrocas(content) {
  const raiz = h("div", { class: "page pg-catalogo-trocas" });
  clear(content);
  content.append(raiz);
  est = { raiz, aba: "nova", dados: null, cancelar: [] };
  est.cancelar.push(on("catalogo_changed", (ev) => est?.raiz.isConnected && ev?.entidade === "troca" && carregar()));
  carregar();
}

export function desmontarTrocas() {
  est?.cancelar.forEach((f) => f());
  est = null;
}

async function carregar() {
  const res = await call("troca_painel");
  if (!est) return;
  est.dados = res;
  desenhar();
}

function desenhar() {
  clear(est.raiz);
  est.raiz.append(
    cabecalho({ titulo: "Trocas e Devoluções", sub: "Registre trocas e devoluções; o estoque e o financeiro são ajustados.", icon: "troca" }),
    abas([["nova", "Nova Troca/Devolução"], ["historico", "Histórico"]], est.aba, (id) => { est.aba = id; desenhar(); }, "Trocas e devoluções")
  );
  if (!est.dados.ok) return est.raiz.append(h("div", { class: "alert alert-danger", role: "alert" }, msgErro(est.dados, "Erro ao carregar as trocas.")));
  est.raiz.append(est.aba === "nova" ? formulario(est.dados.data) : historico(est.dados.data.trocas));
}

function formulario({ produtos, clientes }) {
  const tipo = (valor, rotulo, marcado) => h("label", { class: "checkbox" }, h("input", { type: "radio", name: "pg-troca-tipo", value: valor, id: `pg-troca-tipo-${valor}`, checked: marcado }), h("span", {}, rotulo));
  const radios = h("div", { class: "pg-catalogo-linha", role: "radiogroup", "aria-label": "Tipo" }, tipo("troca", "Troca", true), tipo("devolucao", "Devolução", false));
  const cliente = selecao(clientes, "Consumidor Final", { id: "pg-troca-cliente" });
  const opcoes = produtos.map((p) => [String(p.id), `${p.nome} (estoque: ${fmtQtd(p.quantidade)})`]);
  const devolvido = selecao(opcoes.length ? opcoes : [["", "(nenhum)"]], "", { id: "pg-troca-dev" });
  const qtdDev = entrada({ id: "pg-troca-qtd-dev", inputmode: "numeric", value: "1" });
  const novo = selecao([["", "(nenhum)"], ...opcoes], "", { id: "pg-troca-novo" });
  const qtdNova = entrada({ id: "pg-troca-qtd-nova", inputmode: "numeric", value: "1" });
  const dif = dinheiro({ id: "pg-troca-dif", value: "0" });
  const obs = entrada({ id: "pg-troca-obs", placeholder: "(opcional)" });
  const erro = alerta();
  const btn = h("button", { class: "btn btn-primary", type: "button", id: "pg-troca-confirmar" }, "CONFIRMAR");
  const tipoAtual = () => radios.querySelector("input:checked").value;
  // Em devolução o produto novo é ignorado pelo serviço; os campos ficam visíveis mas desativados.
  const sincronizar = () => { const dev = tipoAtual() === "devolucao"; novo.disabled = dev; qtdNova.disabled = dev; };
  radios.addEventListener("change", sincronizar);
  btn.addEventListener("click", async () => {
    mostrar(erro, "");
    btn.disabled = true;
    const res = await call("troca_registrar", {
      tipo: tipoAtual(), cliente: cliente.value, produto_devolvido_id: devolvido.value ? Number(devolvido.value) : null, qtd_devolvida: qtdDev.value,
      produto_novo_id: novo.value ? Number(novo.value) : null, qtd_nova: qtdNova.value, diferenca_valor: lerDinheiro(dif) ?? "0", observacao: obs.value,
    });
    btn.disabled = false;
    if (!res.ok) return mostrar(erro, msgErro(res));
    toast(res.data.mensagem, "success");
    qtdDev.value = "1"; qtdNova.value = "1"; dif.value = "0"; obs.value = "";
    est.aba = "historico";
    carregar();
  });
  sincronizar();
  return h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Nova troca/devolução"), radios,
    h("div", { class: "grid-2" }, campo("Cliente", cliente), campo("Produto devolvido", devolvido), campo("Qtd devolvida", qtdDev), campo("Produto novo", novo),
      campo("Qtd nova", qtdNova), campo("Diferença de valor (R$)", dif, { dica: "Positivo: o cliente paga a mais. Negativo: a loja devolve." })),
    campo("Observação", obs), erro, h("div", { class: "row-end" }, btn));
}

function historico(trocas) {
  if (!trocas.length) return h("section", { class: "card glass-content stack" }, vazio("Nenhuma troca/devolução registrada."));
  const colunas = [
    { rotulo: "Data", render: (t) => fmtData(t.data) },
    { rotulo: "Tipo", render: (t) => (t.tipo === "troca" ? "Troca" : "Devolução") },
    { rotulo: "Cliente", render: (t) => t.cliente || "Consumidor Final" },
    { rotulo: "Devolvido", render: (t) => `${fmtQtd(t.qtd_devolvida)}x ${t.produto_devolvido_nome || ""}` },
    { rotulo: "Novo", render: (t) => (t.produto_novo_nome ? `${fmtQtd(t.qtd_nova)}x ${t.produto_novo_nome}` : "—") },
    { rotulo: "Diferença", num: true, render: (t) => `R$ ${fmtNum(t.diferenca_valor)}` },
    { rotulo: "Observação", render: (t) => t.observacao || "" },
  ];
  return h("section", { class: "card glass-content stack" }, tabela(colunas, trocas, { rotulo: "Histórico de trocas e devoluções" }));
}
