// Cozinha (ação "cozinha_dialog"): três colunas por status, avanço de item e recarga a cada 15 s.
import { h, clear, toast, call, on, criarCiclo, cabecalho, alertaErro } from "./comum.js";

const COR_COLUNA = { Recebido: "pg-operacao-tag-laranja", Preparando: "pg-operacao-tag-azul", Pronto: "pg-operacao-tag-verde" };
const INTERVALO_MS = 15000;

let ciclo = null;
let estado = null;

export function renderCozinha(content) {
  desmontarCozinha();
  ciclo = criarCiclo(content);
  estado = { itens: [], colunas: ["Recebido", "Preparando", "Pronto"], erro: "", ocupado: false };
  // o timer morre junto com a tela (desmontar do ciclo roda as limpezas)
  const timer = setInterval(() => {
    if (ciclo?.ativo()) recarregar();
  }, INTERVALO_MS);
  ciclo.aoDesmontar(() => clearInterval(timer));
  ciclo.aoDesmontar(
    on("restaurante_changed", () => {
      if (ciclo?.ativo()) recarregar();
    })
  );
  return recarregar();
}

export function desmontarCozinha() {
  ciclo?.desmontar();
  ciclo = null;
  estado = null;
}

async function recarregar() {
  const meu = ciclo;
  const res = await call("cozinha_listar");
  if (ciclo !== meu || !meu?.ativo()) return;
  estado.erro = res.ok ? "" : res.error?.message || "Não foi possível carregar o painel.";
  if (res.ok) {
    estado.itens = res.data.itens;
    estado.colunas = res.data.colunas;
  }
  desenhar();
}

function desenhar() {
  const { raiz } = ciclo;
  clear(raiz);
  raiz.append(
    cabecalho(
      "Painel da Cozinha",
      "Pedidos pendentes de preparo. Atualiza sozinho a cada 15 segundos.",
      "flame",
      h("button", { class: "btn", type: "button", id: "coz-atualizar", onClick: recarregar }, "Atualizar")
    )
  );
  if (estado.erro) raiz.append(alertaErro(estado.erro));
  raiz.append(h("div", { class: "pg-operacao-cozinha", id: "coz-colunas" }, estado.colunas.map((status) => coluna(status))));
}

function coluna(status) {
  const itens = estado.itens.filter((i) => i.status === status);
  const vazia = status === estado.colunas[0] && !estado.itens.length;
  return h(
    "section",
    { class: "card glass-content stack", "aria-label": `Coluna ${status}`, "data-coluna": status },
    h("div", { class: "card-title" }, h("span", { class: `pg-operacao-tag ${COR_COLUNA[status] || ""}` }, status.toUpperCase())),
    vazia ? h("p", { class: "page-sub" }, "Nenhum pedido pendente!") : null,
    itens.map(cartao)
  );
}

function cartao(i) {
  return h(
    "article",
    { class: "pg-operacao-mesa", "data-item-id": String(i.id) },
    h("span", { class: "page-sub" }, i.local),
    h("strong", {}, `${i.quantidade}x ${i.produto_nome}`),
    i.observacao ? h("span", { class: "page-sub" }, `Obs: ${i.observacao}`) : null,
    h("span", { class: "page-sub tabular-nums" }, i.hora),
    i.proximo_status
      ? h("button", { class: "btn btn-primary", type: "button", "aria-label": `Avançar ${i.produto_nome} para ${i.proximo_status}`, onClick: () => avancar(i) }, `→ ${i.proximo_status}`)
      : null
  );
}

async function avancar(i) {
  if (estado.ocupado) return;
  estado.ocupado = true;
  const res = await call("cozinha_avancar", i.id);
  if (!ciclo?.ativo()) return;
  estado.ocupado = false;
  if (!res.ok) toast(res.error?.message || "Não foi possível atualizar o item.", "danger");
  await recarregar();
}
