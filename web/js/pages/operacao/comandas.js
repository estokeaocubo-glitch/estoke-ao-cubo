// Comandas (ação "comandas_dialog"): abertas, histórico e editor de itens.
// O fechamento com pagamento reaproveita o PDV e fica para o integrador: o botão Fechar mostra o aviso da ponte.
import { h, clear, toast, call, on, criarCiclo, cabecalho, abas, alertaErro, vazio, ganchos } from "./comum.js";

const ABAS = [["abertas", "Abertas"], ["historico", "Histórico"]];
const NOVAS = [["Balcão", "balcão"], ["Delivery", "delivery"], ["Retirada", "retirada"]];
const ROTULO_TIPO = { mesa: "Mesa", "balcão": "Balcão", delivery: "Delivery", retirada: "Retirada" };
const TAG_STATUS = { fechada: "pg-operacao-tag-verde", aberta: "pg-operacao-tag-laranja" };

let ciclo = null;
let estado = null;

export function renderComandas(content) {
  desmontarComandas();
  ciclo = criarCiclo(content);
  estado = { aba: "abertas", lista: { abertas: [], historico: [] }, editor: null, busca: "", categoria: "Todos", erro: "" };
  ciclo.aoDesmontar(
    on("restaurante_changed", () => {
      if (!ciclo?.ativo()) return;
      if (estado.editor) recarregarEditor();
      else carregarLista();
    })
  );
  const alvo = ganchos.comandaAlvo;
  ganchos.comandaAlvo = null;
  return alvo ? abrirEditor(alvo) : carregarLista();
}

export function desmontarComandas() {
  ciclo?.desmontar();
  ciclo = null;
  estado = null;
}

function mensagem(res, padrao) {
  return res?.error?.message || padrao;
}

async function carregarLista() {
  const res = await call("comanda_listar");
  if (!ciclo?.ativo()) return;
  estado.erro = res.ok ? "" : mensagem(res, "Não foi possível carregar as comandas.");
  if (res.ok) estado.lista = res.data;
  desenhar();
}

async function abrirEditor(id) {
  const res = await call("comanda_obter", id);
  if (!ciclo?.ativo()) return;
  if (!res.ok) {
    toast(mensagem(res, "Comanda não encontrada ou já fechada."), "danger");
    return carregarLista();
  }
  estado.editor = res.data;
  estado.busca = "";
  estado.categoria = "Todos";
  desenhar();
}

async function recarregarEditor() {
  const res = await call("comanda_obter", estado.editor.comanda.id);
  if (!ciclo?.ativo()) return;
  if (!res.ok) {
    estado.editor = null;
    return carregarLista();
  }
  estado.editor = res.data;
  desenhar();
}

function desenhar() {
  const { raiz } = ciclo;
  const buscaFoco = document.activeElement?.id === "cmd-busca";
  clear(raiz);
  raiz.append(estado.editor ? editor() : lista());
  if (buscaFoco) document.getElementById("cmd-busca")?.focus();
}

// ---------------------------------------------------------------------------- lista
function lista() {
  const novas = h(
    "div",
    { class: "pg-operacao-acoes" },
    NOVAS.map(([rotulo, tipo]) => h("button", { class: "btn btn-primary", type: "button", onClick: () => nova(tipo) }, `Nova: ${rotulo}`))
  );
  const painel = h("div", { role: "tabpanel", "aria-labelledby": `tab-cmd-${estado.aba}` });
  if (estado.erro) painel.append(alertaErro(estado.erro));
  painel.append(estado.aba === "abertas" ? abertas() : historico());
  return h(
    "div",
    { class: "stack" },
    cabecalho("Comandas", "Atendimentos abertos e o histórico dos últimos 30 dias.", "receipt", novas),
    abas(ABAS, estado.aba, (id) => {
      estado.aba = id;
      desenhar();
    }, "tab-cmd", "Seções de comandas"),
    painel
  );
}

function titulo(c) {
  const mesa = c.mesa_numero != null ? ` — Mesa ${c.mesa_numero}` : "";
  return `${ROTULO_TIPO[c.tipo] || c.tipo} · Comanda #${c.id}${mesa}`;
}

function abertas() {
  if (!estado.lista.abertas.length) return h("div", { class: "card glass-content" }, vazio("Nenhuma comanda aberta.", "Use um dos botões Nova acima."));
  return h(
    "div",
    { class: "stack", id: "cmd-abertas" },
    estado.lista.abertas.map((c) =>
      h(
        "article",
        { class: "card glass-content pg-operacao-comanda", "data-comanda-id": String(c.id) },
        h(
          "div",
          {},
          h("strong", {}, titulo(c)),
          h("div", { class: "page-sub" }, `Cliente: ${c.cliente} | Aberta: ${c.abertura} | Garçom: ${c.garcom || "—"}`),
          h("div", { class: "pg-operacao-total tabular-nums" }, `Total: R$ ${c.total}`)
        ),
        h(
          "div",
          { class: "pg-operacao-acoes" },
          h("button", { class: "btn btn-primary", type: "button", "aria-label": `Editar comanda ${c.id}`, onClick: () => abrirEditor(c.id) }, "Editar"),
          h("button", { class: "btn", type: "button", "aria-label": `Fechar comanda ${c.id}`, onClick: () => fechar(c.id) }, "Fechar")
        )
      )
    )
  );
}

function historico() {
  if (!estado.lista.historico.length) return h("div", { class: "card glass-content" }, vazio("Nenhum registro.", "Ainda não há comandas neste período."));
  return h(
    "div",
    { class: "card glass-content", id: "cmd-historico" },
    h(
      "ul",
      { class: "stack" },
      estado.lista.historico.map((c) =>
        h(
          "li",
          { class: "pg-operacao-comanda" },
          h("span", {}, `#${c.id} ${c.mesa_numero != null ? `Mesa ${c.mesa_numero}` : ROTULO_TIPO[c.tipo] || c.tipo} · ${c.abertura} · ${c.cliente}`),
          h("span", { class: "tabular-nums" }, `R$ ${c.total}`),
          h("span", { class: `pg-operacao-tag ${TAG_STATUS[c.status] || "pg-operacao-tag-roxo"}` }, c.status)
        )
      )
    )
  );
}

async function nova(tipo) {
  const res = await call("comanda_nova", tipo);
  if (!ciclo?.ativo()) return;
  if (!res.ok) return toast(mensagem(res, "Não foi possível abrir a comanda."), "danger");
  await abrirEditor(res.data.comanda_id);
}

async function fechar(id) {
  const res = await call("comanda_fechar", id);
  if (!ciclo?.ativo()) return;
  // Sem fechamento nesta versão: a ponte devolve o aviso (NOT_IMPLEMENTED) e a tela só o mostra.
  toast(res.ok ? "Comanda fechada." : mensagem(res, "Não foi possível fechar a comanda."), res.ok ? "success" : "warning");
}

// ---------------------------------------------------------------------------- editor
function editor() {
  const { comanda, itens, cardapio } = estado.editor;
  const categorias = ["Todos", ...new Set(cardapio.map((p) => p.categoria).filter(Boolean))];
  const filtro = estado.busca.trim().toLowerCase();
  const visiveis = cardapio.filter((p) => (!filtro || p.nome.toLowerCase().includes(filtro)) && (estado.categoria === "Todos" || p.categoria === estado.categoria));
  const busca = h("input", {
    class: "input",
    id: "cmd-busca",
    type: "search",
    placeholder: "Buscar item...",
    "aria-label": "Buscar item do cardápio",
    value: estado.busca,
    onInput: (ev) => {
      estado.busca = ev.target.value;
      desenhar();
    },
  });
  const cat = h(
    "select",
    { class: "select", "aria-label": "Categoria", onChange: (ev) => { estado.categoria = ev.target.value; desenhar(); } },
    categorias.map((c) => h("option", { value: c, selected: c === estado.categoria }, c))
  );
  return h(
    "div",
    { class: "stack" },
    cabecalho(titulo(comanda), `Cliente: ${comanda.cliente}`, "receipt", h("button", { class: "btn", type: "button", id: "cmd-voltar", onClick: voltar }, "Voltar às comandas")),
    h(
      "div",
      { class: "pg-operacao-duas-colunas" },
      h(
        "section",
        { class: "card glass-content stack" },
        h("div", { class: "card-title" }, "Cardápio"),
        h("div", { class: "pg-operacao-acoes" }, busca, cat),
        visiveis.length
          ? h("ul", { class: "stack pg-operacao-lista", id: "cmd-cardapio" }, visiveis.map(linhaProduto))
          : vazio("Nenhum produto cadastrado.", cardapio.length ? "Nada corresponde à busca." : "Cadastre produtos para vender na comanda.")
      ),
      h(
        "section",
        { class: "card glass-content stack" },
        h("div", { class: "card-title" }, "Itens do pedido"),
        itens.length ? h("ul", { class: "stack pg-operacao-lista", id: "cmd-itens" }, itens.map(linhaItem)) : vazio("Nenhum item adicionado.", "Use o cardápio ao lado."),
        h("div", { class: "pg-operacao-total tabular-nums", id: "cmd-total" }, `Total: R$ ${comanda.total}`),
        h("div", { class: "pg-operacao-acoes" }, h("button", { class: "btn btn-primary", type: "button", id: "cmd-fechar", onClick: () => fechar(comanda.id) }, "Fechar comanda"))
      )
    )
  );
}

function voltar() {
  estado.editor = null;
  carregarLista();
}

function linhaProduto(p) {
  const obs = h("input", { class: "input", type: "text", placeholder: "Obs...", "aria-label": `Observação de ${p.nome}`, maxlength: "200" });
  const qtd = h("input", { class: "input tabular-nums", type: "text", inputmode: "numeric", value: "1", "aria-label": `Quantidade de ${p.nome}` });
  return h(
    "li",
    { class: "pg-operacao-comanda", "data-produto-id": String(p.id) },
    h("span", {}, h("strong", {}, p.nome), h("span", { class: "page-sub" }, ` R$ ${p.preco} · Est: ${p.estoque ?? "—"}`)),
    h(
      "span",
      { class: "pg-operacao-prod-acoes" },
      obs,
      qtd,
      h("button", { class: "btn btn-primary", type: "button", "aria-label": `Adicionar ${p.nome}`, onClick: () => adicionar(p, qtd.value, obs.value) }, "+")
    )
  );
}

function linhaItem(i) {
  return h(
    "li",
    { class: "pg-operacao-comanda", "data-item-id": String(i.id) },
    h("span", {}, h("strong", {}, `${i.quantidade}x ${i.produto_nome}`), h("span", { class: "page-sub" }, ` R$ ${i.subtotal}${i.observacao ? ` · ${i.observacao}` : ""}`)),
    h(
      "span",
      { class: "pg-operacao-acoes" },
      h("span", { class: "pg-operacao-tag pg-operacao-tag-azul" }, i.status),
      i.proximo_status ? h("button", { class: "btn", type: "button", "aria-label": `Avançar ${i.produto_nome} para ${i.proximo_status}`, onClick: () => agir("comanda_item_avancar", i.id) }, `→ ${i.proximo_status}`) : null,
      h("button", { class: "btn btn-danger", type: "button", "aria-label": `Remover ${i.produto_nome}`, onClick: () => agir("comanda_item_remover", i.id) }, "✕")
    )
  );
}

async function adicionar(p, quantidade, observacao) {
  const res = await call("comanda_item_adicionar", estado.editor.comanda.id, { produto_id: p.id, quantidade, observacao });
  if (!ciclo?.ativo()) return;
  if (!res.ok) return toast(mensagem(res, "Não foi possível adicionar o item."), "danger");
  estado.editor = res.data;
  desenhar();
}

async function agir(metodo, itemId) {
  const res = await call(metodo, estado.editor.comanda.id, itemId);
  if (!ciclo?.ativo()) return;
  if (!res.ok) return toast(mensagem(res, "Não foi possível atualizar o item."), "danger");
  estado.editor = res.data;
  desenhar();
}
