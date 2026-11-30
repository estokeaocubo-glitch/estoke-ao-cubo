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
  return {
    get_sidebar_menu: menuComAcoesReais(ctx),
    ...mockClientes(ctx),
    ...mockVendedores(ctx),
  };
}
