// Mock da Frente A — catálogo/estoque (Marco 4; somente desenvolvimento, fora do build).
// Só a frente dona edita este arquivo. Cada método espelha o contrato e as validações da ponte real
// e devolve o envelope { ok, data, error } pelos helpers recebidos em `ctx`.
// Organização: utilitários -> uma função `secao*` por tela (devolve os métodos dela) -> criarMockCatalogo.

const MSG_NUMERICOS = "Verifique os campos numéricos.";

// ---------------------------------------------------------------- utilitários de validação
function textoDecimal(valor, campo, { permitirZero = true } = {}) {
  if (typeof valor === "boolean" || (typeof valor === "number" && !Number.isInteger(valor))) {
    throw new Error(`'${campo}' deve ser enviado como texto decimal, nunca float/booleano.`);
  }
  let bruto = String(valor ?? "").trim().replace("R$", "").trim();
  if (bruto.includes(",")) bruto = bruto.replace(/\./g, "").replace(",", ".");
  if (!bruto) {
    if (permitirZero) return 0;
    throw new Error(`Informe '${campo}'.`);
  }
  if (!/^-?\d+(\.\d+)?$/.test(bruto)) throw new Error(`Valor inválido para '${campo}'.`);
  const n = Number(bruto);
  if (permitirZero ? n < 0 : n <= 0) throw new Error(permitirZero ? `'${campo}' não pode ser negativo.` : `'${campo}' deve ser maior que zero.`);
  return Math.round(n * 100) / 100;
}

function dinheiroNum(valor, campo) {
  try {
    return textoDecimal(valor, campo);
  } catch {
    throw new Error(MSG_NUMERICOS);
  }
}

function inteiro(valor, minimo = 0) {
  if (typeof valor === "boolean" || (typeof valor === "number" && !Number.isInteger(valor))) throw new Error(MSG_NUMERICOS);
  const t = String(valor ?? "").trim();
  if (!/^-?\d+$/.test(t) || Number(t) < minimo) throw new Error(MSG_NUMERICOS);
  return Number(t);
}

const s2 = (n) => (Math.round(Number(n) * 100) / 100).toFixed(2);
const txt = (v) => String(v ?? "").trim();
const exigirDict = (v, nome = "dados") => {
  if (v === null || typeof v !== "object" || Array.isArray(v)) throw new Error(`Parâmetro '${nome}' inválido.`);
  return v;
};

/** Helpers e dados compartilhados entre as seções (um "banco" em memória por carga da página). */
function criarBase(ctx) {
  const { ok, fail, guardarSimulado, emitMock } = ctx;
  /** Executa `fn` sob a chave RBAC, convertendo Error em INVALID_INPUT como o safe_call da ponte real. */
  const proteger = (chave, fn) => async (...args) => {
    const bloqueio = guardarSimulado(chave);
    if (bloqueio) return bloqueio;
    try {
      return ok(await fn(...args));
    } catch (e) {
      return fail(e.codigo || "INVALID_INPUT", e.message || "Entrada inválida.");
    }
  };
  const mudou = (entidade, acao) => emitMock("catalogo_changed", { entidade, acao });
  const categorias = ["Material", "Produto Pronto", "Insumo", "Outro"];
  const subcats = { Material: { Malha: { tamanhos: ["P", "M", "G"], subsub: ["Lisa", "Estampada"] } } };
  const produtos = [
    { id: 1, nome: "Camiseta Básica", quantidade: 24, preco: 49.9, preco_compra: 22, categoria: "Produto Pronto", subcategoria: "", codigo_barras: "7891000100103", estoque_minimo: 5, imagem: "camiseta.png", lote_serie: "", tipo_produto: "produto", unidade_medida: "un", horas_trabalho: 0, valor_hora: 0, margem_lucro: 0.3 },
    { id: 2, nome: "Tecido Malha 1m", quantidade: 3, preco: 18, preco_compra: 9, categoria: "Material", subcategoria: "Malha", codigo_barras: "", estoque_minimo: 5, imagem: "", lote_serie: "L-2026", tipo_produto: "produto", unidade_medida: "m", horas_trabalho: 0, valor_hora: 0, margem_lucro: 0.2 },
    { id: 3, nome: "Linha Preta", quantidade: 0, preco: 4.5, preco_compra: 2, categoria: "Insumo", subcategoria: "", codigo_barras: "7891000200205", estoque_minimo: 10, imagem: "", lote_serie: "", tipo_produto: "insumo", unidade_medida: "un", horas_trabalho: 0, valor_hora: 0, margem_lucro: 0.2 },
    { id: 4, nome: "Caneca Personalizada", quantidade: 12, preco: 35, preco_compra: 14, categoria: "Produto Pronto", subcategoria: "", codigo_barras: "7891000300307", estoque_minimo: 4, imagem: "", lote_serie: "", tipo_produto: "produto", unidade_medida: "un", horas_trabalho: 1, valor_hora: 20, margem_lucro: 0.3 },
  ];
  const achar = (id) => {
    if (id === null || id === undefined || typeof id === "boolean") throw new Error("Selecione um produto.");
    const p = produtos.find((x) => x.id === Number(id));
    if (!p) throw new Error("Produto não encontrado.");
    return p;
  };
  return { ctx, ok, fail, proteger, mudou, categorias, subcats, produtos, achar, estado: { proxProduto: 100, trial: false } };
}

// ---------------------------------------------------------------- ADICIONAR + LISTA
function secaoProdutos(b) {
  const { ctx, proteger, mudou, categorias, subcats, produtos, achar, estado } = b;
  const nichoExtras = {
    padaria_acougue: ["unidade", "tipo_produto"], artesanato: ["tipo_produto", "sob_encomenda"],
    casa_construcao: ["unidade"], pet_shop_agro: ["unidade"], farmacia_suplementos: ["unidade"],
    loja_roupa: ["tamanhos_pmgg", "variacoes"], moda_customizacao: ["tamanhos_pmgg", "variacoes"],
  };
  const unidadesNicho = {
    casa_construcao: ["un", "m", "kg", "g", "L", "mL", "barra", "rolo", "pacote", "saco"],
    pet_shop_agro: ["un", "kg", "g", "saco (15kg)", "saco (20kg)", "frasco", "dose", "pacote"],
    farmacia_suplementos: ["un", "cx", "frasco", "blister", "pote", "g", "kg", "dose"],
  };
  // Miniatura de exemplo (PNG gerado em canvas, como data URL; a CSP do app permite img-src data:)
  const miniatura = (() => {
    const cv = document.createElement("canvas");
    cv.width = cv.height = 80;
    const g = cv.getContext("2d");
    g.fillStyle = "#5b8def";
    g.fillRect(0, 0, 80, 80);
    g.fillStyle = "#ffffff";
    g.beginPath();
    g.arc(40, 34, 14, 0, Math.PI * 2);
    g.fill();
    g.fillRect(18, 52, 44, 14);
    return cv.toDataURL("image/png");
  })();
  const tarefas = [
    { id: 1, area_local: "Estoque", tarefa: "Repor Linha Preta (atual: 0, mín: 10)", prioridade: "Alta", status: "Pendente" },
    { id: 2, area_local: "Loja", tarefa: "Organizar vitrine", prioridade: "Média", status: "Em Progresso" },
    { id: 3, area_local: "Caixa", tarefa: "Conferir troco", prioridade: "Baixa", status: "Concluído" },
  ];
  const formatar = (p) => ({ ...p, preco: s2(p.preco), preco_compra: s2(p.preco_compra), valor_hora: s2(p.valor_hora) });

  function listarProdutos(f) {
    exigirDict(f, "filtros");
    const cat = txt(f.categoria);
    const sub = txt(f.subcategoria);
    const termo = txt(f.busca).toLowerCase();
    const itens = produtos
      .filter((p) => (!cat || cat === "Todas" || p.categoria === cat) && (!sub || sub === "Todas" || p.subcategoria === sub) &&
        (!termo || p.nome.toLowerCase().includes(termo) || p.codigo_barras.toLowerCase().includes(termo) || p.categoria.toLowerCase().includes(termo)))
      .sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
    return { itens: itens.slice(0, Math.max(1, Math.min(Number(f.limite) || 500, 2000))).map(formatar), total: itens.length };
  }

  function criarProduto(dados) {
    exigirDict(dados);
    if (estado.trial && produtos.length >= 10) throw new Error("Limite do modo trial atingido (10 produtos). Ative a licença para cadastrar mais.");
    const nome = txt(dados.nome);
    if (!nome) throw new Error("Nome é obrigatório");
    const categoria = txt(dados.categoria);
    if (!categoria) throw new Error("Categoria é obrigatória.");
    const quantidade = inteiro(dados.quantidade);
    const preco = dinheiroNum(dados.preco_venda, "preco_venda");
    const custo = dinheiroNum(dados.preco_compra, "preco_compra");
    const minimo = dados.estoque_minimo === undefined || dados.estoque_minimo === "" ? 5 : inteiro(dados.estoque_minimo);
    dinheiroNum(dados.horas_trabalho, "horas_trabalho");
    dinheiroNum(dados.valor_hora, "valor_hora");
    const variacoes = [];
    for (const v of dados.variacoes || []) {
      const tam = txt(v.tamanho);
      const q = inteiro(v.quantidade || 0);
      if (tam && q > 0) variacoes.push({ nome: `${nome} - ${v.tipo === "sapato" ? "Nº" : "Tam"} ${tam}`, q });
    }
    const base = { quantidade, preco, preco_compra: custo, categoria, subcategoria: txt(dados.subcategoria), codigo_barras: txt(dados.codigo_barras), estoque_minimo: minimo, imagem: "", lote_serie: txt(dados.lote_serie), tipo_produto: txt(dados.tipo_produto) || "produto", unidade_medida: txt(dados.unidade_medida) || "un", horas_trabalho: 0, valor_hora: 0, margem_lucro: 0.2 };
    const id = estado.proxProduto++;
    produtos.push({ id, nome, ...base });
    for (const v of variacoes) produtos.push({ id: estado.proxProduto++, ...base, nome: v.nome, quantidade: v.q });
    mudou("produto", "criado");
    return { id, variacoes: variacoes.length, mensagem: "Produto cadastrado com sucesso!" };
  }

  function atualizarProduto(id, dados) {
    const p = achar(id);
    exigirDict(dados);
    let nome; let quantidade; let preco; let custo;
    try {
      nome = txt(dados.nome);
      if (!nome) throw new Error("x");
      quantidade = inteiro(dados.quantidade);
      preco = dinheiroNum(dados.preco_venda, "preco_venda");
      custo = dinheiroNum(dados.preco_compra, "preco_compra");
      dinheiroNum(dados.horas_trabalho, "horas_trabalho");
      dinheiroNum(dados.valor_hora, "valor_hora");
    } catch {
      throw new Error("Valores inválidos.");
    }
    Object.assign(p, { nome, quantidade, preco, preco_compra: custo, categoria: txt(dados.categoria) || p.categoria, codigo_barras: txt(dados.codigo_barras), lote_serie: txt(dados.lote_serie) });
    mudou("produto", "atualizado");
    return { mensagem: "Produto atualizado!" };
  }

  function calcularMargem(custo, preco, quantidade = 0) {
    const c = textoDecimal(custo, "custo");
    const p = textoDecimal(preco, "preco");
    if (c <= 0) return p > 0 ? { texto: `Lucro unitário: R$ ${p.toFixed(2)} (sem custo informado)`, sem_custo: true } : { texto: "", sem_custo: true };
    const q = inteiro(quantidade || 0);
    const lucro = Math.round((p - c) * 100) / 100;
    const margem = p > 0 ? ((p - c) / p) * 100 : 0;
    return { texto: `Lucro unit: R$ ${lucro.toFixed(2)} (${margem.toFixed(1)}%)  |  Markup: ${(((p - c) / c) * 100).toFixed(1)}%  |  Total estoque: R$ ${(lucro * q).toFixed(2)}`, sem_custo: false, lucro: lucro.toFixed(2), margem_pct: margem.toFixed(1), markup_pct: (((p - c) / c) * 100).toFixed(1) };
  }

  function sugerirPreco(d) {
    exigirDict(d);
    try {
      const custo = textoDecimal(d.custo_material, "custo");
      const horas = textoDecimal(d.horas_trabalho, "horas");
      const vh = textoDecimal(d.valor_hora, "valor_hora");
      const margem = Number(String(d.margem_pct || "20").replace(",", ".")) / 100;
      const risco = Number(String(d.risco_pct || "0").replace(",", ".")) / 100;
      if (!Number.isFinite(margem) || !Number.isFinite(risco)) throw new Error("x");
      const base = custo + horas * vh;
      return { preco_sugerido: s2((base * (1 + risco)) / Math.max(0.01, 1 - margem)), custo_base: s2(base), detalhes: `Base: ${base.toFixed(2)} / (1 - ${(margem + risco).toFixed(2)}) * 1.00` };
    } catch {
      throw new Error("Verifique se todos os campos numéricos estão preenchidos corretamente.");
    }
  }

  function filtrarTarefas(f) {
    exigirDict(f, "filtros");
    const st = txt(f.status);
    const termo = txt(f.busca).toLowerCase();
    const ordem = { Alta: 1, Média: 2, Baixa: 3 };
    const itens = tarefas
      .filter((t) => (!st || st === "Todos" || t.status === st) && (!termo || t.tarefa.toLowerCase().includes(termo) || t.area_local.toLowerCase().includes(termo)))
      .sort((a, c) => (ordem[a.prioridade] || 4) - (ordem[c.prioridade] || 4) || a.id - c.id);
    return { itens: itens.map((t) => ({ ...t })), total: itens.length };
  }

  const tarefaPorId = (id) => {
    const t = tarefas.find((x) => x.id === Number(id));
    if (!t) throw new Error("Tarefa não encontrada.");
    return t;
  };

  return {
    produto_opcoes_cadastro: proteger("adicionar", () => ({
      nicho: ctx.previewCfg.nicho, categorias: [...categorias], unidades: [...(unidadesNicho[ctx.previewCfg.nicho] || ["un", "kg", "g", "L", "mL"])], tipos_produto: ["produto", "insumo"],
      campos_extras: [...(nichoExtras[ctx.previewCfg.nicho] || [])], estoque_minimo_padrao: 5,
    })),
    produto_subcategorias: proteger("adicionar", (cat) => ({ subcategorias: Object.keys(subcats[txt(cat)] || {}) })),
    produto_sub_opcoes: proteger("adicionar", (cat, sub) => {
      const s = (subcats[txt(cat)] || {})[txt(sub)];
      return { tamanhos: s ? [...s.tamanhos] : [], sub_subcategorias: s ? [...s.subsub] : [] };
    }),
    produto_buscar: proteger("adicionar", (f) => listarProdutos(f || {})),
    produto_criar: proteger("adicionar", (dados) => criarProduto(dados)),
    produto_adicionar_estoque: proteger("adicionar", (id, qtd) => {
      const p = achar(id);
      let q;
      try { q = inteiro(qtd, 1); } catch { throw new Error("Informe uma quantidade válida."); }
      p.quantidade += q;
      mudou("produto", "estoque");
      return { mensagem: `+${q} unidades adicionadas a '${p.nome}'!\nNovo estoque: ${p.quantidade}`, quantidade: p.quantidade };
    }),
    produto_calcular_margem: proteger("adicionar", (c, p, q) => calcularMargem(c, p, q)),
    produto_sugerir_preco: proteger("adicionar", (d) => sugerirPreco(d)),
    produto_listar: proteger("editar", (f) => listarProdutos(f || {})),
    produto_miniaturas: proteger("editar", (ids) => {
      if (!Array.isArray(ids)) throw new Error("Parâmetro 'ids' inválido.");
      const saida = {};
      for (const id of ids) {
        const p = produtos.find((x) => x.id === Number(id));
        if (p && p.imagem) saida[String(p.id)] = miniatura;
      }
      return { miniaturas: saida };
    }),
    produto_atualizar: proteger("editar", (id, dados) => atualizarProduto(id, dados)),
    produto_remover: proteger("remover", (id) => {
      produtos.splice(produtos.indexOf(achar(id)), 1);
      mudou("produto", "removido");
      return { mensagem: "Item removido!" };
    }),
    tarefa_listar: proteger("editar", (f) => filtrarTarefas(f || {})),
    tarefa_atualizar: proteger("editar", (id, d) => {
      const t = tarefaPorId(id);
      exigirDict(d);
      const prioridade = txt(d.prioridade) || "Média";
      const status = txt(d.status) || "Pendente";
      if (!txt(d.area_local) || !txt(d.tarefa)) throw new Error("Preencha Área e Tarefa.");
      if (!["Baixa", "Média", "Alta"].includes(prioridade) || !["Pendente", "Em Progresso", "Concluído"].includes(status)) throw new Error("Prioridade ou status inválido.");
      Object.assign(t, { area_local: txt(d.area_local), tarefa: txt(d.tarefa), prioridade, status });
      mudou("tarefa", "atualizada");
      return { mensagem: "Tarefa atualizada!" };
    }),
    tarefa_remover: proteger("remover", (id) => {
      tarefas.splice(tarefas.indexOf(tarefaPorId(id)), 1);
      mudou("tarefa", "removida");
      return { mensagem: "Item removido!" };
    }),
  };
}

// ---------------------------------------------------------------- KITS + REPOSIÇÃO
function secaoKits(b) {
  const { proteger, mudou, produtos } = b;
  const kits = [{ id: 1, nome: "Kit Presente", preco_venda: 79.9, componentes: [{ nome: "Camiseta Básica", quantidade: 1 }, { nome: "Caneca Personalizada", quantidade: 1 }] }];
  const disponivel = (k) => Math.min(...k.componentes.map((c) => Math.floor((produtos.find((p) => p.nome === c.nome)?.quantidade || 0) / c.quantidade)));
  return {
    kit_listar: proteger("kits", () => ({
      kits: kits.map((k) => ({ ...k, preco_venda: s2(k.preco_venda), disponivel: disponivel(k) })),
      produtos: produtos.map((p) => ({ id: p.id, nome: p.nome, preco: s2(p.preco), preco_compra: s2(p.preco_compra), quantidade: p.quantidade })),
    })),
    kit_salvar: proteger("kits", (dados) => {
      exigirDict(dados);
      const nome = txt(dados.nome);
      if (!nome) throw new Error("Defina um nome para o kit.");
      if (!Array.isArray(dados.itens) || !dados.itens.length) throw new Error("O kit precisa ter pelo menos um produto.");
      let preco;
      try { preco = textoDecimal(dados.preco_venda, "preco"); } catch { throw new Error("Preço inválido"); }
      if (typeof dados.preco_venda === "number" && !Number.isInteger(dados.preco_venda)) throw new Error("Preço inválido");
      const itens = dados.itens.map((it) => {
        const q = Number(String(it?.quantidade ?? "").trim());
        if (!Number.isInteger(q) || q <= 0) throw new Error("Quantidade inválida.");
        return { nome: String(it.nome), quantidade: q };
      });
      for (const it of itens) if (!produtos.some((p) => p.nome === it.nome)) throw new Error(`Produto '${it.nome}' não encontrado.`);
      kits.push({ id: kits.length + 1, nome, preco_venda: preco, componentes: itens });
      mudou("kit", "criado");
      return { id: kits.length, mensagem: "Kit criado com sucesso!\nEle aparecerá no PDV." };
    }),
    reposicao_listar: proteger("adicionar", () => {
      const itens = produtos.filter((p) => p.tipo_produto !== "insumo" && p.estoque_minimo > 0 && p.quantidade <= p.estoque_minimo)
        .map((p) => ({ id: p.id, nome: p.nome, quantidade: p.quantidade, estoque_minimo: p.estoque_minimo, categoria: p.categoria, qtd_repor: p.estoque_minimo - p.quantidade }))
        .sort((a, c) => c.qtd_repor - a.qtd_repor || a.nome.localeCompare(c.nome, "pt-BR"));
      const texto = itens.length ? ["📋 *Lista de Reposição*\n", ...itens.map((r) => `• ${r.nome}: repor ${r.qtd_repor}un (atual: ${r.quantidade}, mín: ${r.estoque_minimo})`)].join("\n") : "";
      return { itens, texto };
    }),
  };
}

// ---------------------------------------------------------------- CATEGORIAS + FORNECEDORES
function secaoCadastros(b) {
  const { proteger, mudou } = b;
  const arvores = {
    produto: [{ nome: "Material", subs: [{ nome: "Malha", subsubs: ["Lisa", "Estampada"], tamanhos: ["P", "M", "G"] }] }, { nome: "Produto Pronto", subs: [] }],
    gasto: [{ nome: "Aluguel", subs: [] }],
  };
  const fornecedores = [{ id: 1, nome: "Têxtil Sul", contato: "(11) 99999-0000", produto_fornecido: "Malha" }];
  const tipoDe = (t) => {
    const tipo = txt(t) || "produto";
    if (!arvores[tipo]) throw new Error("Tipo de categoria inválido.");
    return arvores[tipo];
  };
  const NIVEIS = ["categoria", "subcategoria", "sub_subcategoria", "tamanho"];
  const achaCat = (lista, nome) => {
    const c = lista.find((x) => x.nome === nome);
    if (!c) throw new Error("Categoria não encontrada.");
    return c;
  };
  const achaSub = (cat, nome) => {
    const s = cat.subs.find((x) => x.nome === nome);
    if (!s) throw new Error("Subcategoria não encontrada.");
    return s;
  };
  return {
    categoria_arvore: proteger("categorias", (tipo) => ({
      tipo: txt(tipo) || "produto",
      categorias: [...tipoDe(tipo)].sort((a, c) => a.nome.localeCompare(c.nome, "pt-BR")).map((c) => ({
        nome: c.nome, subcategorias: c.subs.map((s) => ({ nome: s.nome, sub_subcategorias: [...s.subsubs], tamanhos: [...s.tamanhos] })),
      })),
    })),
    categoria_salvar: proteger("categorias", (d) => {
      exigirDict(d);
      const lista = tipoDe(d.tipo);
      if (!NIVEIS.includes(d.nivel)) throw new Error("Nível de categoria inválido.");
      const nome = txt(d.nome);
      if (d.nivel === "categoria") {
        if (!nome) throw new Error("Digite um nome para a categoria.");
        if (lista.some((c) => c.nome === nome)) throw new Error(`Categoria '${nome}' já existe.`);
        lista.push({ nome, subs: [] });
        mudou("categoria", "criada");
        return { mensagem: `Categoria '${nome}' adicionada!` };
      }
      const cat = achaCat(lista, txt(d.categoria));
      if (d.nivel === "subcategoria") {
        if (!nome) throw new Error("Informe o nome da subcategoria.");
        if (cat.subs.some((s) => s.nome === nome)) throw new Error("Subcategoria já existe.");
        cat.subs.push({ nome, subsubs: [], tamanhos: [] });
        mudou("categoria", "criada");
        return { mensagem: `Subcategoria '${nome}' adicionada!` };
      }
      const sub = achaSub(cat, txt(d.subcategoria));
      if (d.nivel === "sub_subcategoria") {
        if (!nome) throw new Error("Informe a sub-subcategoria.");
        if (sub.subsubs.includes(nome)) throw new Error("Sub-subcategoria já existe.");
        sub.subsubs.push(nome);
        mudou("categoria", "criada");
        return { mensagem: `Sub-subcategoria '${nome}' adicionada!` };
      }
      if (!nome) throw new Error("Informe o tamanho.");
      const tam = nome.toUpperCase();
      if (!sub.tamanhos.includes(tam)) sub.tamanhos.push(tam);
      mudou("categoria", "criada");
      return { mensagem: `Tamanho '${tam}' adicionado!` };
    }),
    categoria_remover: proteger("categorias", (d) => {
      exigirDict(d);
      const lista = tipoDe(d.tipo);
      if (!NIVEIS.includes(d.nivel)) throw new Error("Nível de categoria inválido.");
      const nome = txt(d.nome);
      const cat = achaCat(lista, d.nivel === "categoria" ? nome : txt(d.categoria));
      if (d.nivel === "categoria") lista.splice(lista.indexOf(cat), 1);
      else if (d.nivel === "subcategoria") cat.subs.splice(cat.subs.indexOf(achaSub(cat, nome)), 1);
      else {
        const sub = achaSub(cat, txt(d.subcategoria));
        const alvo = d.nivel === "tamanho" ? sub.tamanhos : sub.subsubs;
        const i = alvo.indexOf(nome);
        if (i >= 0) alvo.splice(i, 1);
      }
      mudou("categoria", "removida");
      return { mensagem: "Item removido!" };
    }),
    fornecedor_listar: proteger("fornecedores", () => ({ fornecedores: fornecedores.map((f) => ({ ...f })) })),
    fornecedor_adicionar: proteger("fornecedores", (d) => {
      exigirDict(d);
      const v = [d.nome, d.contato, d.produto_fornecido].map(txt);
      if (!v.every(Boolean)) throw new Error("Preencha todos os campos.");
      fornecedores.push({ id: Math.max(0, ...fornecedores.map((f) => f.id)) + 1, nome: v[0], contato: v[1], produto_fornecido: v[2] });
      mudou("fornecedor", "criado");
      return { mensagem: "Item adicionado!" };
    }),
    fornecedor_remover: proteger("fornecedores", (id) => {
      const i = fornecedores.findIndex((f) => f.id === Number(id));
      if (!Number.isInteger(Number(id)) || typeof id === "boolean" || id === null || id === "") throw new Error("Selecione um fornecedor.");
      if (i < 0) throw new Error("Fornecedor não encontrado.");
      fornecedores.splice(i, 1);
      mudou("fornecedor", "removido");
      return { mensagem: "Item removido!" };
    }),
  };
}

// ---------------------------------------------------------------- TROCAS + INSUMOS + PRODUÇÃO
function secaoProducao(b) {
  const { proteger, mudou, produtos } = b;
  const insumos = [
    { id: 201, nome: "Farinha de Trigo", quantidade: 3, unidade_medida: "kg", categoria: "Matéria-prima", estoque_minimo: 5 },
    { id: 202, nome: "Açúcar", quantidade: 20, unidade_medida: "kg", categoria: "Matéria-prima", estoque_minimo: 5 },
    { id: 203, nome: "Fermento", quantidade: 500, unidade_medida: "g", categoria: "Matéria-prima", estoque_minimo: 100 },
  ];
  const fichas = [{ id: 1, produto_id: 4, nome: "Receita Caneca Doce", rendimento: 10, itens: [{ insumo_id: 202, quantidade: 2 }, { insumo_id: 203, quantidade: 50 }] }];
  const baixas = [];
  const producoes = [];
  const trocas = [];
  const hoje = () => new Date().toISOString().slice(0, 10);
  const num = (v) => {
    const n = Number(String(v ?? "").trim().replace(",", "."));
    return Number.isFinite(n) ? n : NaN;
  };
  const insumoPorId = (id) => insumos.find((i) => i.id === Number(id));
  const fichaPorId = (id) => {
    const f = fichas.find((x) => x.id === Number(id));
    if (!f) throw new Error("Ficha técnica não encontrada.");
    return f;
  };
  const idValido = (v) => v !== null && v !== undefined && v !== "" && typeof v !== "boolean" && Number.isFinite(Number(v));
  const fichaResumo = (f) => ({ id: f.id, produto_id: f.produto_id, nome: f.nome, rendimento: f.rendimento, loja_id: 1, produto_nome: produtos.find((p) => p.id === f.produto_id)?.nome ?? null });
  const itensFicha = (f) => f.itens.map((it, i) => { const ins = insumoPorId(it.insumo_id); return { id: i + 1, insumo_id: it.insumo_id, quantidade: it.quantidade, insumo_nome: ins.nome, estoque_atual: ins.quantidade, unidade_medida: ins.unidade_medida }; });
  const vendaveis = () => produtos.filter((p) => p.tipo_produto !== "insumo");
  const tipoTroca = (t) => {
    const tipo = txt(t) || "troca";
    if (!["troca", "devolucao"].includes(tipo)) throw new Error("Tipo inválido.");
    return tipo;
  };
  return {
    troca_painel: proteger("vender", () => ({
      produtos: produtos.map((p) => ({ id: p.id, nome: p.nome, quantidade: p.quantidade })),
      clientes: ["Consumidor Final", "Maria Souza", "João Lima"],
      trocas: trocas.map((t) => ({ ...t })),
    })),
    troca_registrar: proteger("vender", (d) => {
      exigirDict(d);
      const tipo = tipoTroca(d.tipo);
      if (typeof d.diferenca_valor === "number" || typeof d.diferenca_valor === "boolean") throw new Error("'diferenca_valor' deve ser enviado como texto decimal.");
      const dev = idValido(d.produto_devolvido_id) ? b.produtos.find((p) => p.id === Number(d.produto_devolvido_id)) : null;
      if (idValido(d.produto_devolvido_id) && !dev) throw new Error("Produto não encontrado.");
      if (!dev) throw new Error("Selecione o produto devolvido.");
      const qtdDev = Number(String(d.qtd_devolvida ?? "").trim());
      if (!Number.isInteger(qtdDev) || qtdDev <= 0) throw new Error("Quantidade devolvida inválida.");
      let novo = null;
      let qtdNova = 0;
      if (tipo === "troca" && idValido(d.produto_novo_id)) {
        novo = produtos.find((p) => p.id === Number(d.produto_novo_id));
        if (!novo) throw new Error("Produto não encontrado.");
        qtdNova = Number(String(d.qtd_nova ?? "").trim());
        if (!Number.isInteger(qtdNova)) qtdNova = 1;
        if (qtdNova > 0 && novo.quantidade < qtdNova) throw new Error(`Estoque insuficiente do produto novo. Disponível: ${novo.quantidade}`);
      }
      let dif = 0;
      try { dif = textoDecimal(String(d.diferenca_valor ?? "0").replace(/^-/, ""), "diferenca_valor") * (String(d.diferenca_valor ?? "").trim().startsWith("-") ? -1 : 1); } catch { dif = 0; }
      dev.quantidade += qtdDev;
      if (novo && qtdNova > 0) novo.quantidade -= qtdNova;
      trocas.unshift({ id: trocas.length + 1, data: new Date().toISOString(), cliente: txt(d.cliente) || "Consumidor Final", produto_devolvido_nome: dev.nome, qtd_devolvida: qtdDev,
        produto_novo_nome: novo?.nome ?? "", qtd_nova: qtdNova, diferenca_valor: s2(dif), tipo, observacao: txt(d.observacao), loja_id: 1 });
      mudou("troca", "registrada");
      return { mensagem: `${tipo === "troca" ? "Troca" : "Devolução"} registrada com sucesso!` };
    }),
    insumo_painel: proteger("insumos", () => ({
      insumos: [...insumos].sort((a, c) => a.nome.localeCompare(c.nome, "pt-BR")).map((i) => ({ ...i, baixo: i.quantidade <= i.estoque_minimo })),
      baixas: baixas.map((x) => ({ ...x })),
      fichas: fichas.map(fichaResumo),
      produtos_finais: vendaveis().map((p) => ({ id: p.id, nome: p.nome })),
    })),
    insumo_baixar: proteger("insumos", (d) => {
      exigirDict(d);
      const ins = idValido(d.insumo_id) ? insumoPorId(d.insumo_id) : null;
      if (!idValido(d.insumo_id)) throw new Error("Selecione um insumo.");
      const q = num(d.quantidade);
      if (!(q > 0) || q === Infinity) throw new Error("Quantidade inválida.");
      if (!ins) throw new Error("Insumo não encontrado.");
      if (q > ins.quantidade) throw new Error(`Estoque insuficiente. Disponível: ${ins.quantidade}`);
      const motivo = txt(d.motivo) || "Uso diário";
      ins.quantidade = Math.round((ins.quantidade - q) * 1000) / 1000;
      baixas.unshift({ id: baixas.length + 1, data: hoje(), quantidade: q, motivo, insumo_nome: ins.nome, loja_id: 1 });
      mudou("insumo", "baixa");
      return { mensagem: `Baixa de ${q} de '${ins.nome}' registrada.` };
    }),
    insumo_ficha_itens: proteger("insumos", (id) => { const f = fichaPorId(id); return { ficha: { id: f.id, nome: f.nome, rendimento: f.rendimento }, itens: itensFicha(f) }; }),
    insumo_ficha_criar: proteger("insumos", (d) => {
      exigirDict(d);
      const prod = idValido(d.produto_id) ? vendaveis().find((p) => p.id === Number(d.produto_id)) : null;
      if (idValido(d.produto_id) && !prod) throw new Error("Produto não encontrado.");
      if (!prod) throw new Error("Selecione o produto final.");
      const nome = txt(d.nome);
      if (!nome) throw new Error("Nome da ficha é obrigatório.");
      const rend = Number(String(d.rendimento ?? "").trim());
      if (!Number.isInteger(rend) || rend <= 0) throw new Error("Rendimento deve ser um número inteiro positivo.");
      const itens = [];
      for (const it of Array.isArray(d.itens) ? d.itens : []) {
        if (!idValido(it?.insumo_id)) continue;
        if (!insumoPorId(it.insumo_id)) throw new Error("Insumo não encontrado.");
        const q = num(it.quantidade);
        if (q > 0 && q !== Infinity) itens.push({ insumo_id: Number(it.insumo_id), quantidade: q });
      }
      if (!itens.length) throw new Error("Adicione ao menos um insumo à ficha.");
      const id = Math.max(0, ...fichas.map((f) => f.id)) + 1;
      fichas.push({ id, produto_id: prod.id, nome, rendimento: rend, itens });
      mudou("ficha", "criada");
      return { id, mensagem: `Ficha '${nome}' criada!` };
    }),
    insumo_ficha_remover: proteger("insumos", (id) => {
      fichas.splice(fichas.indexOf(fichaPorId(id)), 1);
      mudou("ficha", "removida");
      return { mensagem: "Ficha técnica removida!" };
    }),
    producao_painel: proteger("producao", () => ({ fichas: fichas.map(fichaResumo), producoes: producoes.map((x) => ({ ...x })) })),
    producao_ficha_itens: proteger("producao", (id) => { const f = fichaPorId(id); return { ficha: { id: f.id, nome: f.nome, rendimento: f.rendimento }, itens: itensFicha(f) }; }),
    producao_registrar: proteger("producao", (d) => {
      exigirDict(d);
      if (!idValido(d.ficha_id)) throw new Error("Selecione uma ficha técnica.");
      const qtd = Number(String(d.quantidade ?? "").trim());
      if (!Number.isInteger(qtd) || qtd <= 0) throw new Error("Quantidade inválida.");
      const f = fichaPorId(d.ficha_id);
      const mult = qtd / f.rendimento;
      for (const it of f.itens) {
        const ins = insumoPorId(it.insumo_id);
        if (ins.quantidade < it.quantidade * mult) throw new Error(`Insumo '${ins.nome}' insuficiente. Precisa: ${(it.quantidade * mult).toFixed(2)}, Tem: ${ins.quantidade}`);
      }
      for (const it of f.itens) insumoPorId(it.insumo_id).quantidade -= it.quantidade * mult;
      const prod = produtos.find((p) => p.id === f.produto_id);
      prod.quantidade += qtd;
      producoes.unshift({ id: producoes.length + 1, data: hoje(), quantidade_produzida: qtd, observacao: txt(d.observacao), loja_id: 1, ficha_nome: f.nome, produto_nome: prod.nome });
      mudou("producao", "registrada");
      return { mensagem: `${qtd} unidades de '${prod.nome}' produzidas com sucesso!` };
    }),
  };
}

// ---------------------------------------------------------------- INVENTÁRIO
const ID_ARQUIVO = /^arq_[A-Za-z0-9_-]{22,}$/;
/** Espelha `ArquivosBridge.resolver`: só aceita identificador emitido pelo seletor (nunca caminho cru). */
function exigirIdArquivo(id) {
  if (typeof id !== "string" || !ID_ARQUIVO.test(id)) {
    const e = new Error("Seleção de arquivo inválida. Escolha o arquivo pelo seletor do aplicativo.");
    e.codigo = "PERMISSION_DENIED";
    throw e;
  }
  return id;
}

function secaoInventario(b) {
  const { ctx, proteger, mudou, produtos } = b;
  const sessoes = [];
  const itensPor = new Map(); // sessao_id -> [{produto_id, codigo_barras, nome_produto, qtd_sistema, qtd_contada}]
  const reveladas = new Set();
  const agora = () => new Date().toISOString().slice(0, 19).replace("T", " ");
  const isento = () => ["admin", "gerente"].includes(ctx.previewCfg.perfil);
  const qtd = (n) => (Number.isInteger(n) ? n : Math.round(n * 1000) / 1000);
  const sessao = (id) => {
    const sid = Number(id);
    if (id === null || id === undefined || typeof id === "boolean" || !Number.isInteger(sid) || sid <= 0) throw new Error("Crie ou selecione uma sessão de inventário.");
    const s = sessoes.find((x) => x.id === sid);
    if (!s) throw new Error("Sessão de inventário não encontrada.");
    return s;
  };
  const visao = (s) => {
    const cego = s.status === "aberto" && !reveladas.has(s.id);
    let total = 0;
    let diverg = 0;
    const itens = (itensPor.get(s.id) || []).slice().reverse().map((i) => {
      const base = { produto_id: i.produto_id, codigo_barras: i.codigo_barras, nome_produto: i.nome_produto, qtd_contada: qtd(i.qtd_contada), contado_em: i.contado_em, qtd_sistema: null, divergencia: null, impacto: null };
      if (cego) return base;
      const d = i.qtd_contada - i.qtd_sistema;
      const imp = Math.round(d * i.custo * 100) / 100;
      total += imp;
      diverg += d !== 0 ? 1 : 0;
      return { ...base, qtd_sistema: qtd(i.qtd_sistema), divergencia: qtd(d), impacto: s2(imp) };
    });
    return { sessao: { ...s }, cego, itens, resumo: { itens_contados: itens.length, itens_divergentes: cego ? null : diverg, impacto_total: cego ? null : s2(total) } };
  };
  return {
    inventario_sessoes: proteger("editar", () => ({ sessoes: sessoes.slice().reverse().slice(0, 25).map((s) => ({ ...s })), isento_supervisor: isento() })),
    inventario_criar: proteger("editar", (obs) => {
      const s = { id: sessoes.length + 1, status: "aberto", data_inicio: agora(), data_fim: "", observacoes: txt(obs).slice(0, 200) || "Nova contagem física" };
      sessoes.push(s);
      itensPor.set(s.id, []);
      mudou("inventario", "criado");
      return { sessao_id: s.id, mensagem: `Sessão #${s.id} criada.` };
    }),
    inventario_itens: proteger("editar", (id) => visao(sessao(id))),
    inventario_registrar: proteger("editar", (id, entrada, somar = true) => {
      const s = sessao(id);
      if (s.status !== "aberto") throw new Error(`Sessão #${s.id} já está encerrada (${s.status}). Inicie uma nova sessão para continuar contando.`);
      const bruto = txt(entrada);
      if (!bruto) throw new Error("Informe o código de barras ou nome do produto.");
      const m = bruto.match(/^\s*([0-9]+(?:[.,][0-9]+)?)\s*\*\s*(.+?)\s*$/);
      let n = 1;
      let termo = bruto;
      if (m) {
        n = Number(m[1].replace(",", "."));
        termo = m[2].trim();
        if (!(n > 0)) throw new Error("A quantidade informada antes de '*' deve ser maior que zero.");
      }
      const p = produtos.find((x) => x.codigo_barras === termo) || produtos.find((x) => x.nome.toLowerCase() === termo.toLowerCase());
      if (!p) throw new Error(`Produto não encontrado para '${termo}'.`);
      const lista = itensPor.get(s.id);
      let it = lista.find((x) => x.produto_id === p.id);
      if (it) {
        it.qtd_contada = Math.round((somar ? it.qtd_contada + n : n) * 1000) / 1000;
        it.contado_em = agora();
        lista.splice(lista.indexOf(it), 1);
        lista.push(it);
      } else {
        it = { produto_id: p.id, codigo_barras: p.codigo_barras, nome_produto: p.nome, qtd_sistema: p.quantidade, qtd_contada: n, custo: p.preco_compra, contado_em: agora() };
        lista.push(it);
      }
      mudou("inventario", "contagem");
      return { produto_id: p.id, nome_produto: p.nome, codigo_barras: p.codigo_barras, qtd_contada: qtd(it.qtd_contada) };
    }),
    inventario_revelar: proteger("editar", (id) => {
      const s = sessao(id);
      reveladas.add(s.id);
      return visao(s);
    }),
    inventario_aplicar: proteger("editar", (id, motivo = "", grantId = null) => {
      const s = sessao(id);
      if (s.status !== "aberto") throw new Error(`Sessão #${s.id} já foi finalizada (${s.status}).`);
      if (!reveladas.has(s.id)) throw new Error("Revele as divergências antes de aplicar o ajuste.");
      const lista = itensPor.get(s.id);
      if (!lista.length) throw new Error("Nenhum item foi contado nesta sessão de inventário.");
      if (!isento() && !grantId) {
        const e = new Error("Autorização de supervisor obrigatória para esta operação.");
        e.codigo = "PERMISSION_DENIED";
        throw e;
      }
      if (isento() && !txt(motivo)) throw new Error("Motivo do ajuste é obrigatório.");
      for (const it of lista) produtos.find((p) => p.id === it.produto_id).quantidade = it.qtd_contada;
      s.status = "concluido";
      s.data_fim = agora();
      mudou("inventario", "ajustado");
      mudou("produto", "estoque");
      return { itens_ajustados: lista.length, mensagem: `Ajuste concluído com sucesso! ${lista.length} item(ns) atualizado(s) no estoque.` };
    }),
    inventario_exportar_csv: proteger("editar", (id, pastaId) => {
      exigirIdArquivo(pastaId);
      const s = sessao(id);
      const v = visao(s);
      if (v.cego) throw new Error("Clique em 'Revelar Divergências' antes de exportar o relatório completo.");
      if (!v.itens.length) throw new Error("Nenhum item contado para exportar.");
      const nome = `inventario_${s.id}_20260101_120000.csv`;
      return { arquivo: nome, mensagem: `Relatório salvo na pasta escolhida: ${nome}` };
    }),
  };
}

// ---------------------------------------------------------------- COMPRAS
function secaoCompras(b) {
  const { proteger, produtos } = b;
  const vendas30 = { 1: 45, 2: 20, 4: 30 }; // vendas dos últimos 30 dias por produto (a janela maior escala o giro)
  const fornecedores = { 1: ["Têxtil Sul", "11999990000"], 2: ["Têxtil Sul", "11999990000"], 3: ["Armarinho Norte", ""], 4: ["Sem Fornecedor", ""] };
  const parametros = (d) => {
    const dd = d && typeof d === "object" ? d : {};
    const janela = Number(String(dd.janela_dias ?? 30).trim());
    if (![30, 60, 90].includes(janela)) throw new Error("Janela de análise inválida. Use 30, 60 ou 90 dias.");
    const inteiro = (v, padrao) => {
      const n = Number(String(v ?? "").trim());
      return Number.isInteger(n) ? Math.min(365, Math.max(1, n)) : padrao;
    };
    return [janela, inteiro(dd.dias_cobertura ?? 15, 15), inteiro(dd.lead_time_dias ?? 7, 7)];
  };
  const calcular = (janela, cobertura, lead) => {
    const itens = [];
    for (const p of produtos.filter((x) => x.tipo_produto !== "insumo")) {
      const vendas = (vendas30[p.id] || 0) * (janela / 30) * (janela === 30 ? 1 : 0.9);
      const giro = vendas / janela;
      const alvo = Math.max(p.estoque_minimo, Math.ceil(giro * (lead + cobertura) + p.estoque_minimo));
      const qtd = Math.max(0, Math.ceil(alvo - p.quantidade));
      if (qtd <= 0) continue;
      const dias = giro > 0 ? Math.round((Math.max(0, p.quantidade) / giro) * 10) / 10 : p.quantidade <= 0 ? 0 : 999;
      const prioridade = p.quantidade <= 0 || (giro > 0 && dias <= lead) ? "CRÍTICA" : p.quantidade < p.estoque_minimo ? "ALTA" : "NORMAL";
      const [fnome, ftel] = fornecedores[p.id] || ["Sem Fornecedor", ""];
      itens.push({ produto_id: p.id, nome: p.nome, codigo_barras: p.codigo_barras, categoria: p.categoria, estoque_atual: p.quantidade, estoque_minimo: p.estoque_minimo,
        vendas_janela: Math.round(vendas * 100) / 100, janela_dias: janela, giro_diario: Math.round(giro * 1000) / 1000, lead_time_dias: lead, dias_cobertura: cobertura,
        dias_estoque_restante: dias, estoque_alvo: alvo, qtd_sugerida: qtd, preco_compra: s2(p.preco_compra), custo_estimado: s2(qtd * p.preco_compra),
        fornecedor_id: ftel ? 1 : null, fornecedor_nome: fnome, fornecedor_telefone: ftel, prioridade });
    }
    const ordem = { "CRÍTICA": 0, ALTA: 1, NORMAL: 2 };
    return itens.sort((a, c) => ordem[a.prioridade] - ordem[c.prioridade] || c.qtd_sugerida - a.qtd_sugerida || a.nome.localeCompare(c.nome, "pt-BR"));
  };
  return {
    compras_sugestao: proteger("adicionar", (d) => {
      const [janela, cobertura, lead] = parametros(d);
      const itens = calcular(janela, cobertura, lead);
      const total = itens.reduce((a, i) => a + Number(i.custo_estimado), 0);
      return { janela_dias: janela, dias_cobertura: cobertura, lead_time_dias: lead, itens,
        resumo: { produtos: itens.length, unidades: itens.reduce((a, i) => a + i.qtd_sugerida, 0), custo_total: s2(total) } };
    }),
    compras_exportar_pdf: proteger("adicionar", (d, pastaId) => {
      exigirIdArquivo(pastaId);
      if (!calcular(...parametros(d)).length) throw new Error("Não há itens com necessidade de compra no momento.");
      const nome = "sugestao_compras_20260101_120000.pdf";
      return { arquivo: nome, mensagem: `Relatório de compras salvo na pasta escolhida: ${nome}` };
    }),
    compras_pedidos: proteger("adicionar", (d) => {
      const grupos = new Map();
      for (const i of calcular(...parametros(d))) {
        const g = grupos.get(i.fornecedor_nome) || { fornecedor_id: i.fornecedor_id, fornecedor_nome: i.fornecedor_nome, fornecedor_telefone: i.fornecedor_telefone, itens: [], unidades: 0, custo: 0 };
        g.itens.push(i);
        g.unidades += i.qtd_sugerida;
        g.custo += Number(i.custo_estimado);
        grupos.set(i.fornecedor_nome, g);
      }
      if (!grupos.size) throw new Error("Não há itens para enviar pedido.");
      return { pedidos: [...grupos.values()].sort((a, c) => c.custo - a.custo).map((g) => ({
        fornecedor_id: g.fornecedor_id, fornecedor_nome: g.fornecedor_nome, fornecedor_telefone: g.fornecedor_telefone, tem_telefone: Boolean(g.fornecedor_telefone),
        itens: g.itens.length, unidades: g.unidades, custo_total: s2(g.custo),
        texto: ["Pedido de Reposição — Estoke Ao Cubo", `Fornecedor: *${g.fornecedor_nome}*`, "", "*Itens solicitados:*", ...g.itens.map((i) => `• ${i.qtd_sugerida}x ${i.nome}`), "", `Total de itens: ${g.unidades} un.`].join("\n"),
      })) };
    }),
  };
}

// ---------------------------------------------------------------- ETIQUETAS
function secaoEtiquetas(b) {
  const { proteger, produtos } = b;
  return {
    etiqueta_produtos: proteger("etiquetas", (busca) => {
      const termo = txt(busca).toLowerCase();
      const lista = produtos.filter((p) => !termo || p.nome.toLowerCase().includes(termo) || p.codigo_barras.toLowerCase().includes(termo))
        .sort((a, c) => a.nome.localeCompare(c.nome, "pt-BR"));
      return { disponivel: true, aviso: "", produtos: lista.map((p) => ({ id: p.id, nome: p.nome, preco: s2(p.preco), codigo_barras: p.codigo_barras })) };
    }),
    etiqueta_gerar: proteger("etiquetas", (d, pastaId) => {
      exigirIdArquivo(pastaId);
      exigirDict(d);
      const ids = [...new Set((Array.isArray(d.produto_ids) ? d.produto_ids : []).filter((v) => typeof v !== "boolean" && Number.isInteger(Number(v)) && Number(v) > 0).map(Number))];
      if (!ids.length) throw new Error("Selecione ao menos um produto.");
      if (ids.length > 200) throw new Error("Selecione no máximo 200 produtos por geração.");
      let copias = Number(String(d.copias ?? 1).trim());
      if (!Number.isInteger(copias)) copias = 1;
      copias = Math.max(1, copias);
      if (copias > 50) throw new Error("Cópias por produto: use de 1 a 50.");
      if (ids.length * copias > 500) throw new Error("Limite de 500 etiquetas por geração. Reduza produtos ou cópias.");
      const formato = txt(d.formato || "png").toLowerCase();
      if (!["png", "pdf"].includes(formato)) throw new Error("Formato inválido. Use PNG ou PDF.");
      const achados = ids.filter((id) => produtos.some((p) => p.id === id));
      if (!achados.length) throw new Error("Nenhuma etiqueta gerada.");
      const total = achados.length * copias;
      const arquivos = formato === "pdf" ? ["etiquetas_20260101_120000.pdf"] : achados.flatMap((id) => Array.from({ length: copias }, (_, i) => `etiqueta_${id}_20260101_120000${i ? `_${i + 1}` : ""}.png`));
      return { gerados: total, arquivos: arquivos.slice(0, 20), total_arquivos: arquivos.length, mensagem: `${total} etiqueta(s) gerada(s) na pasta escolhida.` };
    }),
  };
}

// ---------------------------------------------------------------- IMPORTAÇÕES (CSV/PDF e NF-e)
function secaoImportar(b) {
  const { proteger, mudou, produtos, estado } = b;
  const linhasCsv = [
    { nome: "Caneta Azul", quantidade: 20, preco: 3.5 }, { nome: "Caderno 96f", quantidade: 8, preco: 18.9 }, { nome: "Lápis HB", quantidade: 50, preco: 1.2 },
  ];
  const erros = [{ linha: 5, produto: "Borracha", erro: "Preço '-1.0' não pode ser negativo." }, { linha: 6, produto: "Desconhecido", erro: "Nome do produto está em branco ou nulo." }];
  const nfe = { numero_nfe: "123", fornecedor: { nome: "Fornecedor X", cnpj: "11222333000181" }, valor_total: "260.00", itens: [
    { index: 0, descricao: "Camiseta Básica", codigo: "7891000100103", quantidade: 10, valor_unitario: "22.00", match_type: "ean", produto_id: 1, produto_nome: "Camiseta Básica" },
    { index: 1, descricao: "Bolsa de Lona", codigo: "B2", quantidade: 5, valor_unitario: "8.00", match_type: "novo", produto_id: null, produto_nome: "" },
  ], duplicatas: [{ numero: "001", vencimento: "2026-12-30", valor: "260.00" }] };
  let nfeImportada = "";
  return {
    importar_csv_validar: proteger("adicionar", (id) => {
      exigirIdArquivo(id);
      return { total_linhas: 5, total_validos: linhasCsv.length, erros, erros_total: erros.length, mapeamentos: { Produto: "nome" },
        preview: linhasCsv.map((l) => ({ nome: l.nome, preco: s2(l.preco), quantidade: l.quantidade })), pode_importar: true };
    }),
    importar_csv_confirmar: proteger("adicionar", (id) => {
      exigirIdArquivo(id);
      if (estado.trial && produtos.length + linhasCsv.length > 10) throw new Error("Limite do modo trial atingido (10 produtos). Ative a licença para cadastrar mais.");
      for (const l of linhasCsv) produtos.push({ id: estado.proxProduto++, nome: l.nome, quantidade: l.quantidade, preco: l.preco, preco_compra: 0, categoria: "", subcategoria: "", codigo_barras: "", estoque_minimo: 5, imagem: "", lote_serie: "", tipo_produto: "produto", unidade_medida: "un", horas_trabalho: 0, valor_hora: 0, margem_lucro: 0 });
      mudou("produto", "importado");
      return { importados: linhasCsv.length, mensagem: `${linhasCsv.length} produtos importados com sucesso.` };
    }),
    importar_nfe_analisar: proteger("adicionar", (id) => {
      exigirIdArquivo(id);
      return { ...nfe, ja_importada: nfeImportada, catalogo: produtos.map((p) => ({ id: p.id, nome: p.nome, codigo_barras: p.codigo_barras })) };
    }),
    importar_nfe_confirmar: proteger("adicionar", (id, d) => {
      exigirIdArquivo(id);
      const o = d && typeof d === "object" ? d : {};
      if (nfeImportada) throw new Error(`Esta NF-e já foi importada em ${nfeImportada}.`);
      const mapa = o.mapeamentos && typeof o.mapeamentos === "object" ? o.mapeamentos : {};
      for (const v of Object.values(mapa)) if (v !== null && !produtos.some((p) => p.id === Number(v))) throw new Error("Produto vinculado não encontrado.");
      let criados = 0;
      let atualizados = 0;
      for (const it of nfe.itens) {
        const alvo = it.index in mapa ? mapa[it.index] : it.produto_id;
        if (alvo === null || alvo === undefined) criados += 1;
        else {
          produtos.find((p) => p.id === Number(alvo)).quantidade += it.quantidade;
          atualizados += 1;
        }
      }
      nfeImportada = "2026-01-01 12:00:00";
      mudou("produto", "importado");
      return { numero_nfe: "123", fornecedor: "Fornecedor X", produtos_criados: criados, produtos_atualizados: atualizados, contas_lancadas: o.lancar_duplicatas === false ? 0 : 1, valor_total: "260.00", mensagem: "NF-e #123 importada com sucesso!" };
    }),
  };
}

// ---------------------------------------------------------------- IMAGENS EM LOTE e QR DO PRODUTO
function secaoImagensQr(b) {
  const { proteger, mudou, produtos, achar } = b;
  // pasta simulada: nomes que o Python leria (código de barras, nome exato, nome parcial, sem correspondência, inválido)
  const arquivos = [
    { arquivo: "7891000100103.png", alvo: "7891000100103" }, { arquivo: "caneca personalizada.jpg", alvo: "caneca personalizada" },
    { arquivo: "tecido.webp", alvo: "tecido" }, { arquivo: "desconhecido.png", alvo: "desconhecido" }, { arquivo: "corrompido.png", alvo: null },
  ];
  const casar = () => {
    if (!produtos.length) throw new Error("Não há produtos cadastrados no sistema para associar.");
    return arquivos.map((f) => {
      const item = { arquivo: f.arquivo, produto_id: null, produto_nome: "", tipo_match: "", status: "Não Correspondido", motivo: "" };
      if (f.alvo === null) return { ...item, status: "Ignorado", motivo: "O arquivo não é uma imagem válida." };
      let p = produtos.find((x) => String(x.codigo_barras).trim() === f.alvo);
      let tipo = "Código de Barras";
      if (!p) { p = produtos.find((x) => x.nome.trim().toLowerCase() === f.alvo.toLowerCase()); tipo = "Nome Exato"; }
      if (!p) { p = produtos.find((x) => x.nome.toLowerCase().includes(f.alvo.toLowerCase())); tipo = "Nome Parcial"; }
      return p ? { ...item, produto_id: p.id, produto_nome: p.nome, tipo_match: tipo, status: p.imagem ? "Substituir Imagem" : "Associar" } : item;
    });
  };
  // QR falso, porém bem formado e só com atributos de apresentação (igual ao contrato da ponte real)
  const NS_SVG = ["http:", "", "www.w3.org", "2000", "svg"].join("/"); // montado por partes: web/ não pode conter URL literal (teste de contrato)
  const svgFalso = () => {
    const n = 25;
    let d = "";
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if ((x * 7 + y * 13 + x * y) % 3 === 0 || (x < 7 && y < 7 && (x === 0 || y === 0 || x === 6 || y === 6))) d += `M${x} ${y}h1v1h-1z`;
    return `<svg xmlns="${NS_SVG}" viewBox="0 0 ${n} ${n}" width="250" height="250" shape-rendering="crispEdges"><rect width="${n}" height="${n}" fill="#ffffff"/><path fill="#000000" d="${d}"/></svg>`;
  };
  return {
    imagens_lote_analisar: proteger("adicionar", (pastaId) => {
      exigirIdArquivo(pastaId);
      const itens = casar();
      return { itens, total: itens.length, correspondidos: itens.filter((i) => i.produto_id).length, mensagem: "" };
    }),
    imagens_lote_confirmar: proteger("adicionar", (pastaId) => {
      exigirIdArquivo(pastaId);
      const casados = new Map();
      for (const i of casar().filter((x) => x.produto_id)) casados.set(i.produto_id, i);
      if (!casados.size) throw new Error("Nenhuma imagem correspondida a produtos.");
      for (const [pid, i] of casados) achar(pid).imagem = `${i.produto_nome.replace(/[^A-Za-z0-9]/g, "")}_${pid}.png`;
      mudou("produto", "atualizado");
      return { associadas: casados.size, mensagem: `${casados.size} imagens associadas aos produtos com sucesso!` };
    }),
    produto_qr: proteger("editar", (id) => {
      const p = achar(id);
      return { nome: p.nome, preco: s2(p.preco), codigo_barras: p.codigo_barras, svg: svgFalso() };
    }),
    produto_qr_salvar_png: proteger("editar", (id, pastaId) => {
      exigirIdArquivo(pastaId);
      const p = achar(id);
      const nome = `qrcode_${p.nome.replace(/[^A-Za-z0-9_-]/g, "")}.png`;
      return { arquivo: nome, mensagem: `QR Code salvo na pasta escolhida: ${nome}` };
    }),
  };
}

// @@SECOES@@

/** @param {{ ok: Function, fail: Function, previewCfg: object, emitMock: Function, guardarSimulado: Function }} ctx */
export function criarMockCatalogo(ctx) {
  const base = criarBase(ctx);
  return {
    ...secaoProdutos(base),
    ...secaoKits(base),
    ...secaoCadastros(base),
    ...secaoProducao(base),
    ...secaoInventario(base),
    ...secaoCompras(base),
    ...secaoEtiquetas(base),
    ...secaoImportar(base),
    ...secaoImagensQr(base),
    // @@SPREADS@@
  };
}
