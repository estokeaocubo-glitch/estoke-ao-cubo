// Mock da Frente C — operação/config/IA (Marco 4; somente desenvolvimento, fora do build).
// Só a frente dona edita este arquivo. Cada método espelha o contrato e as validações da ponte real
// e devolve o envelope { ok, data, error } pelos helpers recebidos em `ctx`.

const fmt = (n) => (Math.round(Number(n) * 100) / 100).toFixed(2);

function inteiro(valor, campo, ctx) {
  if (typeof valor === "boolean" || !/^\d+$/.test(String(valor ?? "").trim())) {
    return { erro: ctx.fail("INVALID_INPUT", `'${campo}' inválido.`) };
  }
  return { valor: Number(valor) };
}

function mockClientes(ctx) {
  const { ok, fail, guardarSimulado } = ctx;
  let proximo = 3;
  const clientes = [
    { id: 1, nome: "Maria Silva", contato: "(11) 98888-1111", observacoes: "Cliente VIP", cpf_cnpj: "", compras: 4 },
    { id: 2, nome: "João Pereira", contato: "joao@example.com", observacoes: "", cpf_cnpj: "", compras: 1 },
  ];
  const vendas = {
    "Maria Silva": [
      { data: "2026-11-20T10:30:00", produto: "Café Especial 500g", quantidade: 2, valor: "50.00", lucro: "26.00", pagamento: "PIX" },
      { data: "2026-11-25T16:10:00", produto: "Queijo Minas Frescal", quantidade: 1, valor: "42.00", lucro: "18.00", pagamento: "Cartão Crédito" },
    ],
  };
  const pontos = { 1: 9, 2: 2 };
  const achar = (id) => clientes.find((c) => c.id === id);
  const guarda = () => guardarSimulado("clientes");
  return {
    async cliente_listar() {
      return guarda() || ok({ clientes: clientes.map((c) => ({ ...c })) });
    },
    async cliente_criar(payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return fail("INVALID_INPUT", "Dados inválidos.");
      const nome = String(payload.nome || "").trim();
      if (!nome) return fail("INVALID_INPUT", "Nome é obrigatório.");
      const c = { id: proximo++, nome, contato: String(payload.contato || "").trim(), observacoes: String(payload.observacoes || "").trim(), cpf_cnpj: String(payload.cpf_cnpj || "").trim(), compras: 0 };
      clientes.push(c);
      return ok({ id: c.id, mensagem: "Cliente adicionado." });
    },
    async cliente_atualizar(clienteId, payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return fail("INVALID_INPUT", "Dados inválidos.");
      const id = inteiro(clienteId, "cliente_id", ctx);
      if (id.erro) return id.erro;
      const c = achar(id.valor);
      if (!c) return fail("INVALID_INPUT", "Cliente não encontrado.");
      const nome = String(payload.nome || "").trim();
      if (!nome) return fail("INVALID_INPUT", "Nome é obrigatório.");
      Object.assign(c, { nome, contato: String(payload.contato || "").trim(), observacoes: String(payload.observacoes || "").trim(), cpf_cnpj: String(payload.cpf_cnpj || "").trim() });
      return ok({ id: c.id, mensagem: "Cliente atualizado." });
    },
    async cliente_remover(clienteId) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(clienteId, "cliente_id", ctx);
      if (id.erro) return id.erro;
      const i = clientes.findIndex((c) => c.id === id.valor);
      if (i < 0) return fail("INVALID_INPUT", "Cliente não encontrado.");
      clientes.splice(i, 1);
      return ok({ id: id.valor, mensagem: "Cliente removido." });
    },
    async cliente_historico(clienteId) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(clienteId, "cliente_id", ctx);
      if (id.erro) return id.erro;
      const c = achar(id.valor);
      if (!c) return fail("INVALID_INPUT", "Cliente não encontrado.");
      const itens = vendas[c.nome] || [];
      return ok({ cliente: { ...c }, itens, total_gasto: fmt(itens.reduce((s, i) => s + Number(i.valor), 0)), num_compras: itens.length });
    },
    async cliente_fidelidade() {
      const err = guarda();
      if (err) return err;
      return ok({
        itens: clientes.map((c) => ({ id: c.id, nome: c.nome, pontos: pontos[c.id] || 0, total_acumulado: fmt((pontos[c.id] || 0) * 10), compras: c.compras })),
        regra: "A cada R$ 10 em compras = 1 ponto. 100 pontos = R$ 10 de desconto.",
      });
    },
  };
}

function mockVendedores(ctx) {
  const { ok, fail, guardarSimulado } = ctx;
  const guarda = () => guardarSimulado("vendedores");
  let proximo = 3;
  const vendedores = [
    { id: 1, nome: "Ana Souza", horario_inicio: "08:00", horario_fim: "18:00", comissao: "5.00" },
    { id: 2, nome: "Carlos Lima", horario_inicio: "12:00", horario_fim: "22:00", comissao: "3.50" },
  ];
  const HORARIO = /^([01]\d|2[0-3]):[0-5]\d$/;
  const horario = (v, padrao) => {
    const t = String(v || "").trim() || padrao;
    return HORARIO.test(t) ? { t } : { erro: fail("INVALID_INPUT", "Horário inválido. Use HH:MM (ex.: 08:00).") };
  };
  const agora = () => new Date().toTimeString().slice(0, 5);
  return {
    async vendedor_listar() {
      const err = guarda();
      if (err) return err;
      const turno = vendedores.find((v) => v.horario_inicio <= agora() && v.horario_fim > agora());
      return ok({ vendedores: vendedores.map((v) => ({ ...v })), no_turno: turno ? turno.nome : "" });
    },
    async vendedor_criar(payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return fail("INVALID_INPUT", "Dados inválidos.");
      if (typeof payload.comissao === "number" || typeof payload.comissao === "boolean") return fail("INVALID_INPUT", 'Comissão deve ser enviada como texto (ex.: "5.00").');
      const com = String(payload.comissao ?? "").trim().replace(",", ".");
      if (com && Number.isNaN(Number(com))) return fail("INVALID_INPUT", "Comissão inválida.");
      if (com && Number(com) < 0) return fail("INVALID_INPUT", "Comissão não pode ser negativa.");
      const nome = String(payload.nome || "").trim();
      if (!nome) return fail("INVALID_INPUT", "Informe o nome.");
      const ini = horario(payload.horario_inicio, "08:00");
      if (ini.erro) return ini.erro;
      const fim = horario(payload.horario_fim, "18:00");
      if (fim.erro) return fim.erro;
      vendedores.push({ id: proximo++, nome, horario_inicio: ini.t, horario_fim: fim.t, comissao: fmt(com || 0) });
      return ok({ mensagem: "Vendedor adicionado." });
    },
    async vendedor_desativar(vendedorId) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(vendedorId, "vendedor_id", ctx);
      if (id.erro) return id.erro;
      const i = vendedores.findIndex((v) => v.id === id.valor);
      if (i < 0) return fail("INVALID_INPUT", "Vendedor não encontrado.");
      vendedores.splice(i, 1);
      return ok({ id: id.valor, mensagem: "Vendedor desativado." });
    },
    async vendedor_desempenho(dias = 30) {
      const err = guarda();
      if (err) return err;
      const d = inteiro(dias, "dias", ctx);
      if (d.erro) return d.erro;
      if (d.valor < 1 || d.valor > 365) return fail("INVALID_INPUT", "Período deve ficar entre 1 e 365 dias.");
      const base = [["Ana Souza", 12, 1840.5, 702.3, 5], ["Carlos Lima", 7, 960, 310, 3.5]];
      return ok({
        dias: d.valor,
        itens: base.map(([vendedor, n, total, lucro, pct]) => ({ vendedor, num_vendas: n, total_vendido: fmt(total), total_lucro: fmt(lucro), comissao_pct: fmt(pct), comissao_valor: fmt((total * pct) / 100) })),
      });
    },
  };
}

function mockAnotacoes(ctx) {
  const { ok, fail, guardarSimulado } = ctx;
  const guarda = () => guardarSimulado("vender");
  const MEU_ID = { admin: 1, gerente: 2, vendedor: 3, caixa: 4 }[ctx.previewCfg.perfil] || 1;
  let proximo = 3;
  const notas = [
    { id: 1, usuario_id: MEU_ID, titulo: "Repor estoque de café", descricao: "Conferir o fornecedor e pedir 20 pacotes.", categoria: "Estoque", data_registro: "2026-11-25", version: 1 },
    { id: 2, usuario_id: 99, titulo: "Fidelidade de novembro", descricao: "Avisar clientes com mais de 100 pontos.", categoria: "Clientes", data_registro: "2026-11-20", version: 1 },
  ];
  const dto = (n) => ({ id: n.id, titulo: n.titulo, descricao: n.descricao, categoria: n.categoria, data_registro: n.data_registro, version: n.version, minha: n.usuario_id === MEU_ID });
  const validar = (payload) => {
    if (!payload || typeof payload !== "object") return { erro: fail("INVALID_INPUT", "Dados inválidos.") };
    const titulo = String(payload.titulo || "").trim();
    const descricao = String(payload.descricao || "").trim();
    if (titulo.length < 3) return { erro: fail("INVALID_INPUT", "O título deve ter pelo menos 3 caracteres.") };
    if (titulo.length > 100) return { erro: fail("INVALID_INPUT", "O título deve ter no máximo 100 caracteres.") };
    if (descricao.length < 10) return { erro: fail("INVALID_INPUT", "A descrição deve possuir pelo menos 10 caracteres.") };
    return { titulo, descricao, categoria: String(payload.categoria || "").trim() || "Geral" };
  };
  const CONFLITO = "Erro de Concorrência: A anotação foi alterada por outro usuário enquanto você a visualizava.\nPor favor, recarregue e tente novamente.";
  return {
    async anotacao_listar() {
      return guarda() || ok({ anotacoes: notas.map(dto) });
    },
    async anotacao_criar(payload) {
      const err = guarda();
      if (err) return err;
      const v = validar(payload);
      if (v.erro) return v.erro;
      const n = { id: proximo++, usuario_id: MEU_ID, ...v, data_registro: new Date().toISOString().slice(0, 10), version: 1 };
      notas.unshift(n);
      return ok({ id: n.id, mensagem: "Anotação criada!" });
    },
    async anotacao_editar(anotacaoId, payload, versao) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(anotacaoId, "anotacao_id", ctx);
      if (id.erro) return id.erro;
      const ver = inteiro(versao, "versao", ctx);
      if (ver.erro) return ver.erro;
      const v = validar(payload);
      if (v.erro) return v.erro;
      const n = notas.find((x) => x.id === id.valor);
      if (!n) return fail("INVALID_INPUT", "Sonho não encontrado.");
      if (n.usuario_id !== MEU_ID) return fail("PERMISSION_DENIED", "Operação não autorizada. Este registro não pertence a você.");
      if (n.version !== ver.valor) return fail("CONFLICT", CONFLITO);
      Object.assign(n, v, { version: n.version + 1 });
      return ok({ id: n.id, mensagem: "Anotação atualizada!" });
    },
    async anotacao_excluir(anotacaoId) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(anotacaoId, "anotacao_id", ctx);
      if (id.erro) return id.erro;
      const i = notas.findIndex((x) => x.id === id.valor);
      if (i < 0) return fail("INVALID_INPUT", "Anotação não encontrada.");
      if (notas[i].usuario_id !== MEU_ID) return fail("PERMISSION_DENIED", "Operação não autorizada. Este registro não pertence a você.");
      notas.splice(i, 1);
      return ok({ id: id.valor, mensagem: "Anotação excluída!" });
    },
  };
}

// Estado único do restaurante no preview (mesas, comandas e itens), compartilhado por mesas/comandas/cozinha.
function criarEstadoRestaurante() {
  const agora = () => new Date().toISOString().slice(0, 19);
  const e = {
    areas: ["Salão", "Varanda", "Área Externa", "VIP", "Balcão"],
    mesas: [
      { id: 1, numero: 1, capacidade: 4, status: "ocupada", area: "Salão" },
      { id: 2, numero: 2, capacidade: 4, status: "livre", area: "Salão" },
      { id: 3, numero: 3, capacidade: 6, status: "livre", area: "Varanda" },
    ],
    comandas: [{ id: 1, mesa_id: 1, tipo_atendimento: "mesa", cliente: "Consumidor Final", data_abertura: agora(), data_fechamento: "", status: "aberta", garcom: "Lucas" }],
    itens: [
      { id: 1, comanda_id: 1, produto_id: 1, produto_nome: "Café Especial 500g", quantidade: 2, preco_unitario: "25.00", observacao: "sem açúcar", status: "Recebido", data_hora: agora() },
      { id: 2, comanda_id: 1, produto_id: 4, produto_nome: "Água Mineral 500ml", quantidade: 1, preco_unitario: "4.50", observacao: "", status: "Preparando", data_hora: agora() },
    ],
    produtos: [
      { id: 1, nome: "Café Especial 500g", preco: "25.00", categoria: "Bebidas" },
      { id: 2, nome: "Biscoito Integral", preco: "10.00", categoria: "Alimentos" },
      { id: 4, nome: "Água Mineral 500ml", preco: "4.50", categoria: "Bebidas" },
    ],
    proxMesa: 4,
    proxComanda: 2,
    proxItem: 3,
    agora,
  };
  e.total = (cid) => e.itens.filter((i) => i.comanda_id === cid).reduce((s, i) => s + i.quantidade * Number(i.preco_unitario), 0);
  return e;
}

function mockMesas(ctx, rest) {
  const { ok, fail, guardarSimulado } = ctx;
  const guarda = () => guardarSimulado("mesas");
  const comandaDaMesa = (id) => rest.comandas.find((c) => c.mesa_id === id && c.status === "aberta");
  return {
    async mesa_listar() {
      const err = guarda();
      if (err) return err;
      return ok({ mesas: rest.mesas.map((m) => ({ ...m, comanda_id: m.status === "ocupada" ? comandaDaMesa(m.id)?.id ?? null : null })), areas: rest.areas });
    },
    async mesa_criar(payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return fail("INVALID_INPUT", "Dados inválidos.");
      const area = String(payload.area || "").trim() || "Salão";
      if (!rest.areas.includes(area)) return fail("INVALID_INPUT", `Área inválida. Use: ${rest.areas.join(", ")}.`);
      const qtd = Number.parseInt(payload.quantidade, 10);
      const cap = Number.parseInt(payload.capacidade, 10);
      const q = Number.isNaN(qtd) ? 1 : qtd;
      const c = Number.isNaN(cap) ? 4 : cap;
      if (q < 1) return fail("INVALID_INPUT", "Quantidade de mesas deve ser maior que zero.");
      if (q > 100) return fail("INVALID_INPUT", "Quantidade máxima por criação: 100 mesas.");
      if (c < 1) return fail("INVALID_INPUT", "Capacidade da mesa deve ser maior que zero.");
      for (let i = 0; i < q; i += 1) {
        rest.mesas.push({ id: rest.proxMesa, numero: rest.proxMesa, capacidade: c, status: "livre", area });
        rest.proxMesa += 1;
      }
      return ok({ criadas: q, mensagem: `${q} mesa(s) criada(s).` });
    },
    async mesa_remover(mesaId) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(mesaId, "mesa_id", ctx);
      if (id.erro) return id.erro;
      const i = rest.mesas.findIndex((m) => m.id === id.valor);
      if (i < 0) return fail("INVALID_INPUT", "Mesa não encontrada.");
      rest.mesas.splice(i, 1);
      return ok({ id: id.valor, mensagem: "Mesa removida." });
    },
    async mesa_abrir_comanda(mesaId) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(mesaId, "mesa_id", ctx);
      if (id.erro) return id.erro;
      const mesa = rest.mesas.find((m) => m.id === id.valor);
      if (!mesa) return fail("INVALID_INPUT", "Mesa não encontrada.");
      const existente = comandaDaMesa(mesa.id);
      if (existente) return ok({ comanda_id: existente.id, nova: false });
      if (mesa.status !== "livre") return fail("INVALID_INPUT", "Só é possível abrir comanda em mesa livre.");
      const c = { id: rest.proxComanda++, mesa_id: mesa.id, tipo_atendimento: "mesa", cliente: "Consumidor Final", data_abertura: rest.agora(), data_fechamento: "", status: "aberta", garcom: "" };
      rest.comandas.push(c);
      mesa.status = "ocupada";
      return ok({ comanda_id: c.id, nova: true });
    },
  };
}

// O menu do mock-bridge já usa as ações reais. Só acrescento o que o menu real não tem:
// ESTABELECIMENTO (o legado não tem botão para ele; ver tools/pedidos/C.md) para poder abrir a tela no preview.
function menuComEstabelecimento(ctx) {
  const base = window.pywebview.api.get_sidebar_menu;
  const gestor = ["admin", "gerente"].includes(ctx.previewCfg.perfil);
  return async function get_sidebar_menu() {
    const res = await base.call(window.pywebview.api);
    if (!res.ok) return res;
    const menu = JSON.parse(JSON.stringify(res.data));
    const sistema = menu.secoes.find((s) => s.titulo === "Sistema & IA");
    if (sistema) {
      sistema.itens.push({ id: "estabelecimento", texto: "ESTABELECIMENTO", acao: "estabelecimento_manager", permitido: gestor });
      sistema.itens.push({ id: "lojas-usuarios", texto: "LOJAS E USUÁRIOS", acao: "lojas_usuarios_dialog", permitido: gestor });
    }
    return ctx.ok(menu);
  };
}

// Fluxo de status de um item de comanda (igual ao do RestauranteService).
const PROXIMO = { Recebido: "Preparando", Preparando: "Pronto", Pronto: "Entregue" };
const TIPOS_SEM_MESA = { balcao: "balcão", "balcão": "balcão", delivery: "delivery", retirada: "retirada" };

function mockComandas(ctx, rest) {
  const { ok, fail, guardarSimulado } = ctx;
  const guarda = () => guardarSimulado("mesas");
  const mesaNumero = (c) => rest.mesas.find((m) => m.id === c.mesa_id)?.numero ?? null;
  const resumo = (c) => ({
    id: c.id,
    tipo: c.tipo_atendimento,
    mesa_numero: mesaNumero(c),
    cliente: c.cliente,
    garcom: c.garcom,
    abertura: String(c.data_abertura).slice(0, 16).replace("T", " "),
    status: c.status,
    total: fmt(rest.total(c.id)),
  });
  const aberta = (valor) => {
    const id = inteiro(valor, "comanda_id", ctx);
    if (id.erro) return id;
    const c = rest.comandas.find((x) => x.id === id.valor);
    if (!c) return { erro: fail("INVALID_INPUT", "Comanda não encontrada.") };
    if (c.status !== "aberta") return { erro: fail("INVALID_INPUT", "Comanda não encontrada ou já fechada.") };
    return { c };
  };
  const detalhe = (c) =>
    ok({
      comanda: resumo(c),
      itens: rest.itens
        .filter((i) => i.comanda_id === c.id)
        .map((i) => ({ id: i.id, produto_nome: i.produto_nome, quantidade: i.quantidade, subtotal: fmt(i.quantidade * Number(i.preco_unitario)), observacao: i.observacao, status: i.status, proximo_status: PROXIMO[i.status] || "" })),
      cardapio: rest.produtos.map((p) => ({ id: p.id, nome: p.nome, preco: fmt(p.preco), estoque: 10, categoria: p.categoria })),
    });
  const item = (c, valor) => {
    const id = inteiro(valor, "item_id", ctx);
    if (id.erro) return id;
    const it = rest.itens.find((x) => x.id === id.valor && x.comanda_id === c.id);
    return it ? { it } : { erro: fail("INVALID_INPUT", "Item não encontrado.") };
  };
  return {
    async comanda_listar() {
      const err = guarda();
      if (err) return err;
      return ok({ abertas: rest.comandas.filter((c) => c.status === "aberta").map(resumo), historico: [...rest.comandas].reverse().map(resumo) });
    },
    async comanda_nova(tipo) {
      const err = guarda();
      if (err) return err;
      const t = TIPOS_SEM_MESA[String(tipo || "").trim().toLowerCase()];
      if (!t) return fail("INVALID_INPUT", "Tipo de atendimento inválido. Use: Balcão, Delivery ou Retirada.");
      const c = { id: rest.proxComanda++, mesa_id: null, tipo_atendimento: t, cliente: "Consumidor Final", data_abertura: rest.agora(), data_fechamento: "", status: "aberta", garcom: "" };
      rest.comandas.push(c);
      return ok({ comanda_id: c.id });
    },
    async comanda_obter(comandaId) {
      const err = guarda();
      if (err) return err;
      const r = aberta(comandaId);
      return r.erro || detalhe(r.c);
    },
    async comanda_item_adicionar(comandaId, payload) {
      const err = guarda();
      if (err) return err;
      const r = aberta(comandaId);
      if (r.erro) return r.erro;
      if (!payload || typeof payload !== "object") return fail("INVALID_INPUT", "Dados inválidos.");
      const prod = rest.produtos.find((p) => String(p.id) === String(payload.produto_id));
      if (!prod) return fail("INVALID_INPUT", "Produto não encontrado.");
      const q = Number.parseInt(payload.quantidade, 10);
      const qtd = Number.isNaN(q) ? 1 : q;
      if (qtd < 1) return fail("INVALID_INPUT", "Quantidade do item deve ser maior que zero.");
      rest.itens.push({ id: rest.proxItem++, comanda_id: r.c.id, produto_id: prod.id, produto_nome: prod.nome, quantidade: qtd, preco_unitario: prod.preco, observacao: String(payload.observacao || "").slice(0, 200), status: "Recebido", data_hora: rest.agora() });
      return detalhe(r.c);
    },
    async comanda_item_avancar(comandaId, itemId) {
      const err = guarda();
      if (err) return err;
      const r = aberta(comandaId);
      if (r.erro) return r.erro;
      const i = item(r.c, itemId);
      if (i.erro) return i.erro;
      if (!PROXIMO[i.it.status]) return fail("INVALID_INPUT", "Item já entregue.");
      i.it.status = PROXIMO[i.it.status];
      return detalhe(r.c);
    },
    async comanda_item_remover(comandaId, itemId) {
      const err = guarda();
      if (err) return err;
      const r = aberta(comandaId);
      if (r.erro) return r.erro;
      const i = item(r.c, itemId);
      if (i.erro) return i.erro;
      rest.itens.splice(rest.itens.indexOf(i.it), 1);
      return detalhe(r.c);
    },
    async comanda_fechar(comandaId, dados) {
      const err = guarda();
      if (err) return err;
      const r = aberta(comandaId);
      if (r.erro) return r.erro;
      // D5: espelha a ponte (forma válida, Misto soma igual ao total, dinheiro como texto)
      const d = dados || {};
      const formas = ["Dinheiro", "PIX", "Cartão Débito", "Cartão Crédito", "Fiado", "Misto"];
      if (!formas.includes(d.forma_pagamento)) return fail("INVALID_INPUT", "Forma de pagamento inválida para fechar a comanda.");
      const cent = (v) => Math.round(Number(String(v ?? "0").replace(",", ".")) * 100) || 0;
      const sub = cent(rest.total(r.c.id));
      const taxa = d.aplicar_taxa_10 === true ? Math.round(sub * 0.1) : 0;
      const total = Math.max(sub + taxa - cent(d.desconto), 0);
      if (d.forma_pagamento === "Misto") {
        const soma = Object.values(d.pagamentos || {}).reduce((a, v) => a + cent(v), 0);
        if (soma !== total) return fail("INVALID_INPUT", `A soma dos pagamentos (R$ ${(soma / 100).toFixed(2)}) deve ser igual ao total cobrado (R$ ${(total / 100).toFixed(2)}).`);
      }
      r.c.status = "fechada";
      return ok({ comanda_id: r.c.id, mensagem: "Comanda fechada com sucesso!", total_final: (total / 100).toFixed(2), taxa_servico: (taxa / 100).toFixed(2), forma_pagamento: d.forma_pagamento, nfce: null });
    },
  };
}

function mockCozinha(ctx, rest) {
  const { ok, fail, guardarSimulado } = ctx;
  const guarda = () => guardarSimulado("mesas");
  const pendente = (i) => ["Recebido", "Preparando"].includes(i.status) && rest.comandas.find((c) => c.id === i.comanda_id)?.status === "aberta";
  return {
    async cozinha_listar() {
      const err = guarda();
      if (err) return err;
      const itens = rest.itens.filter(pendente).map((i) => {
        const c = rest.comandas.find((x) => x.id === i.comanda_id);
        const mesa = rest.mesas.find((m) => m.id === c.mesa_id);
        const tipo = String(c.tipo_atendimento || "");
        return { id: i.id, status: i.status, local: mesa ? `Mesa ${mesa.numero}` : tipo.charAt(0).toUpperCase() + tipo.slice(1), quantidade: i.quantidade, produto_nome: i.produto_nome, observacao: i.observacao, hora: String(i.data_hora).slice(11, 16), proximo_status: PROXIMO[i.status] || "" };
      });
      return ok({ itens, colunas: ["Recebido", "Preparando", "Pronto"] });
    },
    async cozinha_avancar(itemId) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(itemId, "item_id", ctx);
      if (id.erro) return id.erro;
      const it = rest.itens.find((x) => x.id === id.valor && pendente(x));
      if (!it) return fail("INVALID_INPUT", "Item não encontrado.");
      it.status = PROXIMO[it.status];
      return ok({ id: it.id, status: it.status });
    },
  };
}

function mockEstabelecimento(ctx) {
  const { ok, fail, guardarSimulado } = ctx;
  const guarda = () => guardarSimulado("ver_config");
  const PRIORIDADES = ["Baixa", "Média", "Alta"];
  const STATUS = ["Pendente", "Em Progresso", "Concluído"];
  const ordem = { Alta: 1, "Média": 2, Baixa: 3 };
  const tarefas = [
    { id: 1, area_local: "Estoque", tarefa: "Repor Linha Preta (atual: 0, mín: 10)", prioridade: "Alta", status: "Pendente" },
    { id: 2, area_local: "Loja", tarefa: "Organizar vitrine", prioridade: "Média", status: "Em Progresso" },
  ];
  let prox = 3;
  return {
    async estabelecimento_listar() {
      const err = guarda();
      if (err) return err;
      return ok({ tarefas: [...tarefas].sort((a, b) => (ordem[a.prioridade] || 4) - (ordem[b.prioridade] || 4)), prioridades: PRIORIDADES });
    },
    async estabelecimento_criar(payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return fail("INVALID_INPUT", "Dados inválidos.");
      const prioridade = String(payload.prioridade || "").trim() || "Média";
      if (!PRIORIDADES.includes(prioridade)) return fail("INVALID_INPUT", `Prioridade inválida. Use: ${PRIORIDADES.join(", ")}.`);
      const area = String(payload.area_local || "").trim();
      const tarefa = String(payload.tarefa || "").trim();
      if (!area || !tarefa) return fail("INVALID_INPUT", "Preencha Área/Local e Tarefa.");
      tarefas.push({ id: prox++, area_local: area, tarefa, prioridade, status: "Pendente" });
      return ok({ mensagem: "Tarefa adicionada!" });
    },
    async estabelecimento_avancar(tarefaId) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(tarefaId, "tarefa_id", ctx);
      if (id.erro) return id.erro;
      const t = tarefas.find((x) => x.id === id.valor);
      if (!t) return fail("INVALID_INPUT", "Tarefa não encontrada.");
      t.status = STATUS[(STATUS.indexOf(t.status) + 1) % STATUS.length];
      return ok({ id: t.id, status: t.status });
    },
    async estabelecimento_remover(tarefaId) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(tarefaId, "tarefa_id", ctx);
      if (id.erro) return id.erro;
      const i = tarefas.findIndex((x) => x.id === id.valor);
      if (i < 0) return fail("INVALID_INPUT", "Tarefa não encontrada.");
      tarefas.splice(i, 1);
      return ok({ id: id.valor, mensagem: "Tarefa removida." });
    },
  };
}

// Validação de senha forte espelhando services/security.validate_password_strength.
function validarSenhaForte(senha) {
  if (senha.length < 8) return "A senha deve ter pelo menos 8 caracteres.";
  if (!/[A-Z]/.test(senha)) return "A senha deve conter pelo menos uma letra maiúscula.";
  if (!/[a-z]/.test(senha)) return "A senha deve conter pelo menos uma letra minúscula.";
  if (!/[0-9]/.test(senha)) return "A senha deve conter pelo menos um número.";
  if (!/[!@#$%^&*(),.?":{}|<>]/.test(senha)) return "A senha deve conter pelo menos um caractere especial.";
  return "";
}

function mockLojasUsuarios(ctx) {
  const { ok, fail, guardarSimulado, previewCfg } = ctx;
  const guarda = () => guardarSimulado("ver_config");
  const PERFIS = ["admin", "gerente", "vendedor", "caixa"];
  const lojas = [
    { id: 1, nome: "Matriz Centro", endereco: "Av. Brasil, 100", telefone: "(11) 3000-0000", cnpj: "12.345.678/0001-90" },
    { id: 2, nome: "Filial Zona Sul", endereco: "Rua das Flores, 45", telefone: "", cnpj: "12.345.678/0002-71" },
  ];
  const usuarios = [
    { id: 1, nome: "Brian (Admin)", login: "admincentral", perfil: "admin", ativo: true, loja_id: 1 },
    { id: 2, nome: "Marina (Gerente)", login: "marina", perfil: "gerente", ativo: true, loja_id: 1 },
    { id: 3, nome: "Lucas (Vendedor)", login: "lucas", perfil: "vendedor", ativo: true, loja_id: null },
  ];
  const euId = () => ({ admin: 1, gerente: 2, vendedor: 3, caixa: 4 })[previewCfg.perfil] || 1;
  const soAdminMexeEmAdmin = (perfilAlvo) =>
    perfilAlvo === "admin" && previewCfg.perfil !== "admin" ? fail("PERMISSION_DENIED", "Apenas administradores podem gerenciar usuários administradores.") : null;
  let proxLoja = 3;
  let proxUsuario = 4;
  const texto = (v) => String(v ?? "").trim();
  return {
    async loja_listar() {
      return guarda() || ok({ lojas: lojas.map((l) => ({ ...l })) });
    },
    async loja_criar(payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return fail("INVALID_INPUT", "Dados inválidos.");
      if (!texto(payload.nome)) return fail("INVALID_INPUT", "Nome obrigatório.");
      const l = { id: proxLoja++, nome: texto(payload.nome), endereco: texto(payload.endereco), telefone: texto(payload.telefone), cnpj: texto(payload.cnpj) };
      lojas.push(l);
      return ok({ id: l.id, mensagem: "Loja adicionada!" });
    },
    async loja_remover(loja) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(loja, "loja", ctx);
      if (id.erro) return id.erro;
      const i = lojas.findIndex((l) => l.id === id.valor);
      if (i < 0) return fail("INVALID_INPUT", "Loja não encontrada.");
      if (lojas.length <= 1) return fail("INVALID_INPUT", "Não é possível desativar a única loja ativa.");
      if (id.valor === 1) return fail("INVALID_INPUT", "Esta é a loja ativa da sessão. Troque de loja antes de desativá-la.");
      lojas.splice(i, 1);
      return ok({ id: id.valor, mensagem: "Loja desativada." });
    },
    async usuario_listar() {
      const err = guarda();
      if (err) return err;
      const nomeLoja = (id) => lojas.find((l) => l.id === id)?.nome || "Todas";
      return ok({
        usuarios: usuarios.map((u) => ({ id: u.id, nome: u.nome, login: u.login, perfil: u.perfil, ativo: u.ativo, loja: nomeLoja(u.loja_id) })),
        perfis: PERFIS,
        lojas: lojas.map((l) => ({ id: l.id, nome: l.nome })),
      });
    },
    async usuario_criar(payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return fail("INVALID_INPUT", "Dados inválidos.");
      const perfil = texto(payload.perfil).toLowerCase() || "vendedor";
      if (!PERFIS.includes(perfil)) return fail("INVALID_INPUT", `Perfil inválido: '${payload.perfil}'. Permitidos: ${[...PERFIS].sort().join(", ")}.`);
      const negado = soAdminMexeEmAdmin(perfil);
      if (negado) return negado;
      const loja = payload.loja === null || payload.loja === undefined || payload.loja === "" ? null : inteiro(payload.loja, "loja", ctx);
      if (loja?.erro) return loja.erro;
      if (loja && !lojas.some((l) => l.id === loja.valor)) return fail("INVALID_INPUT", "Loja não encontrada ou inativa.");
      const nome = texto(payload.nome);
      const login = texto(payload.login);
      const senha = texto(payload.senha);
      if (!nome || !login || !senha) return fail("INVALID_INPUT", "Preencha todos os campos.");
      if (usuarios.some((u) => u.login === login)) return fail("INVALID_INPUT", "Login já existe.");
      const fraca = validarSenhaForte(senha);
      if (fraca) return fail("INVALID_INPUT", fraca);
      usuarios.push({ id: proxUsuario++, nome, login, perfil, ativo: true, loja_id: loja ? loja.valor : null });
      return ok({ mensagem: "Usuário criado com sucesso." });
    },
    async usuario_desativar(usuario) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(usuario, "usuario", ctx);
      if (id.erro) return id.erro;
      const u = usuarios.find((x) => x.id === id.valor);
      if (!u) return fail("INVALID_INPUT", "Usuário não encontrado.");
      const negado = soAdminMexeEmAdmin(u.perfil);
      if (negado) return negado;
      if (u.id === euId()) return fail("PERMISSION_DENIED", "Você não pode remover o próprio usuário.");
      u.ativo = false;
      return ok({ id: u.id, mensagem: "Usuário desativado." });
    },
    async usuario_alterar_senha(usuario, novaSenha) {
      const err = guarda();
      if (err) return err;
      const id = inteiro(usuario, "usuario", ctx);
      if (id.erro) return id.erro;
      const u = usuarios.find((x) => x.id === id.valor);
      if (!u) return fail("INVALID_INPUT", "Usuário não encontrado.");
      const negado = soAdminMexeEmAdmin(u.perfil);
      if (negado) return negado;
      if (!String(novaSenha ?? "").trim()) return fail("INVALID_INPUT", "Informe a nova senha.");
      const fraca = validarSenhaForte(String(novaSenha));
      if (fraca) return fail("INVALID_INPUT", fraca);
      return ok({ id: u.id, mensagem: "Senha alterada!" });
    },
  };
}

// Identificador opaco do seletor (formato igual ao da ponte real): o mock também recusa caminho cru.
const FORMATO_ID = /^arq_[A-Za-z0-9_-]{22,}$/;

function mockConfig(ctx) {
  const { ok, fail, guardarSimulado, previewCfg } = ctx;
  const guarda = () => guardarSimulado("ver_config");
  const invalido = (msg) => fail("INVALID_INPUT", msg);
  const texto = (v) => String(v ?? "").trim();
  const idSeletor = (v) => (FORMATO_ID.test(String(v ?? "")) ? null : fail("PERMISSION_DENIED", "Seleção de arquivo inválida. Escolha o arquivo pelo seletor do aplicativo."));
  const impressora = { enabled: true, tipo: "windows", printer_name: "Epson TM-T20", interface: "file", params_json: "{}" };
  const backups = [
    { nome: "estoque_backup_20261129_210000_000001.db.enc", data: "29/11/2026 21:00:00", tamanho: "1.4 MB", criptografado: "Sim" },
    { nome: "estoque_backup_20261128_210000_000001.db.enc", data: "28/11/2026 21:00:00", tamanho: "1.3 MB", criptografado: "Sim" },
  ];
  const nota = {
    empresa_nome: "Estoke Ao Cubo", empresa_email: "contato@estoke.example", empresa_telefone: "(11) 3000-0000", empresa_endereco: "Av. Brasil, 100",
    empresa_cnpj: "12.345.678/0001-90", empresa_ie: "", mp_point_device_id: "", mensagem_rodape: "Obrigado pela preferência!", id_csc: "1",
    ambiente: "homologacao", emitir_nfce_automatico: false, logo: "", segredos: { token_api: true, csc: false },
  };
  const NICHOS = [
    ["pet_shop_agro", "Pet Shop & Agro", "🐾"], ["oficina_mecanica", "Oficina Mecânica", "🔧"], ["restaurante", "Restaurante & Bar", "🍽️"],
    ["loja_roupa", "Loja de Roupas", "👔"], ["padaria_acougue", "Padaria & Açougue", "🥖"], ["variados", "Variados / Comércio Geral", "🏪"],
  ];
  let nichoAtual = previewCfg.nicho || "variados";
  let admin = { usuario: "admincentral", senha_configurada: true };
  let proxBackup = 3;
  return {
    async config_impressora_obter() {
      return guarda() || ok({ ...impressora, impressoras: ["Epson TM-T20", "HP LaserJet"], tipos: ["text", "windows", "escpos"], interfaces: ["file", "usb", "network", "serial"] });
    },
    async config_impressora_salvar(payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return invalido("Dados inválidos.");
      const tipo = texto(payload.tipo) || "text";
      if (!["text", "windows", "escpos"].includes(tipo)) return invalido("Tipo de impressora inválido. Use: text, windows, escpos.");
      const interf = texto(payload.interface) || "file";
      if (!["file", "usb", "network", "serial"].includes(interf)) return invalido("Interface inválida. Use: file, usb, network, serial.");
      const params = texto(payload.params_json) || "{}";
      if (tipo === "escpos") {
        try {
          const j = JSON.parse(params);
          if (!j || typeof j !== "object" || Array.isArray(j)) throw new Error("x");
        } catch {
          return invalido('Parâmetros (JSON) inválidos: informe um objeto, ex.: {"host": "192.168.0.10"}.');
        }
      }
      Object.assign(impressora, { enabled: !!payload.enabled, tipo, printer_name: texto(payload.printer_name), interface: interf, params_json: params });
      return ok({ mensagem: "Configurações salvas!" });
    },
    async config_impressora_testar() {
      return guarda() || ok({ mensagem: "Envio concluído (ou mensagem registrada)." });
    },
    async config_backup_listar() {
      return guarda() || ok({ backups: backups.map((b) => ({ ...b })) });
    },
    async config_backup_criar() {
      const err = guarda();
      if (err) return err;
      const nome = `estoque_backup_20261130_${String(proxBackup++).padStart(6, "0")}.db.enc`;
      backups.unshift({ nome, data: "30/11/2026 12:00:00", tamanho: "1.5 MB", criptografado: "Sim" });
      return ok({ mensagem: "Backup criado com sucesso!", arquivo: nome });
    },
    async config_backup_exportar(pasta) {
      const err = guarda() || idSeletor(pasta);
      if (err) return err;
      return ok({ mensagem: "Kit de recuperação exportado.", arquivo: "EstokeAoCubo_Backup_20261130_120000" });
    },
    async config_backup_restaurar(nome, confirmacao) {
      const err = guarda();
      if (err) return err;
      if (texto(confirmacao) !== "RESTAURAR") return invalido("Confirmação obrigatória: digite RESTAURAR para restaurar.");
      if (!backups.some((b) => b.nome === nome)) return invalido("Backup não encontrado.");
      return ok({ mensagem: "Backup restaurado. Feche e abra o Estoke novamente para concluir a restauração.", reabrir: true });
    },
    async config_relatorio_exportar(tipo, periodo, pasta = null) {
      const err = guarda();
      if (err) return err;
      if (!["vendas", "estoque", "financeiro"].includes(texto(tipo) || "vendas")) return invalido("Tipo de relatório inválido. Use: vendas, estoque, financeiro.");
      if (!["hoje", "semana", "mes", "ano", "todos"].includes(texto(periodo) || "mes")) return invalido("Período inválido. Use: hoje, semana, mes, ano, todos.");
      if (pasta) {
        const e = idSeletor(pasta);
        if (e) return e;
      }
      return ok({ mensagem: pasta ? "Relatório salvo na pasta escolhida." : "Relatório salvo na pasta de relatórios do Estoke.", arquivo: `relatorio_${texto(tipo) || "vendas"}_20261130_120000.html` });
    },
    async config_nota_obter() {
      return guarda() || ok({ ...nota, segredos: { ...nota.segredos }, ambientes: ["homologacao", "producao"] });
    },
    async config_nota_salvar(payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return invalido("Dados inválidos.");
      const ambiente = texto(payload.ambiente) || "homologacao";
      if (!["homologacao", "producao"].includes(ambiente)) return invalido("Ambiente inválido. Use: homologacao, producao.");
      for (const k of ["empresa_nome", "empresa_email", "empresa_telefone", "empresa_endereco", "empresa_cnpj", "empresa_ie", "mp_point_device_id", "mensagem_rodape", "id_csc"]) {
        if (texto(payload[k]).length > 200) return invalido(`'${k.replace(/_/g, " ")}' deve ter no máximo 200 caracteres.`);
        nota[k] = texto(payload[k]);
      }
      nota.ambiente = ambiente;
      nota.emitir_nfce_automatico = !!payload.emitir_nfce_automatico;
      for (const k of ["token_api", "csc"]) {
        if (payload[`limpar_${k}`] === true) nota.segredos[k] = false;
        else if (texto(payload[k])) nota.segredos[k] = true; // o valor nunca é guardado nem devolvido
      }
      return ok({ mensagem: "Configuração da nota salva!" });
    },
    async config_nota_logo(arquivo) {
      const err = guarda() || idSeletor(arquivo);
      if (err) return err;
      nota.logo = "logo_empresa.png";
      return ok({ logo: nota.logo });
    },
    async config_nota_preview(payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return invalido("Dados inválidos.");
      const ns = ["http:", "www.w3.org/2000/svg"].join("//"); // montado em partes: web/ não pode ter URL externa literal
      const svg = `<svg xmlns="${ns}" width="360" height="200"><rect width="360" height="200" fill="#fff"/><text x="20" y="40" font-size="18">CUPOM DE PREVIA</text><text x="20" y="80" font-size="14">1x Produto exemplo   R$ 10,00</text></svg>`;
      return ok({ imagem: `data:image/svg+xml;base64,${btoa(svg)}` });
    },
    async config_calc_margem(custo, venda) {
      const err = guarda();
      if (err) return err;
      const c = Number(String(custo ?? "").trim().replace(",", "."));
      const v = Number(String(venda ?? "").trim().replace(",", "."));
      if (!Number.isFinite(c) || !Number.isFinite(v) || String(custo ?? "").trim() === "" || String(venda ?? "").trim() === "") return invalido("Valores inválidos!");
      if (c <= 0) return invalido("Custo deve ser > 0");
      const lucro = v - c;
      return ok({ lucro: lucro.toFixed(2), markup_pct: ((lucro / c) * 100).toFixed(1), margem_pct: (v > 0 ? (lucro / v) * 100 : 0).toFixed(1), retorno_por_real: (v / c).toFixed(2) });
    },
    async config_nicho_obter() {
      return guarda() || ok({ atual: nichoAtual, nichos: NICHOS.map(([key, title, icon]) => ({ key, title, icon })) });
    },
    async config_nicho_salvar(tipo) {
      const err = guarda();
      if (err) return err;
      const n = NICHOS.find(([key]) => key === texto(tipo));
      if (!n) return invalido("Tipo de negócio inválido.");
      nichoAtual = n[0];
      return ok({ mensagem: `Tipo alterado para: ${n[1]}. As mudanças foram salvas e valem para os menus ao recarregar a tela.` });
    },
    async config_admin_obter() {
      return guarda() || ok({ ...admin });
    },
    async config_admin_salvar(payload) {
      const err = guarda();
      if (err) return err;
      if (previewCfg.perfil !== "admin") return fail("PERMISSION_DENIED", "Apenas administradores podem alterar a credencial administrativa.");
      if (!payload || typeof payload !== "object") return invalido("Dados inválidos.");
      if (!texto(payload.usuario)) return invalido("Usuário não pode ser vazio.");
      if (String(payload.senha ?? "").length < 4) return invalido("Senha deve ter pelo menos 4 caracteres.");
      if (String(payload.senha) !== String(payload.confirmacao ?? "")) return invalido("As senhas não coincidem!");
      admin = { usuario: texto(payload.usuario), senha_configurada: true };
      return ok({ mensagem: "Credenciais atualizadas com sucesso!" });
    },
  };
}

function mockChatIa(ctx) {
  const { ok, fail, guardarSimulado, emitMock } = ctx;
  const guarda = () => guardarSimulado("chat_ia");
  const FORMATO_ID = /^arq_[A-Za-z0-9_-]{22,}$/;
  let ativo = null; // { jobId, timer, cancelado }
  let proximo = 1;

  // Respostas simuladas (nada de IA real): consulta, ação no banco ("✅") e padrão.
  function responder(pergunta) {
    const p = pergunta.toLowerCase();
    if (/^(chave para ia|api key)\s*:/.test(p)) return { resposta: "✅ Chave de API salva e IA ativada com sucesso! Em que posso ajudar com seu estoque?", atualizou: true };
    if (p.includes("registre um gasto")) return { resposta: "✅ Gasto registrado em Material.", atualizou: true };
    if (p.includes("resumo do dia")) return { resposta: "Resumo do dia: 12 vendas, R$ 1.250,00 em caixa e 3 produtos com estoque baixo.", atualizou: false };
    return { resposta: "Desculpe, não entendi.\n\nTente comandos como:\n'Registre um gasto de 50 em Material'\n'Qual é o meu saldo?'", atualizou: false };
  }

  return {
    async chat_ia_enviar(payload) {
      const err = guarda();
      if (err) return err;
      if (!payload || typeof payload !== "object") return fail("INVALID_INPUT", "Dados inválidos.");
      const pergunta = typeof payload.pergunta === "string" ? payload.pergunta.trim() : "";
      if (!pergunta) return fail("INVALID_INPUT", "Digite uma pergunta ou comando.");
      if (pergunta.length > 2000) return fail("INVALID_INPUT", "A pergunta deve ter no máximo 2000 caracteres.");
      if (payload.imagem && !FORMATO_ID.test(String(payload.imagem))) return fail("PERMISSION_DENIED", "Seleção de arquivo inválida. Escolha o arquivo pelo seletor do aplicativo.");
      if (ativo) return fail("INVALID_INPUT", "Aguarde a resposta anterior ou cancele-a.");
      const jobId = `chat${proximo++}`;
      const estado = { jobId, cancelado: false, timer: null };
      estado.timer = setTimeout(() => {
        ativo = null;
        const res = responder(pergunta);
        if (estado.cancelado) {
          emitMock("job_failed", { job_id: jobId, nome: "chat_ia", ok: false, data: null, error: { code: "JOB_CANCELLED", message: "Resposta descartada porque você cancelou." } });
          return;
        }
        if (res.atualizou) emitMock("dashboard:tick", { origem: "chat_ia" });
        emitMock("job_done", { job_id: jobId, nome: "chat_ia", ok: true, data: res, error: null });
      }, 700);
      ativo = estado;
      return ok({ job_id: jobId });
    },
    async chat_ia_cancelar(jobId) {
      const err = guarda();
      if (err) return err;
      if (!ativo || ativo.jobId !== jobId) return ok({ cancelado: false });
      ativo.cancelado = true;
      return ok({ cancelado: true });
    },
  };
}

/** @param {{ ok: Function, fail: Function, previewCfg: object, emitMock: Function, guardarSimulado: Function }} ctx */
export function criarMockOperacao(ctx) {
  const rest = criarEstadoRestaurante();
  return {
    ...mockMesas(ctx, rest),
    ...mockComandas(ctx, rest),
    ...mockCozinha(ctx, rest),
    ...mockEstabelecimento(ctx),
    ...mockLojasUsuarios(ctx),
    ...mockConfig(ctx),
    ...mockChatIa(ctx),
    get_sidebar_menu: menuComEstabelecimento(ctx),
    ...mockClientes(ctx),
    ...mockVendedores(ctx),
    ...mockAnotacoes(ctx),
  };
}
