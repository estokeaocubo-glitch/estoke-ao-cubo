// Blocos de interface compartilhados pelas telas da Frente A (catálogo/estoque).
// Só monta DOM com h()/textContent (nunca innerHTML com dado da ponte) e usa as classes dos componentes.
import { h, clear, toast } from "../../dom.js";
import { call } from "../../bridge-client.js";
import { applyMoneyInput, normalizarParaDecimalString, formatBRL } from "../../money.js";

export { h, clear, toast, call, applyMoneyInput, normalizarParaDecimalString, formatBRL };

const ICONES = {
  caixa: '<path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="m3 8 9 5 9-5M12 13v8"/>',
  lista: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="3.5" cy="6" r="1"/><circle cx="3.5" cy="12" r="1"/><circle cx="3.5" cy="18" r="1"/>',
  mais: '<path d="M12 5v14M5 12h14"/>',
  kit: '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M8 8V6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18"/>',
  tag: '<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1"/>',
  troca: '<path d="M7 4 3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"/>',
  prancheta: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4h6v3H9zM9 12h6M9 16h4"/>',
  panela: '<path d="M4 11h16v7a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3zM2 11h20M8 7c0-2 2-2 2-4M14 7c0-2 2-2 2-4"/>',
  carrinho: '<circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/><path d="M2 3h3l2.2 11a2 2 0 0 0 2 1.6h8.6a2 2 0 0 0 2-1.5L21 7H6"/>',
  lixeira: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  editar: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
  arquivo: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 13h6M9 17h6"/>',
  imagem: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.5"/><path d="m21 16-5-5-9 9"/>',
  qr: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM18 14h3v7h-7v-3"/>',
  alerta: '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><path d="M12 9v4M12 17h.01"/>',
  check: '<path d="m5 12 5 5L20 7"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  busca: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  cadeado: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  folha: '<path d="M5 21c0-9 5-15 15-16 0 10-6 15-15 16zM5 21l8-8"/>',
};

/** Ícone SVG inline (stroke 1.75, currentColor), igual à família de icons.js. */
export function icone(nome, size = 20) {
  const tpl = document.createElement("template");
  tpl.innerHTML = `<svg viewBox="0 0 24 24" width="${Number(size)}" height="${Number(size)}" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONES[nome] || ICONES.caixa}</svg>`;
  return tpl.content.firstElementChild;
}

let seq = 0;
/** Id único para ligar label e campo. */
export function novoId(prefixo = "cat") {
  seq += 1;
  return `${prefixo}-${seq}`;
}

export function cabecalho({ titulo, sub, icon = "caixa", direita = null }) {
  return h(
    "header",
    { class: "page-head" },
    h(
      "div",
      {},
      h("div", { class: "page-title-row" }, h("span", { class: "page-icon", "aria-hidden": "true" }, icone(icon)), h("h1", {}, titulo)),
      h("p", { class: "page-sub" }, sub)
    ),
    direita
  );
}

/** Abas com role=tablist e navegação por setas. `defs` = [[id, rótulo]]. */
export function abas(defs, ativa, aoTrocar, rotulo = "Seções") {
  const prefixo = novoId("tab");
  const barra = h("div", { class: "tabs", role: "tablist", "aria-label": rotulo });
  defs.forEach(([id, texto], idx) => {
    const sel = id === ativa;
    barra.append(
      h(
        "button",
        {
          class: "tab-btn",
          type: "button",
          role: "tab",
          id: `${prefixo}-${id}`,
          dataset: { aba: id },
          "aria-selected": sel ? "true" : "false",
          tabindex: sel ? "0" : "-1",
          onClick: () => aoTrocar(id),
          onKeydown: (ev) => {
            if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
            ev.preventDefault();
            const prox = defs[(idx + (ev.key === "ArrowRight" ? 1 : -1) + defs.length) % defs.length][0];
            aoTrocar(prox);
            requestAnimationFrame(() => document.getElementById(`${prefixo}-${prox}`)?.focus());
          },
        },
        texto
      )
    );
  });
  return barra;
}

export function campo(rotulo, controle, { dica = null, classe = "" } = {}) {
  if (!controle.id) controle.id = novoId("f");
  return h("div", { class: `field ${classe}`.trim() }, h("label", { for: controle.id }, rotulo), controle, dica ? h("span", { class: "page-sub" }, dica) : null);
}

export function entrada(attrs = {}) {
  return h("input", { class: "input", type: "text", autocomplete: "off", ...attrs });
}

export function dinheiro(attrs = {}) {
  return applyMoneyInput(h("input", { class: "input", type: "text", autocomplete: "off", placeholder: "0,00", ...attrs }));
}

export function selecao(opcoes, valor = "", attrs = {}) {
  const sel = h("select", { class: "select", ...attrs });
  for (const op of opcoes) {
    const [v, t] = Array.isArray(op) ? op : [op, op];
    sel.append(h("option", { value: v }, t));
  }
  if (valor !== "" && valor !== null && valor !== undefined) sel.value = String(valor);
  return sel;
}

export function alerta(tipo = "danger") {
  return h("div", { class: `alert alert-${tipo}`, role: tipo === "danger" ? "alert" : "status", hidden: true });
}

export function mostrar(caixa, texto) {
  caixa.textContent = texto || "";
  caixa.hidden = !texto;
}

export function msgErro(res, padrao = "Não foi possível concluir a operação.") {
  return res?.error?.message || padrao;
}

export function vazio(texto) {
  return h("p", { class: "page-sub pg-catalogo-vazio", role: "status" }, texto);
}

export function debounce(fn, ms = 300) {
  let t = null;
  const f = (...a) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...a), ms);
  };
  f.cancelar = () => clearTimeout(t);
  return f;
}

/** Texto decimal da ponte -> "1.234,50" (sem prefixo). */
export function fmtNum(valor) {
  const n = Number(valor);
  return Number.isFinite(n) ? n.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "0,00";
}

export function fmtQtd(valor) {
  const n = Number(valor);
  if (!Number.isFinite(n)) return "0";
  return Number.isInteger(n) ? String(n) : n.toLocaleString("pt-BR", { maximumFractionDigits: 3 });
}

export function fmtData(iso) {
  if (!iso) return "—";
  const d = new Date(String(iso).replace(" ", "T"));
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16).replace("T", " ");
  return d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

/** Tabela simples: colunas [{rotulo, num?, render(linha)}]. */
export function tabela(colunas, linhas, { rotulo = "Tabela", aoLinha = null } = {}) {
  const thead = h("thead", {}, h("tr", {}, colunas.map((c) => h("th", { scope: "col", class: c.num ? "num" : "" }, c.rotulo))));
  const tbody = h("tbody", {});
  for (const lin of linhas) {
    const tr = h("tr", {}, colunas.map((c) => h("td", { class: c.num ? "num" : "" }, c.render(lin))));
    if (aoLinha) aoLinha(tr, lin);
    tbody.append(tr);
  }
  return h("div", { class: "table-wrap" }, h("table", { class: "data-table", "aria-label": rotulo }, thead, tbody));
}

// ---------------------------------------------------------------- modais
const pilha = [];

function aoEsc(ev) {
  if (ev.key !== "Escape" || !pilha.length) return;
  ev.preventDefault();
  ev.stopPropagation();
  pilha[pilha.length - 1].fechar();
}

/**
 * Modal acessível sobre #modal-root. Devolve {el, corpo, fechar}. Vários modais empilham;
 * Esc e clique no fundo fecham só o do topo.
 */
export function modal({ titulo, corpo, acoes = null, largura = "560px", aoFechar = null, rotuloFechar = "Fechar" }) {
  const host = document.getElementById("modal-root");
  const idTitulo = novoId("pg-catalogo-modal");
  let fechado = false;
  const fundo = h("div", { class: "modal-backdrop pg-catalogo-fundo" });
  const fechar = (valor) => {
    if (fechado) return;
    fechado = true;
    const i = pilha.findIndex((m) => m.fundo === fundo);
    if (i >= 0) pilha.splice(i, 1);
    if (!pilha.length) document.removeEventListener("keydown", aoEsc, true);
    fundo.remove();
    if (aoFechar) aoFechar(valor);
  };
  const el = h(
    "div",
    { class: "modal glass-modal pg-catalogo-modal", role: "dialog", "aria-modal": "true", "aria-labelledby": idTitulo, style: { width: `min(${largura}, 100%)` } },
    h(
      "div",
      { class: "row-between" },
      h("h2", { id: idTitulo }, titulo),
      h("button", { class: "btn btn-ghost btn-icon", type: "button", "aria-label": rotuloFechar, onClick: () => fechar(null) }, icone("x", 18))
    ),
    corpo,
    acoes ? h("div", { class: "modal-actions" }, acoes) : null
  );
  fundo.append(el);
  fundo.addEventListener("click", (ev) => {
    if (ev.target === fundo) fechar(null);
  });
  if (!pilha.length) document.addEventListener("keydown", aoEsc, true);
  pilha.push({ fundo, fechar });
  host.append(fundo);
  requestAnimationFrame(() => el.querySelector("input, select, textarea, button.btn-primary")?.focus());
  return { el, fechar };
}

/** Fecha todos os modais abertos por esta frente (desmontagem da tela). */
export function fecharModais() {
  while (pilha.length) pilha[pilha.length - 1].fechar();
}

/** Confirmação com Promise<boolean>. */
export function confirmar(titulo, mensagem, { rotulo = "Confirmar", perigo = false } = {}) {
  return new Promise((resolve) => {
    let respondeu = false;
    const responder = (v) => {
      if (respondeu) return;
      respondeu = true;
      resolve(v);
      m.fechar();
    };
    const m = modal({
      titulo,
      largura: "420px",
      aoFechar: () => {
        if (!respondeu) {
          respondeu = true;
          resolve(false);
        }
      },
      corpo: h("p", {}, mensagem),
      acoes: [
        h("button", { class: "btn", type: "button", onClick: () => responder(false) }, "Cancelar"),
        h("button", { class: `btn ${perigo ? "btn-danger" : "btn-primary"}`, type: "button", dataset: { confirmar: "1" }, onClick: () => responder(true) }, rotulo),
      ],
    });
  });
}

/** Seleciona arquivo/pasta pelo seletor do app; devolve {id, nome} ou null. */
export async function escolherArquivo(tipos) {
  const res = tipos === "pasta" ? await call("selecionar_pasta") : await call("selecionar_arquivo", tipos);
  if (!res.ok) {
    toast(msgErro(res, "Não foi possível abrir o seletor."), "danger");
    return null;
  }
  return res.data || null;
}

/** Modal "Cálculo Realizado" da precificação (preço, custo base e fórmula, como o legado). */
export function mostrarCalculo(d) {
  return modal({
    titulo: "Cálculo Realizado",
    largura: "480px",
    corpo: h("div", { class: "stack" },
      h("p", { class: "tabular-nums", id: "pg-calculo-preco" }, `Preço Sugerido: R$ ${fmtNum(d.preco_sugerido)}`),
      h("pre", { class: "pg-catalogo-detalhes", id: "pg-calculo-detalhes" }, `Custo Base: R$ ${fmtNum(d.custo_base)}\nFórmula: ${d.detalhes}`)),
  });
}

/** Lê o <input> de dinheiro como texto decimal; null se inválido; "" se vazio. */
export function lerDinheiro(input) {
  return normalizarParaDecimalString(input.value);
}

/** Assina o evento catalogo_changed e devolve a função de cancelamento. */
export { on } from "../../bridge-client.js";
