// Tela INVENTÁRIO ("inventario_dialog"): contagem cega por sessão, bipe (N*código), revelar divergências,
// ajuste de estoque com supervisor e exportação CSV (a pasta é escolhida pelo seletor do app; o JS nunca vê caminho).
import { h, clear, toast, call, on, cabecalho, campo, entrada, selecao, alerta, mostrar, msgErro, vazio, tabela, fmtQtd, fmtNum, fmtData, escolherArquivo, modal, confirmar, icone, fecharModais } from "./ui.js";
import { solicitarSupervisor } from "../../components/supervisor-modal.js";

const SEM_SESSAO = "Crie ou selecione uma sessão de inventário.";
let est = null; // { raiz, sessoes, sessaoId, dados, isento, somar, cancelar[] }

export function renderInventario(content) {
  const raiz = h("div", { class: "page pg-catalogo-inventario" });
  clear(content);
  content.append(raiz);
  est = { raiz, sessoes: [], sessaoId: null, dados: null, isento: false, somar: true, cancelar: [] };
  est.cancelar.push(on("catalogo_changed", (ev) => est?.raiz.isConnected && ["inventario", "produto"].includes(ev?.entidade) && est.sessaoId && recarregarItens()));
  montarEsqueleto();
  carregarSessoes(true);
}

export function desmontarInventario() {
  est?.cancelar.forEach((f) => f());
  fecharModais();
  est = null;
}

function montarEsqueleto() {
  const combo = selecao([["", "Nenhuma sessão"]], "", { id: "pg-inv-sessao", "aria-label": "Sessão de contagem" });
  combo.addEventListener("change", () => {
    est.sessaoId = combo.value ? Number(combo.value) : null;
    recarregarItens();
  });
  const novo = h("button", { class: "btn", type: "button", id: "pg-inv-nova" }, icone("mais", 18), "Nova Contagem");
  novo.addEventListener("click", async () => {
    novo.disabled = true;
    const res = await call("inventario_criar", "Nova contagem física");
    novo.disabled = false;
    if (!res.ok) return mostrar(est.erro, msgErro(res));
    est.sessaoId = res.data.sessao_id;
    await carregarSessoes(false);
  });

  const scan = entrada({ id: "pg-inv-scan", placeholder: "Bipe o código de barras ou digite ex: 5*7891234567895", autocomplete: "off", "aria-label": "Leitura" });
  const somar = h("input", { type: "checkbox", id: "pg-inv-somar", checked: true });
  somar.addEventListener("change", () => (est.somar = somar.checked));
  const feedback = h("p", { class: "pg-catalogo-feedback", id: "pg-inv-feedback", role: "status", "aria-live": "polite" });
  const registrar = h("button", { class: "btn btn-primary", type: "submit", id: "pg-inv-registrar" }, "Registrar");
  const form = h("form", { class: "pg-catalogo-linha", novalidate: true, "aria-label": "Registrar leitura" }, campo("Leitura", scan), registrar);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const termo = scan.value.trim();
    if (!termo) return;
    if (!est.sessaoId) return definirFeedback(SEM_SESSAO, true);
    registrar.disabled = true;
    const res = await call("inventario_registrar", est.sessaoId, termo, est.somar);
    registrar.disabled = false;
    if (!est) return;
    if (!res.ok) definirFeedback(`✗ ${msgErro(res)}`, true);
    else {
      definirFeedback(`✓ ${res.data.nome_produto.slice(0, 24)} -> Contado: ${fmtQtd(res.data.qtd_contada)}`, false);
      scan.value = "";
    }
    scan.focus();
    recarregarItens();
  });

  const resumo = h("p", { class: "page-sub tabular-nums", id: "pg-inv-resumo", "aria-live": "polite" }, "Itens contados: 0");
  const corpo = h("div", { id: "pg-inv-tabela" });
  const erro = alerta();
  const revelar = h("button", { class: "btn", type: "button", id: "pg-inv-revelar" }, icone("busca", 18), "Revelar Divergências");
  const exportar = h("button", { class: "btn", type: "button", id: "pg-inv-exportar" }, icone("arquivo", 18), "Exportar CSV");
  const aplicar = h("button", { class: "btn btn-primary", type: "button", id: "pg-inv-aplicar" }, icone("check", 18), "Aplicar Ajuste no Estoque");
  revelar.addEventListener("click", () => revelarDivergencias());
  exportar.addEventListener("click", () => exportarCsv());
  aplicar.addEventListener("click", () => aplicarAjuste());

  est.ui = { combo, scan, feedback, resumo, corpo, erro, revelar, exportar, aplicar };
  est.raiz.append(
    cabecalho({ titulo: "Inventário Físico & Contagem Cega", sub: "Conte o estoque sem ver o saldo do sistema; revele as divergências só ao final.", icon: "prancheta" }),
    h("section", { class: "card glass-content stack" }, h("div", { class: "pg-catalogo-linha" }, campo("Sessão", combo), novo)),
    h("section", { class: "card glass-content stack", "aria-label": "Leitura" },
      form, h("label", { class: "checkbox", for: "pg-inv-somar" }, somar, h("span", {}, "Somar leituras repetidas")), feedback),
    h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Itens da contagem"), corpo, resumo, erro,
      h("div", { class: "row-end" }, revelar, exportar, aplicar))
  );
}

function definirFeedback(texto, erro) {
  est.ui.feedback.textContent = texto;
  est.ui.feedback.classList.toggle("pg-catalogo-feedback-erro", Boolean(erro));
}

async function carregarSessoes(inicial) {
  const res = await call("inventario_sessoes");
  if (!est) return;
  if (!res.ok) return mostrar(est.ui.erro, msgErro(res, "Erro ao carregar as sessões."));
  est.isento = res.data.isento_supervisor;
  est.sessoes = res.data.sessoes;
  if (inicial && !est.sessoes.length) {
    // Primeira abertura: cria a sessão automática, como o legado.
    const c = await call("inventario_criar", "Contagem automática inicial");
    if (!est) return;
    if (c.ok) return carregarSessoes(false);
    return mostrar(est.ui.erro, msgErro(c));
  }
  if (!est.sessoes.some((s) => s.id === est.sessaoId)) est.sessaoId = est.sessoes[0]?.id ?? null;
  const { combo } = est.ui;
  clear(combo);
  if (!est.sessoes.length) combo.append(h("option", { value: "" }, "Nenhuma sessão"));
  for (const s of est.sessoes) combo.append(h("option", { value: String(s.id) }, `#${s.id} · ${fmtData(s.data_inicio)} · ${s.status}`));
  if (est.sessaoId) combo.value = String(est.sessaoId);
  await recarregarItens();
  est?.ui.scan.focus();
}

async function recarregarItens() {
  if (!est) return;
  if (!est.sessaoId) {
    est.dados = null;
    return pintar();
  }
  const id = est.sessaoId;
  const res = await call("inventario_itens", id);
  if (!est || id !== est.sessaoId) return;
  if (!res.ok) return mostrar(est.ui.erro, msgErro(res));
  mostrar(est.ui.erro, "");
  est.dados = res.data;
  pintar();
}

function pintar() {
  const { corpo, resumo, revelar, exportar, aplicar, scan } = est.ui;
  const d = est.dados;
  const aberta = d?.sessao.status === "aberto";
  revelar.disabled = !d || !aberta || !d.cego;
  aplicar.disabled = !d || !aberta;
  exportar.disabled = !d;
  scan.disabled = !d || !aberta;
  clear(corpo);
  if (!d || !d.itens.length) {
    resumo.textContent = "Itens contados: 0";
    return corpo.append(vazio(d ? "Nenhum item contado ainda. Bipe um produto para começar." : SEM_SESSAO));
  }
  const oculto = () => h("span", { class: "pg-catalogo-muted pg-catalogo-oculto" }, icone("cadeado", 14), "Cego");
  corpo.append(
    tabela(
      [
        { rotulo: "Código", render: (i) => i.codigo_barras || "—" },
        { rotulo: "Produto", render: (i) => i.nome_produto },
        { rotulo: "Contada", num: true, render: (i) => fmtQtd(i.qtd_contada) },
        { rotulo: "Sistema", num: true, render: (i) => (i.qtd_sistema === null ? oculto() : fmtQtd(i.qtd_sistema)) },
        { rotulo: "Divergência", num: true, render: (i) => (i.divergencia === null ? oculto() : h("span", { class: classeDiv(i.divergencia) }, fmtQtd(i.divergencia))) },
        { rotulo: "Impacto (R$)", num: true, render: (i) => (i.impacto === null ? oculto() : fmtNum(i.impacto)) },
        { rotulo: "Hora", render: (i) => fmtData(i.contado_em) },
      ],
      d.itens,
      { rotulo: "Itens contados no inventário", aoLinha: (tr, i) => (tr.dataset.produtoId = String(i.produto_id)) }
    )
  );
  const r = d.resumo;
  resumo.textContent = d.cego ? `Itens contados: ${r.itens_contados} (saldo do sistema oculto)` : `Itens contados: ${r.itens_contados} · Divergentes: ${r.itens_divergentes} · Impacto total: R$ ${fmtNum(r.impacto_total)}`;
}

function classeDiv(v) {
  return v < 0 ? "pg-catalogo-qtd-critico" : v > 0 ? "pg-catalogo-qtd-baixo" : "pg-catalogo-qtd-ok";
}

async function revelarDivergencias() {
  if (!est.sessaoId) return mostrar(est.ui.erro, SEM_SESSAO);
  est.ui.revelar.disabled = true;
  const res = await call("inventario_revelar", est.sessaoId);
  if (!est) return;
  if (!res.ok) {
    est.ui.revelar.disabled = false;
    return mostrar(est.ui.erro, msgErro(res));
  }
  mostrar(est.ui.erro, "");
  est.dados = res.data;
  pintar();
  return true;
}

async function exportarCsv() {
  mostrar(est.ui.erro, "");
  if (!est.sessaoId) return mostrar(est.ui.erro, SEM_SESSAO);
  if (est.dados?.cego) return mostrar(est.ui.erro, "Clique em 'Revelar Divergências' antes de exportar o relatório completo.");
  const pasta = await escolherArquivo("pasta");
  if (!pasta || !est) return;
  const res = await call("inventario_exportar_csv", est.sessaoId, pasta.id);
  if (!res.ok) return mostrar(est.ui.erro, msgErro(res));
  toast(res.data.mensagem, "success");
}

/** Pede o motivo (gerente/admin são isentos de supervisor, mas o motivo continua obrigatório). */
function pedirMotivo() {
  return new Promise((resolve) => {
    const motivo = entrada({ id: "pg-inv-motivo", placeholder: "Ex: Contagem anual", maxlength: "200", required: true });
    const erro = alerta();
    let resolvido = false;
    const fim = (v) => {
      if (resolvido) return;
      resolvido = true;
      resolve(v);
      m.fechar();
    };
    const ok = h("button", { class: "btn btn-primary", type: "submit", id: "pg-inv-motivo-ok" }, "Aplicar ajuste");
    const form = h("form", { class: "stack", novalidate: true }, campo("Motivo do ajuste", motivo), erro, h("div", { class: "modal-actions" },
      h("button", { class: "btn", type: "button", onClick: () => fim(null) }, "Cancelar"), ok));
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      if (!motivo.value.trim()) return mostrar(erro, "Motivo do ajuste é obrigatório.");
      fim(motivo.value.trim());
    });
    const m = modal({ titulo: "Aplicar ajuste no estoque", largura: "440px", corpo: form, aoFechar: () => { resolvido = true; resolve(null); } });
  });
}

async function aplicarAjuste() {
  mostrar(est.ui.erro, "");
  if (!est.sessaoId) return mostrar(est.ui.erro, SEM_SESSAO);
  if (est.dados?.cego) {
    // Em contagem cega, o ajuste força a revelação e exige conferência explícita antes de seguir.
    if (!(await revelarDivergencias())) return;
    const seguir = await confirmar("Conferir Divergências", "As divergências foram reveladas na tabela. Deseja prosseguir e aplicar os ajustes no estoque agora?", { rotulo: "Prosseguir" });
    if (!seguir || !est) return;
  }
  const sessaoId = est.sessaoId;
  let motivo = "";
  let grant = null;
  if (est.isento) {
    motivo = await pedirMotivo();
    if (!motivo || !est) return;
  } else {
    grant = await solicitarSupervisor({ titulo: "Autorizar ajuste de inventário", acao: "inventario_ajuste", contexto: { inventario_id: String(sessaoId) }, exigirMotivo: true });
    if (!grant || !est) return;
  }
  est.ui.aplicar.disabled = true;
  const res = await call("inventario_aplicar", sessaoId, motivo, grant);
  if (!est) return;
  if (!res.ok) {
    est.ui.aplicar.disabled = false;
    return mostrar(est.ui.erro, msgErro(res));
  }
  toast(res.data.mensagem, "success");
  await carregarSessoes(false);
}
