// Clientes (ação "clientes_manager"): cadastro, histórico de compras e fidelidade.
import { formatBRL } from "../../money.js";
import { h, clear, toast, call, on, criarCiclo, cabecalho, abas, alertaErro, vazio, campo, entrada, mostrarErro, confirmar, formatarData } from "./comum.js";

const ABAS = [
  ["clientes", "Clientes"],
  ["historico", "Histórico de Compras"],
  ["fidelidade", "Fidelidade"],
];

let ciclo = null;
let estado = null;

export function renderClientes(content) {
  desmontarClientes();
  ciclo = criarCiclo(content);
  estado = { aba: "clientes", clientes: [], editando: null, histId: "", hist: null, fid: null, erro: "" };
  ciclo.aoDesmontar(
    on("cadastro_changed", (p) => {
      if (p?.dominio === "cliente" && ciclo?.ativo()) recarregar();
    })
  );
  return recarregar();
}

export function desmontarClientes() {
  ciclo?.desmontar();
  ciclo = null;
  estado = null;
}

async function recarregar() {
  const res = await call("cliente_listar");
  if (!ciclo?.ativo()) return;
  estado.erro = res.ok ? "" : res.error?.message || "Não foi possível carregar os clientes.";
  estado.clientes = res.ok ? res.data.clientes : [];
  estado.fid = null; // pontos podem ter mudado
  desenhar();
}

function desenhar() {
  const { raiz } = ciclo;
  clear(raiz);
  raiz.append(
    cabecalho(
      "Clientes",
      "Cadastro, histórico de compras e pontos de fidelidade.",
      "users",
      abas(ABAS, estado.aba, (id) => {
        estado.aba = id;
        desenhar();
      }, "tab-cli", "Seções de clientes")
    )
  );
  const painel = h("div", { role: "tabpanel", "aria-labelledby": `tab-cli-${estado.aba}` });
  if (estado.erro) painel.append(alertaErro(estado.erro));
  if (estado.aba === "clientes") painel.append(abaClientes());
  else if (estado.aba === "historico") painel.append(abaHistorico());
  else painel.append(abaFidelidade());
  raiz.append(painel);
}

function abaClientes() {
  const edit = estado.editando;
  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const nome = entrada({ placeholder: "Nome do cliente", value: edit?.nome || "", maxlength: "120" });
  const contato = entrada({ placeholder: "Telefone ou e-mail", value: edit?.contato || "" });
  const doc = entrada({ placeholder: "Opcional", value: edit?.cpf_cnpj || "", inputmode: "numeric" });
  const obs = entrada({ placeholder: "Observações", value: edit?.observacoes || "" });
  const btn = h("button", { class: "btn btn-primary", type: "submit" }, edit ? "Salvar alterações" : "Adicionar");
  const form = h(
    "form",
    {
      class: "card glass-content stack",
      novalidate: true,
      onsubmit: async (ev) => {
        ev.preventDefault();
        err.hidden = true;
        btn.disabled = true;
        const dados = { nome: nome.value, contato: contato.value, observacoes: obs.value, cpf_cnpj: doc.value };
        const res = edit ? await call("cliente_atualizar", edit.id, dados) : await call("cliente_criar", dados);
        btn.disabled = false;
        if (!res.ok) return mostrarErro(err, res, "Não foi possível salvar o cliente.");
        toast(res.data.mensagem, "success");
        estado.editando = null;
        await recarregar();
      },
    },
    h("div", { class: "card-title" }, edit ? `Editar cliente #${edit.id}` : "Novo cliente"),
    err,
    h("div", { class: "grid-2" }, campo("Nome", nome, "cli-nome"), campo("Contato", contato, "cli-contato")),
    h("div", { class: "grid-2" }, campo("CPF/CNPJ", doc, "cli-doc"), campo("Observações", obs, "cli-obs")),
    h(
      "div",
      { class: "row-end" },
      edit
        ? h("button", { class: "btn", type: "button", onClick: () => { estado.editando = null; desenhar(); } }, "Cancelar")
        : null,
      btn
    )
  );

  const lista = estado.clientes.length
    ? h(
        "section",
        { class: "card glass-content table-wrap" },
        h("div", { class: "card-title" }, `Clientes (${estado.clientes.length})`),
        h(
          "table",
          { class: "data-table" },
          h("thead", {}, h("tr", {}, h("th", {}, "ID"), h("th", {}, "Nome"), h("th", {}, "Contato"), h("th", {}, "Observações"), h("th", { class: "num" }, "Compras"), h("th", {}, "Ações"))),
          h(
            "tbody",
            {},
            estado.clientes.map((c) =>
              h(
                "tr",
                { "data-cliente-id": String(c.id) },
                h("td", {}, String(c.id)),
                h("td", {}, c.nome),
                h("td", {}, c.contato),
                h("td", {}, c.observacoes),
                h("td", { class: "num" }, String(c.compras)),
                h(
                  "td",
                  { class: "pg-operacao-acoes" },
                  h("button", { class: "btn btn-ghost", type: "button", "aria-label": `Editar ${c.nome}`, onClick: () => { estado.editando = c; desenhar(); } }, "Editar"),
                  h("button", { class: "btn btn-ghost", type: "button", "aria-label": `Ver histórico de ${c.nome}`, onClick: () => { estado.aba = "historico"; estado.histId = String(c.id); carregarHistorico(); } }, "Histórico"),
                  h("button", { class: "btn btn-danger", type: "button", "aria-label": `Remover ${c.nome}`, onClick: () => remover(c) }, "Remover")
                )
              )
            )
          )
        )
      )
    : h("div", { class: "card glass-content" }, vazio("Nenhum cliente cadastrado", "Preencha o formulário acima para adicionar o primeiro."));
  return h("div", { class: "stack" }, form, lista);
}

async function remover(c) {
  if (!(await confirmar({ titulo: "Confirmar", mensagem: "Remover este cliente?", rotuloOk: "Remover", perigo: true }))) return;
  const res = await call("cliente_remover", c.id);
  if (!ciclo?.ativo()) return;
  if (!res.ok) return toast(res.error?.message || "Não foi possível remover.", "danger");
  toast(res.data.mensagem, "success");
  if (String(c.id) === estado.histId) {
    estado.histId = "";
    estado.hist = null;
  }
  await recarregar();
}

async function carregarHistorico() {
  estado.hist = null;
  if (!estado.histId) return desenhar();
  const res = await call("cliente_historico", Number(estado.histId));
  if (!ciclo?.ativo()) return;
  if (res.ok) estado.hist = res.data;
  else estado.erro = res.error?.message || "Não foi possível carregar o histórico.";
  desenhar();
}

function abaHistorico() {
  const sel = h("select", { class: "select", id: "cli-hist-sel" }, h("option", { value: "" }, "Selecione um cliente"));
  estado.clientes.forEach((c) => sel.append(h("option", { value: String(c.id), selected: String(c.id) === estado.histId }, c.nome)));
  sel.value = estado.histId;
  const ver = h("button", { class: "btn btn-primary", type: "button", id: "cli-hist-ver", onClick: () => { estado.histId = sel.value; estado.erro = ""; carregarHistorico(); } }, "Ver Histórico");
  const topo = h("div", { class: "card glass-content row-between" }, campo("Cliente", sel, "cli-hist-sel"), ver);
  const hist = estado.hist;
  let corpo;
  if (!hist) corpo = h("div", { class: "card glass-content" }, vazio("Selecione um cliente", "Escolha o cliente e clique em Ver Histórico."));
  else if (!hist.itens.length) corpo = h("div", { class: "card glass-content" }, vazio("Sem compras", `${hist.cliente.nome} ainda não tem compras registradas.`));
  else
    corpo = h(
      "section",
      { class: "card glass-content table-wrap" },
      h("div", { class: "card-title pg-operacao-total tabular-nums", id: "cli-hist-total" }, `Total gasto: ${formatBRL(hist.total_gasto)} | ${hist.num_compras} compras`),
      h(
        "table",
        { class: "data-table" },
        h("thead", {}, h("tr", {}, h("th", {}, "Data"), h("th", {}, "Produto"), h("th", { class: "num" }, "Qtd"), h("th", { class: "num" }, "Valor"), h("th", { class: "num" }, "Lucro"), h("th", {}, "Pagamento"))),
        h(
          "tbody",
          {},
          hist.itens.map((i) =>
            h("tr", {}, h("td", {}, formatarData(i.data)), h("td", {}, i.produto), h("td", { class: "num" }, String(i.quantidade)), h("td", { class: "num" }, formatBRL(i.valor)), h("td", { class: "num" }, formatBRL(i.lucro)), h("td", {}, i.pagamento))
          )
        )
      )
    );
  return h("div", { class: "stack" }, topo, corpo);
}

function abaFidelidade() {
  if (!estado.fid) {
    call("cliente_fidelidade").then((res) => {
      if (!ciclo?.ativo()) return;
      estado.fid = res.ok ? res.data : { itens: [], regra: "" };
      if (!res.ok) estado.erro = res.error?.message || "Não foi possível carregar a fidelidade.";
      if (estado.aba === "fidelidade") desenhar();
    });
    return h("div", { class: "card glass-content" }, vazio("Carregando…", "Buscando os pontos dos clientes."));
  }
  const { itens, regra } = estado.fid;
  return h(
    "div",
    { class: "stack" },
    h("p", { class: "page-sub" }, regra),
    itens.length
      ? h(
          "div",
          { class: "pg-operacao-fid-grid" },
          itens.map((i) =>
            h(
              "article",
              { class: "card glass-content pg-operacao-fid-card" },
              h("strong", {}, i.nome),
              h("span", { class: "pg-operacao-pontos tabular-nums" }, `${i.pontos} pontos`),
              h("span", { class: "page-sub tabular-nums" }, `Total acumulado: ${formatBRL(i.total_acumulado)}`),
              h("span", { class: "page-sub" }, `Compras recorrentes: ${i.compras}`)
            )
          )
        )
      : h("div", { class: "card glass-content" }, vazio("Nenhum cliente cadastrado.", "Cadastre clientes para acompanhar a fidelidade."))
  );
}
