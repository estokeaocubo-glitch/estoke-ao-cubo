// Telas CATEGORIAS ("categorias_manager") e FORNECEDORES ("fornecedores_manager"): cadastros auxiliares do catálogo.
import { h, clear, toast, call, on, cabecalho, campo, entrada, abas, alerta, mostrar, msgErro, vazio, icone, modal, confirmar, fecharModais } from "./ui.js";

let est = null;

// ---------------------------------------------------------------- CATEGORIAS
export function renderCategorias(content) {
  const raiz = h("div", { class: "page pg-catalogo-categorias" });
  clear(content);
  content.append(raiz);
  est = { raiz, tipo: "produto", cancelar: [] };
  est.cancelar.push(on("catalogo_changed", (ev) => est?.raiz.isConnected && ev?.entidade === "categoria" && carregarArvore()));
  desenharCategorias();
}

export function desmontarCategorias() {
  fecharModais();
  est?.cancelar.forEach((f) => f());
  est = null;
}

function desenharCategorias() {
  clear(est.raiz);
  est.raiz.append(
    cabecalho({ titulo: "Gerenciar categorias", sub: "Organize categorias, subcategorias, sub-subcategorias e tamanhos.", icon: "tag" }),
    abas([["produto", "Categorias de Produto"], ["gasto", "Categorias de Gasto"]], est.tipo, (id) => { est.tipo = id; desenharCategorias(); }, "Tipo de categoria")
  );
  const nova = entrada({ id: "pg-cat-nova", placeholder: "Ex: Camisa, Calça, Acessórios..." });
  const erro = alerta();
  const btn = h("button", { class: "btn btn-primary", type: "button", id: "pg-cat-add" }, "Adicionar Categoria");
  btn.addEventListener("click", async () => {
    mostrar(erro, "");
    const res = await call("categoria_salvar", { tipo: est.tipo, nivel: "categoria", nome: nova.value });
    if (!res.ok) return mostrar(erro, msgErro(res));
    nova.value = "";
    toast(res.data.mensagem, "success");
  });
  nova.addEventListener("keydown", (ev) => ev.key === "Enter" && btn.click());
  est.arvore = h("div", { class: "stack", id: "pg-cat-arvore", "aria-live": "polite" });
  est.raiz.append(
    h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Nova categoria"),
      h("div", { class: "pg-catalogo-linha" }, campo("Nova Categoria", nova), btn), erro),
    est.arvore
  );
  carregarArvore();
}

async function carregarArvore() {
  const tipo = est.tipo;
  const res = await call("categoria_arvore", tipo);
  if (!est || tipo !== est.tipo) return;
  clear(est.arvore);
  if (!res.ok) return est.arvore.append(h("div", { class: "alert alert-danger", role: "alert" }, msgErro(res, "Erro ao carregar as categorias.")));
  if (!res.data.categorias.length) return est.arvore.append(vazio("Nenhuma categoria cadastrada."));
  for (const cat of res.data.categorias) est.arvore.append(cartaoCategoria(cat));
}

/** Remoção que o legado confirmava (categoria e subcategoria) ou não (sub-subcategoria e tamanho). */
async function remover(dados, confirmacao) {
  if (confirmacao && !(await confirmar("Confirmar", confirmacao, { rotulo: "Remover", perigo: true }))) return;
  const res = await call("categoria_remover", { tipo: est.tipo, ...dados });
  if (!res.ok) toast(msgErro(res), "danger");
}

function botaoRemover(rotulo, aoClicar) {
  return h("button", { class: "btn btn-ghost btn-icon", type: "button", "aria-label": rotulo, title: rotulo, onClick: aoClicar }, icone("x", 16));
}

function pedirNome(titulo, dica, nivel, categoria, subcategoria) {
  const nome = entrada({ id: "pg-cat-nome", placeholder: dica });
  const erro = alerta();
  const form = h("form", { class: "stack", novalidate: true }, erro, campo(titulo, nome, { dica }),
    h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: () => m.fechar() }, "Cancelar"), h("button", { class: "btn btn-primary", type: "submit", id: "pg-cat-nome-ok" }, "Adicionar")));
  const m = modal({ titulo: "Novo item", corpo: form, largura: "420px" });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    mostrar(erro, "");
    const res = await call("categoria_salvar", { tipo: est.tipo, nivel, categoria, subcategoria, nome: nome.value });
    if (!res.ok) return mostrar(erro, msgErro(res));
    m.fechar();
  });
}

function chips(rotulo, nomes, aoRemover) {
  if (!nomes.length) return null;
  return h("div", { class: "pg-catalogo-chips", "aria-label": rotulo }, nomes.map((n) => h("span", { class: "badge pg-catalogo-chip" }, n, botaoRemover(`Remover ${n}`, () => aoRemover(n)))));
}

function cartaoCategoria(cat) {
  const subs = cat.subcategorias.map((s) => h("div", { class: "pg-catalogo-sub", dataset: { sub: s.nome } },
    h("div", { class: "row-between" },
      h("strong", {}, s.nome),
      h("div", { class: "pg-catalogo-acoes" },
        h("button", { class: "btn btn-ghost", type: "button", "data-acao": "sub-subcategoria", onClick: () => pedirNome(`Nova sub-subcategoria em '${s.nome}'`, "Ex: Estampada, Lisa, Bordada...", "sub_subcategoria", cat.nome, s.nome) }, "+ Sub-Subcat"),
        h("button", { class: "btn btn-ghost", type: "button", "data-acao": "tamanho", onClick: () => pedirNome(`Tamanho para '${s.nome}'`, "Ex: P, M, G, GG, 38, 40...", "tamanho", cat.nome, s.nome) }, "+ Tamanho"),
        botaoRemover(`Remover subcategoria ${s.nome}`, () => remover({ nivel: "subcategoria", categoria: cat.nome, nome: s.nome }, `Remover subcategoria '${s.nome}'?`))
      )),
    chips(`Sub-subcategorias de ${s.nome}`, s.sub_subcategorias, (n) => remover({ nivel: "sub_subcategoria", categoria: cat.nome, subcategoria: s.nome, nome: n })),
    chips(`Tamanhos de ${s.nome}`, s.tamanhos, (n) => remover({ nivel: "tamanho", categoria: cat.nome, subcategoria: s.nome, nome: n }))
  ));
  return h("section", { class: "card glass-content stack", dataset: { cat: cat.nome } },
    h("div", { class: "row-between" },
      h("div", { class: "card-title" }, cat.nome),
      h("div", { class: "pg-catalogo-acoes" },
        h("button", { class: "btn", type: "button", "data-acao": "subcategoria", onClick: () => pedirNome(`Nova subcategoria em '${cat.nome}'`, "Ex: Malha, Linho, Jeans...", "subcategoria", cat.nome, "") }, "+ Subcategoria"),
        botaoRemover(`Remover categoria ${cat.nome}`, () => remover({ nivel: "categoria", nome: cat.nome }, `Remover categoria '${cat.nome}' e todas suas subcategorias?`)))),
    subs.length ? h("div", { class: "stack" }, subs) : null
  );
}

// ---------------------------------------------------------------- FORNECEDORES
const CAMPOS_FORNECEDOR = [["nome", "Nome"], ["contato", "Contato"], ["produto_fornecido", "Produto Fornecido"]];

export function renderFornecedores(content) {
  const raiz = h("div", { class: "page pg-catalogo-fornecedores" });
  clear(content);
  content.append(raiz);
  est = { raiz, cancelar: [] };
  est.cancelar.push(on("catalogo_changed", (ev) => est?.raiz.isConnected && ev?.entidade === "fornecedor" && carregarFornecedores()));
  const campos = CAMPOS_FORNECEDOR.map(([chave, rotulo]) => [chave, entrada({ id: `pg-forn-${chave}`, placeholder: `Digite ${rotulo.toLowerCase()}...` }), rotulo]);
  const erro = alerta();
  const btn = h("button", { class: "btn btn-primary", type: "button", id: "pg-forn-add" }, "Adicionar");
  btn.addEventListener("click", async () => {
    mostrar(erro, "");
    const res = await call("fornecedor_adicionar", Object.fromEntries(campos.map(([c, el]) => [c, el.value])));
    if (!res.ok) return mostrar(erro, msgErro(res));
    campos.forEach(([, el]) => { el.value = ""; });
    toast(res.data.mensagem, "success");
  });
  est.lista = h("div", { class: "stack", "aria-live": "polite" });
  raiz.append(
    cabecalho({ titulo: "Fornecedores", sub: "Cadastre quem abastece a sua loja.", icon: "caixa" }),
    h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Adicionar Fornecedores"),
      h("div", { class: "grid-2" }, campos.map(([, el, rotulo]) => campo(rotulo, el))), erro, h("div", { class: "row-end" }, btn)),
    h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Lista de Fornecedores"), est.lista)
  );
  carregarFornecedores();
}

export function desmontarFornecedores() {
  fecharModais();
  est?.cancelar.forEach((f) => f());
  est = null;
}

async function carregarFornecedores() {
  const res = await call("fornecedor_listar");
  if (!est) return;
  clear(est.lista);
  if (!res.ok) return est.lista.append(h("div", { class: "alert alert-danger", role: "alert" }, msgErro(res, "Erro ao carregar os fornecedores.")));
  const itens = res.data.fornecedores;
  if (!itens.length) return est.lista.append(vazio("Nenhum item encontrado."));
  est.lista.append(h("ul", { class: "mov-list", "aria-label": "Fornecedores cadastrados" }, itens.map((f) => h("li", { class: "mov-item", dataset: { fornId: String(f.id) } },
    h("span", {}, [f.nome, f.contato, f.produto_fornecido].filter(Boolean).join(" - ")),
    h("button", { class: "btn btn-ghost", type: "button", "data-acao": "remover", "aria-label": `Deletar ${f.nome}`, onClick: async () => {
      if (!(await confirmar("Confirmar", "Remover este item?", { rotulo: "Remover", perigo: true }))) return;
      const r = await call("fornecedor_remover", f.id);
      toast(r.ok ? r.data.mensagem : msgErro(r), r.ok ? "success" : "danger");
    } }, "Deletar")))));
}
