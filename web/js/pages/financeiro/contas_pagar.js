// Contas a Pagar (sidebar "contas_pagar_dialog"): lista com filtro, pagar/cancelar e nova conta parcelada.
import { h, clear, toast } from "../../dom.js";
import { call, on } from "../../bridge-client.js";
import { formatBRL, normalizarParaDecimalString, applyMoneyInput } from "../../money.js";
import { abas, cabecalho, caixaErro, confirmar, estadoVazio, falhaCarregar, formatarData, hojeISO } from "./comum.js";

const FILTROS = ["Pendente", "Pago", "Todos"];
let tela = null; // { root, dados, aba, filtro, selecionada, off }

export function renderContasPagar(content) {
  const root = h("div", { class: "page pg-financeiro-pagina" });
  clear(content);
  content.append(root);
  tela = { root, dados: null, aba: "contas", filtro: "Pendente", selecionada: null, off: null };
  tela.off = on("financeiro_changed", (p) => {
    if (tela && tela.root.isConnected && p?.area !== "contas_pagar") recarregar();
  });
  return recarregar();
}

export function desmontarContasPagar() {
  if (tela?.off) tela.off();
  tela = null;
}

async function recarregar() {
  const alvo = tela;
  if (!alvo) return;
  const res = await call("conta_pagar_listar", alvo.filtro);
  if (tela !== alvo || !alvo.root.isConnected) return;
  if (!res.ok) return falhaCarregar(alvo.root, res, "Não foi possível carregar as contas a pagar.");
  alvo.dados = res.data;
  if (!res.data.contas.some((c) => c.id === alvo.selecionada)) alvo.selecionada = null;
  desenhar();
}

function desenhar() {
  const { root, aba } = tela;
  clear(root);
  root.append(
    cabecalho({
      titulo: "Contas a Pagar",
      sub: "Acompanhe vencimentos, quite parcelas e cadastre novas contas.",
      icon: "calendar",
      direita: abas({
        itens: [["contas", "Contas"], ["nova", "+ Nova Conta"]],
        atual: aba,
        prefixo: "pgf-cp-aba",
        rotulo: "Seções de contas a pagar",
        onTroca: (id) => {
          tela.aba = id;
          desenhar();
        },
      }),
    }),
    h("div", { role: "tabpanel", "aria-labelledby": `pgf-cp-aba-${aba}` }, aba === "contas" ? painelLista() : painelNova())
  );
}

function painelLista() {
  const { dados, filtro, selecionada } = tela;
  const barra = h(
    "div",
    { class: "seg", role: "group", "aria-label": "Filtrar por status" },
    FILTROS.map((f) =>
      h(
        "button",
        {
          type: "button",
          "aria-pressed": f === filtro ? "true" : "false",
          onClick: () => {
            tela.filtro = f;
            recarregar();
          },
        },
        f
      )
    )
  );
  const sel = dados.contas.find((c) => c.id === selecionada);
  const acaoOk = Boolean(sel && sel.status === "Pendente");
  const btnPagar = h("button", { class: "btn btn-primary", type: "button", id: "pgf-cp-pagar", disabled: !acaoOk, onClick: () => agir("pagar") }, "Pagar Selecionada");
  const btnCancelar = h("button", { class: "btn", type: "button", id: "pgf-cp-cancelar", disabled: !acaoOk, onClick: () => agir("cancelar") }, "Cancelar Conta");

  const tabela = dados.contas.length
    ? h(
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
              h("th", { scope: "col" }, "Sel."),
              h("th", { scope: "col" }, "ID"),
              h("th", { scope: "col" }, "Descrição"),
              h("th", { scope: "col", class: "num" }, "Valor"),
              h("th", { scope: "col" }, "Vencimento"),
              h("th", { scope: "col" }, "Fornecedor"),
              h("th", { scope: "col" }, "Status"),
              h("th", { scope: "col" }, "Parcela")
            )
          ),
          h(
            "tbody",
            {},
            dados.contas.map((c) =>
              h(
                "tr",
                { class: c.id === selecionada ? "pg-financeiro-linha-sel" : "" },
                h(
                  "td",
                  {},
                  h("input", {
                    type: "radio",
                    name: "pgf-cp-sel",
                    "aria-label": `Selecionar conta ${c.id}: ${c.descricao}`,
                    checked: c.id === selecionada,
                    onChange: () => {
                      tela.selecionada = c.id;
                      desenhar();
                    },
                  })
                ),
                h("td", {}, String(c.id)),
                h("td", {}, c.descricao),
                h("td", { class: "num" }, formatBRL(c.valor)),
                h("td", { class: c.vencida ? "val-neg" : "" }, formatarData(c.data_vencimento) + (c.vencida ? " (vencida)" : "")),
                h("td", {}, c.fornecedor_nome),
                h("td", {}, c.status),
                h("td", {}, c.parcela_texto)
              )
            )
          )
        )
      )
    : estadoVazio("Nenhuma conta encontrada", "Nenhuma conta neste filtro.");

  return h(
    "section",
    { class: "card glass-content stack" },
    h(
      "div",
      { class: "row-between" },
      barra,
      h("div", { class: "page-sub tabular-nums", id: "pgf-cp-total" }, `Total Pendente: ${formatBRL(dados.total_pendente)}`)
    ),
    tabela,
    h("div", { class: "row-end" }, h("button", { class: "btn", type: "button", onClick: () => recarregar() }, "Atualizar"), btnCancelar, btnPagar)
  );
}

async function agir(tipo) {
  const c = tela.dados.contas.find((x) => x.id === tela.selecionada);
  if (!c) {
    toast("Selecione uma conta.", "warning");
    return;
  }
  const pagar = tipo === "pagar";
  const sim = await confirmar({
    titulo: pagar ? "Pagar conta" : "Cancelar conta",
    mensagem: pagar ? "Marcar esta conta como PAGA?" : "Cancelar esta conta?",
    confirmarTexto: pagar ? "Marcar como paga" : "Cancelar conta",
    perigo: !pagar,
  });
  if (!sim || !tela) return;
  const res = await call(pagar ? "conta_pagar_pagar" : "conta_pagar_cancelar", c.id);
  if (!res.ok) {
    toast(res.error?.message || "Não foi possível concluir a operação.", "danger");
    await recarregar();
    return;
  }
  toast(res.data?.mensagem || "Concluído.", "success");
  tela.selecionada = null;
  await recarregar();
}

function painelNova() {
  const { dados } = tela;
  const err = caixaErro();
  const inpDesc = h("input", { class: "input", id: "pgf-cp-desc", type: "text", maxlength: "120", autocomplete: "off" });
  const inpValor = applyMoneyInput(h("input", { class: "input", id: "pgf-cp-valor", placeholder: "0,00", autocomplete: "off" }));
  const inpVenc = h("input", { class: "input", id: "pgf-cp-venc", type: "date", min: dados.hoje || hojeISO(), value: dados.hoje || hojeISO() });
  const inpCat = h("input", { class: "input", id: "pgf-cp-cat", type: "text", maxlength: "60", value: "Outro" });
  const inpParc = h("input", { class: "input", id: "pgf-cp-parcelas", type: "number", min: "1", max: "60", value: "1", inputmode: "numeric" });
  const inpObs = h("input", { class: "input", id: "pgf-cp-obs", type: "text", maxlength: "200" });
  const selForn = h("select", { class: "select", id: "pgf-cp-forn" }, h("option", { value: "" }, "Nenhum"), dados.fornecedores.map((f) => h("option", { value: String(f.id) }, f.nome)));
  const btn = h("button", { class: "btn btn-primary", type: "submit", id: "pgf-cp-salvar" }, "Salvar Conta");
  return h(
    "form",
    {
      class: "card glass-content stack",
      novalidate: true,
      onsubmit: async (ev) => {
        ev.preventDefault();
        err.hide();
        if (!inpDesc.value.trim()) return (err.show("Preencha a descrição."), inpDesc.focus());
        const valor = normalizarParaDecimalString(inpValor.value);
        if (!valor) return (err.show("Valor inválido."), inpValor.focus());
        if (Number(valor) <= 0) return (err.show("O valor deve ser maior que zero."), inpValor.focus());
        if (!/^\d{4}-\d{2}-\d{2}$/.test(inpVenc.value)) return (err.show("Data de vencimento inválida (use AAAA-MM-DD)."), inpVenc.focus());
        btn.disabled = true;
        const res = await call("conta_pagar_criar", inpDesc.value.trim(), valor, inpVenc.value, selForn.value || null, inpCat.value.trim() || "Outro", inpParc.value || "1", inpObs.value.trim());
        btn.disabled = false;
        if (!res.ok) return err.show(res.error?.message || "Não foi possível salvar a conta.");
        toast(res.data?.mensagem || "Conta registrada!", "success");
        tela.aba = "contas";
        tela.filtro = "Pendente";
        await recarregar();
      },
    },
    h("div", { class: "card-title" }, "Nova conta"),
    err,
    h("div", { class: "grid-2" }, h("div", { class: "field" }, h("label", { for: "pgf-cp-desc" }, "Descrição"), inpDesc), h("div", { class: "field" }, h("label", { for: "pgf-cp-valor" }, "Valor (R$)"), inpValor)),
    h("div", { class: "grid-3" }, h("div", { class: "field" }, h("label", { for: "pgf-cp-venc" }, "Vencimento"), inpVenc), h("div", { class: "field" }, h("label", { for: "pgf-cp-cat" }, "Categoria"), inpCat), h("div", { class: "field" }, h("label", { for: "pgf-cp-parcelas" }, "Parcelas"), inpParc)),
    h("div", { class: "grid-2" }, h("div", { class: "field" }, h("label", { for: "pgf-cp-forn" }, "Fornecedor"), selForn), h("div", { class: "field" }, h("label", { for: "pgf-cp-obs" }, "Observação"), inpObs)),
    h("div", { class: "row-end" }, btn)
  );
}
