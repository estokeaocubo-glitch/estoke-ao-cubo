// Mesas (ação "mesas_manager"): mapa por área, criação em lote, remoção e abertura/consulta de comanda.
import { h, clear, toast, call, on, criarCiclo, cabecalho, alertaErro, vazio, campo, entrada, mostrarErro, confirmar, ganchos } from "./comum.js";

const ROTULO_STATUS = { livre: "Livre", ocupada: "Ocupada", reservada: "Reservada" };

let ciclo = null;
let estado = null;

export function renderMesas(content) {
  desmontarMesas();
  ciclo = criarCiclo(content);
  estado = { mesas: [], areas: ["Salão"], erro: "" };
  ciclo.aoDesmontar(
    on("restaurante_changed", () => {
      if (ciclo?.ativo()) recarregar();
    })
  );
  return recarregar();
}

export function desmontarMesas() {
  ciclo?.desmontar();
  ciclo = null;
  estado = null;
}

async function recarregar() {
  const res = await call("mesa_listar");
  if (!ciclo?.ativo()) return;
  estado.erro = res.ok ? "" : res.error?.message || "Não foi possível carregar as mesas.";
  if (res.ok) {
    estado.mesas = res.data.mesas;
    estado.areas = res.data.areas;
  }
  desenhar();
}

function desenhar() {
  const { raiz } = ciclo;
  clear(raiz);
  raiz.append(cabecalho("Mesas", "Mapa do salão por área, com abertura rápida de comanda.", "table"));
  if (estado.erro) raiz.append(alertaErro(estado.erro));
  raiz.append(formulario(), mapa());
}

function formulario() {
  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const qtd = entrada({ value: "5", inputmode: "numeric", class: "input tabular-nums" });
  const cap = entrada({ value: "4", inputmode: "numeric", class: "input tabular-nums" });
  const area = h("select", { class: "select" }, estado.areas.map((a) => h("option", { value: a }, a)));
  const btn = h("button", { class: "btn btn-primary", type: "submit" }, "+ Criar");
  return h(
    "form",
    {
      class: "card glass-content stack",
      novalidate: true,
      onsubmit: async (ev) => {
        ev.preventDefault();
        err.hidden = true;
        btn.disabled = true;
        const res = await call("mesa_criar", { quantidade: qtd.value, capacidade: cap.value, area: area.value });
        btn.disabled = false;
        if (!res.ok) return mostrarErro(err, res, "Não foi possível criar as mesas.");
        toast(res.data.mensagem, "success");
        await recarregar();
      },
    },
    h("div", { class: "card-title" }, "Criar mesas"),
    err,
    h("div", { class: "grid-3" }, campo("Quantidade", qtd, "mesa-qtd"), campo("Lugares", cap, "mesa-cap"), campo("Área", area, "mesa-area")),
    h("div", { class: "row-end" }, btn)
  );
}

function mapa() {
  if (!estado.mesas.length) {
    return h("div", { class: "card glass-content" }, vazio("Nenhuma mesa cadastrada.", "Use o botão + Criar acima."));
  }
  const porArea = new Map();
  estado.mesas.forEach((m) => porArea.set(m.area, [...(porArea.get(m.area) || []), m]));
  return h(
    "div",
    { class: "stack", id: "mesas-mapa" },
    [...porArea.entries()].map(([area, mesas]) =>
      h(
        "section",
        { class: "card glass-content pg-operacao-area" },
        h("div", { class: "card-title" }, `${area} (${mesas.length})`),
        h("div", { class: "pg-operacao-mesas" }, mesas.map(cartaoMesa))
      )
    )
  );
}

function cartaoMesa(m) {
  const livre = m.status === "livre";
  return h(
    "article",
    { class: `pg-operacao-mesa pg-operacao-mesa-${m.status}`, "data-mesa-id": String(m.id) },
    h("strong", {}, `Mesa ${m.numero}`),
    h("span", { class: "page-sub" }, `${m.capacidade} lugares`),
    h("span", { class: "pg-operacao-status" }, ROTULO_STATUS[m.status] || m.status),
    h(
      "div",
      { class: "pg-operacao-acoes" },
      h("button", { class: "btn btn-primary", type: "button", "aria-label": `${livre ? "Abrir" : "Ver"} comanda da mesa ${m.numero}`, onClick: () => abrir(m) }, livre ? "Abrir" : "Ver"),
      h("button", { class: "btn btn-danger", type: "button", "aria-label": `Remover mesa ${m.numero}`, onClick: () => remover(m) }, "Remover")
    )
  );
}

async function abrir(m) {
  const res = await call("mesa_abrir_comanda", m.id);
  if (!ciclo?.ativo()) return;
  if (!res.ok) return toast(res.error?.message || "Não foi possível abrir a comanda.", "danger");
  if (ganchos.abrirComanda) ganchos.abrirComanda(res.data.comanda_id);
  else toast(`Comanda #${res.data.comanda_id} ${res.data.nova ? "aberta" : "em andamento"}.`, "success");
  if (res.data.nova) await recarregar();
}

async function remover(m) {
  if (!(await confirmar({ titulo: "Confirmar", mensagem: "Remover esta mesa?", rotuloOk: "Remover", perigo: true }))) return;
  const res = await call("mesa_remover", m.id);
  if (!ciclo?.ativo()) return;
  if (!res.ok) return toast(res.error?.message || "Não foi possível remover a mesa.", "danger");
  toast(res.data.mensagem, "success");
  await recarregar();
}
