// Mock da Frente C — operação/config/IA (Marco 4; somente desenvolvimento, fora do build).
// Só a frente dona edita este arquivo. Cada método espelha o contrato e as validações da ponte real
// e devolve o envelope { ok, data, error } pelos helpers recebidos em `ctx`.

const slug = (t) => String(t || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-|-$/g, "").toLowerCase();

// ação do menu (BOTAO_ACAO_MAP) por texto do botão; o menu do mock-bridge usa slugs, então refaço aqui.
const ACAO_POR_TEXTO = {
  CLIENTES: "clientes_manager",
  VENDEDORES: "vendedores_dialog",
  "ANOTA TUDO": "anota_tudo_dialog",
  MESAS: "mesas_manager",
  CONFIG: "config_dialog",
  "CHAT IA": "chat_ai",
};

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
    if (titulo.length < 3 || titulo.length > 100) return { erro: fail("INVALID_INPUT", "O título deve ter entre 3 e 100 caracteres.") };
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

// O mock-bridge usa slugs no menu; reescrevo as ações para as chaves reais das telas registradas e
// acrescento os itens que só existem em alguns nichos ou ainda não estão no menu real (ver tools/pedidos/C.md).
function menuComAcoesReais(ctx) {
  const base = window.pywebview.api.get_sidebar_menu;
  const perfil = ctx.previewCfg.perfil;
  const admin = perfil === "admin";
  const gestor = admin || perfil === "gerente";
  return async function get_sidebar_menu() {
    const res = await base.call(window.pywebview.api);
    if (!res.ok) return res;
    const menu = JSON.parse(JSON.stringify(res.data));
    for (const secao of menu.secoes) {
      for (const item of secao.itens) if (ACAO_POR_TEXTO[item.texto]) item.acao = ACAO_POR_TEXTO[item.texto];
    }
    const operacao = menu.secoes.find((s) => s.titulo === "Operação");
    if (operacao && ctx.previewCfg.nicho === "restaurante") {
      for (const [texto, acao] of [["COMANDAS", "comandas_dialog"], ["COZINHA", "cozinha_dialog"]]) {
        operacao.itens.push({ id: slug(texto), texto, acao, permitido: gestor });
      }
    }
    const sistema = menu.secoes.find((s) => s.titulo === "Sistema & IA");
    if (sistema) {
      sistema.itens.push({ id: "estabelecimento", texto: "ESTABELECIMENTO", acao: "estabelecimento_manager", permitido: gestor });
      sistema.itens.push({ id: "lojas-e-usuarios", texto: "LOJAS E USUÁRIOS", acao: "lojas_usuarios_dialog", permitido: admin });
    }
    return ctx.ok(menu);
  };
}

/** @param {{ ok: Function, fail: Function, previewCfg: object, emitMock: Function, guardarSimulado: Function }} ctx */
export function criarMockOperacao(ctx) {
  const rest = criarEstadoRestaurante();
  return {
    ...mockMesas(ctx, rest),
    get_sidebar_menu: menuComAcoesReais(ctx),
    ...mockClientes(ctx),
    ...mockVendedores(ctx),
    ...mockAnotacoes(ctx),
  };
}
