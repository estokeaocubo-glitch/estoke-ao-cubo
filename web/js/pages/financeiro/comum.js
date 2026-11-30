// Peças comuns das telas da Frente B (financeiro/relatórios): cabeçalho, ícones, confirmação, formatação.
// Dados da bridge entram sempre via textContent (h() nunca usa innerHTML).
import { h, clear, toast } from "../../dom.js";
import { call } from "../../bridge-client.js";
import { formatBRL } from "../../money.js";

// Ícones da família visual do app (stroke 1.75, currentColor) usados só nas telas financeiras.
const ICONES = {
  wallet: '<path d="M3 7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v2"/><path d="M3 7v11a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-8a1 1 0 0 0-1-1H5a2 2 0 0 1-2-2z"/><path d="M16 14.5h.01"/>',
  receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
  chart: '<path d="M4 20V4M4 20h16"/><path d="M8 16v-4M12 16V8M16 16v-6"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
};

export function icone(nome, size = 20) {
  const tpl = document.createElement("template");
  tpl.innerHTML = `<svg viewBox="0 0 24 24" width="${Number(size)}" height="${Number(size)}" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONES[nome] || ICONES.file}</svg>`;
  return tpl.content.firstElementChild;
}

/** Cabeçalho padrão de página (ícone + h1 + subtítulo de 1 linha + ação/abas à direita). */
export function cabecalho({ titulo, sub, icon = "wallet", direita = null }) {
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

/** Caixa de erro acessível (role=alert) com show()/hide(). */
export function caixaErro() {
  const el = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  el.show = (msg) => {
    el.textContent = msg;
    el.hidden = false;
  };
  el.hide = () => {
    el.hidden = true;
  };
  return el;
}

export function estadoVazio(titulo, texto) {
  return h("div", { class: "empty" }, h("strong", {}, titulo), h("span", {}, texto));
}

export function falhaCarregar(root, res, fallback) {
  clear(root);
  root.append(h("div", { class: "card glass-content" }, h("div", { class: "alert alert-danger", role: "alert" }, res?.error?.message || fallback)));
}

/** "2026-02-28" -> "28/02/2026" (sem passar por Date, para não deslocar o dia por fuso). */
export function formatarData(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  return m ? `${m[3]}/${m[2]}/${m[1]}` : "—";
}

export function formatarDataHora(iso) {
  const s = String(iso || "");
  const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(s);
  return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}` : formatarData(s);
}

export function hojeISO() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** Valor com sinal colorido (classe val-pos/val-neg dos tokens) em texto BRL. */
export function valorColorido(valor, extra = "") {
  const n = Number(valor);
  return h("span", { class: `tabular-nums ${n < 0 ? "val-neg" : "val-pos"} ${extra}`.trim() }, formatBRL(valor));
}

/** Aviso de permissão/sessão: devolve true quando o erro já foi tratado como "sem acesso". */
export function semAcesso(res) {
  return !res.ok && (res.error?.code === "PERMISSION_DENIED" || res.error?.code === "NOT_AUTHENTICATED");
}

/**
 * Confirmação em modal (Promise<boolean>). Esc/fundo/Cancelar = false.
 * Usa o mesmo #modal-root e as classes .modal/.glass-modal do restante do app.
 */
export function confirmar({ titulo = "Confirmar", mensagem, confirmarTexto = "Confirmar", perigo = false }) {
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
    const btnOk = h("button", { class: perigo ? "btn btn-danger" : "btn btn-primary", type: "button", onClick: () => encerrar(true) }, confirmarTexto);
    const backdrop = h(
      "div",
      {
        class: "modal-backdrop",
        onClick: (ev) => {
          if (ev.target === backdrop) encerrar(false);
        },
      },
      h(
        "div",
        { class: "modal glass-modal", role: "alertdialog", "aria-modal": "true", "aria-labelledby": "pgf-conf-titulo", "aria-describedby": "pgf-conf-msg" },
        h("h2", { id: "pgf-conf-titulo" }, titulo),
        h("p", { id: "pgf-conf-msg", class: "page-sub" }, mensagem),
        h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: () => encerrar(false) }, "Cancelar"), btnOk)
      )
    );
    clear(host);
    host.append(backdrop);
    requestAnimationFrame(() => btnOk.focus());
  });
}

/** Abas acessíveis (role=tablist, setas); `onTroca(id)` redesenha. */
export function abas({ itens, atual, prefixo, rotulo, onTroca }) {
  const bar = h("div", { class: "tabs", role: "tablist", "aria-label": rotulo });
  itens.forEach(([id, texto], idx) => {
    const sel = atual === id;
    bar.append(
      h(
        "button",
        {
          class: "tab-btn",
          type: "button",
          role: "tab",
          id: `${prefixo}-${id}`,
          "aria-selected": sel ? "true" : "false",
          tabindex: sel ? "0" : "-1",
          onClick: () => onTroca(id),
          onKeydown: (ev) => {
            if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
            ev.preventDefault();
            const prox = itens[(idx + (ev.key === "ArrowRight" ? 1 : -1) + itens.length) % itens.length][0];
            onTroca(prox);
            requestAnimationFrame(() => document.getElementById(`${prefixo}-${prox}`)?.focus());
          },
        },
        texto
      )
    );
  });
  return bar;
}

/** Seletor de pasta do app: devolve o identificador opaco {id, nome} (nunca um caminho) ou null se cancelar. */
export async function escolherPasta() {
  const res = await call("selecionar_pasta");
  if (!res.ok) {
    toast(res.error?.message || "Não foi possível abrir o seletor de pasta.", "danger");
    return null;
  }
  return res.data || null;
}

/** Seletor segmentado (role=group + aria-pressed); `onEscolha(valor)` redesenha. */
export function seletor(opcoes, atual, rotulo, onEscolha) {
  return h(
    "div",
    { class: "seg", role: "group", "aria-label": rotulo },
    opcoes.map(([v, t]) => h("button", { type: "button", "aria-pressed": v === atual ? "true" : "false", dataset: { valor: v }, onClick: () => onEscolha(v) }, t))
  );
}

/** Pede um texto obrigatório em modal (Promise<string|null>). Esc/fundo/Cancelar = null. */
export function pedirTexto({ titulo, descricao, rotulo, confirmarTexto = "Continuar", maxlength = 200 }) {
  const host = document.getElementById("modal-root");
  if (!host) return Promise.resolve(null);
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
        encerrar(null);
      }
    };
    document.addEventListener("keydown", onEsc, true);
    const erro = caixaErro();
    const inp = h("input", { class: "input", id: "pgf-texto-valor", type: "text", maxlength: String(maxlength), autocomplete: "off", required: true });
    const form = h(
      "form",
      {
        class: "stack",
        novalidate: true,
        onSubmit: (ev) => {
          ev.preventDefault();
          const v = inp.value.trim();
          if (!v) return erro.show(`Informe: ${rotulo.toLowerCase()}.`);
          encerrar(v);
        },
      },
      h("p", { class: "page-sub" }, descricao),
      h("div", { class: "field" }, h("label", { for: "pgf-texto-valor" }, rotulo), inp),
      erro,
      h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: () => encerrar(null) }, "Cancelar"), h("button", { class: "btn btn-primary", type: "submit" }, confirmarTexto))
    );
    const backdrop = h(
      "div",
      { class: "modal-backdrop", onClick: (ev) => ev.target === backdrop && encerrar(null) },
      h("div", { class: "modal glass-modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "pgf-texto-titulo" }, h("h2", { id: "pgf-texto-titulo" }, titulo), form)
    );
    clear(host);
    host.append(backdrop);
    requestAnimationFrame(() => inp.focus());
  });
}

/** Tabela padrão (cabeçalho + linhas); colunas: [titulo, (linha) => conteudo, numerica?]. Dados entram via textContent. */
export function tabela(colunas, linhas, { caption = "", id = "", classe = "" } = {}) {
  return h(
    "div",
    { class: `table-wrap pg-financeiro-tabela${classe ? ` ${classe}` : ""}` },
    h(
      "table",
      { class: "data-table", id: id || undefined },
      caption ? h("caption", { class: "sr-only" }, caption) : null,
      h("thead", {}, h("tr", {}, colunas.map(([t, , num]) => h("th", { scope: "col", class: num ? "num" : "" }, t)))),
      h("tbody", {}, linhas.map((r) => h("tr", {}, colunas.map(([, f, num]) => h("td", { class: num ? "num" : "" }, f(r))))))
    )
  );
}

export { call };
