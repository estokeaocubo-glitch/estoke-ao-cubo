// Tela REPOSIÇÃO (ação "lista_reposicao"): produtos no ou abaixo do estoque mínimo, com texto para o WhatsApp.
import { h, clear, toast, call, on, cabecalho, msgErro, fmtQtd, modal } from "./ui.js";
import { getState } from "../../state.js";
import { navigate } from "../../router.js";

// Abre a tela COMPRAS (ação "sugestao_compras_dialog") pelo item do menu; o slug varia por nicho.
function abrirCompras() {
  const itens = (getState().menu?.secoes || []).flatMap((s) => s.itens || []);
  const item = itens.find((i) => i.acao === "sugestao_compras_dialog");
  if (!item || item.permitido === false) return toast("Seu perfil não tem acesso à sugestão de compras.", "danger");
  navigate(`/m/${item.id}`);
}

let est = null;

export function renderReposicao(content) {
  const raiz = h("div", { class: "page pg-catalogo-reposicao" });
  clear(content);
  content.append(raiz);
  est = { raiz, cancelar: [] };
  est.cancelar.push(on("catalogo_changed", () => est?.raiz.isConnected && carregar()));
  carregar();
}

export function desmontarReposicao() {
  est?.cancelar.forEach((f) => f());
  est = null;
}

async function carregar() {
  const res = await call("reposicao_listar");
  if (!est) return;
  clear(est.raiz);
  const btnAtualizar = h("button", { class: "btn", type: "button", id: "pg-repo-atualizar", onClick: carregar }, "Atualizar");
  const btnCompras = h("button", { class: "btn", type: "button", id: "pg-repo-compras", onClick: abrirCompras }, "Sugestão Compra (30/60/90d)");
  est.raiz.append(cabecalho({ titulo: "Lista de reposição", sub: "Produtos com estoque no mínimo ou abaixo dele.", icon: "caixa", direita: h("div", { class: "pg-catalogo-acoes" }, btnCompras, btnAtualizar) }));
  if (!res.ok) return est.raiz.append(h("div", { class: "alert alert-danger", role: "alert" }, msgErro(res, "Erro ao carregar a reposição.")));
  const { itens, texto } = res.data;
  const btnZap = h("button", { class: "btn btn-primary", type: "button", id: "pg-repo-copiar" }, "Copiar para WhatsApp");
  btnZap.addEventListener("click", async () => {
    if (!itens.length) return toast("Nenhum produto para repor.", "info");
    try {
      await navigator.clipboard.writeText(texto);
      toast("Lista copiada para a área de transferência! Cole no WhatsApp para enviar ao fornecedor.", "success");
    } catch {
      modal({ titulo: "Copie o texto", corpo: h("pre", { class: "pg-catalogo-detalhes" }, texto) });
    }
  });
  const corpo = itens.length
    ? h("ul", { class: "mov-list", "aria-label": "Itens para repor" }, itens.map((p) => h("li", { class: "mov-item", dataset: { prodId: String(p.id) } },
        h("div", {}, h("strong", {}, p.nome), p.categoria ? h("div", { class: "page-sub" }, p.categoria) : null),
        h("div", { class: "tabular-nums" }, h("span", { class: `pg-catalogo-qtd pg-catalogo-qtd-${Number(p.quantidade) === 0 ? "critico" : "baixo"}` }, `${fmtQtd(p.quantidade)} em estoque`), ` · mín. ${fmtQtd(p.estoque_minimo)} · repor ${fmtQtd(p.qtd_repor)}`))))
    : h("p", { class: "alert alert-info", role: "status" }, "Todos os produtos estão acima do estoque mínimo!");
  est.raiz.append(h("section", { class: "card glass-content stack" }, h("div", { class: "row-end" }, btnZap), corpo));
}
