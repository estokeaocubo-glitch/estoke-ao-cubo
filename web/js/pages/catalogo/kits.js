// Tela KITS (ação "kit_manager"): monta kits virtuais (estoque calculado pelos componentes) e lista os existentes.
import { h, clear, toast, call, on, cabecalho, campo, entrada, dinheiro, alerta, mostrar, msgErro, vazio, fmtNum, icone, lerDinheiro, modal, fecharModais } from "./ui.js";

let est = null;

export function renderKits(content) {
  const raiz = h("div", { class: "page pg-catalogo-kits" });
  clear(content);
  content.append(raiz);
  est = { raiz, produtos: [], kits: [], itens: [], cancelar: [] };
  est.cancelar.push(on("catalogo_changed", () => est?.raiz.isConnected && carregar()));
  carregar();
}

export function desmontarKits() {
  fecharModais();
  est?.cancelar.forEach((f) => f());
  est = null;
}

async function carregar() {
  const res = await call("kit_listar");
  if (!est) return;
  clear(est.raiz);
  if (!res.ok) return est.raiz.append(h("div", { class: "alert alert-danger", role: "alert" }, msgErro(res, "Erro ao carregar os kits.")));
  est.produtos = res.data.produtos;
  est.kits = res.data.kits;
  est.raiz.append(
    cabecalho({ titulo: "Kits", sub: "Combine produtos em um kit com preço fixo; o estoque do kit é calculado pelos componentes.", icon: "kit" }),
    h("div", { class: "pg-catalogo-cols" }, painelEscolha(), painelComposicao()),
    painelExistentes()
  );
  atualizarComposicao();
}

function painelEscolha() {
  const busca = entrada({ id: "pg-kit-busca", type: "search", placeholder: "Buscar produto..." });
  const lista = h("div", { class: "pg-catalogo-seletor", "aria-label": "Produtos disponíveis" });
  const desenhar = () => {
    clear(lista);
    const termo = busca.value.trim().toLowerCase();
    const itens = est.produtos.filter((p) => p.nome.toLowerCase().includes(termo));
    if (!itens.length) return lista.append(vazio("Nenhum produto encontrado."));
    for (const p of itens) {
      lista.append(h("div", { class: "pg-catalogo-item", dataset: { prodId: String(p.id) } }, h("span", {}, p.nome),
        h("button", { class: "btn btn-icon", type: "button", "aria-label": `Adicionar ${p.nome} ao kit`, onClick: () => pedirQuantidade(p) }, icone("mais", 16))));
    }
  };
  busca.addEventListener("input", desenhar);
  desenhar();
  return h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Produtos"), campo("Buscar", busca), lista);
}

function pedirQuantidade(p) {
  const qtd = entrada({ id: "pg-kit-qtd", inputmode: "numeric", value: "1" });
  const erro = alerta();
  const form = h("form", { class: "stack", novalidate: true }, erro, campo(`Quantidade de "${p.nome}" no kit`, qtd),
    h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: () => m.fechar() }, "Cancelar"), h("button", { class: "btn btn-primary", type: "submit", id: "pg-kit-qtd-ok" }, "Adicionar")));
  const m = modal({ titulo: "Composição", corpo: form, largura: "380px" });
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const n = Number(qtd.value.trim());
    if (!Number.isInteger(n) || n <= 0) return mostrar(erro, "Quantidade inválida.");
    est.itens.push({ nome: p.nome, quantidade: n });
    m.fechar();
    atualizarComposicao();
  });
}

function painelComposicao() {
  est.nome = entrada({ id: "pg-kit-nome", placeholder: "Nome do kit" });
  est.preco = dinheiro({ id: "pg-kit-preco" });
  est.erro = alerta();
  est.comp = h("ul", { class: "mov-list", "aria-label": "Composição do kit" });
  est.soma = h("p", { class: "tabular-nums page-sub", id: "pg-kit-soma", "aria-live": "polite" });
  const btn = h("button", { class: "btn btn-primary", type: "button", id: "pg-kit-salvar" }, "Salvar kit");
  btn.addEventListener("click", async () => {
    mostrar(est.erro, "");
    btn.disabled = true;
    const res = await call("kit_salvar", { nome: est.nome.value, preco_venda: lerDinheiro(est.preco) ?? "x", itens: est.itens });
    btn.disabled = false;
    if (!res.ok) return mostrar(est.erro, msgErro(res));
    toast(res.data.mensagem, "success");
    est.itens = [];
    carregar();
  });
  return h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Composição"), est.comp, est.soma,
    h("div", { class: "grid-2" }, campo("Nome do kit", est.nome), campo("Preço de venda fixo/promo (R$)", est.preco)), est.erro, h("div", { class: "row-end" }, btn));
}

function atualizarComposicao() {
  clear(est.comp);
  let soma = 0;
  if (!est.itens.length) est.comp.append(h("li", { class: "page-sub" }, "Nenhum produto na composição."));
  est.itens.forEach((it, i) => {
    const prod = est.produtos.find((p) => p.nome === it.nome);
    if (prod) soma += Number(prod.preco_compra) * it.quantidade;
    est.comp.append(h("li", { class: "mov-item" }, h("span", {}, `${it.quantidade}un - ${it.nome}`),
      h("button", { class: "btn btn-ghost btn-icon", type: "button", "aria-label": `Remover ${it.nome}`, onClick: () => { est.itens.splice(i, 1); atualizarComposicao(); } }, icone("x", 16))));
  });
  est.soma.textContent = `Soma dos produtos (custo): R$ ${fmtNum(soma)}`;
}

function painelExistentes() {
  const corpo = est.kits.length
    ? h("ul", { class: "mov-list", "aria-label": "Kits cadastrados" }, est.kits.map((k) => h("li", { class: "mov-item", dataset: { kitId: String(k.id) } },
        h("div", {}, h("strong", {}, k.nome), h("div", { class: "page-sub" }, k.componentes.map((c) => `${c.quantidade}x ${c.nome}`).join(", "))),
        h("div", { class: "tabular-nums" }, `R$ ${fmtNum(k.preco_venda)} · `, h("span", { class: "badge" }, `${k.disponivel} disponível(is)`)))))
    : vazio("Nenhum kit cadastrado.");
  return h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Kits cadastrados"), corpo);
}
