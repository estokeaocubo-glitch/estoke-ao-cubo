// Estabelecimento (ação "estabelecimento_manager"): tarefas operacionais por área, prioridade e status.
// O legado não tem botão para esta janela no menu; a tela fica registrada na ação que ele usa.
import { h, clear, toast, call, criarCiclo, cabecalho, alertaErro, vazio, campo, entrada, mostrarErro, confirmar } from "./comum.js";

const TAG_PRIORIDADE = { Alta: "pg-operacao-tag-laranja", "Média": "pg-operacao-tag-azul", Baixa: "pg-operacao-tag-verde" };
const PROXIMO = { Pendente: "Em Progresso", "Em Progresso": "Concluído", "Concluído": "Pendente" };

let ciclo = null;
let estado = null;

export function renderEstabelecimento(content) {
  desmontarEstabelecimento();
  ciclo = criarCiclo(content);
  estado = { tarefas: [], prioridades: ["Baixa", "Média", "Alta"], erro: "" };
  return recarregar();
}

export function desmontarEstabelecimento() {
  ciclo?.desmontar();
  ciclo = null;
  estado = null;
}

async function recarregar() {
  const res = await call("estabelecimento_listar");
  if (!ciclo?.ativo()) return;
  estado.erro = res.ok ? "" : res.error?.message || "Não foi possível carregar as tarefas.";
  if (res.ok) {
    estado.tarefas = res.data.tarefas;
    estado.prioridades = res.data.prioridades;
  }
  desenhar();
}

function desenhar() {
  const { raiz } = ciclo;
  clear(raiz);
  raiz.append(cabecalho("Gestão de Estabelecimento", "Organização do estabelecimento: tarefas por área e prioridade.", "tasks"));
  if (estado.erro) raiz.append(alertaErro(estado.erro));
  raiz.append(formulario(), lista());
}

function formulario() {
  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const area = entrada({ placeholder: "Ex: Cozinha, Estoque...", maxlength: "80" });
  const tarefa = entrada({ placeholder: "Ex: Limpar prateleiras...", maxlength: "200" });
  const prioridade = h("select", { class: "select" }, estado.prioridades.map((p) => h("option", { value: p, selected: p === "Média" }, p)));
  const btn = h("button", { class: "btn btn-primary", type: "submit" }, "Adicionar Tarefa");
  return h(
    "form",
    {
      class: "card glass-content stack",
      novalidate: true,
      onsubmit: async (ev) => {
        ev.preventDefault();
        err.hidden = true;
        btn.disabled = true;
        const res = await call("estabelecimento_criar", { area_local: area.value, tarefa: tarefa.value, prioridade: prioridade.value });
        btn.disabled = false;
        if (!res.ok) return mostrarErro(err, res, "Não foi possível adicionar a tarefa.");
        toast(res.data.mensagem, "success");
        await recarregar();
      },
    },
    h("div", { class: "card-title" }, "Nova tarefa"),
    err,
    h("div", { class: "grid-3" }, campo("Área/Local", area, "est-area"), campo("Tarefa", tarefa, "est-tarefa"), campo("Prioridade", prioridade, "est-prioridade")),
    h("div", { class: "row-end" }, btn)
  );
}

function lista() {
  if (!estado.tarefas.length) return h("div", { class: "card glass-content" }, vazio("Nenhuma tarefa encontrada.", "Adicione a primeira tarefa acima."));
  return h(
    "ul",
    { class: "card glass-content stack", id: "est-lista" },
    estado.tarefas.map((t) =>
      h(
        "li",
        { class: "pg-operacao-comanda", "data-tarefa-id": String(t.id) },
        h(
          "span",
          {},
          h("span", { class: `pg-operacao-tag ${TAG_PRIORIDADE[t.prioridade] || ""}` }, t.prioridade),
          h("strong", {}, ` ${t.area_local}`),
          h("span", { class: "page-sub" }, ` — ${t.tarefa}`)
        ),
        h(
          "span",
          { class: "pg-operacao-acoes" },
          h("span", { class: "pg-operacao-status" }, t.status),
          h("button", { class: "btn", type: "button", "aria-label": `Marcar "${t.tarefa}" como ${PROXIMO[t.status] || "Pendente"}`, onClick: () => avancar(t) }, `→ ${PROXIMO[t.status] || "Pendente"}`),
          h("button", { class: "btn btn-danger", type: "button", "aria-label": `Remover tarefa ${t.tarefa}`, onClick: () => remover(t) }, "Remover")
        )
      )
    )
  );
}

async function avancar(t) {
  const res = await call("estabelecimento_avancar", t.id);
  if (!ciclo?.ativo()) return;
  if (!res.ok) return toast(res.error?.message || "Não foi possível atualizar a tarefa.", "danger");
  await recarregar();
}

async function remover(t) {
  if (!(await confirmar({ titulo: "Confirmar", mensagem: "Remover esta tarefa?", rotuloOk: "Remover", perigo: true }))) return;
  const res = await call("estabelecimento_remover", t.id);
  if (!ciclo?.ativo()) return;
  if (!res.ok) return toast(res.error?.message || "Não foi possível remover a tarefa.", "danger");
  toast(res.data.mensagem, "success");
  await recarregar();
}
