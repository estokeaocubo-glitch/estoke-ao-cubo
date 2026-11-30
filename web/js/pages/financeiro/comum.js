// Peças comuns das telas da Frente B (financeiro/relatórios): cabeçalho, ícones, confirmação, formatação.
// Dados da bridge entram sempre via textContent (h() nunca usa innerHTML).
import { h, clear } from "../../dom.js";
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

export { call };
