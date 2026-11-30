// Vendedores / Funcionários (ação "vendedores_dialog"): equipe, turno atual e desempenho de 30 dias.
import { formatBRL } from "../../money.js";
import { h, clear, toast, call, on, criarCiclo, cabecalho, abas, alertaErro, vazio, campo, entrada, mostrarErro, confirmar } from "./comum.js";

const ABAS = [
  ["equipe", "Equipe"],
  ["desempenho", "Desempenho"],
];

let ciclo = null;
let estado = null;

export function renderVendedores(content) {
  desmontarVendedores();
  ciclo = criarCiclo(content);
  estado = { aba: "equipe", vendedores: [], noTurno: "", desempenho: null, erro: "" };
  ciclo.aoDesmontar(
    on("cadastro_changed", (p) => {
      if (p?.dominio === "vendedor" && ciclo?.ativo()) recarregar();
    })
  );
  return recarregar();
}

export function desmontarVendedores() {
  ciclo?.desmontar();
  ciclo = null;
  estado = null;
}

async function recarregar() {
  const res = await call("vendedor_listar");
  if (!ciclo?.ativo()) return;
  estado.erro = res.ok ? "" : res.error?.message || "Não foi possível carregar a equipe.";
  estado.vendedores = res.ok ? res.data.vendedores : [];
  estado.noTurno = res.ok ? res.data.no_turno : "";
  estado.desempenho = null; // comissão depende do cadastro
  desenhar();
}

function desenhar() {
  const { raiz } = ciclo;
  clear(raiz);
  raiz.append(
    cabecalho(
      "Vendedores / Funcionários",
      "Equipe da loja ativa, turno atual e desempenho dos últimos 30 dias.",
      "badge",
      abas(ABAS, estado.aba, (id) => {
        estado.aba = id;
        desenhar();
      }, "tab-vend", "Seções de vendedores")
    )
  );
  const painel = h("div", { role: "tabpanel", "aria-labelledby": `tab-vend-${estado.aba}` });
  if (estado.erro) painel.append(alertaErro(estado.erro));
  painel.append(estado.aba === "equipe" ? abaEquipe() : abaDesempenho());
  raiz.append(painel);
}

function abaEquipe() {
  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const nome = entrada({ placeholder: "Nome do vendedor", maxlength: "80" });
  const ini = entrada({ placeholder: "08:00", value: "08:00", maxlength: "5", inputmode: "numeric" });
  const fim = entrada({ placeholder: "18:00", value: "18:00", maxlength: "5", inputmode: "numeric" });
  const com = entrada({ placeholder: "0", value: "0", inputmode: "decimal", class: "input tabular-nums" });
  const btn = h("button", { class: "btn btn-primary", type: "submit" }, "Adicionar");
  const form = h(
    "form",
    {
      class: "card glass-content stack",
      novalidate: true,
      onsubmit: async (ev) => {
        ev.preventDefault();
        err.hidden = true;
        btn.disabled = true;
        const res = await call("vendedor_criar", { nome: nome.value, horario_inicio: ini.value, horario_fim: fim.value, comissao: com.value });
        btn.disabled = false;
        if (!res.ok) return mostrarErro(err, res, "Não foi possível adicionar o vendedor.");
        toast(res.data.mensagem, "success");
        await recarregar();
      },
    },
    h("div", { class: "card-title" }, "Novo vendedor"),
    err,
    h(
      "div",
      { class: "grid-2" },
      campo("Nome", nome, "vend-nome"),
      h("div", { class: "grid-3" }, campo("Entrada", ini, "vend-ini"), campo("Saída", fim, "vend-fim"), campo("Comissão (%)", com, "vend-com"))
    ),
    h("div", { class: "row-end" }, btn)
  );

  const turno = estado.noTurno
    ? h("div", { class: "alert alert-info", role: "status", id: "vend-turno" }, `No turno agora: ${estado.noTurno}`)
    : null;
  const lista = estado.vendedores.length
    ? h(
        "section",
        { class: "card glass-content table-wrap" },
        h("div", { class: "card-title" }, `Equipe (${estado.vendedores.length})`),
        h(
          "table",
          { class: "data-table" },
          h("thead", {}, h("tr", {}, h("th", {}, "Nome"), h("th", {}, "Entrada"), h("th", {}, "Saída"), h("th", { class: "num" }, "Comissão"), h("th", {}, "Ações"))),
          h(
            "tbody",
            {},
            estado.vendedores.map((v) =>
              h(
                "tr",
                { "data-vendedor-id": String(v.id) },
                h("td", {}, v.nome),
                h("td", {}, v.horario_inicio),
                h("td", {}, v.horario_fim),
                h("td", { class: "num" }, `${v.comissao.replace(".", ",")}%`),
                h("td", {}, h("button", { class: "btn btn-danger", type: "button", "aria-label": `Desativar ${v.nome}`, onClick: () => desativar(v) }, "Desativar"))
              )
            )
          )
        )
      )
    : h("div", { class: "card glass-content" }, vazio("Nenhum vendedor ativo", "Cadastre a equipe da loja no formulário acima."));
  return h("div", { class: "stack" }, form, turno, lista);
}

async function desativar(v) {
  if (!(await confirmar({ titulo: "Confirmar", mensagem: "Desativar este vendedor?", rotuloOk: "Desativar", perigo: true }))) return;
  const res = await call("vendedor_desativar", v.id);
  if (!ciclo?.ativo()) return;
  if (!res.ok) return toast(res.error?.message || "Não foi possível desativar.", "danger");
  toast(res.data.mensagem, "success");
  await recarregar();
}

function abaDesempenho() {
  if (!estado.desempenho) {
    call("vendedor_desempenho", 30).then((res) => {
      if (!ciclo?.ativo()) return;
      estado.desempenho = res.ok ? res.data : { itens: [] };
      if (!res.ok) estado.erro = res.error?.message || "Não foi possível carregar o desempenho.";
      if (estado.aba === "desempenho") desenhar();
    });
    return h("div", { class: "card glass-content" }, vazio("Carregando…", "Somando as vendas dos últimos 30 dias."));
  }
  const itens = estado.desempenho.itens;
  if (!itens.length) {
    return h("div", { class: "card glass-content" }, vazio("Sem vendas identificadas", "Nenhuma venda com vendedor identificado nos últimos 30 dias."));
  }
  return h(
    "div",
    { class: "pg-operacao-fid-grid" },
    itens.map((i) =>
      h(
        "article",
        { class: "card glass-content pg-operacao-fid-card" },
        h("strong", {}, i.vendedor),
        h("span", { class: "tabular-nums" }, `${i.num_vendas} vendas`),
        h("span", { class: "pg-operacao-pontos tabular-nums" }, formatBRL(i.total_vendido)),
        h("span", { class: "page-sub tabular-nums" }, `Lucro: ${formatBRL(i.total_lucro)}`),
        h("span", { class: "page-sub tabular-nums" }, `Comissão (${i.comissao_pct.replace(".", ",")}%): ${formatBRL(i.comissao_valor)}`)
      )
    )
  );
}
