// Anota Tudo (ação "anota_tudo_dialog"): anotações com busca, filtro por categoria e edição com versão (OCC).
import { h, clear, toast, call, on, criarCiclo, cabecalho, vazio, alertaErro, campo, entrada, mostrarErro, confirmar, formatarDia } from "./comum.js";

let ciclo = null;
let estado = null;

// Cor da etiqueta por palavra-chave da categoria (classes com tokens no CSS).
function classeTag(categoria) {
  const c = String(categoria || "").toLowerCase();
  if (/financeiro|gasto|saldo/.test(c)) return "pg-operacao-tag-verde";
  if (/estoque|produto|kit/.test(c)) return "pg-operacao-tag-laranja";
  if (/cliente|fidelidade|vendedor/.test(c)) return "pg-operacao-tag-roxo";
  return "pg-operacao-tag-azul";
}

export function renderAnotaTudo(content) {
  desmontarAnotaTudo();
  ciclo = criarCiclo(content);
  estado = { itens: [], editando: null, busca: "", categoria: "", erro: "" };
  ciclo.aoDesmontar(
    on("cadastro_changed", (p) => {
      if (p?.dominio === "anotacao" && ciclo?.ativo()) recarregar();
    })
  );
  return recarregar();
}

export function desmontarAnotaTudo() {
  ciclo?.desmontar();
  ciclo = null;
  estado = null;
}

async function recarregar() {
  const res = await call("anotacao_listar");
  if (!ciclo?.ativo()) return;
  estado.erro = res.ok ? "" : res.error?.message || "Não foi possível carregar as anotações.";
  estado.itens = res.ok ? res.data.anotacoes : [];
  desenhar();
}

function desenhar() {
  const { raiz } = ciclo;
  clear(raiz);
  raiz.append(cabecalho("Anota Tudo", "Anotações da equipe com busca, categorias e controle de versão.", "note"));
  if (estado.erro) raiz.append(alertaErro(estado.erro));
  raiz.append(h("div", { class: "pg-operacao-duas-colunas" }, formulario(), painelLista()));
}

function formulario() {
  const edit = estado.editando;
  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const titulo = entrada({ placeholder: "Título", value: edit?.titulo || "", maxlength: "100" });
  const categoria = entrada({ placeholder: "Geral", value: edit?.categoria || "" });
  const descricao = h("textarea", { class: "textarea", rows: "5", placeholder: "Descrição" });
  descricao.value = edit?.descricao || "";
  const btn = h("button", { class: "btn btn-primary", type: "submit" }, edit ? "Salvar Alterações" : "Adicionar");
  return h(
    "form",
    {
      class: "card glass-content stack",
      novalidate: true,
      onsubmit: async (ev) => {
        ev.preventDefault();
        err.hidden = true;
        btn.disabled = true;
        const dados = { titulo: titulo.value, categoria: categoria.value, descricao: descricao.value };
        const res = edit ? await call("anotacao_editar", edit.id, dados, edit.version) : await call("anotacao_criar", dados);
        btn.disabled = false;
        if (!res.ok) return mostrarErro(err, res, "Falha ao salvar a anotação.");
        toast(res.data.mensagem, "success");
        estado.editando = null;
        await recarregar();
      },
    },
    h("div", { class: "card-title" }, edit ? "Editar anotação" : "Nova anotação"),
    err,
    campo("Título", titulo, "anot-titulo"),
    campo("Categoria / Tag", categoria, "anot-categoria"),
    campo("Descrição", descricao, "anot-descricao"),
    h(
      "div",
      { class: "row-end" },
      h("button", { class: "btn", type: "button", onClick: () => { estado.editando = null; desenhar(); } }, edit ? "Cancelar" : "Limpar"),
      btn
    )
  );
}

function filtrados() {
  const q = estado.busca.trim().toLowerCase();
  return estado.itens.filter(
    (a) =>
      (!estado.categoria || a.categoria === estado.categoria) &&
      (!q || a.titulo.toLowerCase().includes(q) || a.descricao.toLowerCase().includes(q))
  );
}

function painelLista() {
  const busca = entrada({ type: "search", placeholder: "Pesquisar por título ou descrição", value: estado.busca, "aria-label": "Pesquisar anotações" });
  const cats = [...new Set(estado.itens.map((a) => a.categoria))].sort();
  const sel = h("select", { class: "select", "aria-label": "Filtrar por categoria" }, h("option", { value: "" }, "Todas as Categorias"), cats.map((c) => h("option", { value: c, selected: c === estado.categoria }, c)));
  const lista = h("div", { class: "stack", id: "anot-lista" });
  const pintar = () => {
    clear(lista);
    const itens = filtrados();
    if (!itens.length) return lista.append(vazio("Nenhuma anotação encontrada.", "Ajuste a busca ou crie uma anotação."));
    itens.forEach((a) =>
      lista.append(
        h(
          "article",
          { class: "card glass-content pg-operacao-nota", "data-anotacao-id": String(a.id) },
          h("div", { class: "row-between" }, h("strong", {}, a.titulo), h("span", { class: `pg-operacao-tag ${classeTag(a.categoria)}` }, a.categoria)),
          h("span", { class: "page-sub" }, formatarDia(a.data_registro)),
          h("p", { class: "pg-operacao-nota-texto" }, a.descricao),
          a.minha
            ? h(
                "div",
                { class: "pg-operacao-acoes" },
                h("button", { class: "btn btn-ghost", type: "button", "aria-label": `Editar ${a.titulo}`, onClick: () => { estado.editando = a; desenhar(); } }, "Editar"),
                h("button", { class: "btn btn-danger", type: "button", "aria-label": `Excluir ${a.titulo}`, onClick: () => excluir(a) }, "Excluir")
              )
            : null
        )
      )
    );
  };
  busca.addEventListener("input", () => {
    estado.busca = busca.value;
    pintar();
  });
  sel.addEventListener("change", () => {
    estado.categoria = sel.value;
    pintar();
  });
  pintar();
  return h("section", { class: "stack" }, h("div", { class: "grid-2" }, busca, sel), lista);
}

async function excluir(a) {
  if (!(await confirmar({ titulo: "Confirmar Exclusão", mensagem: `Deseja realmente excluir a anotação '${a.titulo}'?`, rotuloOk: "Excluir", perigo: true }))) return;
  const res = await call("anotacao_excluir", a.id);
  if (!ciclo?.ativo()) return;
  if (!res.ok) return toast(res.error?.message || "Não foi possível excluir.", "danger");
  toast(res.data.mensagem, "success");
  if (estado.editando?.id === a.id) estado.editando = null;
  await recarregar();
}
