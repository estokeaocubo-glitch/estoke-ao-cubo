// Tela PRODUÇÃO ("producao_dialog"): produz a partir de uma ficha técnica (baixa insumos, dá entrada no produto final).
import { h, clear, toast, call, on, cabecalho, campo, entrada, selecao, alerta, mostrar, msgErro, vazio, fmtQtd, fmtData } from "./ui.js";

let est = null;

export function renderProducao(content) {
  const raiz = h("div", { class: "page pg-catalogo-producao" });
  clear(content);
  content.append(raiz);
  est = { raiz, ficha: "", cancelar: [] };
  est.cancelar.push(on("catalogo_changed", (ev) => est?.raiz.isConnected && ["producao", "ficha", "insumo"].includes(ev?.entidade) && carregar()));
  carregar();
}

export function desmontarProducao() {
  est?.cancelar.forEach((f) => f());
  est = null;
}

async function carregar() {
  const res = await call("producao_painel");
  if (!est) return;
  clear(est.raiz);
  est.raiz.append(cabecalho({ titulo: "Produção diária", sub: "Produza a partir de uma ficha técnica: os insumos são baixados e o produto final entra no estoque.", icon: "panela" }));
  if (!res.ok) return est.raiz.append(h("div", { class: "alert alert-danger", role: "alert" }, msgErro(res, "Erro ao carregar a produção.")));
  const { fichas, producoes } = res.data;
  const opcoes = fichas.length ? fichas.map((f) => [String(f.id), `${f.nome} → ${f.produto_nome || "—"}`]) : [["", "(nenhuma ficha cadastrada)"]];
  const combo = selecao(opcoes, est.ficha, { id: "pg-prod-ficha" });
  const insumos = h("ul", { class: "mov-list", id: "pg-prod-insumos", "aria-label": "Insumos por lote", "aria-live": "polite" });
  const qtd = entrada({ id: "pg-prod-qtd", inputmode: "numeric", placeholder: "Ex: 50" });
  const obs = entrada({ id: "pg-prod-obs", placeholder: "(opcional)" });
  const erro = alerta();
  const btn = h("button", { class: "btn btn-primary", type: "button", id: "pg-prod-produzir" }, "PRODUZIR");

  const mostrarInsumos = async () => {
    est.ficha = combo.value;
    clear(insumos);
    if (!combo.value) return;
    const r = await call("producao_ficha_itens", Number(combo.value));
    if (!est || !r.ok || combo.value !== est.ficha) return;
    for (const i of r.data.itens) {
      insumos.append(h("li", { class: "mov-item" }, h("span", {}, i.insumo_nome || "—"), h("span", { class: "tabular-nums" }, `${fmtQtd(i.quantidade)} ${i.unidade_medida || "un"} · estoque ${fmtQtd(i.estoque_atual)}`)));
    }
  };
  combo.addEventListener("change", mostrarInsumos);
  btn.addEventListener("click", async () => {
    mostrar(erro, "");
    btn.disabled = true;
    const res2 = await call("producao_registrar", { ficha_id: combo.value ? Number(combo.value) : null, quantidade: qtd.value, observacao: obs.value });
    btn.disabled = false;
    if (!res2.ok) return mostrar(erro, msgErro(res2));
    toast(res2.data.mensagem, "success");
  });

  const historico = producoes.length
    ? h("ul", { class: "mov-list", "aria-label": "Produções dos últimos 30 dias" }, producoes.map((p) => h("li", { class: "mov-item" },
        h("div", {}, h("strong", {}, p.produto_nome || "—"), h("div", { class: "page-sub" }, `${fmtData(p.data)} · ${p.ficha_nome || "—"}${p.observacao ? ` · ${p.observacao}` : ""}`)),
        h("span", { class: "tabular-nums" }, `${fmtQtd(p.quantidade_produzida)} un`))))
    : vazio("Nenhuma produção registrada.");

  est.raiz.append(
    h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Nova produção"), campo("Ficha técnica", combo),
      h("div", { class: "page-sub" }, "Insumos necessários por lote"), insumos,
      h("div", { class: "grid-2" }, campo("Quantidade a produzir", qtd), campo("Observação", obs)), erro, h("div", { class: "row-end" }, btn)),
    h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Histórico de produções (últimos 30 dias)"), historico)
  );
  mostrarInsumos();
}
