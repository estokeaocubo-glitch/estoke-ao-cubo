// Controle de Caixa (#/m/caixa — Marco 3): abertura, fechamento cego, suprimento/sangria,
// abertura manual de gaveta (grant de supervisor) e histórico de 60 dias.
import { h, clear, toast } from "../dom.js";
import { call, on } from "../bridge-client.js";
import { svgIcon } from "../icons.js";
import { formatBRL, normalizarParaDecimalString, applyMoneyInput } from "../money.js";
import { solicitarSupervisor } from "../components/supervisor-modal.js";

const MOTIVOS_SANGRIA = ["Depósito bancário", "Pagamento fornecedor", "Despesa urgente", "Retirada proprietário", "Outro"];
const MOTIVOS_SUPRIMENTO = ["Reforço de troco", "Devolução de fundo", "Ajuste inicial", "Outro"];

let estadoUI = null; // { root, aba, conferenciaResultado, cleanup[] }
let eventosLigados = false;

export function isCaixaMounted() {
  return Boolean(estadoUI && estadoUI.root.isConnected);
}

export function renderCaixa(container) {
  const root = h("div", { class: "page" });
  clear(container);
  container.append(root);
  estadoUI = { root, aba: "caixa", conferencia: null, estado: null };
  ligarEventos();
  return recarregarCaixa();
}

function ligarEventos() {
  if (eventosLigados) return;
  eventosLigados = true;
  on("caixa_changed", () => {
    if (isCaixaMounted()) recarregarCaixa();
  });
}

async function recarregarCaixa() {
  if (!isCaixaMounted()) return;
  const res = await call("caixa_obter_estado");
  if (!isCaixaMounted()) return;
  if (!res.ok) {
    clear(estadoUI.root);
    estadoUI.root.append(
      h("div", { class: "card glass-content" }, h("div", { class: "alert alert-danger", role: "alert" }, res.error?.message || "Erro ao carregar o caixa."))
    );
    return;
  }
  estadoUI.estado = res.data;
  desenhar();
}

function formatarDataHora(iso) {
  if (!iso) return "—";
  const d = new Date(String(iso).replace(" ", "T"));
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16).replace("T", " ");
  return d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

function construirAbas() {
  const tabsDef = [
    ["caixa", "Caixa"],
    ["movimentos", "Sangrias / Suprimentos"],
    ["historico", "Histórico (60 dias)"],
  ];
  const bar = h("div", { class: "tabs", role: "tablist", "aria-label": "Seções do caixa" });
  tabsDef.forEach(([id, label], idx) => {
    const sel = estadoUI.aba === id;
    const btn = h(
      "button",
      {
        class: "tab-btn",
        type: "button",
        role: "tab",
        id: `tab-cx-${id}`,
        "aria-selected": sel ? "true" : "false",
        tabindex: sel ? "0" : "-1",
        onClick: () => {
          estadoUI.aba = id;
          desenhar();
        },
        onKeydown: (ev) => {
          if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") {
            ev.preventDefault();
            const dir = ev.key === "ArrowRight" ? 1 : -1;
            const nxt = tabsDef[(idx + dir + tabsDef.length) % tabsDef.length][0];
            estadoUI.aba = nxt;
            desenhar();
            estadoUI.root.querySelector(`#tab-cx-${nxt}`)?.focus();
          }
        },
      },
      label
    );
    bar.append(btn);
  });
  return bar;
}

function desenhar() {
  const { root, estado, aba } = estadoUI;
  clear(root);

  const head = h(
    "header",
    { class: "page-head" },
    h(
      "div",
      {},
      h(
        "div",
        { class: "page-title-row" },
        h("span", { class: "page-icon", "aria-hidden": "true" }, svgIcon("cash-register", { size: 20 })),
        h("h1", {}, "Controle de Caixa")
      ),
      h("p", { class: "page-sub" }, "Abertura, conferência cega no fechamento, sangria/suprimento e gaveta com auditoria.")
    ),
    construirAbas()
  );
  root.append(head);

  const panel = h("div", { role: "tabpanel", "aria-labelledby": `tab-cx-${aba}` });
  if (aba === "caixa") panel.append(renderAbaCaixa(estado));
  else if (aba === "movimentos") panel.append(renderAbaMovimentos(estado));
  else panel.append(renderAbaHistorico(estado));
  root.append(panel);
}

function renderAbaCaixa(estado) {
  const frag = h("div", { class: "stack" });

  if (estadoUI.conferencia && !estado.aberto) {
    const c = estadoUI.conferencia;
    const difNum = Number(c.diferenca_dinheiro);
    frag.append(
      h(
        "section",
        { class: "card glass-content", "aria-live": "polite" },
        h("div", { class: "row-between" }, h("div", { class: "card-title" }, "Resultado da Conferência"), h("span", { class: "badge badge-success" }, "Caixa Fechado")),
        h(
          "div",
          { class: "grid-3 tabular-nums" },
          cardConf("Dinheiro", c.esperado_dinheiro, c.informado_dinheiro, c.diferenca_dinheiro),
          cardConf("PIX", c.esperado_pix, c.conferido_pix, c.diferenca_pix),
          cardConf("Cartão", c.esperado_cartao, c.conferido_cartao, c.diferenca_cartao)
        ),
        h(
          "div",
          { class: "page-sub tabular-nums" },
          `Vendas: ${formatBRL(c.total_vendas)} · Abertura: ${formatBRL(c.valor_abertura)} · Suprimentos: ${formatBRL(c.total_suprimentos)} · Sangrias: ${formatBRL(c.total_sangrias)}`
        ),
        difNum < 0 ? h("div", { class: "alert alert-danger" }, `Diferença de caixa em dinheiro: ${formatBRL(c.diferenca_dinheiro)}`) : null
      )
    );
  }

  if (!estado.aberto) {
    const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
    const inpInicial = applyMoneyInput(h("input", { class: "input", id: "cx-abrir-valor", placeholder: "0,00" }), "0,00");
    const inpObs = h("input", { class: "input", id: "cx-abrir-obs", type: "text", placeholder: "Observação (opcional)" });
    const btnAbrir = h("button", { class: "btn btn-primary", type: "submit" }, "Abrir Caixa");

    const form = h(
      "form",
      {
        class: "card glass-content stack",
        onsubmit: async (ev) => {
          ev.preventDefault();
          err.hidden = true;
          const valDec = normalizarParaDecimalString(inpInicial.value || "0");
          if (valDec === null || valDec === "" || Number(valDec) < 0) {
            err.textContent = "Informe um valor inicial válido (>= 0).";
            err.hidden = false;
            inpInicial.focus();
            return;
          }
          btnAbrir.disabled = true;
          const res = await call("caixa_abrir", valDec, inpObs.value.trim());
          btnAbrir.disabled = false;
          if (!res.ok) {
            err.textContent = res.error?.message || "Não foi possível abrir o caixa.";
            err.hidden = false;
            return;
          }
          estadoUI.conferencia = null;
          toast("Caixa aberto com sucesso.", "success");
          await recarregarCaixa();
        },
      },
      h("div", { class: "row-between" }, h("div", { class: "card-title" }, "Abertura de Turno"), h("span", { class: "status-pill fechado" }, "Caixa Fechado")),
      err,
      h("div", { class: "grid-2" }, h("div", { class: "field" }, h("label", { for: "cx-abrir-valor" }, "Valor inicial em gaveta (R$)"), inpInicial), h("div", { class: "field" }, h("label", { for: "cx-abrir-obs" }, "Observação"), inpObs)),
      h("div", { class: "row-end" }, btnAbrir)
    );
    frag.append(form);
    return frag;
  }

  const cx = estado.caixa;
  frag.append(
    h(
      "section",
      { class: "card glass-content status-banner" },
      h(
        "div",
        { class: "stack" },
        h("span", { class: "status-pill aberto" }, "Caixa Aberto"),
        h("strong", {}, `Operador: ${cx.operador_nome} · Abertura: ${formatarDataHora(cx.data_abertura)}`)
      ),
      h(
        "div",
        { class: "stack", style: { "text-align": "right" } },
        h("span", { class: "page-sub" }, "Troco inicial"),
        h("strong", { class: "tabular-nums", style: { "font-size": "var(--fs-xl)" } }, formatBRL(cx.valor_abertura))
      )
    )
  );

  // Fechamento CEGO: nunca exibe esperado antes de confirmar; os 3 campos começam vazios e são obrigatórios
  const errF = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const inpDin = applyMoneyInput(h("input", { class: "input", id: "cx-fechar-din", placeholder: "0,00" }));
  const inpPix = applyMoneyInput(h("input", { class: "input", id: "cx-fechar-pix", placeholder: "0,00" }));
  const inpCart = applyMoneyInput(h("input", { class: "input", id: "cx-fechar-cart", placeholder: "0,00" }));
  const inpObsF = h("input", { class: "input", id: "cx-fechar-obs", type: "text", placeholder: "Opcional" });
  const btnFechar = h("button", { class: "btn btn-primary", type: "submit" }, "Confirmar Fechamento Cego");

  const formFechar = h(
    "form",
    {
      class: "card glass-content stack",
      novalidate: true,
      onsubmit: async (ev) => {
        ev.preventDefault();
        errF.hidden = true;
        for (const campo of [inpDin, inpPix, inpCart]) {
          if (!campo.value.trim()) {
            errF.textContent = "Informe o valor contado (digite 0 se não houver)";
            errF.hidden = false;
            campo.focus();
            return;
          }
        }
        const din = normalizarParaDecimalString(inpDin.value);
        const pix = normalizarParaDecimalString(inpPix.value);
        const cart = normalizarParaDecimalString(inpCart.value);
        if (din === null || Number(din) < 0 || pix === null || Number(pix) < 0 || cart === null || Number(cart) < 0) {
          errF.textContent = "Informe valores numéricos maiores ou iguais a zero.";
          errF.hidden = false;
          return;
        }
        btnFechar.disabled = true;
        const res = await call("caixa_fechar", din, pix, cart, inpObsF.value.trim());
        btnFechar.disabled = false;
        if (!res.ok) {
          errF.textContent = res.error?.message || "Falha ao fechar o caixa.";
          errF.hidden = false;
          return;
        }
        estadoUI.conferencia = res.data;
        toast("Caixa fechado e conferido.", "success");
        await recarregarCaixa();
      },
    },
    h("div", { class: "card-title" }, "Fechar Caixa (Conferência Cega)"),
    h("p", { class: "page-sub" }, "Informe os valores contados fisicamente antes de visualizar os saldos esperados do sistema."),
    errF,
    h(
      "div",
      { class: "grid-3" },
      h("div", { class: "field" }, h("label", { for: "cx-fechar-din" }, "Dinheiro contado (R$)"), inpDin),
      h("div", { class: "field" }, h("label", { for: "cx-fechar-pix" }, "PIX conferido (R$)"), inpPix),
      h("div", { class: "field" }, h("label", { for: "cx-fechar-cart" }, "Cartão conferido (R$)"), inpCart)
    ),
    h("div", { class: "field" }, h("label", { for: "cx-fechar-obs" }, "Observação"), inpObsF),
    h("div", { class: "row-end" }, btnFechar)
  );
  frag.append(formFechar);
  return frag;
}

function cardConf(nome, esp, inf, dif) {
  const n = Number(dif);
  return h(
    "div",
    { class: "card", style: { padding: "var(--sp-3)", border: "var(--border)", background: "var(--solid)" } },
    h("div", { class: "card-title" }, nome),
    h("div", {}, `Esperado: ${formatBRL(esp)}`),
    h("div", {}, `Contado: ${formatBRL(inf)}`),
    h("div", { class: n < 0 ? "val-neg" : "val-pos" }, `Diferença: ${formatBRL(dif)}`)
  );
}

function renderAbaMovimentos(estado) {
  if (!estado.aberto) {
    return h(
      "div",
      { class: "card glass-content" },
      h("div", { class: "empty" }, h("strong", {}, "Caixa fechado"), h("span", {}, "Abra o caixa na aba anterior para registrar suprimentos, sangrias ou abrir a gaveta."))
    );
  }

  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const selTipo = h(
    "select",
    { class: "select", id: "cx-mov-tipo" },
    h("option", { value: "suprimento" }, "Suprimento (Entrada / Reforço)"),
    h("option", { value: "sangria" }, "Sangria (Retirada — Supervisor)")
  );
  const selMotivo = h("select", { class: "select", id: "cx-mov-motivo" });
  const popularMotivos = () => {
    clear(selMotivo);
    const lista = selTipo.value === "sangria" ? MOTIVOS_SANGRIA : MOTIVOS_SUPRIMENTO;
    lista.forEach((m) => selMotivo.append(h("option", { value: m }, m)));
  };
  popularMotivos();
  selTipo.addEventListener("change", popularMotivos);

  const inpValor = applyMoneyInput(h("input", { class: "input", id: "cx-mov-valor", placeholder: "0,00", required: true }));
  const inpObs = h("input", { class: "input", id: "cx-mov-obs", type: "text", placeholder: "Opcional" });
  const btnMov = h("button", { class: "btn btn-primary", type: "submit" }, "Confirmar Movimentação");
  const btnGaveta = h(
    "button",
    {
      class: "btn",
      type: "button",
      onClick: async () => {
        let grantId = null;
        if (!estado.isento_supervisor) {
          grantId = await solicitarSupervisor({
            titulo: "Autorizar Abertura da Gaveta",
            descricao: "Operação restrita: informe credenciais de Gerente ou Administrador.",
            acao: "gaveta",
          });
          if (!grantId) return;
        }
        btnGaveta.disabled = true;
        const res = await call("caixa_abrir_gaveta", grantId);
        btnGaveta.disabled = false;
        if (!res.ok) toast(res.error?.message || "Não foi possível abrir a gaveta.", "danger");
        else toast("Pulso de abertura enviado para a gaveta.", "success");
      },
    },
    estado.isento_supervisor ? "Abrir Gaveta" : "Abrir Gaveta (Supervisor)"
  );

  const formMov = h(
    "form",
    {
      class: "card glass-content stack",
      onsubmit: async (ev) => {
        ev.preventDefault();
        err.hidden = true;
        const val = normalizarParaDecimalString(inpValor.value);
        if (!val || Number(val) <= 0) {
          err.textContent = "Informe um valor maior que zero.";
          err.hidden = false;
          inpValor.focus();
          return;
        }
        const tipo = selTipo.value;
        const motivo = selMotivo.value;
        const obs = inpObs.value.trim();

        let grantId = null;
        if (tipo === "sangria" && !estado.isento_supervisor) {
          grantId = await solicitarSupervisor({
            titulo: "Autorizar Sangria",
            descricao: `Sangria de ${formatBRL(val)} (${motivo}).`,
            acao: "sangria",
            contexto: { valor: val },
          });
          if (!grantId) return;
        }

        btnMov.disabled = true;
        const res =
          tipo === "suprimento"
            ? await call("caixa_registrar_suprimento", val, motivo, obs)
            : await call("caixa_registrar_sangria", val, motivo, obs, grantId);
        btnMov.disabled = false;
        if (!res.ok) {
          err.textContent = res.error?.message || "Não foi possível registrar movimentação.";
          err.hidden = false;
          return;
        }
        toast(tipo === "suprimento" ? "Suprimento registrado." : "Sangria registrada.", "success");
        await recarregarCaixa();
      },
    },
    h("div", { class: "card-title" }, "Nova Movimentação"),
    err,
    h("div", { class: "field" }, h("label", { for: "cx-mov-tipo" }, "Tipo"), selTipo),
    h("div", { class: "field" }, h("label", { for: "cx-mov-valor" }, "Valor (R$)"), inpValor),
    h("div", { class: "field" }, h("label", { for: "cx-mov-motivo" }, "Motivo"), selMotivo),
    h("div", { class: "field" }, h("label", { for: "cx-mov-obs" }, "Observação"), inpObs),
    h("div", { class: "row-between" }, btnGaveta, btnMov)
  );

  const movs = [
    ...(estado.movimentacoes?.suprimentos || []).map((m) => ({ ...m, tipo: "Suprimento" })),
    ...(estado.movimentacoes?.sangrias || []).map((m) => ({ ...m, tipo: "Sangria" })),
  ].sort((a, b) => String(b.data_hora).localeCompare(String(a.data_hora)));

  const listaCard = h(
    "section",
    { class: "card glass-content stack" },
    h("div", { class: "card-title" }, `Movimentações do Turno (${movs.length})`),
    movs.length
      ? h(
          "ul",
          { class: "mov-list" },
          movs.map((m) =>
            h(
              "li",
              { class: "mov-item" },
              h(
                "div",
                {},
                h("strong", {}, `${m.tipo} · ${m.motivo}`),
                h("div", { class: "mov-meta" }, `${formatarDataHora(m.data_hora)}${m.observacao ? ` · ${m.observacao}` : ""}`)
              ),
              h("span", { class: `tabular-nums ${m.tipo === "Suprimento" ? "val-pos" : "val-neg"}` }, `${m.tipo === "Suprimento" ? "+" : "-"} ${formatBRL(m.valor)}`)
            )
          )
        )
      : h("div", { class: "empty" }, h("strong", {}, "Sem movimentações"), h("span", {}, "Nenhuma sangria ou suprimento registrado neste turno."))
  );

  return h("div", { class: "grid-2" }, formMov, listaCard);
}

function renderAbaHistorico(estado) {
  const hist = estado.historico || [];
  if (!hist.length) {
    return h(
      "div",
      { class: "card glass-content" },
      h("div", { class: "empty" }, h("strong", {}, "Sem histórico"), h("span", {}, "Nenhum fechamento de caixa encontrado nos últimos 60 dias para esta loja."))
    );
  }
  return h(
    "section",
    { class: "card glass-content table-wrap" },
    h("div", { class: "card-title" }, `Turnos Anteriores (${hist.length})`),
    h(
      "table",
      { class: "data-table" },
      h(
        "thead",
        {},
        h(
          "tr",
          {},
          h("th", {}, "Período"),
          h("th", { class: "num" }, "Vendas"),
          h("th", { class: "num" }, "Dinheiro"),
          h("th", { class: "num" }, "PIX"),
          h("th", { class: "num" }, "Cartão"),
          h("th", { class: "num" }, "Diferença")
        )
      ),
      h(
        "tbody",
        {},
        hist.map((r) => {
          const dif = Number(r.diferenca);
          return h(
            "tr",
            {},
            h("td", {}, `${formatarDataHora(r.data_abertura)} → ${formatarDataHora(r.data_fechamento)}`),
            h("td", { class: "num" }, formatBRL(r.total_vendas)),
            h("td", { class: "num" }, formatBRL(r.total_dinheiro)),
            h("td", { class: "num" }, formatBRL(r.total_pix)),
            h("td", { class: "num" }, formatBRL(r.total_cartao)),
            h("td", { class: `num ${dif < 0 ? "val-neg" : "val-pos"}` }, formatBRL(r.diferenca))
          );
        })
      )
    )
  );
}
