// Gestão de Gastos (sidebar "gastos_dialog"): lançamento, lista dos mais recentes e exclusão com confirmação.
import { h, clear, toast } from "../../dom.js";
import { call, on } from "../../bridge-client.js";
import { formatBRL, normalizarParaDecimalString, applyMoneyInput } from "../../money.js";
import { cabecalho, caixaErro, confirmar, estadoVazio, falhaCarregar, formatarData, hojeISO, icone } from "./comum.js";

let tela = null; // { root, dados, off }

export function renderGastos(content) {
  const root = h("div", { class: "page pg-financeiro-pagina" });
  clear(content);
  content.append(root);
  tela = { root, dados: null, off: null };
  tela.off = on("financeiro_changed", (p) => {
    if (tela && tela.root.isConnected && p?.area !== "gastos") recarregar();
  });
  return recarregar();
}

export function desmontarGastos() {
  if (tela?.off) tela.off();
  tela = null;
}

async function recarregar() {
  const alvo = tela;
  if (!alvo) return;
  const res = await call("gasto_listar");
  if (tela !== alvo || !alvo.root.isConnected) return;
  if (!res.ok) return falhaCarregar(alvo.root, res, "Não foi possível carregar os gastos.");
  alvo.dados = res.data;
  desenhar();
}

function desenhar() {
  const { root, dados } = tela;
  clear(root);
  root.append(
    cabecalho({
      titulo: "Gestão de Gastos",
      sub: "Lance despesas da loja e acompanhe os lançamentos mais recentes.",
      icon: "receipt",
    }),
    h("div", { class: "grid-2" }, formulario(dados), lista(dados))
  );
}

function formulario(dados) {
  const err = caixaErro();
  const inpValor = applyMoneyInput(h("input", { class: "input", id: "pgf-gasto-valor", placeholder: "0,00", autocomplete: "off" }));
  const inpData = h("input", { class: "input", id: "pgf-gasto-data", type: "date", value: dados.hoje || hojeISO() });
  const selCat = h("select", { class: "select", id: "pgf-gasto-cat" });
  const cats = dados.categorias?.length ? dados.categorias : ["Material"];
  cats.forEach((c) => selCat.append(h("option", { value: c, selected: c === "Material" }, c)));
  const selTipo = h("select", { class: "select", id: "pgf-gasto-tipo" });
  (dados.tipos || ["Variável", "Fixo"]).forEach((t) => selTipo.append(h("option", { value: t }, t)));
  const inpDesc = h("input", { class: "input", id: "pgf-gasto-desc", type: "text", maxlength: "200", placeholder: "Opcional" });
  const btn = h("button", { class: "btn btn-primary", type: "submit", id: "pgf-gasto-salvar" }, "Adicionar Gasto");

  return h(
    "form",
    {
      class: "card glass-content stack",
      novalidate: true,
      onsubmit: async (ev) => {
        ev.preventDefault();
        err.hide();
        const valor = normalizarParaDecimalString(inpValor.value);
        if (!valor) {
          err.show("Valor inválido.");
          inpValor.focus();
          return;
        }
        if (Number(valor) <= 0) {
          err.show("O valor deve ser maior que zero.");
          inpValor.focus();
          return;
        }
        if (!/^\d{4}-\d{2}-\d{2}$/.test(inpData.value)) {
          err.show("Data inválida. Use o formato YYYY-MM-DD (ex: 2026-02-28).");
          inpData.focus();
          return;
        }
        btn.disabled = true;
        const res = await call("gasto_adicionar", valor, inpData.value, selCat.value, inpDesc.value.trim(), selTipo.value);
        btn.disabled = false;
        if (!res.ok) {
          err.show(res.error?.message || "Não foi possível registrar o gasto.");
          return;
        }
        toast(res.data?.mensagem || "Gasto registrado!", "success");
        await recarregar();
      },
    },
    h("div", { class: "card-title" }, "Novo gasto"),
    err,
    h("div", { class: "field" }, h("label", { for: "pgf-gasto-valor" }, "Valor (R$)"), inpValor),
    h("div", { class: "field" }, h("label", { for: "pgf-gasto-data" }, "Data"), inpData),
    h(
      "div",
      { class: "grid-2" },
      h("div", { class: "field" }, h("label", { for: "pgf-gasto-cat" }, "Categoria"), selCat),
      h("div", { class: "field" }, h("label", { for: "pgf-gasto-tipo" }, "Tipo"), selTipo)
    ),
    h("div", { class: "field" }, h("label", { for: "pgf-gasto-desc" }, "Descrição"), inpDesc),
    h("div", { class: "row-end" }, btn)
  );
}

function lista(dados) {
  const itens = dados.gastos || [];
  const corpo = itens.length
    ? h(
        "ul",
        { class: "mov-list pg-financeiro-lista", "aria-label": "Gastos registrados" },
        itens.map((g) =>
          h(
            "li",
            { class: "mov-item" },
            h(
              "div",
              {},
              h("strong", {}, `${g.categoria}${g.tipo === "Fixo" ? " · Fixo" : ""}`),
              h("div", { class: "mov-meta" }, `${formatarData(g.data)}${g.descricao ? ` · ${g.descricao}` : ""}`)
            ),
            h(
              "div",
              { class: "pg-financeiro-linha-acao" },
              h("span", { class: "tabular-nums val-neg" }, formatBRL(g.valor)),
              h(
                "button",
                {
                  class: "btn btn-ghost btn-icon",
                  type: "button",
                  "aria-label": `Remover gasto de ${formatBRL(g.valor)} em ${g.categoria}`,
                  title: "Remover gasto",
                  onClick: () => remover(g),
                },
                icone("trash", 18)
              )
            )
          )
        )
      )
    : estadoVazio("Nenhum gasto registrado.", "Os lançamentos aparecerão aqui.");
  return h(
    "section",
    { class: "card glass-content stack" },
    h(
      "div",
      { class: "row-between" },
      h("div", { class: "card-title" }, `Gastos (${dados.quantidade ?? itens.length})`),
      h("span", { class: "page-sub tabular-nums" }, `Total: ${formatBRL(dados.total)}`)
    ),
    dados.truncado
      ? h("div", { class: "page-sub", role: "status" }, `Mostrando os ${itens.length} gastos mais recentes de ${dados.quantidade}. Os mais antigos não aparecem nesta lista.`)
      : null,
    corpo
  );
}

async function remover(g) {
  const sim = await confirmar({ titulo: "Confirmar", mensagem: "Deletar gasto?", confirmarTexto: "Deletar", perigo: true });
  if (!sim || !tela) return;
  const res = await call("gasto_remover", g.id);
  if (!res.ok) {
    toast(res.error?.message || "Não foi possível remover o gasto.", "danger");
    return;
  }
  toast(res.data?.mensagem || "Gasto removido.", "success");
  await recarregar();
}
