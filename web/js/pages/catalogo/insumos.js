// Tela INSUMOS ("insumos_manager"): estoque de insumos, baixa manual e fichas técnicas (receitas).
import { h, clear, toast, call, on, cabecalho, campo, entrada, selecao, abas, alerta, mostrar, msgErro, vazio, fmtQtd, fmtData, icone, modal, confirmar, fecharModais } from "./ui.js";

let est = null;

export function renderInsumos(content) {
  const raiz = h("div", { class: "page pg-catalogo-insumos" });
  clear(content);
  content.append(raiz);
  est = { raiz, aba: "estoque", dados: null, cancelar: [] };
  est.cancelar.push(on("catalogo_changed", (ev) => est?.raiz.isConnected && ["insumo", "ficha", "producao", "produto"].includes(ev?.entidade) && carregar()));
  carregar();
}

export function desmontarInsumos() {
  fecharModais();
  est?.cancelar.forEach((f) => f());
  est = null;
}

async function carregar() {
  const res = await call("insumo_painel");
  if (!est) return;
  est.dados = res;
  desenhar();
}

function desenhar() {
  clear(est.raiz);
  est.raiz.append(
    cabecalho({ titulo: "Gerenciador de insumos", sub: "Estoque de matéria-prima, baixas e receitas de produção.", icon: "folha" }),
    abas([["estoque", "Estoque de Insumos"], ["baixa", "Baixa de Insumos"], ["fichas", "Fichas Técnicas"]], est.aba, (id) => { est.aba = id; desenhar(); }, "Seções de insumos")
  );
  if (!est.dados.ok) return est.raiz.append(h("div", { class: "alert alert-danger", role: "alert" }, msgErro(est.dados, "Erro ao carregar os insumos.")));
  const d = est.dados.data;
  est.raiz.append(est.aba === "estoque" ? painelEstoque(d.insumos) : est.aba === "baixa" ? painelBaixa(d) : painelFichas(d));
}

function painelEstoque(insumos) {
  if (!insumos.length) return h("section", { class: "card glass-content stack" }, vazio("Nenhum insumo cadastrado. Cadastre um produto com Tipo = 'insumo' na tela Adicionar."));
  return h("section", { class: "card glass-content stack" }, h("ul", { class: "mov-list", "aria-label": "Insumos em estoque" }, insumos.map((i) =>
    h("li", { class: "mov-item", dataset: { insumoId: String(i.id) } },
      h("div", {}, h("strong", {}, i.nome), i.categoria ? h("div", { class: "page-sub" }, i.categoria) : null),
      h("div", { class: "tabular-nums" }, `${fmtQtd(i.quantidade)} ${i.unidade_medida} `, i.baixo ? h("span", { class: "badge badge-warning" }, "BAIXO") : null)))));
}

function painelBaixa({ insumos, baixas }) {
  const opcoes = insumos.map((i) => [String(i.id), `${i.nome} (${fmtQtd(i.quantidade)} ${i.unidade_medida})`]);
  const combo = selecao(opcoes.length ? opcoes : [["", "(nenhum)"]], "", { id: "pg-ins-insumo" });
  const qtd = entrada({ id: "pg-ins-qtd", inputmode: "decimal", placeholder: "Ex: 2,5" });
  const motivo = entrada({ id: "pg-ins-motivo", value: "Uso diário" });
  const erro = alerta();
  const btn = h("button", { class: "btn btn-primary", type: "button", id: "pg-ins-baixar" }, "REGISTRAR BAIXA");
  btn.addEventListener("click", async () => {
    mostrar(erro, "");
    btn.disabled = true;
    const res = await call("insumo_baixar", { insumo_id: combo.value ? Number(combo.value) : null, quantidade: qtd.value, motivo: motivo.value });
    btn.disabled = false;
    if (!res.ok) return mostrar(erro, msgErro(res));
    toast(res.data.mensagem, "success");
  });
  const historico = baixas.length
    ? h("ul", { class: "mov-list", "aria-label": "Baixas dos últimos 30 dias" }, baixas.map((b) => h("li", { class: "mov-item" },
        h("span", {}, `${fmtData(b.data)} · ${b.insumo_nome || "—"}`), h("span", { class: "tabular-nums" }, `-${fmtQtd(b.quantidade)} · ${b.motivo || ""}`))))
    : vazio("Nenhuma baixa registrada.");
  return h("div", { class: "stack" },
    h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Registrar baixa"),
      h("div", { class: "grid-2" }, campo("Insumo", combo), campo("Quantidade", qtd)), campo("Motivo", motivo), erro, h("div", { class: "row-end" }, btn)),
    h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Baixas dos últimos 30 dias"), historico));
}

function painelFichas({ fichas, insumos, produtos_finais: produtos }) {
  const novo = h("button", { class: "btn btn-primary", type: "button", id: "pg-ins-nova-ficha", onClick: () => dialogoFicha(insumos, produtos) }, "+ NOVA FICHA TÉCNICA");
  const corpo = fichas.length
    ? h("ul", { class: "mov-list", "aria-label": "Fichas técnicas" }, fichas.map((f) => h("li", { class: "mov-item", dataset: { fichaId: String(f.id) } },
        h("div", {}, h("strong", {}, f.nome), h("div", { class: "page-sub" }, `${f.produto_nome || "—"} · rendimento ${fmtQtd(f.rendimento)}`)),
        h("div", { class: "pg-catalogo-acoes" },
          h("button", { class: "btn", type: "button", "data-acao": "ver", onClick: () => verFicha(f) }, "Ver"),
          h("button", { class: "btn btn-ghost btn-icon", type: "button", "data-acao": "remover", "aria-label": `Remover ficha ${f.nome}`, onClick: () => removerFicha(f) }, icone("x", 16))))))
    : vazio("Nenhuma ficha técnica cadastrada.");
  return h("section", { class: "card glass-content stack" }, h("div", { class: "row-end" }, novo), corpo);
}

async function verFicha(f) {
  const res = await call("insumo_ficha_itens", f.id);
  if (!res.ok) return toast(msgErro(res), "danger");
  const corpo = res.data.itens.length
    ? h("ul", { class: "mov-list", "aria-label": `Itens de ${f.nome}` }, res.data.itens.map((i) => h("li", { class: "mov-item" }, h("span", {}, i.insumo_nome || "—"),
        h("span", { class: "tabular-nums" }, `${fmtQtd(i.quantidade)} ${i.unidade_medida || "un"} · estoque ${fmtQtd(i.estoque_atual)}`))))
    : h("p", { class: "page-sub" }, `'${f.nome}' não tem insumos vinculados.`);
  modal({ titulo: `Ficha técnica: ${f.nome}`, corpo, largura: "520px" });
}

async function removerFicha(f) {
  if (!(await confirmar("Confirmar", "Remover esta ficha técnica?", { rotulo: "Remover", perigo: true }))) return;
  const res = await call("insumo_ficha_remover", f.id);
  if (!res.ok) toast(msgErro(res), "danger");
}

/** Diálogo "Nova ficha técnica": produto final, nome, rendimento e linhas de insumo+quantidade. */
function dialogoFicha(insumos, produtos) {
  const prod = selecao(produtos.length ? produtos.map((p) => [String(p.id), p.nome]) : [["", "(nenhum)"]], "", { id: "pg-ficha-produto" });
  const nome = entrada({ id: "pg-ficha-nome", placeholder: "Ex: Receita Pão Francês" });
  const rend = entrada({ id: "pg-ficha-rend", inputmode: "numeric", value: "1" });
  const erro = alerta();
  const linhas = h("div", { class: "stack", "aria-label": "Insumos da receita" });
  const opcoes = insumos.length ? insumos.map((i) => [String(i.id), `${i.nome} (${i.unidade_medida})`]) : [["", "(nenhum insumo cadastrado)"]];
  const adicionarLinha = () => {
    const combo = selecao(opcoes, "", { "aria-label": "Insumo" });
    const q = entrada({ placeholder: "Qtd", inputmode: "decimal", "aria-label": "Quantidade", class: "input pg-catalogo-ficha-qtd" });
    const linha = h("div", { class: "pg-catalogo-linha pg-catalogo-ficha-linha" }, combo, q,
      h("button", { class: "btn btn-ghost btn-icon", type: "button", "aria-label": "Remover insumo", onClick: () => linha.remove() }, icone("x", 16)));
    linha._ler = () => ({ insumo_id: combo.value ? Number(combo.value) : null, quantidade: q.value });
    linhas.append(linha);
  };
  adicionarLinha();
  const salvar = h("button", { class: "btn btn-primary", type: "submit", id: "pg-ficha-salvar" }, "SALVAR FICHA TÉCNICA");
  const form = h("form", { class: "stack", novalidate: true }, erro, campo("Produto final (que será produzido)", prod), campo("Nome da ficha/receita", nome), campo("Rendimento (unidades produzidas)", rend),
    h("div", { class: "card-title" }, "Insumos da receita"), linhas,
    h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", id: "pg-ficha-add", onClick: adicionarLinha }, "+ Adicionar Insumo"), salvar));
  const m = modal({ titulo: "Criar ficha técnica", corpo: form, largura: "600px" });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    mostrar(erro, "");
    const itens = [...linhas.children].map((l) => l._ler());
    const res = await call("insumo_ficha_criar", { produto_id: prod.value ? Number(prod.value) : null, nome: nome.value, rendimento: rend.value, itens });
    if (!res.ok) return mostrar(erro, msgErro(res));
    toast(res.data.mensagem, "success");
    m.fechar();
  });
}
