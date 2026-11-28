// Ordem de Serviço (#/t/servico — Marco 3): campos dinâmicos por nicho vindos da bridge,
// avanço de status na trilha e nota/WhatsApp sem custo interno.
import { h, clear, toast } from "../dom.js";
import { call, on } from "../bridge-client.js";
import { svgIcon } from "../icons.js";
import { formatBRL, normalizarParaDecimalString, applyMoneyInput } from "../money.js";

let estadoUI = null; // { root, aba, cfg, lista, filtroStatus, filtroBusca }
let eventosLigados = false;

export function isServicoMounted() {
  return Boolean(estadoUI && estadoUI.root.isConnected);
}

export function renderServico(container) {
  const root = h("div", { class: "page" });
  clear(container);
  container.append(root);
  estadoUI = { root, aba: "nova", cfg: null, lista: [], filtroStatus: "", filtroBusca: "" };
  ligarEventos();
  return carregarInicial();
}

function ligarEventos() {
  if (eventosLigados) return;
  eventosLigados = true;
  on("servicos_changed", () => {
    if (isServicoMounted()) carregarLista();
  });
}

async function carregarInicial() {
  const [cfgRes, listRes] = await Promise.all([
    call("servico_carregar_config_e_auxiliares"),
    call("servico_listar", 90, estadoUI.filtroStatus, estadoUI.filtroBusca),
  ]);
  if (!isServicoMounted()) return;
  if (!cfgRes.ok) {
    clear(estadoUI.root);
    estadoUI.root.append(
      h("div", { class: "card glass-content" }, h("div", { class: "alert alert-danger", role: "alert" }, cfgRes.error?.message || "Erro ao carregar ordens de serviço."))
    );
    return;
  }
  estadoUI.cfg = cfgRes.data;
  estadoUI.lista = listRes.ok ? listRes.data.servicos : [];
  desenhar();
}

async function carregarLista() {
  if (!isServicoMounted()) return;
  const res = await call("servico_listar", 90, estadoUI.filtroStatus, estadoUI.filtroBusca);
  if (!isServicoMounted() || !res.ok) return;
  estadoUI.lista = res.data.servicos;
  if (estadoUI.aba === "historico") {
    desenhar();
  } else {
    const tabHist = estadoUI.root.querySelector("#tab-os-historico");
    if (tabHist) tabHist.textContent = `Histórico (${estadoUI.lista.length})`;
  }
}

function formatarDataHora(iso) {
  if (!iso) return "—";
  const d = new Date(String(iso).replace(" ", "T"));
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16).replace("T", " ");
  return d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

function construirAbas() {
  const tabsDef = [
    ["nova", "Novo Serviço / OS"],
    ["historico", `Histórico (${estadoUI.lista.length})`],
  ];
  const bar = h("div", { class: "tabs", role: "tablist", "aria-label": "Seções de serviço" });
  tabsDef.forEach(([id, label], idx) => {
    const sel = estadoUI.aba === id;
    bar.append(
      h(
        "button",
        {
          class: "tab-btn",
          type: "button",
          role: "tab",
          id: `tab-os-${id}`,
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
              estadoUI.root.querySelector(`#tab-os-${nxt}`)?.focus();
            }
          },
        },
        label
      )
    );
  });
  return bar;
}

function desenhar() {
  const { root, cfg, aba } = estadoUI;
  clear(root);
  const osCfg = cfg.os_config;
  const titulo = osCfg.titulo_limpo || String(osCfg.title || "Ordens de Serviço").replace(/^[^\p{L}\p{N}]+/u, "").trim();
  root.append(
    h(
      "header",
      { class: "page-head" },
      h(
        "div",
        {},
        h(
          "div",
          { class: "page-title-row" },
          h("span", { class: "page-icon", "aria-hidden": "true" }, svgIcon("wrench", { size: 20 })),
          h("h1", {}, titulo)
        ),
        h("p", { class: "page-sub" }, "Fluxo configurado pelo perfil do negócio. O custo interno nunca aparece na nota ao cliente.")
      ),
      construirAbas()
    )
  );
  const panel = h("div", { role: "tabpanel", "aria-labelledby": `tab-os-${aba}` });
  panel.append(aba === "nova" ? renderAbaNova() : renderAbaHistorico());
  root.append(panel);
}

function renderAbaNova() {
  const { cfg } = estadoUI;
  const osCfg = cfg.os_config;
  const clientes = cfg.clientes || [{ nome: "Consumidor Final", contato: "" }];
  const contatoMap = new Map(clientes.map((c) => [c.nome, c.contato || ""]));

  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const selCliente = h("select", { class: "select", id: "os-cliente" }, clientes.map((c) => h("option", { value: c.nome }, c.nome)));
  const inpContato = h("input", { class: "input", id: "os-contato", type: "text", placeholder: "(00) 00000-0000" });
  selCliente.addEventListener("change", () => {
    inpContato.value = contatoMap.get(selCliente.value) || "";
  });

  const txtDesc = h("textarea", { class: "textarea", id: "os-descricao", placeholder: "Descreva o serviço executado ou diagnóstico..." });
  const inpValor = applyMoneyInput(h("input", { class: "input", id: "os-valor", placeholder: "0,00" }));
  const inpCusto = applyMoneyInput(h("input", { class: "input", id: "os-custo", placeholder: "0,00 (opcional)" }));
  const lblLucro = h("div", { class: "page-sub tabular-nums" }, "Lucro estimado: R$ 0,00");

  const atualizarLucro = () => {
    const v = normalizarParaDecimalString(inpValor.value || "0");
    const c = normalizarParaDecimalString(inpCusto.value || "0");
    if (v === null || c === null) {
      lblLucro.textContent = "Lucro estimado: —";
      return;
    }
    const lucroCents = Math.round(Number(v || 0) * 100) - Math.round(Number(c || 0) * 100);
    const lucro = (lucroCents / 100).toFixed(2);
    lblLucro.textContent = `Lucro estimado: ${formatBRL(lucro)}`;
    lblLucro.className = `page-sub tabular-nums ${lucroCents >= 0 ? "val-pos" : "val-neg"}`;
  };
  inpValor.addEventListener("input", atualizarLucro);
  inpCusto.addEventListener("input", atualizarLucro);

  const selForma = h(
    "select",
    { class: "select", id: "os-forma" },
    (cfg.formas_pagamento || ["Dinheiro"]).map((f) => h("option", { value: f }, f))
  );
  const inpEquip = h("input", {
    class: "input",
    id: "os-equip",
    type: "text",
    placeholder: osCfg.equip_placeholder || "Identificação do item",
  });
  const statuses = osCfg.statuses || ["Concluído"];
  const selStatus = h(
    "select",
    { class: "select", id: "os-status" },
    statuses.map((s) => h("option", { value: s, selected: s === statuses[statuses.length - 1] }, s))
  );
  const selVendedor = h(
    "select",
    { class: "select", id: "os-vendedor" },
    (cfg.vendedores || [""]).map((v) => h("option", { value: v, selected: v === cfg.vendedor_turno }, v || "— Sem atendente —"))
  );
  const inpObs = h("input", { class: "input", id: "os-obs", type: "text", placeholder: "Observação (opcional)" });
  const btnSalvar = h("button", { class: "btn btn-primary", type: "submit" }, "Registrar Ordem de Serviço");

  return h(
    "form",
    {
      class: "card glass-content stack",
      onsubmit: async (ev) => {
        ev.preventDefault();
        err.hidden = true;
        const desc = txtDesc.value.trim();
        const valDec = normalizarParaDecimalString(inpValor.value);
        const custoDec = normalizarParaDecimalString(inpCusto.value || "0") || "0.00";
        if (!desc) {
          err.textContent = "Descreva o serviço realizado.";
          err.hidden = false;
          txtDesc.focus();
          return;
        }
        if (!valDec || Number(valDec) <= 0) {
          err.textContent = "Informe um valor cobrado maior que zero.";
          err.hidden = false;
          inpValor.focus();
          return;
        }
        btnSalvar.disabled = true;
        const res = await call("servico_registrar", {
          cliente: selCliente.value,
          contato_cliente: inpContato.value.trim(),
          descricao: desc,
          valor: valDec,
          custo: custoDec,
          forma_pagamento: selForma.value,
          equipamento: inpEquip.value.trim(),
          status_os: selStatus.value,
          vendedor: selVendedor.value,
          observacao: inpObs.value.trim(),
        });
        btnSalvar.disabled = false;
        if (!res.ok) {
          err.textContent = res.error?.message || "Não foi possível registrar a OS.";
          err.hidden = false;
          return;
        }
        toast(`OS #${res.data.servico_id} registrada com sucesso.`, "success");
        await carregarLista();
        await abrirModalNota(res.data.servico_id);
        txtDesc.value = "";
        inpValor.value = "";
        inpCusto.value = "";
        inpEquip.value = "";
        inpObs.value = "";
        atualizarLucro();
      },
    },
    err,
    h(
      "div",
      { class: "grid-2" },
      h("div", { class: "field" }, h("label", { for: "os-cliente" }, "Cliente"), selCliente),
      h("div", { class: "field" }, h("label", { for: "os-contato" }, "Contato (WhatsApp)"), inpContato)
    ),
    h("div", { class: "field" }, h("label", { for: "os-descricao" }, "Serviço Realizado"), txtDesc),
    h(
      "div",
      { class: "grid-2" },
      h("div", { class: "field" }, h("label", { for: "os-equip" }, osCfg.equip_label || "Equipamento / Item:"), inpEquip),
      h("div", { class: "field" }, h("label", { for: "os-status" }, "Status da OS"), selStatus)
    ),
    h(
      "div",
      { class: "grid-3" },
      h("div", { class: "field" }, h("label", { for: "os-valor" }, "Valor Cobrado (R$)"), inpValor),
      h("div", { class: "field" }, h("label", { for: "os-forma" }, "Forma de Pagamento"), selForma),
      h("div", { class: "field" }, h("label", { for: "os-vendedor" }, "Atendente / Técnico"), selVendedor)
    ),
    h(
      "div",
      { class: "cost-box" },
      h("div", { class: "cost-hint" }, svgIcon("lock", { size: 14 }), " Custo Interno (visível apenas no sistema — não aparece na nota ao cliente)"),
      h("div", { class: "grid-2" }, h("div", { class: "field" }, h("label", { for: "os-custo" }, "Custo de peças / material (R$)"), inpCusto), h("div", { class: "stack", style: { "justify-content": "center" } }, lblLucro))
    ),
    h("div", { class: "field" }, h("label", { for: "os-obs" }, "Observação"), inpObs),
    h("div", { class: "row-end" }, btnSalvar)
  );
}

function renderAbaHistorico() {
  const { cfg, lista } = estadoUI;
  const osCfg = cfg.os_config;
  const statuses = osCfg.statuses || [];
  const icons = osCfg.icons || {};

  const inpBusca = h("input", {
    class: "input",
    type: "search",
    placeholder: "Buscar cliente, descrição ou item...",
    value: estadoUI.filtroBusca,
    "aria-label": "Buscar ordens de serviço",
  });
  const selFiltro = h(
    "select",
    { class: "select", "aria-label": "Filtrar por status" },
    h("option", { value: "", selected: estadoUI.filtroStatus === "" }, "Todos os status"),
    statuses.map((s) => h("option", { value: s, selected: estadoUI.filtroStatus === s }, `${icons[s] || ""} ${s}`))
  );

  let timer = null;
  inpBusca.addEventListener("input", () => {
    estadoUI.filtroBusca = inpBusca.value;
    clearTimeout(timer);
    timer = setTimeout(() => carregarLista(), 180);
  });
  selFiltro.addEventListener("change", () => {
    estadoUI.filtroStatus = selFiltro.value;
    carregarLista();
  });

  const barra = h("div", { class: "toolbar-inline" }, inpBusca, selFiltro);
  if (!lista.length) {
    return h(
      "section",
      { class: "card glass-content stack" },
      barra,
      h("div", { class: "empty" }, h("strong", {}, "Nenhuma ordem de serviço"), h("span", {}, "Nenhuma OS encontrada para o filtro informado."))
    );
  }

  return h(
    "section",
    { class: "card glass-content stack" },
    barra,
    h(
      "div",
      { class: "table-wrap" },
      h(
        "table",
        { class: "data-table" },
        h(
          "thead",
          {},
          h(
            "tr",
            {},
            h("th", {}, "OS"),
            h("th", {}, "Cliente / Item"),
            h("th", {}, "Descrição"),
            h("th", {}, "Status"),
            h("th", { class: "num" }, "Valor"),
            h("th", {}, "Ações")
          )
        ),
        h(
          "tbody",
          {},
          lista.map((osItem) => {
            const icone = icons[osItem.status_os] || "";
            const ultimo = statuses.length && osItem.status_os === statuses[statuses.length - 1];
            return h(
              "tr",
              {},
              h("td", { class: "tabular-nums" }, h("strong", {}, `#${osItem.id}`), h("div", { class: "mov-meta" }, formatarDataHora(osItem.data))),
              h("td", {}, h("strong", {}, osItem.cliente), osItem.equipamento ? h("div", { class: "mov-meta" }, osItem.equipamento) : null),
              h("td", {}, osItem.descricao),
              h("td", {}, h("span", { class: "badge" }, `${icone} ${osItem.status_os}`)),
              h("td", { class: "num" }, formatBRL(osItem.valor)),
              h(
                "td",
                {},
                h(
                  "div",
                  { class: "toolbar-inline" },
                  !ultimo
                    ? h(
                        "button",
                        {
                          class: "btn",
                          type: "button",
                          dataset: { action: "avancar-os", id: String(osItem.id) },
                          onClick: async (ev) => {
                            ev.target.disabled = true;
                            const res = await call("servico_avancar_status", osItem.id);
                            if (!res.ok) {
                              ev.target.disabled = false;
                              toast(res.error?.message || "Falha ao avançar status.", "danger");
                              return;
                            }
                            toast(`OS #${osItem.id} → ${res.data.status_os}`, "success");
                            await carregarLista();
                          },
                        },
                        "Avançar Status"
                      )
                    : null,
                  h(
                    "button",
                    {
                      class: "btn btn-primary",
                      type: "button",
                      dataset: { action: "nota-os", id: String(osItem.id) },
                      onClick: () => abrirModalNota(osItem.id),
                    },
                    "Nota / WhatsApp"
                  )
                )
              )
            );
          })
        )
      )
    )
  );
}

async function abrirModalNota(servicoId) {
  const res = await call("servico_gerar_nota", servicoId);
  if (!res.ok) {
    toast(res.error?.message || "Não foi possível gerar a nota da OS.", "danger");
    return;
  }
  const host = document.getElementById("modal-root");
  if (!host) return;

  const fechar = () => {
    document.removeEventListener("keydown", onEsc, true);
    clear(host);
  };
  const onEsc = (ev) => {
    if (ev.key === "Escape") {
      ev.preventDefault();
      fechar();
    }
  };
  document.addEventListener("keydown", onEsc, true);

  const pre = h("pre", { class: "nota-pre" }, res.data.text_content);
  const btnCopiarWpp = h(
    "button",
    {
      class: "btn btn-primary",
      type: "button",
      onClick: async () => {
        try {
          await navigator.clipboard.writeText(res.data.wpp_content || res.data.text_content);
          toast("Texto WhatsApp copiado!", "success");
        } catch {
          toast("Selecione e copie o texto manualmente.", "info");
        }
      },
    },
    "Copiar WhatsApp"
  );
  const btnFechar = h("button", { class: "btn", type: "button", onClick: fechar }, "Fechar");

  const backdrop = h(
    "div",
    {
      class: "modal-backdrop",
      onClick: (ev) => {
        if (ev.target === backdrop) fechar();
      },
    },
    h(
      "div",
      { class: "modal glass-modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "nota-os-titulo", style: { width: "min(620px, 100%)" } },
      h("h2", { id: "nota-os-titulo" }, `Nota de Serviço #${servicoId}`),
      h("p", { class: "page-sub" }, "Documento do cliente gerado sem exibir custos internos."),
      pre,
      h("div", { class: "modal-actions" }, btnFechar, btnCopiarWpp)
    )
  );
  clear(host);
  host.append(backdrop);
  requestAnimationFrame(() => btnFechar.focus());
}
