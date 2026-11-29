// Frente de Caixa / PDV (#/t/vender — Marco 3 Parte 2): busca sempre focada,
// atalhos em escopo, rascunho automático, suspensas, pagamento misto/PIX/TEF e NFC-e.
import { h, clear, toast } from "../dom.js";
import { call, on } from "../bridge-client.js";
import { svgIcon } from "../icons.js";
import { formatBRL, formatNumeroBR, normalizarParaDecimalString, applyMoneyInput } from "../money.js";
import { setScope } from "../hotkeys.js";
import { navigate } from "../router.js";
import { solicitarSupervisor } from "../components/supervisor-modal.js";

const CEDULAS_RAPIDAS = ["10.00", "20.00", "50.00", "100.00", "200.00"];
const MSG_MISTO_UMA_PARCELA_CARTAO = "O pagamento misto aceita só uma parcela de cartão por venda.";
const ehCartaoPgto = (p) => p?.forma === "Cartão Débito" || p?.forma === "Cartão Crédito";

let estadoPdv = null;
let eventosPdvLigados = false;
let cameraAtiva = null;
// Fundo pausado durante toda a permanência na rota do PDV (r2): evita alternar
// o dataset a cada tecla, o que custava estilo/layout no handler da busca.
function marcarPdvBusy(ativo) {
  const bg = document.getElementById("bg-scene");
  if (!bg) return;
  if (ativo) {
    bg.dataset.pdvBusy = "true";
  } else {
    delete bg.dataset.pdvBusy;
  }
}

export function isPdvMounted() {
  return Boolean(estadoPdv && estadoPdv.root.isConnected);
}

export function unmountPdv() {
  pararCamera();
  if (estadoPdv?.buscaTimer) clearTimeout(estadoPdv.buscaTimer);
  if (estadoPdv?.rascunhoTimer) clearTimeout(estadoPdv.rascunhoTimer);
  marcarPdvBusy(false);
  setScope(null);
  estadoPdv = null;
}

function focarBusca() {
  if (!isPdvMounted()) return;
  const modalRoot = document.getElementById("modal-root");
  if (modalRoot && modalRoot.childElementCount > 0) return;
  const inp = estadoPdv.root.querySelector("#pdv-busca");
  if (inp) inp.focus({ preventScroll: true });
}

function ligarEventosPdv() {
  if (eventosPdvLigados) return;
  eventosPdvLigados = true;
  on("caixa_changed", () => {
    if (isPdvMounted()) recarregarAuxiliares();
  });
  on("job_progress", (ev) => {
    if (!isPdvMounted() || !estadoPdv?.tefAtivo) return;
    if (ev?.job_id === estadoPdv.tefAtivo.jobId && typeof estadoPdv.tefAtivo.onProgress === "function") {
      estadoPdv.tefAtivo.onProgress(ev.data || {});
    }
  });
  on("job_done", (ev) => {
    if (!isPdvMounted()) return;
    if (estadoPdv?.tefAtivo && ev?.job_id === estadoPdv.tefAtivo.jobId && typeof estadoPdv.tefAtivo.onDone === "function") {
      estadoPdv.tefAtivo.onDone(ev);
    } else if (estadoPdv?.balancaJobId && ev?.job_id === estadoPdv.balancaJobId) {
      estadoPdv.balancaJobId = null;
      const peso = ev?.data?.peso_kg;
      if (peso) aplicarPesoItemSelecionado(peso);
    }
  });
  on("job_failed", (ev) => {
    if (!isPdvMounted()) return;
    if (estadoPdv?.tefAtivo && ev?.job_id === estadoPdv.tefAtivo.jobId && typeof estadoPdv.tefAtivo.onDone === "function") {
      estadoPdv.tefAtivo.onDone({ ok: false, error: ev.error, data: null });
    } else if (estadoPdv?.balancaJobId && ev?.job_id === estadoPdv.balancaJobId) {
      estadoPdv.balancaJobId = null;
      toast(ev?.error?.message || "Falha ao ler a balança.", "danger");
    }
  });
  on("tef_estorno_pendente", (ev) => {
    if (isPdvMounted()) abrirModalEstornoPendente(ev);
  });
}

export function renderPdv(container) {
  const root = h("div", { class: "page pdv-page" });
  clear(container);
  container.append(root);
  marcarPdvBusy(true);
  estadoPdv = {
    root,
    aux: null,
    catalogo: [],
    termo: "",
    carrinho: [],
    selectedIdx: -1,
    cliente: "Consumidor Final",
    vendedor: "",
    desconto: "0.00",
    tipoDesconto: "R$",
    totais: { subtotal: "0.00", desconto_total: "0.00", desconto_pct: "0.00", total: "0.00", exige_supervisor_desconto: false, hash_carrinho: "" },
    buscaTimer: null,
    rascunhoTimer: null,
    tefAtivo: null,
    balancaJobId: null,
    modalBloqueante: false,
  };
  ligarEventosPdv();
  configurarAtalhos();
  return inicializarPdv();
}

async function inicializarPdv() {
  const [auxRes, prodRes] = await Promise.all([call("pdv_carregar_auxiliares"), call("pdv_buscar_produtos", "", 50)]);
  if (!isPdvMounted()) return;
  if (!auxRes.ok) {
    clear(estadoPdv.root);
    estadoPdv.root.append(h("div", { class: "card glass" }, h("div", { class: "alert alert-danger", role: "alert" }, auxRes.error?.message || "Erro ao iniciar PDV.")));
    return;
  }
  estadoPdv.aux = auxRes.data;
  estadoPdv.vendedor = auxRes.data.vendedor_turno || "";
  estadoPdv.catalogo = prodRes.ok ? prodRes.data.itens || [] : [];

  const rasc = auxRes.data.rascunho;
  if (rasc && Array.isArray(rasc.itens) && rasc.itens.length) {
    estadoPdv.carrinho = rasc.itens.map((it) => ({
      id: it.id,
      type: it.type || "produto",
      nome: it.nome,
      qtd: String(it.qtd || "1"),
      preco: normalizarParaDecimalString(String(it.preco || "0")) || "0.00",
      preco_original: normalizarParaDecimalString(String(it.preco_original ?? it.preco ?? "0")) || "0.00",
      preco_compra: normalizarParaDecimalString(String(it.preco_compra || "0")) || "0.00",
    }));
    estadoPdv.cliente = rasc.cliente || "Consumidor Final";
    estadoPdv.desconto = normalizarParaDecimalString(String(rasc.desconto || "0")) || "0.00";
    estadoPdv.tipoDesconto = rasc.tipo_desconto === "%" ? "%" : "R$";
    estadoPdv.selectedIdx = estadoPdv.carrinho.length - 1;
    await recalcularTotais();
  }
  desenhar();
  focarBusca();
}

async function recarregarAuxiliares() {
  const res = await call("pdv_carregar_auxiliares");
  if (!isPdvMounted() || !res.ok) return;
  estadoPdv.aux = res.data;
  desenhar();
}

function agendarRascunho() {
  if (!isPdvMounted()) return;
  clearTimeout(estadoPdv.rascunhoTimer);
  estadoPdv.rascunhoTimer = setTimeout(async () => {
    if (!isPdvMounted()) return;
    if (!estadoPdv.carrinho.length) {
      await call("pdv_limpar_rascunho");
      return;
    }
    await call("pdv_salvar_rascunho", {
      itens: estadoPdv.carrinho,
      cliente: estadoPdv.cliente,
      desconto: estadoPdv.desconto,
      tipo_desconto: estadoPdv.tipoDesconto,
    });
  }, 350);
}

async function recalcularTotais() {
  if (!estadoPdv.carrinho.length) {
    estadoPdv.totais = { subtotal: "0.00", desconto_total: "0.00", desconto_pct: "0.00", total: "0.00", exige_supervisor_desconto: false, hash_carrinho: "" };
    return;
  }
  const res = await call("pdv_calcular_totais", estadoPdv.carrinho, estadoPdv.desconto || "0.00", estadoPdv.tipoDesconto || "R$");
  if (res.ok) estadoPdv.totais = res.data;
}

// Misto: cálculo de totais com debounce de 200 ms e contador de sequência (resposta velha é descartada).
const MISTO_DEBOUNCE_MS = 200;

function calcularTotaisMisto(stModal, { imediato = false } = {}) {
  clearTimeout(stModal.mistoTimer);
  stModal.mistoTimer = null;
  if (stModal.mistoResolve) { stModal.mistoResolve(null); stModal.mistoResolve = null; } // pendente superado
  const seq = ++stModal.mistoSeq;
  return new Promise((resolve) => {
    const executar = async () => {
      stModal.mistoTimer = null;
      stModal.mistoResolve = null;
      const res = await call("pdv_calcular_totais", estadoPdv.carrinho, estadoPdv.desconto || "0.00", estadoPdv.tipoDesconto || "R$", stModal.misto);
      // Só a última sequência atualiza a tela; as anteriores devolvem null.
      resolve(seq === stModal.mistoSeq ? res : null);
    };
    if (imediato) { executar(); return; }
    stModal.mistoResolve = resolve;
    stModal.mistoTimer = setTimeout(executar, MISTO_DEBOUNCE_MS);
  });
}

async function adicionarAoCarrinho(prod, qtdStr = "1") {
  const qNorm = String(qtdStr || "1").replace(",", ".");
  const qAdd = Number(qNorm);
  if (!Number.isFinite(qAdd) || qAdd <= 0) return;

  const existente = estadoPdv.carrinho.findIndex((c) => c.id === prod.id && c.type === prod.type && c.preco === prod.preco);
  if (existente >= 0 && !prod.preco_por_peso) {
    const soma = (Number(estadoPdv.carrinho[existente].qtd) + qAdd).toFixed(3).replace(/\.?0+$/, "");
    estadoPdv.carrinho[existente].qtd = soma;
    estadoPdv.selectedIdx = existente;
  } else {
    estadoPdv.carrinho.push({
      id: prod.id,
      type: prod.type || "produto",
      nome: prod.nome,
      qtd: String(qAdd),
      preco: prod.preco,
      preco_original: prod.preco,
      preco_compra: prod.preco_compra || "0.00",
    });
    estadoPdv.selectedIdx = estadoPdv.carrinho.length - 1;
  }
  await recalcularTotais();
  agendarRascunho();
  desenharPainelCarrinho();
  focarBusca();
}

async function removerItemComSupervisor(idx) {
  if (idx < 0 || idx >= estadoPdv.carrinho.length) return;
  const item = estadoPdv.carrinho[idx];
  const hashAtual = estadoPdv.totais?.hash_carrinho || "";
  const qtdFmt = Number(String(item.qtd || "0").replace(",", ".")).toFixed(3);
  let grantId = null;

  if (!estadoPdv.aux?.isento_supervisor) {
    grantId = await solicitarSupervisor({
      titulo: "Autorizar Remoção de Item",
      descricao: `Remover ${item.nome} (qtd ${item.qtd}) do carrinho.`,
      acao: "remover_item",
      contexto: {
        checkout_ou_hash: hashAtual,
        item_id: Number(item.id),
        qtd: qtdFmt,
      },
    });
    if (!grantId) return;
  }

  const res = await call("pdv_remover_item", estadoPdv.carrinho, idx, grantId, null);
  if (!res.ok) {
    toast(res.error?.message || "Não foi possível remover o item do carrinho.", "danger");
    return;
  }
  estadoPdv.carrinho = Array.isArray(res.data?.itens)
    ? res.data.itens
    : estadoPdv.carrinho.filter((_, i) => i !== idx);
  estadoPdv.selectedIdx = Math.min(idx, estadoPdv.carrinho.length - 1);
  await recalcularTotais();
  agendarRascunho();
  desenharPainelCarrinho();
  focarBusca();
}

async function alterarQtdItem(idx, novaQtd) {
  if (idx < 0 || idx >= estadoPdv.carrinho.length) return;
  const q = Number(String(novaQtd || "").replace(",", "."));
  if (!Number.isFinite(q) || q <= 0) {
    await removerItemComSupervisor(idx);
    return;
  }
  estadoPdv.carrinho[idx].qtd = String(Number(q.toFixed(3)));
  estadoPdv.selectedIdx = idx;
  await recalcularTotais();
  agendarRascunho();
  desenharPainelCarrinho();
}

function aplicarPesoItemSelecionado(pesoKg) {
  if (!estadoPdv.carrinho.length) {
    toast(`Balança: ${pesoKg} kg. Adicione um produto primeiro.`, "info");
    return;
  }
  const idx = estadoPdv.selectedIdx >= 0 ? estadoPdv.selectedIdx : estadoPdv.carrinho.length - 1;
  alterarQtdItem(idx, pesoKg);
  toast(`Peso aplicado: ${pesoKg} kg`, "success");
}

function configurarAtalhos() {
  setScope("pdv", (ev) => {
    const mod = document.getElementById("modal-root");
    const modalAberto = Boolean(mod && mod.childElementCount > 0);
    const k = ev.key;

    if (k === "F11" && !ev.shiftKey) return false; // F11 reservado globalmente para Tela cheia
    if (estadoPdv?.modalBloqueante) {
      if (k === "Escape" || k === "F12") return true;
      return false;
    }

    if (k === "Escape") {
      if (estadoPdv?.tefAtivo) {
        toast("Há um pagamento em andamento na maquininha. Use 'Cancelar na maquininha'.", "warning");
        return true;
      }
      if (modalAberto) {
        fecharModalAtivo();
        focarBusca();
        return true;
      }
      const inp = estadoPdv?.root?.querySelector("#pdv-busca");
      if (inp && inp.value) {
        inp.value = "";
        estadoPdv.termo = "";
        executarBusca("");
        inp.focus();
        return true;
      }
      return false;
    }

    if ((ev.ctrlKey || ev.metaKey) && !ev.shiftKey && !ev.altKey) {
      const low = String(k || "").toLowerCase();
      if (low === "f") {
        const inp = estadoPdv?.root?.querySelector("#pdv-busca");
        if (inp) { inp.focus(); inp.select(); }
        return true;
      }
      if (low === "p" && !modalAberto) {
        reimprimirUltimoCupom();
        return true;
      }
    }

    if (k === "F2") {
      const inp = estadoPdv?.root?.querySelector("#pdv-busca");
      if (inp) { inp.focus(); inp.select(); }
      return true;
    }
    if (k === "F4" && !modalAberto) {
      abrirPromptQuantidade();
      return true;
    }
    if (k === "F6" && !ev.shiftKey && !modalAberto) {
      suspenderVendaAtual();
      return true;
    }
    if (k === "F6" && ev.shiftKey && !modalAberto) {
      abrirModalSuspensas();
      return true;
    }
    if (k === "F8" && !modalAberto) {
      const inpD = estadoPdv?.root?.querySelector("#pdv-desconto-val");
      if (inpD) { inpD.focus(); inpD.select(); }
      return true;
    }
    if (k === "F9" && !modalAberto) {
      acionarBalanca();
      return true;
    }
    if (k === "F10" && !modalAberto) {
      abrirModalPagamento("PIX");
      return true;
    }
    if (k === "F11" && ev.shiftKey && !modalAberto) {
      reimprimirUltimoCupom();
      return true;
    }
    if (k === "F12") {
      if (modalAberto) {
        const btnConf = mod.querySelector("[data-action='confirmar-pagamento']");
        if (btnConf && !btnConf.disabled) btnConf.click();
      } else {
        abrirModalPagamento("Dinheiro");
      }
      return true;
    }
    return false;
  });
}

async function executarBusca(termo) {
  const res = await call("pdv_buscar_produtos", termo, 50);
  if (!isPdvMounted() || !res.ok) return;
  estadoPdv.catalogo = res.data.itens || [];
  desenharCatalogo();
}

async function tratarEnterBusca() {
  const inp = estadoPdv.root.querySelector("#pdv-busca");
  if (!inp) return;
  const termo = inp.value.trim();
  if (!termo) return;
  const res = await call("pdv_buscar_produtos", termo, 50);
  if (!isPdvMounted() || !res.ok) return;
  const itens = res.data.itens || [];
  estadoPdv.catalogo = itens;
  desenharCatalogo();

  const matchExato = itens.find((p) => p.codigo_barras && p.codigo_barras.toLowerCase() === res.data.termo_busca.toLowerCase());
  const alvo = matchExato || (itens.length === 1 ? itens[0] : null);
  if (alvo) {
    await adicionarAoCarrinho(alvo, res.data.quantidade_detectada || "1");
    inp.value = "";
    estadoPdv.termo = "";
    executarBusca("");
  }
}

function desenhar() {
  const { root, aux } = estadoPdv;
  clear(root);

  const btnSusp = h(
    "button",
    { class: "btn", type: "button", id: "pdv-btn-suspensas", onClick: abrirModalSuspensas },
    svgIcon("pause", { size: 15 }),
    `Suspensas (${aux?.suspensas_count || 0})`
  );
  const btnReimp = h(
    "button",
    { class: "btn", type: "button", id: "pdv-btn-reimprimir", title: "Reimprimir último cupom (Shift+F11)", onClick: reimprimirUltimoCupom },
    svgIcon("printer", { size: 15 }),
    "Reimprimir"
  );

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
          h("span", { class: "page-icon", "aria-hidden": "true" }, svgIcon("shopping-cart", { size: 20 })),
          h("h1", {}, "Frente de Caixa (PDV)")
        ),
        h("p", { class: "page-sub" }, "Leitura rápida por código de barras, balança, pagamento misto, PIX e TEF Point.")
      ),
      h(
        "div",
        { class: "toolbar-inline" },
        h("span", { class: `status-pill ${aux?.caixa_aberto ? "aberto" : "fechado"}` }, aux?.caixa_aberto ? "Caixa Aberto" : "Caixa Fechado"),
        btnSusp,
        btnReimp
      )
    )
  );

  if (!aux?.caixa_aberto) {
    root.append(
      h(
        "section",
        { class: "card glass-content status-banner fechado", id: "pdv-banner-caixa-fechado", role: "alert" },
        h(
          "div",
          { class: "stack" },
          h("strong", {}, "Caixa fechado para esta loja"),
          h(
            "span",
            { class: "page-sub" },
            aux?.pode_abrir_caixa ? "Abra o caixa para iniciar o atendimento no PDV." : "Peça ao responsável para abrir o caixa"
          )
        ),
        aux?.pode_abrir_caixa
          ? h("button", { class: "btn btn-primary", type: "button", id: "pdv-btn-abrir-caixa", onClick: () => navigate("/m/caixa") }, "Abrir caixa")
          : null
      )
    );
  }

  const paneEsq = h("section", { class: "card glass-content pdv-pane", id: "pdv-pane-catalogo" });
  const paneDir = h("section", { class: "card glass-content pdv-pane", id: "pdv-pane-carrinho" });
  root.append(h("div", { class: "pdv-grid" }, paneEsq, paneDir));

  root.append(
    h(
      "footer",
      { class: "pdv-hotkeys-bar", "aria-label": "Legenda de atalhos do PDV" },
      [
        ["F2", "Busca"], ["F4", "Qtd"], ["F6", "Suspender"], ["Shift+F6", "Retomar"],
        ["F8", "Desconto"], ["F9", "Balança"], ["F10", "PIX"], ["F11", "Tela cheia"],
        ["Shift+F11", "Reimprimir"], ["F12", "Finalizar"], ["ESC", "Limpar/Voltar"],
      ].map(([t, l]) => h("span", {}, h("kbd", {}, t), l))
    )
  );

  montarEsquerda(paneEsq);
  desenharPainelCarrinho();
}

function montarEsquerda(pane) {
  clear(pane);
  const inpBusca = h("input", {
    class: "input",
    id: "pdv-busca",
    type: "search",
    placeholder: "Buscar ou bipar código (2*789...)",
    value: estadoPdv.termo,
    "aria-label": "Buscar produto ou ler código de barras",
  });
  inpBusca.addEventListener("input", () => {
    estadoPdv.termo = inpBusca.value;
    clearTimeout(estadoPdv.buscaTimer);
    estadoPdv.buscaTimer = setTimeout(() => executarBusca(inpBusca.value), 150);
  });
  inpBusca.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      tratarEnterBusca();
    }
  });

  const barra = h(
    "div",
    { class: "pdv-search-row" },
    h("div", { class: "pdv-search-wrap" }, h("span", { class: "pdv-search-icon" }, svgIcon("search", { size: 16 })), inpBusca),
    h("button", { class: "btn", type: "button", title: "Ler peso da balança (F9)", onClick: acionarBalanca }, svgIcon("scale", { size: 16 }), "Balança"),
    h("button", { class: "btn", type: "button", title: "Ler código pela webcam", onClick: abrirModalCamera }, svgIcon("barcode", { size: 16 }), "Câmera")
  );
  const lista = h("div", { class: "pdv-scroll", id: "pdv-catalogo-lista", role: "list", "aria-label": "Resultados de produtos" });
  pane.append(barra, lista);
  desenharCatalogo();
}

function desenharCatalogo() {
  const lista = estadoPdv?.root?.querySelector("#pdv-catalogo-lista");
  if (!lista) return;
  clear(lista);
  const itens = estadoPdv.catalogo || [];
  if (!itens.length) {
    lista.append(h("div", { class: "empty" }, h("strong", {}, "Nenhum item encontrado"), h("span", {}, "Tente outro nome, categoria ou código de barras.")));
    return;
  }
  itens.forEach((p) => {
    lista.append(
      h(
        "button",
        {
          class: "pdv-prod-row",
          type: "button",
          dataset: { prodId: String(p.id), prodType: p.type },
          onClick: () => adicionarAoCarrinho(p, "1"),
        },
        h(
          "div",
          {},
          h("strong", {}, p.nome),
          h("div", { class: "pdv-prod-meta" }, `${p.codigo_barras || "Sem código"} · Estoque: ${p.estoque} ${p.unidade_medida}`)
        ),
        h("span", { class: "pdv-prod-preco" }, formatBRL(p.preco))
      )
    );
  });
}

function desenharPainelCarrinho() {
  const pane = estadoPdv?.root?.querySelector("#pdv-pane-carrinho");
  if (!pane) return;
  clear(pane);
  const { aux, carrinho, totais } = estadoPdv;

  const selCli = h(
    "select",
    { class: "select", id: "pdv-cliente", "aria-label": "Cliente da venda" },
    (aux?.clientes || [{ nome: "Consumidor Final" }]).map((c) => h("option", { value: c.nome, selected: c.nome === estadoPdv.cliente }, c.nome))
  );
  selCli.addEventListener("change", () => {
    estadoPdv.cliente = selCli.value;
    agendarRascunho();
  });

  const selVend = h(
    "select",
    { class: "select", id: "pdv-vendedor", "aria-label": "Vendedor" },
    (aux?.vendedores || [""]).map((v) => h("option", { value: v, selected: v === estadoPdv.vendedor }, v || "— Sem vendedor —"))
  );
  selVend.addEventListener("change", () => {
    estadoPdv.vendedor = selVend.value;
  });

  const inpDesc = applyMoneyInput(h("input", { class: "input", id: "pdv-desconto-val", placeholder: "0,00", value: Number(estadoPdv.desconto) > 0 ? formatNumeroBR(estadoPdv.desconto) : "" }));
  const selDescTipo = h(
    "select",
    { class: "select", id: "pdv-desconto-tipo", "aria-label": "Tipo de desconto", style: { width: "76px" } },
    h("option", { value: "R$", selected: estadoPdv.tipoDesconto === "R$" }, "R$"),
    h("option", { value: "%", selected: estadoPdv.tipoDesconto === "%" }, "%")
  );
  let descTimer = null;
  const aplicarDesconto = () => {
    clearTimeout(descTimer);
    descTimer = setTimeout(async () => {
      estadoPdv.desconto = normalizarParaDecimalString(inpDesc.value || "0") || "0.00";
      estadoPdv.tipoDesconto = selDescTipo.value;
      await recalcularTotais();
      agendarRascunho();
      atualizarRodapeTotais();
    }, 120);
  };
  inpDesc.addEventListener("input", aplicarDesconto);
  selDescTipo.addEventListener("change", aplicarDesconto);

  const listaCart = h("div", { class: "pdv-scroll", id: "pdv-carrinho-itens", "aria-label": "Itens do carrinho" });
  if (!carrinho.length) {
    listaCart.append(h("div", { class: "empty" }, h("strong", {}, "Carrinho vazio"), h("span", {}, "Selecione produtos à esquerda ou leia um código de barras.")));
  } else {
    carrinho.forEach((it, idx) => {
      const subLinha = (Math.round(Number(it.preco) * 100) * Number(it.qtd) / 100).toFixed(2);
      listaCart.append(
        h(
          "div",
          { class: "pdv-cart-item", dataset: { selected: idx === estadoPdv.selectedIdx ? "true" : "false", idx: String(idx) } },
          h(
            "div",
            {},
            h("strong", {}, it.nome),
            h("div", { class: "pdv-prod-meta tabular-nums" }, `${formatBRL(it.preco)} un.`)
          ),
          h(
            "div",
            { class: "pdv-qty-ctrl" },
            h("button", { class: "pdv-qty-btn", type: "button", "aria-label": `Diminuir ${it.nome}`, onClick: () => alterarQtdItem(idx, Number(it.qtd) - 1) }, "-"),
            h("span", { class: "pdv-qty-val" }, String(it.qtd)),
            h("button", { class: "pdv-qty-btn", type: "button", "aria-label": `Aumentar ${it.nome}`, onClick: () => alterarQtdItem(idx, Number(it.qtd) + 1) }, "+")
          ),
          h("strong", { class: "tabular-nums" }, formatBRL(subLinha)),
          h("button", { class: "btn btn-ghost btn-icon", type: "button", "aria-label": `Remover ${it.nome}`, onClick: () => alterarQtdItem(idx, 0) }, svgIcon("x", { size: 15 }))
        )
      );
    });
  }

  const rodape = h("div", { class: "pdv-cart-foot", id: "pdv-rodape-totais" });
  pane.append(
    h("div", { class: "grid-2" }, h("div", { class: "field" }, h("label", { for: "pdv-cliente" }, "Cliente"), selCli), h("div", { class: "field" }, h("label", { for: "pdv-vendedor" }, "Vendedor"), selVend)),
    h("div", { class: "toolbar-inline" }, h("span", { class: "page-sub" }, "Desconto:"), inpDesc, selDescTipo, h("span", { id: "pdv-badge-sup-wrap" })),
    listaCart,
    rodape
  );
  atualizarRodapeTotais();
}

function atualizarRodapeTotais() {
  const rodape = estadoPdv?.root?.querySelector("#pdv-rodape-totais");
  if (!rodape) return;
  clear(rodape);
  const { totais, carrinho, aux } = estadoPdv;
  const supWrap = estadoPdv?.root?.querySelector("#pdv-badge-sup-wrap");
  if (supWrap) {
    clear(supWrap);
    if (totais.exige_supervisor_desconto && !aux?.isento_supervisor) {
      supWrap.append(h("span", { class: "badge badge-warning" }, "Exige supervisor"));
    }
  }
  const podeFinalizar = Boolean(carrinho.length && aux?.caixa_aberto);

  rodape.append(
    ...[
      h("div", { class: "pdv-total-line tabular-nums" }, h("span", {}, `Subtotal (${carrinho.length} itens)`), h("span", {}, formatBRL(totais.subtotal))),
      Number(totais.desconto_total) > 0
        ? h("div", { class: "pdv-total-line tabular-nums val-neg" }, h("span", {}, `Desconto (${totais.desconto_pct}%)`), h("span", {}, `- ${formatBRL(totais.desconto_total)}`))
        : null,
      h("div", { class: "pdv-total-grand tabular-nums" }, h("span", {}, "Total"), h("span", { id: "pdv-total-valor" }, formatBRL(totais.total))),
      h(
        "div",
        { class: "row-between" },
        h("button", { class: "btn", type: "button", id: "pdv-btn-suspender", disabled: !carrinho.length, onClick: suspenderVendaAtual }, svgIcon("pause", { size: 15 }), "Suspender (F6)"),
        h("button", { class: "btn btn-primary btn-lg", type: "button", id: "pdv-btn-finalizar", disabled: !podeFinalizar, onClick: () => abrirModalPagamento("Dinheiro") }, "Finalizar Venda (F12)")
      ),
    ].filter(Boolean)
  );
}

// ---------------------------------------------------------------------------
// Modal de pagamento, TEF, PIX SVG e Estados de NFC-e
// ---------------------------------------------------------------------------
function abrirModalEstornoPendente(ev) {
  const host = document.getElementById("modal-root");
  if (!host || !estadoPdv) return;
  const pendencias = Array.isArray(ev?.pendencias) ? ev.pendencias : [];
  estadoPdv.modalBloqueante = true;
  _fecharModalFn = null;

  const itensEl = pendencias.length
    ? h(
        "ul",
        { class: "mov-list" },
        pendencias.map((p) =>
          h(
            "li",
            { class: "mov-item" },
            h("strong", {}, `NSU ${p.nsu || p.payment_id || p.intent_id || "N/D"}`),
            h("strong", { class: "tabular-nums val-neg" }, formatBRL(p.valor || "0.00"))
          )
        )
      )
    : null;

  const box = h(
    "div",
    { class: "modal glass-modal", id: "pdv-modal-estorno-pendente", role: "alertdialog", "aria-modal": "true", "aria-labelledby": "pdv-est-pend-titulo" },
    h("div", { class: "toolbar-inline" }, svgIcon("alert-triangle", { size: 22 }), h("h2", { id: "pdv-est-pend-titulo" }, "Estorno TEF Pendente")),
    h("div", { class: "alert alert-danger", role: "alert" }, "Estorno pendente — não refaça a cobrança; acompanhe em Alertas"),
    itensEl,
    h(
      "div",
      { class: "modal-actions" },
      h(
        "button",
        {
          class: "btn btn-primary",
          type: "button",
          id: "pdv-btn-ack-estorno-pendente",
          onClick: () => {
            if (estadoPdv) estadoPdv.modalBloqueante = false;
            clear(host);
            focarBusca();
          },
        },
        "Entendido — acompanhar em Alertas"
      )
    )
  );
  clear(host);
  host.append(h("div", { class: "modal-backdrop" }, box));
}

let _fecharModalFn = null;
function fecharModalAtivo() {
  if (typeof _fecharModalFn === "function") _fecharModalFn();
  else {
    const host = document.getElementById("modal-root");
    if (host) clear(host);
  }
}

function renderQrSvg(svgStr) {
  const clean = String(svgStr || "").trim();
  if (!clean.startsWith("<svg") || /<script|\bon\w+\s*=|:\/\//i.test(clean)) return null;
  const tpl = document.createElement("template");
  tpl.innerHTML = clean;
  const svg = tpl.content.firstElementChild;
  return svg && svg.tagName.toLowerCase() === "svg" ? svg : null;
}

async function abrirModalPagamento(formaInicial = "Dinheiro") {
  if (!estadoPdv?.carrinho.length) { toast("Adicione itens ao carrinho antes de finalizar.", "warning"); return; }
  if (!estadoPdv?.aux?.caixa_aberto) { toast("Abra o caixa para vender.", "danger"); return; }

  await recalcularTotais();
  const chkRes = await call("pdv_iniciar_checkout");
  if (!chkRes.ok) { toast(chkRes.error?.message || "Não foi possível iniciar o checkout.", "danger"); return; }

  const checkoutId = chkRes.data.checkout_id;
  const totalStr = estadoPdv.totais.total;
  const host = document.getElementById("modal-root");
  if (!host) return;

  const stModal = {
    forma: formaInicial,
    recebidoDinheiro: "",
    pixDados: null,
    pixCarregando: false,
    tipoCartao: "Cartão Crédito",
    parcelas: 1,
    usarTef: Boolean(estadoPdv.aux?.config_pdv?.tef_configurado),
    misto: [
      { forma: "Dinheiro", valor: "" },
      { forma: "PIX", valor: "" },
    ],
    mistoTotais: { soma_pagamentos: "0.00", falta_pagar: totalStr, pagamentos_suficientes: false },
    mistoSeq: 0, mistoTimer: null, mistoResolve: null,
    emitirNfce: Boolean(estadoPdv.aux?.config_pdv?.emitir_nfce_automatico && estadoPdv.aux?.config_pdv?.nfce_configurada),
    cpfNota: "",
    imprimir: Boolean(estadoPdv.aux?.config_pdv?.imprimir_direto),
    enviando: false,
    confirmando: false, // trava de confirmar (duplo clique/F12/Enter)
    erro: "",
    tefEstado: null, // { mensagem, fase, jobId }
    resultadoFinal: null,
  };

  const fechar = () => {
    if (estadoPdv?.tefAtivo) {
      toast("Há um pagamento em andamento na maquininha. Cancele ou aguarde.", "warning");
      return;
    }
    _fecharModalFn = null;
    clear(host);
    focarBusca();
  };
  _fecharModalFn = fechar;

  const box = h("div", { class: "modal glass-modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "pdv-pgto-titulo", style: { width: "min(640px, 100%)" } });
  const backdrop = h("div", { class: "modal-backdrop", onClick: (ev) => { if (ev.target === backdrop) fechar(); } }, box);

  const carregarPix = async () => {
    stModal.pixCarregando = true;
    stModal.erro = "";
    renderBox();
    const res = await call("pdv_gerar_pix_pdv", checkoutId, totalStr, estadoPdv.cliente);
    stModal.pixCarregando = false;
    if (!res.ok) {
      stModal.erro = res.error?.message || "Falha ao gerar QR PIX.";
    } else {
      stModal.pixDados = res.data;
    }
    renderBox();
  };

  const concluirNoBanco = async (pagamentos, grantDescontoId = null) => {
    stModal.enviando = true;
    stModal.erro = "";
    renderBox();

    const payload = {
      checkout_id: checkoutId,
      itens: estadoPdv.carrinho,
      desconto: estadoPdv.desconto || "0.00",
      tipo_desconto: estadoPdv.tipoDesconto || "R$",
      grant_desconto_id: grantDescontoId,
      cliente: estadoPdv.cliente,
      vendedor: estadoPdv.vendedor,
      pagamentos,
      valor_recebido_dinheiro: stModal.forma === "Dinheiro" && stModal.recebidoDinheiro !== "" ? stModal.recebidoDinheiro : null,
      emitir_nfce: stModal.emitirNfce,
      cpf_cnpj_nota: stModal.cpfNota.trim(),
      imprimir: stModal.imprimir,
      // D8: no Misto o operador pode desligar a Point (igual ao cartão puro); só o booleano false desliga
      usar_point: stModal.forma === "Misto" ? Boolean(stModal.usarTef) : undefined,
    };

    const res = await call("pdv_finalizar_venda", payload);
    stModal.enviando = false;
    if (!res.ok) {
      stModal.erro = res.error?.message || "Erro ao registrar venda.";
      renderBox();
      return;
    }

    // Limpar carrinho em memória após venda gravada
    estadoPdv.carrinho = [];
    estadoPdv.desconto = "0.00";
    estadoPdv.selectedIdx = -1;
    await recalcularTotais();
    desenharPainelCarrinho();

    const nfceSt = res.data.nfce?.status;
    if (nfceSt && ["pendente_emissao", "processando", "rejeitado"].includes(nfceSt)) {
      stModal.resultadoFinal = res.data;
      renderBox();
      return;
    }

    const msgTroco = Number(res.data.troco) > 0 ? ` · Troco: ${formatBRL(res.data.troco)}` : "";
    toast(`Venda #${res.data.venda_id || res.data.transacao_id} concluída (${formatBRL(res.data.total)})${msgTroco}.`, "success", 4200);
    fechar();
  };

  // Cobra na Point; no Misto `formaCartao` é a forma da única parcela de cartão (sempre 1x) e a venda só grava após aprovação.
  const iniciarTef = async (valorCartaoStr, pagamentosFinais, grantDescontoId, formaCartao = stModal.tipoCartao, parcelasCartao = stModal.parcelas) => {
    const dadosVenda = {
      itens: estadoPdv.carrinho,
      desconto: estadoPdv.desconto || "0.00",
      tipo_desconto: estadoPdv.tipoDesconto || "R$",
      grant_desconto_id: grantDescontoId,
      cliente: estadoPdv.cliente,
      pagamentos: pagamentosFinais,
    };
    const resJob = await call(
      "pdv_iniciar_tef_point",
      checkoutId,
      valorCartaoStr,
      formaCartao === "Cartão Débito" ? "debit_card" : "credit_card",
      parcelasCartao,
      1.0,
      null,
      dadosVenda
    );
    if (!resJob.ok) {
      stModal.erro = resJob.error?.message || "Não foi possível iniciar cobrança na maquininha.";
      renderBox();
      return;
    }

    const jobId = resJob.data.job_id;
    // Cabeçalho do modal mostra a forma e o valor efetivamente cobrados (no Misto, só a parcela de cartão).
    const cobranca = { forma: formaCartao, valor: valorCartaoStr };
    stModal.tefEstado = { jobId, ...cobranca, fase: "aguardando", mensagem: "Conectando à maquininha Point..." };
    estadoPdv.tefAtivo = {
      jobId,
      onProgress: (p) => {
        stModal.tefEstado = { jobId, ...cobranca, fase: p.estado || "processando", mensagem: p.mensagem || "Aguardando cartão..." };
        renderBox();
      },
      onDone: async (ev) => {
        estadoPdv.tefAtivo = null;
        if (ev?.ok && ev?.data?.aprovado) {
          stModal.tefEstado = null;
          await concluirNoBanco(pagamentosFinais, grantDescontoId);
        } else {
          const cancelado = Boolean(ev?.data?.cancelado);
          stModal.tefEstado = null;
          stModal.erro = ev?.data?.mensagem || ev?.error?.message || (cancelado ? "Cobrança cancelada na maquininha." : "Pagamento recusado na maquininha.");
          renderBox();
        }
      },
    };
    renderBox();
  };

  // Trava de confirmação: clique duplo, F12 e Enter passam por aqui e só o primeiro segue.
  // Liga na entrada e desliga em toda saída que devolve o controle ao operador (erro, cancelamento, recusa);
  // durante a Point a tela já é a do TEF (sem botão de confirmar) e o finally só redesenha.
  const confirmar = async () => {
    if (stModal.confirmando || stModal.enviando) return;
    stModal.confirmando = true;
    renderBox();
    try {
      await confirmarInterno();
    } finally {
      stModal.confirmando = false;
      renderBox();
    }
  };

  const confirmarInterno = async () => {
    stModal.erro = "";
    if (stModal.forma === "Fiado" && estadoPdv.cliente === "Consumidor Final") {
      stModal.erro = "Para venda Fiado, selecione um cliente cadastrado.";
      renderBox();
      return;
    }

    let pagamentos = [];
    if (stModal.forma === "Dinheiro") {
      pagamentos = [{ forma: "Dinheiro", valor: totalStr }];
    } else if (stModal.forma === "PIX") {
      pagamentos = [{ forma: "PIX", valor: totalStr }];
    } else if (stModal.forma === "Cartão") {
      pagamentos = [{ forma: stModal.tipoCartao, valor: totalStr }];
    } else if (stModal.forma === "Misto") {
      if (stModal.misto.some((p) => p.forma === "Fiado" && String(p.valor || "").trim() && String(p.valor).trim() !== "0.00") && estadoPdv.cliente === "Consumidor Final") {
        stModal.erro = "Fiado exige cliente cadastrado selecionado no PDV.";
        renderBox();
        return;
      }
      // Cálculo imediato e mais recente: cancela o debounce pendente e descarta respostas antigas.
      let resMisto = await calcularTotaisMisto(stModal, { imediato: true });
      // null = outro cálculo (edição do operador durante a conferência) superou este; recalcula uma vez com os valores atuais.
      if (!resMisto) resMisto = await calcularTotaisMisto(stModal, { imediato: true });
      if (!resMisto) {
        stModal.erro = "Os valores do pagamento misto mudaram durante a conferência. Confirme novamente.";
        renderBox();
        return;
      }
      if (!resMisto.ok) {
        stModal.erro = resMisto.error?.message || "Erro ao validar pagamento misto.";
        renderBox();
        return;
      }
      stModal.mistoTotais = resMisto.data;
      if (!resMisto.data.pagamentos_suficientes) {
        stModal.erro = `A soma do pagamento misto (${formatBRL(resMisto.data.soma_pagamentos || "0.00")}) é menor que o total (faltam ${formatBRL(resMisto.data.falta_pagar || totalStr)}).`;
        renderBox();
        return;
      }
      pagamentos = stModal.misto
        .filter((p) => String(p.valor || "").trim() !== "" && !/^0+(?:\.0+)?$/.test(String(p.valor).trim()))
        .map((p) => ({ forma: p.forma, valor: p.valor }));
      // Limite de 1 parcela de cartão vale só com a Point configurada (sem Point o Misto é manual, sem limite)
      if (estadoPdv.aux?.config_pdv?.tef_configurado && stModal.usarTef && pagamentos.filter(ehCartaoPgto).length > 1) {
        stModal.erro = MSG_MISTO_UMA_PARCELA_CARTAO;
        renderBox();
        return;
      }
    } else if (stModal.forma === "Fiado") {
      pagamentos = [{ forma: "Fiado", valor: totalStr }];
    }

    let grantDescontoId = null;
    if (estadoPdv.totais.exige_supervisor_desconto && !estadoPdv.aux?.isento_supervisor) {
      grantDescontoId = await solicitarSupervisor({
        titulo: "Autorizar Desconto",
        descricao: `Desconto de ${formatBRL(estadoPdv.totais.desconto_total)} (${estadoPdv.totais.desconto_pct}%) acima do limite.`,
        acao: "desconto",
        contexto: {
          hash_carrinho: estadoPdv.totais.hash_carrinho,
          subtotal: estadoPdv.totais.subtotal,
          desconto: estadoPdv.totais.desconto_total,
        },
      });
      if (!grantDescontoId) {
        host.append(backdrop);
        _fecharModalFn = fechar;
        renderBox();
        return;
      }
      host.append(backdrop);
      _fecharModalFn = fechar;
    }

    const pgCartaoTef = stModal.forma === "Cartão" && stModal.usarTef ? pagamentos[0] : null;
    if (pgCartaoTef) {
      await iniciarTef(pgCartaoTef.valor, pagamentos, grantDescontoId);
      return;
    }
    // Misto com parcela de cartão: cobra na Point (valor = parcela) e só então grava; recusa volta ao Misto com as parcelas.
    // Mesma regra do cartão puro: Point configurada → Point; sem Point → lançamento manual (concluirNoBanco).
    const pgCartaoMisto = stModal.forma === "Misto" && pagamentos.length > 1 && estadoPdv.aux?.config_pdv?.tef_configurado && stModal.usarTef ? pagamentos.find(ehCartaoPgto) : null;
    if (pgCartaoMisto) {
      await iniciarTef(pgCartaoMisto.valor, pagamentos, grantDescontoId, pgCartaoMisto.forma, 1);
      return;
    }
    await concluirNoBanco(pagamentos, grantDescontoId);
  };

  function renderBox() {
    clear(box);
    if (stModal.resultadoFinal) {
      const r = stModal.resultadoFinal;
      box.append(
        ...[
          h("h2", { id: "pdv-pgto-titulo" }, `Venda #${r.venda_id || r.transacao_id} registrada`),
          h(
            "div",
            { class: "pdv-pending-card", id: "pdv-nfce-pendente-card", role: "status" },
            h("div", { class: "toolbar-inline" }, svgIcon("alert-triangle", { size: 18 }), h("strong", {}, "NFC-e Pendente na Outbox")),
            h("p", {}, `A venda (${formatBRL(r.total)}) foi gravada com segurança. A emissão fiscal ficou pendente para reenvio automático: ${r.nfce?.mensagem_sefaz || "SEFAZ indisponível"}.`)
          ),
          r.cupom_texto ? h("pre", { class: "nota-pre" }, r.cupom_texto) : null,
          h("div", { class: "modal-actions" }, h("button", { class: "btn btn-primary", type: "button", id: "pdv-btn-concluir-pendente", onClick: fechar }, "Concluir e Nova Venda")),
        ].filter(Boolean)
      );
      return;
    }

    if (stModal.tefEstado) {
      box.append(
        h("h2", { id: "pdv-pgto-titulo" }, "Pagamento na Maquininha Point"),
        h(
          "div",
          { class: "pdv-tef-box", id: "pdv-tef-progress", role: "status", "aria-live": "polite" },
          h("strong", { class: "tabular-nums" }, `${stModal.tefEstado.forma || stModal.tipoCartao} · ${formatBRL(stModal.tefEstado.valor || totalStr)}`),
          h("p", {}, stModal.tefEstado.mensagem),
          h("span", { class: "badge" }, `Estado: ${stModal.tefEstado.fase}`)
        ),
        h(
          "div",
          { class: "modal-actions" },
          h(
            "button",
            {
              class: "btn btn-danger",
              type: "button",
              id: "pdv-btn-cancelar-tef",
              onClick: async (ev) => {
                ev.target.disabled = true;
                await call("pdv_cancelar_tef_point", stModal.tefEstado.jobId);
              },
            },
            "Cancelar na maquininha"
          )
        )
      );
      return;
    }

    const tabs = h(
      "div",
      { class: "pdv-pay-tabs", role: "tablist", "aria-label": "Formas de pagamento" },
      ["Dinheiro", "PIX", "Cartão", "Misto", "Fiado"].map((f) =>
        h(
          "button",
          {
            class: `tab-btn`,
            type: "button",
            role: "tab",
            dataset: { formaTab: f },
            "aria-selected": stModal.forma === f ? "true" : "false",
            onClick: async () => {
              stModal.forma = f;
              stModal.erro = "";
              if (f === "Misto") {
                const resM = await calcularTotaisMisto(stModal, { imediato: true });
                if (resM && resM.ok) stModal.mistoTotais = resM.data;
              }
              renderBox();
              if (f === "PIX" && !stModal.pixDados && !stModal.pixCarregando) carregarPix();
            },
          },
          f
        )
      )
    );

    const corpo = h("div", { class: "stack" });
    if (stModal.forma === "Dinheiro") {
      const inpRec = applyMoneyInput(h("input", { class: "input", id: "pdv-pg-recebido", placeholder: "0,00", value: stModal.recebidoDinheiro ? formatNumeroBR(stModal.recebidoDinheiro) : "" }));
      const lblTroco = h("strong", { class: "tabular-nums val-pos", id: "pdv-pg-troco" }, "Troco: R$ 0,00");
      const attTroco = () => {
        const raw = inpRec.value.trim();
        if (!raw) {
          stModal.recebidoDinheiro = "";
          lblTroco.textContent = "Troco: R$ 0,00";
          return;
        }
        const d = normalizarParaDecimalString(raw);
        stModal.recebidoDinheiro = d === null ? raw : d;
        const recCents = Math.round(Number(d || 0) * 100);
        const totCents = Math.round(Number(totalStr) * 100);
        const tr = Math.max(0, recCents - totCents);
        lblTroco.textContent = `Troco: ${formatBRL((tr / 100).toFixed(2))}`;
      };
      inpRec.addEventListener("input", attTroco);
      attTroco();

      corpo.append(
        h(
          "div",
          { class: "pdv-cedulas" },
          CEDULAS_RAPIDAS.map((v) =>
            h("button", { class: "btn", type: "button", onClick: () => { inpRec.value = formatNumeroBR(v); attTroco(); } }, formatBRL(v))
          ),
          h("button", { class: "btn", type: "button", onClick: () => { inpRec.value = formatNumeroBR(totalStr); attTroco(); } }, "Valor exato")
        ),
        h("div", { class: "grid-2" }, h("div", { class: "field" }, h("label", { for: "pdv-pg-recebido" }, "Valor recebido em dinheiro (R$)"), inpRec), h("div", { class: "stack", style: { "justify-content": "center" } }, lblTroco))
      );
    } else if (stModal.forma === "PIX") {
      if (stModal.pixCarregando) {
        corpo.append(h("div", { class: "empty" }, "Gerando QR Code PIX..."));
      } else if (stModal.pixDados) {
        const svgEl = renderQrSvg(stModal.pixDados.qr_svg);
        if (stModal.pixDados.aviso) corpo.append(h("div", { class: "alert alert-warning" }, stModal.pixDados.aviso));
        if (svgEl) corpo.append(h("div", { class: "pdv-qr-box", id: "pdv-pix-qr" }, svgEl));
        const txtCopia = h("textarea", { class: "textarea", id: "pdv-pix-copia", readonly: true, rows: 2 }, stModal.pixDados.copia_e_cola);
        corpo.append(
          txtCopia,
          h("div", { class: "row-end" }, h("button", { class: "btn", type: "button", onClick: () => { navigator.clipboard?.writeText(stModal.pixDados.copia_e_cola).catch(() => {}); toast("Código PIX copiado.", "success"); } }, "Copiar código PIX"))
        );
      } else {
        corpo.append(h("button", { class: "btn btn-primary", type: "button", onClick: carregarPix }, svgIcon("qr-code", { size: 16 }), "Gerar QR Code PIX"));
      }
    } else if (stModal.forma === "Cartão") {
      const selTc = h(
        "select",
        { class: "select", id: "pdv-pg-tipo-cartao" },
        h("option", { value: "Cartão Crédito", selected: stModal.tipoCartao === "Cartão Crédito" }, "Cartão de Crédito"),
        h("option", { value: "Cartão Débito", selected: stModal.tipoCartao === "Cartão Débito" }, "Cartão de Débito")
      );
      selTc.addEventListener("change", () => { stModal.tipoCartao = selTc.value; renderBox(); });
      const selParc = h(
        "select",
        { class: "select", id: "pdv-pg-parcelas", disabled: stModal.tipoCartao === "Cartão Débito" },
        Array.from({ length: 12 }, (_, i) => i + 1).map((n) => h("option", { value: String(n), selected: stModal.parcelas === n }, `${n}x`))
      );
      selParc.addEventListener("change", () => { stModal.parcelas = Number(selParc.value); });
      const chkTef = h("input", { type: "checkbox", checked: stModal.usarTef, disabled: !estadoPdv.aux?.config_pdv?.tef_configurado });
      chkTef.addEventListener("change", () => { stModal.usarTef = chkTef.checked; renderBox(); });
      corpo.append(
        h("div", { class: "grid-2" }, h("div", { class: "field" }, h("label", { for: "pdv-pg-tipo-cartao" }, "Modalidade"), selTc), h("div", { class: "field" }, h("label", { for: "pdv-pg-parcelas" }, "Parcelas"), selParc)),
        h("label", { class: "checkbox" }, chkTef, h("span", {}, estadoPdv.aux?.config_pdv?.tef_configurado ? "Cobrar integrado na maquininha Point (TEF)" : "Registrar na maquininha avulsa (Point não configurada)"))
      );
    } else if (stModal.forma === "Misto") {
      const statusMisto = h("span", { class: "tabular-nums", id: "pdv-misto-status" });
      const aplicarStatusMisto = (mt) => {
        const falta = String(mt?.falta_pagar ?? totalStr);
        const soma = String(mt?.soma_pagamentos ?? "0.00");
        const okPgto = Boolean(mt?.pagamentos_suficientes);
        statusMisto.className = `tabular-nums ${okPgto ? "val-pos" : "val-neg"}`;
        statusMisto.textContent = okPgto ? `Soma conferida: ${formatBRL(soma)}` : `Faltam: ${formatBRL(falta)}`;
      };
      const atualizarResumoMisto = async ({ imediato = false } = {}) => {
        const resM = await calcularTotaisMisto(stModal, { imediato });
        if (resM && resM.ok) {
          stModal.mistoTotais = resM.data;
          aplicarStatusMisto(resM.data);
        }
      };
      aplicarStatusMisto(stModal.mistoTotais);
      stModal.misto.forEach((p, idx) => {
        const sF = h(
          "select",
          { class: "select", "aria-label": `Forma #${idx + 1}` },
          ["Dinheiro", "PIX", "Cartão Débito", "Cartão Crédito", "Fiado"].map((opt) => h("option", { value: opt, selected: p.forma === opt }, opt))
        );
        sF.addEventListener("change", () => { p.forma = sF.value; });
        const iV = applyMoneyInput(h("input", { class: "input", "aria-label": `Valor #${idx + 1}`, placeholder: "0,00", value: p.valor ? formatNumeroBR(p.valor) : "" }));
        iV.addEventListener("input", () => {
          const bruto = iV.value.trim();
          p.valor = bruto ? (normalizarParaDecimalString(bruto) || "0.00") : "";
          atualizarResumoMisto();
        });
        iV.addEventListener("blur", () => { atualizarResumoMisto(); });
        corpo.append(
          h("div", { class: "pdv-misto-row" }, sF, iV, stModal.misto.length > 1 ? h("button", { class: "btn btn-icon", type: "button", onClick: async () => { stModal.misto.splice(idx, 1); await atualizarResumoMisto({ imediato: true }); renderBox(); } }, svgIcon("x", { size: 14 })) : h("span", {}))
        );
      });
      corpo.append(
        h(
          "div",
          { class: "row-between" },
          h("button", { class: "btn", type: "button", id: "pdv-btn-add-misto", onClick: async () => { stModal.misto.push({ forma: "PIX", valor: "" }); await atualizarResumoMisto({ imediato: true }); renderBox(); } }, "+ Adicionar forma"),
          statusMisto
        )
      );
      // D8: mesmo interruptor do cartão puro; desligado (ou sem Point) a parcela de cartão é manual
      const chkTefMisto = h("input", { type: "checkbox", id: "pdv-misto-usar-point", checked: stModal.usarTef, disabled: !estadoPdv.aux?.config_pdv?.tef_configurado });
      chkTefMisto.addEventListener("change", () => { stModal.usarTef = chkTefMisto.checked; renderBox(); });
      const pointLigada = Boolean(estadoPdv.aux?.config_pdv?.tef_configurado && stModal.usarTef);
      corpo.append(
        h("label", { class: "checkbox" }, chkTefMisto, h("span", {}, estadoPdv.aux?.config_pdv?.tef_configurado ? "Cobrar a parcela de cartão na maquininha Point (TEF)" : "Registrar na maquininha avulsa (Point não configurada)")),
        h("p", { class: "muted", id: "pdv-misto-aviso-cartao" }, pointLigada ? MSG_MISTO_UMA_PARCELA_CARTAO + " A parcela de cartão é cobrada na maquininha Point (1x) antes de gravar a venda." : "A parcela de cartão é lançada manualmente (maquininha avulsa).")
      );
    } else if (stModal.forma === "Fiado") {
      corpo.append(
        estadoPdv.cliente === "Consumidor Final"
          ? h("div", { class: "alert alert-danger", role: "alert" }, "Para venda Fiado, selecione um cliente cadastrado no campo Cliente.")
          : h("div", { class: "alert alert-info" }, `Valor de ${formatBRL(totalStr)} será lançado em conta Fiado para ${estadoPdv.cliente} (vencimento 30 dias).`)
      );
    }

    const chkNfce = h("input", { type: "checkbox", id: "pdv-chk-nfce", checked: stModal.emitirNfce, disabled: !estadoPdv.aux?.config_pdv?.nfce_configurada });
    chkNfce.addEventListener("change", () => { stModal.emitirNfce = chkNfce.checked; });
    const chkImp = h("input", { type: "checkbox", id: "pdv-chk-imp", checked: stModal.imprimir });
    chkImp.addEventListener("change", () => { stModal.imprimir = chkImp.checked; });
    const inpCpf = h("input", { class: "input", id: "pdv-nfce-cpf", placeholder: "CPF/CNPJ na nota (opcional)", value: stModal.cpfNota });
    inpCpf.addEventListener("input", () => { stModal.cpfNota = inpCpf.value; });

    box.append(
      ...[
        h("div", { class: "row-between" }, h("h2", { id: "pdv-pgto-titulo" }, "Pagamento da Venda"), h("strong", { class: "tabular-nums", style: { "font-size": "var(--fs-xl)" } }, formatBRL(totalStr))),
        tabs,
        stModal.erro ? h("div", { class: "alert alert-danger", role: "alert" }, stModal.erro) : null,
        corpo,
        h("div", { class: "grid-2" }, h("label", { class: "checkbox" }, chkNfce, h("span", {}, "Emitir NFC-e")), h("label", { class: "checkbox" }, chkImp, h("span", {}, "Imprimir cupom"))),
        h("div", { class: "field" }, h("label", { for: "pdv-nfce-cpf" }, "CPF/CNPJ na nota"), inpCpf),
        h(
          "div",
          { class: "modal-actions" },
          h("button", { class: "btn", type: "button", disabled: stModal.enviando || stModal.confirmando, onClick: fechar }, "Cancelar (ESC)"),
          h("button", { class: "btn btn-primary", type: "button", dataset: { action: "confirmar-pagamento" }, id: "pdv-btn-confirmar-pgto", disabled: stModal.enviando || stModal.confirmando, onClick: confirmar }, stModal.enviando || stModal.confirmando ? "Processando..." : stModal.forma === "Cartão" && stModal.usarTef ? "Cobrar na Maquininha" : "Confirmar Venda (F12)")
        ),
      ].filter(Boolean)
    );
  }

  host.append(backdrop);
  renderBox();
  if (formaInicial === "PIX") carregarPix();
}

// ---------------------------------------------------------------------------
// Suspender / Retomar, Alterar Qtd, Balança, Câmera (<= 4 fps) e Reimpressão
// ---------------------------------------------------------------------------
async function suspenderVendaAtual() {
  if (!estadoPdv?.carrinho.length) { toast("Carrinho vazio.", "warning"); return; }
  const res = await call("pdv_suspender_venda", {
    itens: estadoPdv.carrinho,
    desconto: estadoPdv.desconto,
    tipo_desconto: estadoPdv.tipoDesconto,
    cliente: estadoPdv.cliente,
    vendedor: estadoPdv.vendedor,
  });
  if (!res.ok) { toast(res.error?.message || "Erro ao suspender venda.", "danger"); return; }
  estadoPdv.carrinho = [];
  estadoPdv.desconto = "0.00";
  estadoPdv.selectedIdx = -1;
  await call("pdv_limpar_rascunho");
  await recalcularTotais();
  await recarregarAuxiliares();
  toast(`Venda ${res.data.codigo} suspensa.`, "success");
  focarBusca();
}

async function abrirModalSuspensas() {
  const res = await call("pdv_listar_suspensas");
  if (!res.ok) { toast(res.error?.message || "Erro ao listar suspensas.", "danger"); return; }
  const host = document.getElementById("modal-root");
  if (!host) return;
  const fechar = () => { _fecharModalFn = null; clear(host); focarBusca(); };
  _fecharModalFn = fechar;

  const lista = res.data.suspensas || [];
  const corpo = lista.length
    ? h(
        "ul",
        { class: "mov-list" },
        lista.map((s) =>
          h(
            "li",
            { class: "mov-item" },
            h("div", {}, h("strong", {}, `${s.codigo} · ${s.cliente}`), h("div", { class: "mov-meta tabular-nums" }, formatBRL(s.total))),
            h(
              "div",
              { class: "toolbar-inline" },
              h(
                "button",
                {
                  class: "btn btn-primary",
                  type: "button",
                  dataset: { action: "retomar-suspensa", id: String(s.id) },
                  onClick: async () => {
                    const r = await call("pdv_retomar_suspensa", s.id);
                    if (!r.ok) { toast(r.error?.message || "Erro ao retomar.", "danger"); return; }
                    estadoPdv.carrinho = (r.data.itens || []).map((it) => ({ ...it, preco_compra: "0.00" }));
                    estadoPdv.cliente = r.data.cliente || "Consumidor Final";
                    estadoPdv.selectedIdx = estadoPdv.carrinho.length - 1;
                    await recalcularTotais();
                    await recarregarAuxiliares();
                    toast(`Venda ${r.data.codigo} retomada no carrinho.`, "success");
                    fechar();
                  },
                },
                "Retomar"
              ),
              h(
                "button",
                {
                  class: "btn",
                  type: "button",
                  onClick: async () => {
                    await call("pdv_excluir_suspensa", s.id, "Descartada pelo operador");
                    fechar();
                    abrirModalSuspensas();
                  },
                },
                "Excluir"
              )
            )
          )
        )
      )
    : h("div", { class: "empty" }, h("strong", {}, "Sem vendas suspensas"), h("span", {}, "Use F6 com itens no carrinho para suspender uma venda."));

  const backdrop = h(
    "div",
    { class: "modal-backdrop", onClick: (ev) => { if (ev.target === backdrop) fechar(); } },
    h("div", { class: "modal glass-modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "pdv-susp-titulo", style: { width: "min(560px, 100%)" } },
      h("h2", { id: "pdv-susp-titulo" }, "Vendas Suspensas"),
      corpo,
      h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: fechar }, "Fechar (ESC)"))
    )
  );
  clear(host);
  host.append(backdrop);
}

function abrirPromptQuantidade() {
  if (!estadoPdv?.carrinho.length) { toast("Carrinho vazio.", "info"); return; }
  const idx = estadoPdv.selectedIdx >= 0 ? estadoPdv.selectedIdx : estadoPdv.carrinho.length - 1;
  const item = estadoPdv.carrinho[idx];
  const host = document.getElementById("modal-root");
  if (!host) return;
  const fechar = () => { _fecharModalFn = null; clear(host); focarBusca(); };
  _fecharModalFn = fechar;

  const inp = h("input", { class: "input", id: "pdv-qtd-edit", value: String(item.qtd), inputmode: "decimal" });
  const backdrop = h(
    "div",
    { class: "modal-backdrop", onClick: (ev) => { if (ev.target === backdrop) fechar(); } },
    h(
      "form",
      {
        class: "modal glass-modal",
        role: "dialog",
        "aria-modal": "true",
        "aria-labelledby": "pdv-qtd-titulo",
        onsubmit: async (ev) => {
          ev.preventDefault();
          await alterarQtdItem(idx, inp.value);
          fechar();
        },
      },
      h("h2", { id: "pdv-qtd-titulo" }, `Alterar quantidade — ${item.nome}`),
      h("div", { class: "field" }, h("label", { for: "pdv-qtd-edit" }, "Nova quantidade"), inp),
      h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: fechar }, "Cancelar"), h("button", { class: "btn btn-primary", type: "submit" }, "Aplicar"))
    )
  );
  clear(host);
  host.append(backdrop);
  inp.focus();
  inp.select();
}

async function acionarBalanca() {
  const res = await call("pdv_ler_peso_balanca");
  if (!res.ok) { toast(res.error?.message || "Balança indisponível.", "warning"); return; }
  estadoPdv.balancaJobId = res.data.job_id;
  toast("Consultando balança...", "info", 1600);
}

function pararCamera() {
  if (cameraAtiva?.timer) clearInterval(cameraAtiva.timer);
  if (cameraAtiva?.stream) cameraAtiva.stream.getTracks().forEach((t) => t.stop());
  cameraAtiva = null;
}

async function abrirModalCamera() {
  const host = document.getElementById("modal-root");
  if (!host) return;
  const fechar = () => { pararCamera(); _fecharModalFn = null; clear(host); focarBusca(); };
  _fecharModalFn = fechar;

  const video = h("video", { autoplay: true, playsinline: true, style: { width: "100%", "border-radius": "10px", background: "#000" } });
  const statusEl = h("p", { class: "page-sub" }, "Aponte o código de barras para a câmera (<= 4 frames/s)...");
  const backdrop = h(
    "div",
    { class: "modal-backdrop", onClick: (ev) => { if (ev.target === backdrop) fechar(); } },
    h("div", { class: "modal glass-modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "pdv-cam-titulo" },
      h("h2", { id: "pdv-cam-titulo" }, "Scanner por Câmera"),
      statusEl,
      video,
      h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: fechar }, "Fechar (ESC)"))
    )
  );
  clear(host);
  host.append(backdrop);

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } });
    video.srcObject = stream;
    const canvas = document.createElement("canvas");
    canvas.width = 640;
    canvas.height = 480;
    const ctx = canvas.getContext("2d");
    let emVoo = false;
    const timer = setInterval(async () => {
      if (emVoo || !video.videoWidth) return;
      emVoo = true;
      try {
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
        const frame = canvas.toDataURL("image/jpeg", 0.65);
        if (frame.length < 240_000) {
          const r = await call("pdv_decodificar_barcode_imagem", frame);
          if (r.ok && r.data?.codigo) {
            fechar();
            const inp = estadoPdv?.root?.querySelector("#pdv-busca");
            if (inp) { inp.value = r.data.codigo; tratarEnterBusca(); }
          }
        }
      } finally {
        emVoo = false;
      }
    }, 300); // ~3.3 fps <= 4 fps
    cameraAtiva = { stream, timer };
  } catch {
    statusEl.textContent = "Câmera indisponível neste dispositivo. Use o leitor USB ou a busca digitada.";
  }
}

async function reimprimirUltimoCupom() {
  const res = await call("pdv_reimprimir_ultimo_cupom");
  if (!res.ok) {
    toast(res.error?.message || "Nenhum cupom recente para reimprimir.", "warning");
    return;
  }
  toast(res.data?.mensagem || "Último cupom reenviado para impressão.", "success");
}
