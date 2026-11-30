// Tela ADICIONAR (topbar, chave "t:adicionar"): repor estoque de produto existente e cadastrar produto novo.
import { h, clear, toast, call, on, cabecalho, campo, entrada, dinheiro, selecao, alerta, mostrar, msgErro, vazio, debounce, fmtNum, icone, lerDinheiro, escolherArquivo, mostrarCalculo } from "./ui.js";
import { abrirImportarCsv, abrirImportarNfe } from "./importar.js";
import { abrirImagensLote } from "./imagens_qr.js";

let est = null; // { raiz, opcoes, selecionado, arquivo, cancelar[] }

const NUM = "inputmode";

export function renderAdicionar(content) {
  const raiz = h("div", { class: "page pg-catalogo-adicionar" });
  clear(content);
  content.append(raiz);
  est = { raiz, opcoes: null, selecionado: null, arquivo: null, variacoes: [], cancelar: [] };
  est.cancelar.push(on("catalogo_changed", () => est && est.raiz.isConnected && carregarExistentes()));
  iniciar();
}

export function desmontarAdicionar() {
  if (est) est.cancelar.forEach((f) => f());
  est = null;
}

async function iniciar() {
  const res = await call("produto_opcoes_cadastro");
  if (!est) return;
  if (!res.ok) {
    est.raiz.append(h("div", { class: "card glass-content" }, h("div", { class: "alert alert-danger", role: "alert" }, msgErro(res, "Erro ao carregar o cadastro."))));
    return;
  }
  est.opcoes = res.data;
  est.raiz.append(
    cabecalho({ titulo: "Adicionar produto", sub: "Reponha o estoque de um produto existente ou cadastre um produto novo.", icon: "mais",
      direita: h("div", { class: "pg-catalogo-acoes" },
        h("button", { class: "btn", type: "button", id: "pg-add-imp-csv", onClick: abrirImportarCsv }, icone("arquivo", 18), "Importar CSV/PDF"),
        h("button", { class: "btn", type: "button", id: "pg-add-imp-nfe", onClick: abrirImportarNfe }, icone("arquivo", 18), "Importar NF-e (XML)"),
        h("button", { class: "btn", type: "button", id: "pg-add-imp-img", onClick: () => abrirImagensLote() }, icone("imagem", 18), "Importar imagens em lote")) }),
    h("div", { class: "pg-catalogo-cols" }, painelExistente(), painelNovo())
  );
  carregarExistentes();
}

// ------------------------------------------------------------ produto existente
function painelExistente() {
  const busca = entrada({ id: "pg-add-busca", type: "search", placeholder: "Nome ou código de barras" });
  const cat = selecao([["", "Todas"], ...est.opcoes.categorias.map((c) => [c, c])], "", { id: "pg-add-cat" });
  const sub = selecao([["", "Todas"]], "", { id: "pg-add-sub" });
  const qtd = entrada({ id: "pg-add-qtd", [NUM]: "numeric", placeholder: "Ex: 10" });
  const lista = h("div", { class: "pg-catalogo-seletor", role: "listbox", "aria-label": "Produtos existentes" });
  const erro = alerta();
  const rotuloSel = h("p", { class: "page-sub", "aria-live": "polite" }, "Nenhum produto selecionado.");
  est.existente = { busca, cat, sub, lista, rotuloSel };

  const recarregar = debounce(() => carregarExistentes(), 300);
  busca.addEventListener("input", recarregar);
  cat.addEventListener("change", async () => {
    sub.replaceChildren(h("option", { value: "" }, "Todas"));
    if (cat.value) {
      const r = await call("produto_subcategorias", cat.value);
      if (r.ok) r.data.subcategorias.forEach((s) => sub.append(h("option", { value: s }, s)));
    }
    carregarExistentes();
  });
  sub.addEventListener("change", carregarExistentes);

  const btn = h("button", { class: "btn btn-primary", type: "button", id: "pg-add-estoque" }, "Adicionar ao estoque");
  btn.addEventListener("click", async () => {
    mostrar(erro, "");
    if (!est.selecionado) return mostrar(erro, "Selecione um produto da lista.");
    btn.disabled = true;
    const res = await call("produto_adicionar_estoque", est.selecionado.id, qtd.value.trim());
    btn.disabled = false;
    if (!res.ok) return mostrar(erro, msgErro(res));
    toast(res.data.mensagem.replace("\n", " "), "success");  // o toast é de uma linha só
    qtd.value = "";
    est.selecionado = null;
    rotuloSel.textContent = "Nenhum produto selecionado.";
    carregarExistentes();
  });
  return h(
    "section",
    { class: "card glass-content stack", "aria-labelledby": "pg-add-t1" },
    h("div", { class: "card-title", id: "pg-add-t1" }, "Produto existente"),
    h("div", { class: "grid-2" }, campo("Categoria", cat), campo("Subcategoria", sub)),
    campo("Buscar", busca),
    lista,
    rotuloSel,
    erro,
    h("div", { class: "pg-catalogo-linha" }, campo("Qtd a adicionar", qtd), btn)
  );
}

async function carregarExistentes() {
  if (!est?.existente) return;
  const { busca, cat, sub, lista } = est.existente;
  const res = await call("produto_buscar", { categoria: cat.value, subcategoria: sub.value, busca: busca.value.trim(), limite: 200 });
  if (!est) return;
  clear(lista);
  if (!res.ok) return lista.append(vazio(msgErro(res, "Erro ao listar produtos.")));
  if (!res.data.itens.length) {
    const filtrado = Boolean(cat.value || sub.value || busca.value.trim());
    return lista.append(vazio(filtrado ? "Nenhum produto encontrado com esses filtros." : "Nenhum produto cadastrado."));
  }
  for (const p of res.data.itens) {
    const ativo = est.selecionado?.id === p.id;
    lista.append(
      h(
        "button",
        { class: "pg-catalogo-item", type: "button", role: "option", dataset: { prodId: String(p.id) }, "aria-selected": ativo ? "true" : "false",
          onClick: () => {
            est.selecionado = { id: p.id, nome: p.nome };
            est.existente.rotuloSel.textContent = `Selecionado: ${p.nome} (estoque atual: ${p.quantidade})`;
            carregarExistentes();
          } },
        h("span", {}, p.nome),
        h("span", { class: "tabular-nums pg-catalogo-muted" }, `${p.quantidade} un`)
      )
    );
  }
}

// ---------------------------------------------------------------- produto novo
function painelNovo() {
  const o = est.opcoes;
  const extras = new Set(o.campos_extras);
  const f = {
    nome: entrada({ id: "pg-add-nome", placeholder: "Nome do produto", required: true }),
    barras: entrada({ id: "pg-add-barras", placeholder: "Escaneie aqui..." }),
    lote: entrada({ id: "pg-add-lote", placeholder: "Lote, IMEI, SIF..." }),
    qtd: entrada({ id: "pg-add-nqtd", [NUM]: "numeric", placeholder: "0" }),
    cat: selecao(o.categorias, o.categorias[0] || "", { id: "pg-add-ncat" }),
    min: entrada({ id: "pg-add-min", [NUM]: "numeric", value: String(o.estoque_minimo_padrao) }),
    compra: dinheiro({ id: "pg-add-compra" }),
    venda: dinheiro({ id: "pg-add-venda" }),
    sub: selecao([["", "(nenhuma)"]], "", { id: "pg-add-nsub" }),
    tam: selecao([["", "(nenhum)"]], "", { id: "pg-add-tam" }),
    subsub: selecao([["", "(nenhuma)"]], "", { id: "pg-add-subsub" }),
    horas: entrada({ id: "pg-add-horas", [NUM]: "decimal", value: "0" }),
    vhora: dinheiro({ id: "pg-add-vhora", value: "0,00" }),
    margem: entrada({ id: "pg-add-margem", [NUM]: "decimal", value: "20" }),
    risco: entrada({ id: "pg-add-risco", [NUM]: "decimal", value: "10" }),
  };
  est.form = f;
  const erro = alerta();
  const lucro = h("p", { class: "tabular-nums pg-catalogo-lucro", "aria-live": "polite", id: "pg-add-lucro" });
  const blocos = [];

  const atualizarLucro = debounce(async () => {
    const c = lerDinheiro(f.compra);
    const v = lerDinheiro(f.venda);
    if (c === null || v === null) return (lucro.textContent = "");
    const res = await call("produto_calcular_margem", c || "0", v || "0", f.qtd.value.trim() || "0");
    lucro.textContent = res.ok ? res.data.texto : "";
  }, 250);
  [f.compra, f.venda, f.qtd].forEach((i) => i.addEventListener("input", atualizarLucro));

  f.cat.addEventListener("change", async () => {
    f.sub.replaceChildren(h("option", { value: "" }, "(nenhuma)"));
    f.tam.replaceChildren(h("option", { value: "" }, "(nenhum)"));
    f.subsub.replaceChildren(h("option", { value: "" }, "(nenhuma)"));
    const r = await call("produto_subcategorias", f.cat.value);
    if (r.ok) r.data.subcategorias.forEach((s) => f.sub.append(h("option", { value: s }, s)));
  });
  f.sub.addEventListener("change", async () => {
    f.tam.replaceChildren(h("option", { value: "" }, "(nenhum)"));
    f.subsub.replaceChildren(h("option", { value: "" }, "(nenhuma)"));
    if (!f.sub.value) return;
    const r = await call("produto_sub_opcoes", f.cat.value, f.sub.value);
    if (!r.ok) return;
    r.data.tamanhos.forEach((s) => f.tam.append(h("option", { value: s }, s)));
    r.data.sub_subcategorias.forEach((s) => f.subsub.append(h("option", { value: s }, s)));
  });

  blocos.push(
    h("div", { class: "card-title" }, "Informações básicas"),
    h("div", { class: "grid-2" }, campo("Nome *", f.nome), campo("Código de barras", f.barras), campo("Lote / Nº série", f.lote), campo("Quantidade *", f.qtd), campo("Categoria *", f.cat), campo("Estoque mínimo", f.min), campo("Preço de compra (R$)", f.compra), campo("Preço de venda (R$) *", f.venda)),
    lucro,
    h("div", { class: "grid-3" }, campo("Subcategoria", f.sub), campo("Tamanho", f.tam), campo("Sub-subcategoria", f.subsub))
  );

  if (extras.has("tipo_produto")) {
    f.tipo = selecao(o.tipos_produto, "produto", { id: "pg-add-tipo" });
    blocos.push(campo("Tipo de produto", f.tipo));
  }
  if (extras.has("sob_encomenda")) {
    f.encomenda = selecao(["Não", "Sim"], "Não", { id: "pg-add-enc" });
    blocos.push(campo("Sob encomenda", f.encomenda));
  }
  if (extras.has("unidade")) {
    f.unidade = selecao(o.unidades, "un", { id: "pg-add-un" });
    f.precoPeso = dinheiro({ id: "pg-add-pp" });
    blocos.push(h("div", { class: "grid-2" }, campo("Unidade de medida", f.unidade), campo(o.nicho === "padaria_acougue" ? "Preço por Kg (R$)" : "Preço por Unid/Kg (R$)", f.precoPeso)));
  }
  if (extras.has("tamanhos_pmgg")) {
    f.pmgg = ["p", "m", "g", "gg"].map((k) => [k, entrada({ id: `pg-add-e${k}`, [NUM]: "numeric", placeholder: "0" })]);
    blocos.push(h("div", { class: "card-title" }, "Estoque por tamanho"), h("div", { class: "pg-catalogo-grid4" }, f.pmgg.map(([k, i]) => campo(k.toUpperCase(), i))));
  }
  if (extras.has("variacoes")) blocos.push(blocoVariacoes());

  // Imagem
  const rotuloImg = h("span", { class: "page-sub", id: "pg-add-img-nome" }, "Nenhuma imagem selecionada.");
  blocos.push(
    h("div", { class: "pg-catalogo-linha" }, h("button", { class: "btn", type: "button", id: "pg-add-img", onClick: async () => {
      const a = await escolherArquivo(["imagem"]);
      if (a) {
        est.arquivo = a;
        rotuloImg.textContent = a.nome;
      }
    } }, icone("imagem", 18), "Selecionar imagem"), rotuloImg)
  );

  blocos.push(blocoPrecificacao(f, erro));

  const btn = h("button", { class: "btn btn-primary btn-lg btn-block", type: "submit", id: "pg-add-confirmar" }, "Confirmar cadastro");
  const form = h("form", { class: "card glass-content stack", novalidate: true, "aria-label": "Novo produto" }, blocos, erro, btn);
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    mostrar(erro, "");
    const dados = {
      nome: f.nome.value, codigo_barras: f.barras.value, lote_serie: f.lote.value, quantidade: f.qtd.value.trim(),
      categoria: f.cat.value, estoque_minimo: f.min.value.trim(), preco_compra: lerDinheiro(f.compra) ?? "x",
      preco_venda: lerDinheiro(f.venda) ?? "x", subcategoria: f.sub.value, tamanho: f.tam.value, sub_subcategoria: f.subsub.value,
      horas_trabalho: f.horas.value.trim(), valor_hora: lerDinheiro(f.vhora) ?? "x", margem_pct: f.margem.value.trim(), risco_pct: f.risco.value.trim(),
    };
    if (f.tipo) dados.tipo_produto = f.tipo.value;
    if (f.encomenda) dados.sob_encomenda = f.encomenda.value === "Sim";
    if (f.unidade) {
      dados.unidade_medida = f.unidade.value;
      dados.preco_por_peso = lerDinheiro(f.precoPeso) ?? "x";
    }
    if (f.pmgg) f.pmgg.forEach(([k, i]) => (dados[`estoque_${k}`] = i.value.trim() || "0"));
    if (extras.has("variacoes")) dados.variacoes = est.variacoes.map((v) => ({ tipo: v.tipo, tamanho: v.tam.value.trim(), quantidade: v.qtd.value.trim() || "0" }));
    btn.disabled = true;
    const res = await call("produto_criar", dados, est.arquivo?.id || null);
    btn.disabled = false;
    if (!res.ok) return mostrar(erro, msgErro(res));
    toast(res.data.mensagem, "success");
    limparNovo(form);
  });
  return form;
}

function limparNovo(form) {
  form.reset();
  est.arquivo = null;
  est.variacoes = [];
  est.raiz.querySelector("#pg-add-img-nome").textContent = "Nenhuma imagem selecionada.";
  est.raiz.querySelector("#pg-add-lucro").textContent = "";
  est.reiniciarVariacoes?.();  // volta às linhas iniciais (sapato 26, calça 34)
  est.form.nome.focus();
}

function blocoVariacoes() {
  const lista = h("div", { class: "stack", id: "pg-add-var-lista" });
  const adicionar = (tipo, padrao = "") => {
    const v = { tipo, tam: entrada({ placeholder: tipo === "sapato" ? "Nº" : "Tam", value: padrao, "aria-label": `Tamanho (${tipo})` }), qtd: entrada({ [NUM]: "numeric", placeholder: "Qtd", "aria-label": `Quantidade (${tipo})` }) };
    est.variacoes.push(v);
    const linha = h("div", { class: "pg-catalogo-linha" }, h("span", { class: "badge" }, tipo === "sapato" ? "Sapato" : "Calça"), v.tam, v.qtd,
      h("button", { class: "btn btn-ghost btn-icon", type: "button", "aria-label": "Remover variação", onClick: () => {
        est.variacoes = est.variacoes.filter((x) => x !== v);
        linha.remove();
      } }, icone("x", 16)));
    lista.append(linha);
  };
  // Como no legado: uma linha inicial de cada tipo (sapato Nº 26, calça Nº 34, qtd 0) e "+ Tamanho" repete o padrão.
  const iniciar = () => {
    est.variacoes = [];
    lista.replaceChildren();
    adicionar("sapato", "26");
    adicionar("calca", "34");
  };
  est.reiniciarVariacoes = iniciar;
  iniciar();
  return h("div", { class: "stack" }, h("div", { class: "card-title" }, "Variações numéricas (sapatos e calças)"), lista,
    h("div", { class: "row-end" }, h("button", { class: "btn", type: "button", onClick: () => adicionar("sapato", "26") }, "+ Tamanho (sapato)"), h("button", { class: "btn", type: "button", onClick: () => adicionar("calca", "34") }, "+ Tamanho (calça)")));
}

function blocoPrecificacao(f, erro) {
  const btn = h("button", { class: "btn", type: "button", id: "pg-add-ia" }, "Calcular recomendação (IA)");
  btn.addEventListener("click", async () => {
    mostrar(erro, "");
    const custo = lerDinheiro(f.compra);
    const vhora = lerDinheiro(f.vhora);
    btn.disabled = true;
    const res = await call("produto_sugerir_preco", { custo_material: custo ?? "x", horas_trabalho: f.horas.value.trim(), valor_hora: vhora ?? "x", margem_pct: f.margem.value.trim(), risco_pct: f.risco.value.trim() });
    btn.disabled = false;
    if (!res.ok) return mostrar(erro, msgErro(res));
    f.venda.value = fmtNum(res.data.preco_sugerido);
    f.venda.dispatchEvent(new Event("input"));
    mostrarCalculo(res.data);
  });
  return h("div", { class: "stack" }, h("div", { class: "card-title" }, "Precificação inteligente"),
    h("div", { class: "grid-2" }, campo("Horas de trabalho", f.horas), campo("Valor da hora (R$)", f.vhora), campo("Margem de lucro (%)", f.margem), campo("Risco (%)", f.risco)), btn);
}

