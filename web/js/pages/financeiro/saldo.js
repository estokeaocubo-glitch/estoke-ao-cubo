// Gestão de Saldo (sidebar "saldo_dialog"): saldo atual da loja e entrada manual.
import { h, clear, toast } from "../../dom.js";
import { call, on } from "../../bridge-client.js";
import { formatBRL, normalizarParaDecimalString, applyMoneyInput } from "../../money.js";
import { cabecalho, caixaErro, estadoVazio, falhaCarregar, formatarData } from "./comum.js";

let tela = null; // { root, dados, off }

export function renderSaldo(content) {
  const root = h("div", { class: "page pg-financeiro-pagina" });
  clear(content);
  content.append(root);
  tela = { root, dados: null, off: null };
  tela.off = on("financeiro_changed", (p) => {
    if (tela && tela.root.isConnected && p?.area !== "saldo") recarregar();
  });
  return recarregar();
}

export function desmontarSaldo() {
  if (tela?.off) tela.off();
  tela = null;
}

async function recarregar() {
  const alvo = tela;
  if (!alvo) return;
  const res = await call("saldo_obter");
  if (tela !== alvo || !alvo.root.isConnected) return;
  if (!res.ok) return falhaCarregar(alvo.root, res, "Não foi possível carregar o saldo.");
  alvo.dados = res.data;
  desenhar();
}

function desenhar() {
  const { root, dados } = tela;
  clear(root);
  const negativo = Number(dados.saldo) < 0;
  root.append(
    cabecalho({ titulo: "Gestão de Saldo", sub: "Saldo atual da loja e lançamento de entradas manuais.", icon: "wallet" }),
    h(
      "section",
      { class: "card glass-content kpi pg-financeiro-saldo-card", "aria-live": "polite" },
      h("div", { class: "card-title" }, "Saldo atual"),
      h("div", { class: `kpi-valor ${negativo ? "val-neg" : ""}`.trim(), id: "pgf-saldo-valor" }, formatBRL(dados.saldo))
    ),
    h("div", { class: "grid-2" }, formulario(), historico(dados))
  );
}

function formulario() {
  const err = caixaErro();
  const inpValor = applyMoneyInput(h("input", { class: "input", id: "pgf-saldo-entrada", placeholder: "Ex: 1000,00", autocomplete: "off" }));
  const inpDesc = h("input", { class: "input", id: "pgf-saldo-desc", type: "text", maxlength: "200", placeholder: "Ex: Venda de produtos" });
  const btn = h("button", { class: "btn btn-primary", type: "submit", id: "pgf-saldo-adicionar" }, "Adicionar");
  return h(
    "form",
    {
      class: "card glass-content stack",
      novalidate: true,
      onsubmit: async (ev) => {
        ev.preventDefault();
        err.hide();
        const bruto = inpValor.value.trim();
        if (!bruto) {
          err.show("Digite um valor.");
          inpValor.focus();
          return;
        }
        const valor = normalizarParaDecimalString(bruto);
        if (!valor) {
          err.show("Valor inválido. Use vírgula ou ponto como separador decimal.");
          inpValor.focus();
          return;
        }
        if (Number(valor) <= 0) {
          err.show("O valor deve ser maior que zero.");
          inpValor.focus();
          return;
        }
        btn.disabled = true;
        const res = await call("saldo_adicionar_entrada", valor, inpDesc.value.trim());
        btn.disabled = false;
        if (!res.ok) {
          err.show(res.error?.message || "Não foi possível adicionar o saldo.");
          return;
        }
        toast(res.data?.mensagem || "Saldo adicionado!", "success");
        await recarregar();
      },
    },
    h("div", { class: "card-title" }, "Nova entrada"),
    err,
    h("div", { class: "field" }, h("label", { for: "pgf-saldo-entrada" }, "Valor da Entrada (R$)"), inpValor),
    h("div", { class: "field" }, h("label", { for: "pgf-saldo-desc" }, "Descrição"), inpDesc),
    h(
      "div",
      { class: "row-end" },
      h(
        "button",
        {
          class: "btn",
          type: "button",
          onClick: () => {
            inpValor.value = "";
            inpDesc.value = "";
            err.hide();
            inpValor.focus();
          },
        },
        "Limpar"
      ),
      btn
    )
  );
}

function historico(dados) {
  const itens = dados.entradas || [];
  return h(
    "section",
    { class: "card glass-content stack" },
    h("div", { class: "card-title" }, "Últimas entradas manuais"),
    itens.length
      ? h(
          "ul",
          { class: "mov-list pg-financeiro-lista", "aria-label": "Últimas entradas" },
          itens.map((e) =>
            h(
              "li",
              { class: "mov-item" },
              h("div", {}, h("strong", {}, e.descricao || "Entrada Manual"), h("div", { class: "mov-meta" }, formatarData(e.data))),
              h("span", { class: "tabular-nums val-pos" }, `+ ${formatBRL(e.valor)}`)
            )
          )
        )
      : estadoVazio("Sem entradas", "Nenhuma entrada manual registrada ainda.")
  );
}
