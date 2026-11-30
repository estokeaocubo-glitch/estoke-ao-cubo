// Tela LISTA (topbar, chave "t:lista"): abas Produtos, Gastos (D3, pela API da Frente B: gasto_*) e Tarefas.
import { h, clear, toast, call, on, cabecalho, abas, campo, entrada, dinheiro, selecao, alerta, mostrar, msgErro, vazio, debounce, fmtNum, fmtQtd, icone, lerDinheiro, escolherArquivo, modal, confirmar, fecharModais, mostrarCalculo } from "./ui.js";
import { abrirQrProduto } from "./imagens_qr.js";

const STATUS = ["Todos", "Pendente", "Em Progresso", "Concluído"];
const PRIORIDADES = ["Baixa", "Média", "Alta"];

let est = null; // { raiz, aba, busca, filtro, categorias, cancelar[] }

export function renderLista(content) {
  const raiz = h("div", { class: "page pg-catalogo-lista" });
  clear(content);
  content.append(raiz);
  est = { raiz, aba: "produto", busca: "", filtro: "", categorias: [], cancelar: [] };
  est.cancelar.push(on("catalogo_changed", () => est?.raiz.isConnected && carregar()));
  desenhar();
}

export function desmontarLista() {
  fecharModais();
  if (est) est.cancelar.forEach((f) => f());
  est = null;
}

function desenhar() {
  const { raiz } = est;
  clear(raiz);
  const busca = entrada({ id: "pg-lista-busca", type: "search", placeholder: "Buscar…", value: est.busca, "aria-label": "Buscar" });
  const filtro = selecao([], "", { id: "pg-lista-filtro", "aria-label": est.aba === "tarefa" ? "Status" : "Categoria" });
  est.ui = { busca, filtro, contador: h("span", { class: "badge", id: "pg-lista-contador", "aria-live": "polite" }, ""), corpo: h("div", { class: "stack", role: "tabpanel" }) };
  busca.addEventListener("input", debounce(() => { est.busca = busca.value; carregar(); }, 300));
  filtro.addEventListener("change", () => { est.filtro = filtro.value; carregar(); });
  raiz.append(
    cabecalho({
      titulo: "Lista",
      sub: "Consulte, edite e remova produtos, gastos e tarefas do estabelecimento.",
      icon: "lista",
      direita: abas([["produto", "Produtos"], ["gasto", "Gastos"], ["tarefa", "Tarefas"]], est.aba, (id) => { est.aba = id; est.busca = ""; est.filtro = ""; desenhar(); }, "Tipos de item"),
    }),
    h("section", { class: "card glass-content stack" }, h("div", { class: "row-between" }, h("div", { class: "pg-catalogo-linha" }, busca, filtro), est.ui.contador), est.ui.corpo)
  );
  prepararFiltro().then(carregar);
}

async function prepararFiltro() {
  const { filtro } = est.ui;
  filtro.replaceChildren();
  if (est.aba === "produto") {
    filtro.append(h("option", { value: "" }, "Todas"));
    const r = await call("produto_opcoes_cadastro");
    if (est && r.ok) r.data.categorias.forEach((c) => filtro.append(h("option", { value: c }, c)));
  } else if (est.aba === "gasto") {
    filtro.append(h("option", { value: "" }, "Todas"));
    const r = await call("gasto_listar");
    if (est && r.ok) r.data.categorias.forEach((c) => filtro.append(h("option", { value: c }, c)));
  } else {
    STATUS.forEach((s) => filtro.append(h("option", { value: s === "Todos" ? "" : s }, s)));
  }
  if (est) filtro.value = est.filtro;
}

async function carregar() {
  if (!est?.ui) return;
  const { corpo, contador } = est.ui;
  if (est.aba === "gasto") return carregarGastos();
  const produto = est.aba === "produto";
  const res = await call(produto ? "produto_listar" : "tarefa_listar", produto ? { categoria: est.filtro, busca: est.busca.trim() } : { status: est.filtro, busca: est.busca.trim() });
  if (!est?.ui) return;
  clear(corpo);
  if (!res.ok) {
    contador.textContent = "";
    return corpo.append(h("div", { class: "alert alert-danger", role: "alert" }, msgErro(res, "Erro ao carregar a lista.")));
  }
  const { itens, total } = res.data;
  contador.textContent = total === 1 ? "1 item" : `${total} itens`;
  if (!itens.length) return corpo.append(vazio(est.busca || est.filtro ? "Nenhum resultado para a busca." : "Nenhum item cadastrado."));
  corpo.append(produto ? tabelaProdutos(itens) : tabelaTarefas(itens));
  if (produto) carregarMiniaturas(itens, corpo);
}

// Miniatura 40x40: a ponte devolve data: URL pequena (a CSP só permite img-src 'self' data: blob:).
async function carregarMiniaturas(itens, corpo) {
  const ids = itens.filter((p) => p.imagem).map((p) => p.id);
  if (!ids.length) return;
  const res = await call("produto_miniaturas", ids);
  if (!res.ok || !est?.ui || !corpo.isConnected) return;
  for (const [id, url] of Object.entries(res.data.miniaturas || {})) {
    const caixa = corpo.querySelector(`[data-thumb="${CSS.escape(id)}"]`);
    if (!caixa) continue;
    caixa.replaceChildren(h("img", { src: url, width: "40", height: "40", alt: "", loading: "lazy" }));
  }
}

function acoesLinha(editar, remover, rotulo, qr = null) {
  return h("div", { class: "pg-catalogo-acoes" },
    qr ? h("button", { class: "btn btn-ghost btn-icon", type: "button", dataset: { acao: "qr" }, "aria-label": `QR Code de ${rotulo}`, onClick: qr }, icone("qr", 16)) : null,
    h("button", { class: "btn", type: "button", dataset: { acao: "editar" }, "aria-label": `Editar ${rotulo}`, onClick: editar }, icone("editar", 16), "Editar"),
    h("button", { class: "btn btn-ghost btn-icon", type: "button", dataset: { acao: "remover" }, "aria-label": `Remover ${rotulo}`, onClick: remover }, icone("lixeira", 16)));
}

function tabelaProdutos(itens) {
  const linhas = itens.map((p) => {
    const q = Number(p.quantidade);
    const nivel = q <= 0 ? "critico" : q < 5 ? "baixo" : "ok";
    return h("tr", { dataset: { prodId: String(p.id) } },
      h("td", { class: "pg-catalogo-col-thumb" }, h("span", { class: "pg-catalogo-thumb", dataset: { thumb: String(p.id) }, "aria-hidden": "true" }, icone("imagem", 18))),
      h("td", {}, h("strong", {}, p.nome), p.codigo_barras ? h("div", { class: "page-sub tabular-nums" }, p.codigo_barras) : null),
      h("td", {}, p.categoria || "—"),
      h("td", { class: "num" }, h("span", { class: `pg-catalogo-qtd pg-catalogo-qtd-${nivel}` }, fmtQtd(p.quantidade))),
      h("td", { class: "num" }, `R$ ${fmtNum(p.preco)}`),
      h("td", {}, acoesLinha(() => editarProduto(p), () => removerItem("produto", p.id, "Remover este produto?", p.nome), p.nome, () => abrirQrProduto(p))));
  });
  return h("div", { class: "table-wrap" }, h("table", { class: "data-table", "aria-label": "Produtos" },
    h("thead", {}, h("tr", {}, ["", "Produto", "Categoria", "Estoque", "Preço", "Ações"].map((t, i) => h("th", { scope: "col", class: i === 3 || i === 4 || i === 5 ? "num" : "" }, i === 0 ? h("span", { class: "sr-only" }, "Imagem") : t)))), h("tbody", {}, linhas)));
}

function tabelaTarefas(itens) {
  const linhas = itens.map((t) => h("tr", { dataset: { tarefaId: String(t.id) } },
    h("td", {}, h("strong", {}, t.tarefa), h("div", { class: "page-sub" }, t.area_local)),
    h("td", {}, h("span", { class: `pg-catalogo-prio pg-catalogo-prio-${t.prioridade === "Alta" ? "alta" : t.prioridade === "Média" ? "media" : "baixa"}` }, t.prioridade)),
    h("td", {}, h("span", { class: `badge ${t.status === "Concluído" ? "badge-success" : t.status === "Em Progresso" ? "badge-warning" : ""}` }, t.status)),
    h("td", {}, acoesLinha(() => editarTarefa(t), () => removerItem("tarefa", t.id, "Remover esta tarefa?", t.tarefa), t.tarefa))));
  return h("div", { class: "table-wrap" }, h("table", { class: "data-table", "aria-label": "Tarefas" },
    h("thead", {}, h("tr", {}, ["Tarefa", "Prioridade", "Status", "Ações"].map((t, i) => h("th", { scope: "col", class: i === 3 ? "num" : "" }, t)))), h("tbody", {}, linhas)));
}

// ------------------------------------------------------------ aba Gastos (D3)
async function carregarGastos() {
  const { corpo, contador } = est.ui;
  const res = await call("gasto_listar");
  if (!est?.ui) return;
  clear(corpo);
  if (!res.ok) {
    contador.textContent = "";
    return corpo.append(h("div", { class: "alert alert-danger", role: "alert" }, msgErro(res, "Erro ao carregar os gastos.")));
  }
  est.gastos = res.data;
  const termo = est.busca.trim().toLowerCase();
  const itens = res.data.gastos.filter((g) => (!est.filtro || g.categoria === est.filtro)
    && (!termo || `${g.descricao} ${g.categoria}`.toLowerCase().includes(termo)));
  contador.textContent = itens.length === 1 ? "1 item" : `${itens.length} itens`;
  if (!itens.length) return corpo.append(vazio(est.busca || est.filtro ? "Nenhum resultado para a busca." : "Nenhum item cadastrado."));
  const linhas = itens.map((g) => h("tr", { dataset: { gastoId: String(g.id) } },
    h("td", { class: "tabular-nums" }, g.data),
    h("td", {}, h("strong", {}, g.descricao || "—"), h("div", { class: "page-sub" }, g.tipo)),
    h("td", {}, g.categoria || "—"),
    h("td", { class: "num" }, `R$ ${fmtNum(g.valor)}`),
    h("td", {}, acoesLinha(() => editarGasto(g), () => removerItem("gasto", g.id, "Remover este gasto?", `${g.descricao || g.categoria} (R$ ${fmtNum(g.valor)})`), g.descricao || g.categoria))));
  corpo.append(h("div", { class: "table-wrap" }, h("table", { class: "data-table", "aria-label": "Gastos" },
    h("thead", {}, h("tr", {}, ["Data", "Descrição", "Categoria", "Valor", "Ações"].map((t, i) => h("th", { scope: "col", class: i >= 3 ? "num" : "" }, t)))), h("tbody", {}, linhas))));
  if (res.data.truncado) corpo.append(h("p", { class: "page-sub" }, `Mostrando os ${res.data.limite} gastos mais recentes de ${res.data.quantidade}.`));
}

function editarGasto(g) {
  const valor = entrada({ id: "pg-eg-valor", inputmode: "decimal", value: g.valor });
  const data = entrada({ id: "pg-eg-data", type: "date", value: g.data });
  const categoria = selecao(est.gastos?.categorias || [g.categoria], g.categoria, { id: "pg-eg-categoria" });
  const tipo = selecao(est.gastos?.tipos || ["Variável", "Fixo"], g.tipo, { id: "pg-eg-tipo" });
  const descricao = entrada({ id: "pg-eg-descricao", value: g.descricao, maxlength: "200" });
  const erro = alerta();
  const form = h("form", { class: "stack", novalidate: true }, erro,
    h("div", { class: "grid-2" }, campo("Valor (R$)", valor), campo("Data", data)),
    h("div", { class: "grid-2" }, campo("Categoria", categoria), campo("Tipo", tipo)),
    campo("Descrição", descricao),
    h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: () => m.fechar() }, "Cancelar"), h("button", { class: "btn btn-primary", type: "submit", id: "pg-eg-salvar" }, "Salvar")));
  const m = modal({ titulo: "Editar gasto", corpo: form });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    mostrar(erro, "");
    const res = await call("gasto_atualizar", g.id, valor.value.trim().replace(",", "."), data.value, categoria.value, descricao.value, tipo.value);
    if (!res.ok) return mostrar(erro, msgErro(res, "Erro"));
    toast(res.data.mensagem, "success");
    m.fechar();
    carregar();
  });
}

const REMOVER = { produto: "produto_remover", tarefa: "tarefa_remover", gasto: "gasto_remover" };

async function removerItem(tipo, id, pergunta, nome) {
  if (!(await confirmar("Confirmar", `${pergunta}\n${nome}`, { rotulo: "Remover", perigo: true }))) return;
  const res = await call(REMOVER[tipo], id);
  if (!res.ok) return toast(msgErro(res, "Erro"), "danger");
  toast(res.data.mensagem, "success");
  carregar();
}

// ------------------------------------------------------------ editar produto
function editarProduto(p) {
  const f = {
    nome: entrada({ id: "pg-ed-nome", value: p.nome }),
    qtd: entrada({ id: "pg-ed-qtd", inputmode: "numeric", value: String(p.quantidade) }),
    cat: selecao([...new Set([...(est.categorias || []), p.categoria || ""].filter(Boolean))], p.categoria || ""),
    venda: dinheiro({ id: "pg-ed-venda", value: fmtNum(p.preco) }),
    custo: dinheiro({ id: "pg-ed-custo", value: fmtNum(p.preco_compra) }),
    barras: entrada({ id: "pg-ed-barras", value: p.codigo_barras || "" }),
    lote: entrada({ id: "pg-ed-lote", value: p.lote_serie || "" }),
    horas: entrada({ id: "pg-ed-horas", inputmode: "decimal", value: String(p.horas_trabalho || 0) }),
    vhora: dinheiro({ id: "pg-ed-vhora", value: fmtNum(p.valor_hora) }),
    margem: entrada({ id: "pg-ed-margem", inputmode: "decimal", value: String(Math.round((p.margem_lucro || 0.2) * 1000) / 10) }),
  };
  f.cat.id = "pg-ed-cat";
  call("produto_opcoes_cadastro").then((r) => {
    if (!r.ok) return;
    est.categorias = r.data.categorias;
    const atual = f.cat.value;
    f.cat.replaceChildren(...[...new Set([...r.data.categorias, atual].filter(Boolean))].map((c) => h("option", { value: c }, c)));
    f.cat.value = atual;
  });
  let arquivo = null;
  const erro = alerta();
  const lucro = h("p", { class: "tabular-nums pg-catalogo-lucro", "aria-live": "polite" });
  const rotuloImg = h("span", { class: "page-sub" }, p.imagem ? "Imagem atual mantida." : "Sem imagem.");
  const atualizarLucro = debounce(async () => {
    const c = lerDinheiro(f.custo), v = lerDinheiro(f.venda);
    if (c === null || v === null) return (lucro.textContent = "");
    const r = await call("produto_calcular_margem", c || "0", v || "0", f.qtd.value.trim() || "0");
    lucro.textContent = r.ok ? r.data.texto : "";
  }, 250);
  [f.custo, f.venda, f.qtd].forEach((i) => i.addEventListener("input", atualizarLucro));
  atualizarLucro();

  const montarDados = () => ({
    nome: f.nome.value, quantidade: f.qtd.value.trim(), categoria: f.cat.value, preco_venda: lerDinheiro(f.venda) ?? "x",
    preco_compra: lerDinheiro(f.custo) ?? "x", codigo_barras: f.barras.value, lote_serie: f.lote.value,
    horas_trabalho: f.horas.value.trim(), valor_hora: lerDinheiro(f.vhora) ?? "x", margem_pct: f.margem.value.trim(),
  });
  const btnCalc = h("button", { class: "btn", type: "button", id: "pg-ed-sugerir" }, "Calcular preço sugerido");
  btnCalc.addEventListener("click", async () => {
    mostrar(erro, "");
    const r = await call("produto_sugerir_preco", { custo_material: lerDinheiro(f.custo) ?? "x", horas_trabalho: f.horas.value.trim(), valor_hora: lerDinheiro(f.vhora) ?? "x", margem_pct: f.margem.value.trim(), risco_pct: "0" });
    if (!r.ok) return mostrar(erro, msgErro(r));
    f.venda.value = fmtNum(r.data.preco_sugerido);
    f.venda.dispatchEvent(new Event("input"));
    mostrarCalculo(r.data);
  });
  const btnSalvar = h("button", { class: "btn btn-primary", type: "submit", id: "pg-ed-salvar" }, "Salvar alterações");
  const form = h("form", { class: "stack", novalidate: true },
    erro,
    h("div", { class: "grid-2" }, campo("Nome", f.nome), campo("Categoria", f.cat), campo("Quantidade", f.qtd), campo("Preço de venda (R$)", f.venda), campo("Custo material (R$)", f.custo), campo("Código de barras", f.barras), campo("Lote / Nº série", f.lote), campo("Horas de trabalho", f.horas), campo("Valor da hora (R$)", f.vhora), campo("Margem de lucro (%)", f.margem)),
    lucro,
    h("div", { class: "pg-catalogo-linha" }, h("button", { class: "btn", type: "button", onClick: async () => { const a = await escolherArquivo(["imagem"]); if (a) { arquivo = a; rotuloImg.textContent = a.nome; } } }, icone("imagem", 18), "Alterar imagem"), rotuloImg),
    btnCalc,
    h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: () => m.fechar() }, "Cancelar"), btnSalvar));
  const m = modal({ titulo: `Editar produto`, corpo: form, largura: "720px" });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    mostrar(erro, "");
    btnSalvar.disabled = true;
    const res = await call("produto_atualizar", p.id, montarDados(), arquivo?.id || null);
    btnSalvar.disabled = false;
    if (!res.ok) return mostrar(erro, msgErro(res, "Erro"));
    toast(res.data.mensagem, "success");
    m.fechar();
    carregar();
  });
}

// ------------------------------------------------------------ editar tarefa
function editarTarefa(t) {
  const area = entrada({ id: "pg-et-area", value: t.area_local });
  const tarefa = entrada({ id: "pg-et-tarefa", value: t.tarefa });
  const prio = selecao(PRIORIDADES, t.prioridade, { id: "pg-et-prio" });
  const status = selecao(STATUS.slice(1), t.status, { id: "pg-et-status" });
  const erro = alerta();
  const form = h("form", { class: "stack", novalidate: true }, erro,
    campo("Área / Local", area), campo("Tarefa", tarefa), h("div", { class: "grid-2" }, campo("Prioridade", prio), campo("Status", status)),
    h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: () => m.fechar() }, "Cancelar"), h("button", { class: "btn btn-primary", type: "submit", id: "pg-et-salvar" }, "Salvar")));
  const m = modal({ titulo: "Editar tarefa", corpo: form });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    mostrar(erro, "");
    const res = await call("tarefa_atualizar", t.id, { area_local: area.value, tarefa: tarefa.value, prioridade: prio.value, status: status.value });
    if (!res.ok) return mostrar(erro, msgErro(res, "Erro"));
    toast(res.data.mensagem, "success");
    m.fechar();
    carregar();
  });
}
