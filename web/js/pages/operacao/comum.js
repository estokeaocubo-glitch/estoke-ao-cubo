// Peças compartilhadas pelas telas da Frente C (operação/config/IA).
// Dados vindos da ponte entram sempre por textContent (via h()), nunca por innerHTML.
import { h, clear, toast } from "../../dom.js";
import { call, on } from "../../bridge-client.js";

export { h, clear, toast, call, on };

// Ícones locais (stroke 1.75, currentColor, mesma família de icons.js). Criados via <template> (CSP offline).
const ICONES = {
  users: '<circle cx="9" cy="8" r="3.2"/><path d="M3 20a6 6 0 0 1 12 0M16 5.2a3.2 3.2 0 0 1 0 5.6M18 14.2a6 6 0 0 1 3 5.8"/>',
  badge: '<rect x="4" y="3" width="16" height="18" rx="2"/><circle cx="12" cy="10" r="2.6"/><path d="M8 17a4 4 0 0 1 8 0"/>',
  note: '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7M9 17h5"/>',
  table: '<rect x="3" y="6" width="18" height="4" rx="1.5"/><path d="M6 10v9M18 10v9M9 19h6"/>',
  receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/>',
  flame: '<path d="M12 3c1 3 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-6 1-9z"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/>',
  store: '<path d="M4 9 5.5 4h13L20 9M4 9h16v11H4zM4 9a2.7 2.7 0 0 0 5.3 0 2.7 2.7 0 0 0 5.4 0A2.7 2.7 0 0 0 20 9M10 20v-5h4v5"/>',
  tasks: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="m8 12 3 3 5-6"/>',
  spark: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M18 6l-2.5 2.5M8.5 15.5 6 18"/>',
};

export function icone(nome, tamanho = 22) {
  const tpl = document.createElement("template");
  tpl.innerHTML = `<svg viewBox="0 0 24 24" width="${Number(tamanho)}" height="${Number(tamanho)}" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONES[nome] || ICONES.note}</svg>`;
  return tpl.content.firstElementChild;
}

/** Ciclo de vida de uma tela: raiz, flag de montada e limpeza (timers, assinaturas de evento). */
export function criarCiclo(content) {
  clear(content);
  const raiz = h("div", { class: "page pg-operacao-raiz" });
  content.append(raiz);
  const limpezas = [];
  let vivo = true;
  return {
    raiz,
    ativo: () => vivo && raiz.isConnected,
    aoDesmontar(fn) {
      limpezas.push(fn);
      return fn;
    },
    desmontar() {
      vivo = false;
      while (limpezas.length) {
        try {
          limpezas.pop()();
        } catch (e) {
          console.error(e);
        }
      }
    },
  };
}

export function cabecalho(titulo, sub, nomeIcone, direita = null) {
  return h(
    "header",
    { class: "page-head" },
    h(
      "div",
      {},
      h("div", { class: "page-title-row" }, h("span", { class: "page-icon", "aria-hidden": "true" }, icone(nomeIcone)), h("h1", {}, titulo)),
      h("p", { class: "page-sub" }, sub)
    ),
    direita
  );
}

/** Abas acessíveis (tablist com setas). `defs` = [[id, rótulo]]; `aoMudar(id)` redesenha. */
export function abas(defs, atual, aoMudar, prefixo, rotulo = "Seções") {
  const barra = h("div", { class: "tabs", role: "tablist", "aria-label": rotulo });
  defs.forEach(([id, texto], idx) => {
    const sel = atual === id;
    barra.append(
      h(
        "button",
        {
          class: "tab-btn",
          type: "button",
          role: "tab",
          id: `${prefixo}-${id}`,
          "aria-selected": sel ? "true" : "false",
          tabindex: sel ? "0" : "-1",
          onClick: () => aoMudar(id),
          onKeydown: (ev) => {
            if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
            ev.preventDefault();
            const prox = defs[(idx + (ev.key === "ArrowRight" ? 1 : -1) + defs.length) % defs.length][0];
            aoMudar(prox);
            requestAnimationFrame(() => document.getElementById(`${prefixo}-${prox}`)?.focus());
          },
        },
        texto
      )
    );
  });
  return barra;
}

export function alertaErro(texto) {
  return h("div", { class: "alert alert-danger", role: "alert" }, texto);
}

export function vazio(titulo, texto) {
  return h("div", { class: "empty" }, h("strong", {}, titulo), h("span", {}, texto));
}

export function campo(rotulo, entrada, id, dica = null) {
  entrada.id = id;
  return h("div", { class: "field" }, h("label", { for: id }, rotulo), entrada, dica ? h("span", { class: "page-sub" }, dica) : null);
}

export function entrada(attrs = {}) {
  return h("input", { class: "input", type: "text", autocomplete: "off", ...attrs });
}

/** Mostra a mensagem de erro de uma resposta da ponte dentro de um alerta ou toast. */
export function mostrarErro(caixa, res, padrao) {
  const msg = res?.error?.message || padrao;
  if (caixa) {
    caixa.textContent = msg;
    caixa.hidden = false;
  } else {
    toast(msg, "danger");
  }
}

/** Confirmação modal (substitui o askyesno do legado). Resolve true/false. */
export function confirmar({ titulo = "Confirmar", mensagem, rotuloOk = "Confirmar", perigo = false }) {
  const host = document.getElementById("modal-root");
  if (!host) return Promise.resolve(false);
  return new Promise((resolve) => {
    let fim = false;
    const encerrar = (v) => {
      if (fim) return;
      fim = true;
      document.removeEventListener("keydown", onEsc, true);
      clear(host);
      resolve(v);
    };
    const onEsc = (ev) => {
      if (ev.key === "Escape") {
        ev.preventDefault();
        ev.stopPropagation();
        encerrar(false);
      }
    };
    document.addEventListener("keydown", onEsc, true);
    const ok = h("button", { class: `btn ${perigo ? "btn-danger" : "btn-primary"}`, type: "button", id: "op-confirmar-ok", onClick: () => encerrar(true) }, rotuloOk);
    const fundo = h(
      "div",
      { class: "modal-backdrop", onClick: (ev) => ev.target === fundo && encerrar(false) },
      h(
        "div",
        { class: "modal glass-modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "op-confirmar-titulo" },
        h("h2", { id: "op-confirmar-titulo" }, titulo),
        h("p", { class: "page-sub" }, mensagem),
        h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: () => encerrar(false) }, "Cancelar"), ok)
      )
    );
    clear(host);
    host.append(fundo);
    requestAnimationFrame(() => ok.focus());
  });
}

/** Modal com conteúdo livre. Devolve { fechar }. `montar(fechar)` devolve o corpo (nó). */
export function abrirModal(titulo, montar) {
  const host = document.getElementById("modal-root");
  const fechar = () => {
    document.removeEventListener("keydown", onEsc, true);
    if (host) clear(host);
  };
  const onEsc = (ev) => {
    if (ev.key === "Escape") {
      ev.preventDefault();
      ev.stopPropagation();
      fechar();
    }
  };
  if (!host) return { fechar };
  document.addEventListener("keydown", onEsc, true);
  const fundo = h(
    "div",
    { class: "modal-backdrop", onClick: (ev) => ev.target === fundo && fechar() },
    h("div", { class: "modal glass-modal pg-operacao-modal", role: "dialog", "aria-modal": "true", "aria-label": titulo }, h("h2", {}, titulo), montar(fechar))
  );
  clear(host);
  host.append(fundo);
  return { fechar };
}

export function formatarData(iso) {
  if (!iso) return "—";
  const d = new Date(String(iso).replace(" ", "T"));
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16).replace("T", " ");
  return d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

export function formatarDia(iso) {
  if (!iso) return "—";
  const [a, m, d] = String(iso).slice(0, 10).split("-");
  return a && m && d ? `${d}/${m}/${a}` : String(iso);
}

/** Ganchos entre telas (evita import circular): Mesas deixa em `comandaAlvo` a comanda que a tela Comandas deve abrir. */
export const ganchos = { comandaAlvo: null };

/** Seletor nativo: devolve {id, nome} ou null (cancelado). O caminho nunca passa pelo JS. */
export async function escolher(tipo) {
  const res = tipo === "pasta" ? await call("selecionar_pasta") : await call("selecionar_arquivo", ["imagem"]);
  if (!res.ok) {
    toast(res.error?.message || "Não foi possível abrir o seletor.", "danger");
    return null;
  }
  return res.data;
}

/** Desabilita o botão enquanto a ação roda. */
export async function ocupado(botao, acao) {
  botao.disabled = true;
  try {
    return await acao();
  } finally {
    botao.disabled = false;
  }
}
