// Mock da Frente B — financeiro/relatórios (Marco 4; somente desenvolvimento, fora do build).
// Só a frente dona edita este arquivo. Cada método espelha o contrato e as validações da ponte real
// e devolve o envelope { ok, data, error } pelos helpers recebidos em `ctx`.

const ID_ARQUIVO = /^arq_[A-Za-z0-9_-]{22,}$/; // mesmo formato dos identificadores do seletor de pasta
const VALOR_MAXIMO = 999999999.99;
const CATEGORIAS_GASTO = ["Material", "Transporte", "Serviços", "Aluguel", "Outro"];
const TIPOS_GASTO = ["Variável", "Fixo"];

const dinheiro = (n) => (Math.round((Number(n) + Number.EPSILON) * 100) / 100).toFixed(2);

function hojeISO() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

function somarDias(iso, dias) {
  const [a, m, d] = iso.split("-").map(Number);
  const dt = new Date(a, m - 1, d + dias);
  const p = (n) => String(n).padStart(2, "0");
  return `${dt.getFullYear()}-${p(dt.getMonth() + 1)}-${p(dt.getDate())}`;
}

/** Espelha services.financeiro_service.parse_valor: texto decimal (pt-BR ok), > 0, finito, sem float. */
function parseValor(valor, msgVazio, msgInvalido) {
  if (typeof valor === "number" || typeof valor === "boolean") throw new Error("O valor deve ser enviado como texto decimal.");
  let bruto = String(valor ?? "").trim().replace(/^R\$/, "").trim();
  if (!bruto) throw new Error(msgVazio);
  if (bruto.includes(",")) bruto = bruto.replace(/\./g, "").replace(",", ".");
  if (!/^[+-]?(\d+\.?\d*|\.\d+)$/.test(bruto)) throw new Error(msgInvalido);
  const n = Number(bruto);
  if (!Number.isFinite(n) || Math.abs(n) > VALOR_MAXIMO) throw new Error(Number.isFinite(n) ? "Valor acima do limite permitido." : msgInvalido);
  const arred = Math.round(n * 100) / 100;
  if (arred <= 0) throw new Error("O valor deve ser maior que zero.");
  return arred;
}

function dataValida(iso) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(iso || ""))) return false;
  const [a, m, d] = iso.split("-").map(Number);
  const dt = new Date(a, m - 1, d);
  return dt.getFullYear() === a && dt.getMonth() === m - 1 && dt.getDate() === d;
}

/** @param {{ ok: Function, fail: Function, previewCfg: object, emitMock: Function, guardarSimulado: Function }} ctx */
export function criarMockFinanceiro(ctx) {
  const { ok, fail, emitMock, guardarSimulado } = ctx;
  const hoje = hojeISO();

  // Estado em memória (por recarga da página), com dados de exemplo.
  let proximoGasto = 4;
  const gastos = [
    { id: 1, data: somarDias(hoje, -12), valor: 420.0, categoria: "Aluguel", descricao: "Aluguel da loja", tipo: "Fixo" },
    { id: 2, data: somarDias(hoje, -5), valor: 185.9, categoria: "Material", descricao: "Tecidos e aviamentos", tipo: "Variável" },
    { id: 3, data: somarDias(hoje, -1), valor: 62.5, categoria: "Transporte", descricao: "Frete de fornecedor", tipo: "Variável" },
  ];
  let proximaEntrada = 3;
  const entradas = [
    { id: 1, data: somarDias(hoje, -20), valor: 2500.0, descricao: "Saldo inicial" },
    { id: 2, data: somarDias(hoje, -3), valor: 380.0, descricao: "Venda de produtos" },
  ];

  let proximaConta = 4;
  const fornecedores = [{ id: 1, nome: "Tecidos Silva" }, { id: 2, nome: "Aviamentos Norte" }];
  const contas = [
    { id: 1, descricao: "Energia elétrica", valor: 310.4, data_vencimento: somarDias(hoje, -2), fornecedor_id: null, status: "Pendente", parcela_atual: 1, total_parcelas: 1, categoria: "Serviços" },
    { id: 2, descricao: "Fornecedor de tecidos", valor: 450.0, data_vencimento: somarDias(hoje, 9), fornecedor_id: 1, status: "Pendente", parcela_atual: 1, total_parcelas: 2, categoria: "Material" },
    { id: 3, descricao: "Internet", valor: 119.9, data_vencimento: somarDias(hoje, -20), fornecedor_id: null, status: "Pago", parcela_atual: 1, total_parcelas: 1, categoria: "Serviços" },
  ];

  // Dados de exemplo do RELATÓRIO (vendas por linha, fiados, histórico e fechamentos de caixa).
  const vendasMock = [
    { id: 101, data_venda: `${hoje}T09:42`, produto_nome: "Camisa Básica", quantidade: 2, valor_total: 80.0, lucro: 31.0, forma_pagamento: "PIX", cliente: "Consumidor Final", status: "Concluída", transacao_id: "tx-101" },
    { id: 102, data_venda: `${hoje}T10:15`, produto_nome: "Bermuda Jeans", quantidade: 1, valor_total: 70.0, lucro: 23.0, forma_pagamento: "Dinheiro", cliente: "Marina", status: "Concluída", transacao_id: "tx-102" },
    { id: 103, data_venda: `${somarDias(hoje, -1)}T16:30`, produto_nome: "Meia Esportiva", quantidade: 3, valor_total: 36.0, lucro: 12.5, forma_pagamento: "Cartão Crédito", cliente: "Consumidor Final", status: "Concluída", transacao_id: "tx-103" },
    { id: 104, data_venda: `${somarDias(hoje, -2)}T11:05`, produto_nome: "Kit/Outro", quantidade: 1, valor_total: 120.0, lucro: 45.0, forma_pagamento: "Fiado", cliente: "Maria Fiada", status: "Concluída", transacao_id: "" },
  ];
  const fiadosMock = [
    { id: 1, cliente: "Maria Fiada", telefone: "11988887777", valor: 120.0, data_venda: somarDias(hoje, -2), vencimento: somarDias(hoje, 28), status: "Pendente" },
    { id: 2, cliente: "João da Padaria", telefone: "", valor: 64.9, data_venda: somarDias(hoje, -15), vencimento: somarDias(hoje, 15), status: "Pendente" },
    { id: 3, cliente: "Carla Souza", telefone: "11977776666", valor: 45.0, data_venda: somarDias(hoje, -40), vencimento: somarDias(hoje, -10), status: "Pago" },
  ];
  const historicoMock = [
    { id: 5, data_hora: `${hoje}T10:15:02`, acao: "Venda", detalhe: "Venda #102 concluída (R$ 70,00)" },
    { id: 4, data_hora: `${hoje}T09:50:11`, acao: "Gasto", detalhe: "Gasto de R$ 62,50 (Transporte)" },
    { id: 3, data_hora: `${somarDias(hoje, -1)}T17:02:40`, acao: "Atualizar Produto", detalhe: "Estoque de 'Linha 10 branca' ajustado" },
    { id: 2, data_hora: `${somarDias(hoje, -3)}T08:01:00`, acao: "Login", detalhe: "Usuário Brian entrou" },
    { id: 1, data_hora: `${somarDias(hoje, -8)}T18:30:00`, acao: "Config", detalhe: "Configuração da nota atualizada" },
  ];
  const fechamentosMock = [
    { id: 12, data_abertura: `${somarDias(hoje, -1)}T08:00`, data_fechamento: `${somarDias(hoje, -1)}T18:05`, operador: "Brian", valor_abertura: 100, total_vendas: 840, total_dinheiro: 310, total_pix: 380, total_cartao: 150, total_fiado: 0, total_sangrias: 120, total_suprimentos: 0, esperado: 290, informado: 281.5, diferenca: -8.5, observacao: "" },
    { id: 11, data_abertura: `${somarDias(hoje, -2)}T08:10`, data_fechamento: `${somarDias(hoje, -2)}T18:00`, operador: "Marina", valor_abertura: 100, total_vendas: 612, total_dinheiro: 240, total_pix: 290, total_cartao: 82, total_fiado: 0, total_sangrias: 0, total_suprimentos: 50, esperado: 390, informado: 390, diferenca: 0, observacao: "" },
  ];

  const saldo = () => entradas.reduce((s, e) => s + e.valor, 0) - gastos.reduce((s, g) => s + g.valor, 0);
  const guarda = (fn) => async (...args) => {
    try {
      return await fn(...args);
    } catch (e) {
      return fail("INVALID_INPUT", e.message);
    }
  };
  const contaPendente = (id) => {
    const n = Number(id);
    if (!Number.isInteger(n)) return { erro: fail("INVALID_INPUT", "Selecione uma conta.") };
    const conta = contas.find((x) => x.id === n);
    if (!conta) return { erro: fail("INVALID_INPUT", "Conta não encontrada.") };
    if (conta.status !== "Pendente") return { erro: fail("INVALID_INPUT", `Só contas pendentes podem ser alteradas (esta está ${conta.status.toLowerCase()}).`) };
    return { conta };
  };
  const avisar = (area, acao) => emitMock("financeiro_changed", { area, acao, loja_id: 1 });

  return {
    // ---- Gastos ----
    async gasto_listar() {
      const err = guardarSimulado("gastos"); if (err) return err;
      const ordenados = [...gastos].sort((a, b) => (a.data === b.data ? b.id - a.id : a.data < b.data ? 1 : -1));
      return ok({
        categorias: [...CATEGORIAS_GASTO],
        tipos: [...TIPOS_GASTO],
        gastos: ordenados.map((g) => ({ ...g, valor: dinheiro(g.valor) })),
        total: dinheiro(gastos.reduce((s, g) => s + g.valor, 0)),
        quantidade: gastos.length,
        hoje: hojeISO(),
      });
    },
    gasto_adicionar: guarda(async (valor, data, categoria = "", descricao = "", tipo = "Variável") => {
      const err = guardarSimulado("gastos"); if (err) return err;
      const v = parseValor(valor, "Valor inválido.", "Valor inválido.");
      if (!dataValida(data)) throw new Error("Data inválida. Use o formato YYYY-MM-DD (ex: 2026-02-28).");
      if (!TIPOS_GASTO.includes(String(tipo || "Variável"))) throw new Error("Tipo de gasto inválido (Variável ou Fixo).");
      gastos.push({ id: proximoGasto++, data, valor: v, categoria: String(categoria || "").trim().slice(0, 60) || "Outro", descricao: String(descricao || "").trim().slice(0, 200), tipo: tipo || "Variável" });
      avisar("gastos", "adicionado");
      return ok({ mensagem: "Gasto registrado!", valor: dinheiro(v), data, categoria: String(categoria || "").trim() || "Outro" });
    }),
    // D3: edição pela aba Gastos da LISTA (espelha FinanceiroService.atualizar_gasto_da_loja)
    gasto_atualizar: guarda(async (gastoId, valor, data, categoria = "", descricao = "", tipo = "Variável") => {
      const err = guardarSimulado("gastos"); if (err) return err;
      const g = gastos.find((x) => x.id === Number(gastoId));
      if (!g) return fail("INVALID_INPUT", "Gasto não encontrado.");
      const v = parseValor(valor, "Valor inválido.", "Valor inválido.");
      if (!dataValida(data)) throw new Error("Data inválida. Use o formato YYYY-MM-DD (ex: 2026-02-28).");
      if (!TIPOS_GASTO.includes(String(tipo || "Variável"))) throw new Error("Tipo de gasto inválido (Variável ou Fixo).");
      Object.assign(g, { valor: v, data, categoria: String(categoria || "").trim().slice(0, 60) || "Outro", descricao: String(descricao || "").trim().slice(0, 200), tipo: tipo || "Variável" });
      avisar("gastos", "atualizado");
      return ok({ mensagem: "Gasto atualizado!", id: g.id, valor: dinheiro(v), data, categoria: g.categoria });
    }),
    async gasto_remover(gastoId) {
      const err = guardarSimulado("gastos"); if (err) return err;
      const id = Number(gastoId);
      if (!Number.isInteger(id)) return fail("INVALID_INPUT", "Gasto inválido.");
      const idx = gastos.findIndex((g) => g.id === id);
      if (idx < 0) return fail("INVALID_INPUT", "Gasto não encontrado.");
      gastos.splice(idx, 1);
      avisar("gastos", "removido");
      return ok({ mensagem: "Gasto removido." });
    },

    // ---- Saldo ----
    async saldo_obter() {
      const err = guardarSimulado("gastos"); if (err) return err;
      return ok({
        saldo: dinheiro(saldo()),
        entradas: [...entradas].sort((a, b) => b.id - a.id).slice(0, 10).map((e) => ({ ...e, valor: dinheiro(e.valor) })),
      });
    },
    saldo_adicionar_entrada: guarda(async (valor, descricao = "") => {
      const err = guardarSimulado("gastos"); if (err) return err;
      const v = parseValor(valor, "Digite um valor.", "Valor inválido. Use vírgula ou ponto como separador decimal.");
      entradas.push({ id: proximaEntrada++, data: hojeISO(), valor: v, descricao: String(descricao || "").trim().slice(0, 200) || "Entrada Manual" });
      avisar("saldo", "entrada");
      return ok({ mensagem: "Saldo adicionado!", saldo: dinheiro(saldo()), valor: dinheiro(v) });
    }),

    // ---- Contas a pagar ----
    async conta_pagar_listar(status = "Pendente") {
      const err = guardarSimulado("contas_pagar"); if (err) return err;
      const filtro = String(status || "Pendente");
      if (!["Pendente", "Pago", "Todos"].includes(filtro)) return fail("INVALID_INPUT", "Filtro de status inválido (Pendente, Pago ou Todos).");
      const h0 = hojeISO();
      const lista = contas
        .filter((c) => filtro === "Todos" || c.status === filtro)
        .sort((a, b) => (a.data_vencimento < b.data_vencimento ? -1 : a.data_vencimento > b.data_vencimento ? 1 : a.id - b.id));
      return ok({
        filtro,
        hoje: h0,
        total_pendente: dinheiro(contas.filter((c) => c.status === "Pendente").reduce((s, c) => s + c.valor, 0)),
        contas: lista.map((c) => ({
          id: c.id, descricao: c.descricao, valor: dinheiro(c.valor), data_vencimento: c.data_vencimento,
          fornecedor_nome: fornecedores.find((f) => f.id === c.fornecedor_id)?.nome || "Sem fornecedor",
          status: c.status, parcela_texto: `${c.parcela_atual}/${c.total_parcelas}`, categoria: c.categoria,
          vencida: c.status === "Pendente" && c.data_vencimento < h0,
        })),
        fornecedores: fornecedores.map((f) => ({ ...f })),
      });
    },
    conta_pagar_criar: guarda(async (descricao, valor, dataVencimento, fornecedorId = null, categoria = "Outro", totalParcelas = 1, observacao = "") => {
      const err = guardarSimulado("contas_pagar"); if (err) return err;
      const v = parseValor(valor, "Valor inválido.", "Valor inválido.");
      if (!dataValida(dataVencimento)) throw new Error("Data de vencimento inválida (use AAAA-MM-DD).");
      if (!String(descricao || "").trim()) throw new Error("Preencha a descrição.");
      if (typeof totalParcelas === "number" && !Number.isInteger(totalParcelas)) throw new Error("Número de parcelas inválido (1 a 60).");
      const n = Number.parseInt(String(totalParcelas ?? 1).trim() || "1", 10);
      if (!/^\d+$/.test(String(totalParcelas ?? 1).trim() || "1") || n < 1 || n > 60) throw new Error("Número de parcelas inválido (1 a 60).");
      let forn = null;
      if (fornecedorId !== null && fornecedorId !== "" && fornecedorId !== 0 && fornecedorId !== "0") {
        forn = Number(fornecedorId);
        if (!fornecedores.some((f) => f.id === forn)) throw new Error("Fornecedor inválido.");
      }
      for (let p = 1; p <= n; p += 1) {
        contas.push({ id: proximaConta++, descricao: String(descricao).trim(), valor: Math.round((v / n) * 100) / 100, data_vencimento: somarDias(dataVencimento, 30 * (p - 1)), fornecedor_id: forn, status: "Pendente", parcela_atual: p, total_parcelas: n, categoria: String(categoria || "").trim() || "Outro" });
      }
      avisar("contas_pagar", "criada");
      return ok({ mensagem: "Conta registrada!", valor: dinheiro(v), parcelas: n });
    }),
    async conta_pagar_pagar(contaId) {
      const err = guardarSimulado("contas_pagar"); if (err) return err;
      const c = contaPendente(contaId); if (c.erro) return c.erro;
      c.conta.status = "Pago";
      gastos.push({ id: proximoGasto++, data: hojeISO(), valor: c.conta.valor, categoria: c.conta.categoria, descricao: `Pgto: ${c.conta.descricao}`, tipo: "Variável" });
      avisar("contas_pagar", "paga");
      avisar("gastos", "conta_paga");
      return ok({ mensagem: "Conta quitada com sucesso!" });
    },
    async conta_pagar_cancelar(contaId) {
      const err = guardarSimulado("contas_pagar"); if (err) return err;
      const c = contaPendente(contaId); if (c.erro) return c.erro;
      c.conta.status = "Cancelado";
      avisar("contas_pagar", "cancelada");
      return ok({ mensagem: "Conta cancelada." });
    },

    // ---- DRE, fluxo de caixa e comissões ----
    async dre_obter(periodo = "mes") {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const per = String(periodo || "mes");
      if (!["mes", "trimestre", "ano"].includes(per)) return fail("INVALID_INPUT", "Período inválido (mes, trimestre ou ano).");
      const k = { mes: 1, trimestre: 3, ano: 12 }[per];
      const hoje0 = new Date();
      const mesIni = per === "mes" ? hoje0.getMonth() : per === "trimestre" ? Math.floor(hoje0.getMonth() / 3) * 3 : 0;
      const p2 = (n) => String(n).padStart(2, "0");
      const vendas = 4200 * k, servicos = 650 * k, deducoes = 130 * k, cmv = 1900 * k, custoServ = 210 * k;
      const fixas = 420 * k, variaveis = 310 * k;
      const bruta = vendas + servicos, liquida = bruta - deducoes, lucroBruto = liquida - cmv - custoServ, resultado = lucroBruto - fixas - variaveis;
      return ok({
        periodo: per, inicio: `${hoje0.getFullYear()}-${p2(mesIni + 1)}-01`, fim: hojeISO(),
        receita_bruta: dinheiro(bruta), receita_vendas: dinheiro(vendas), receita_servicos: dinheiro(servicos), deducoes: dinheiro(deducoes),
        receita_liquida: dinheiro(liquida), cmv: dinheiro(cmv), custo_servicos: dinheiro(custoServ), custo_total: dinheiro(cmv + custoServ),
        lucro_bruto: dinheiro(lucroBruto), despesas_fixas: dinheiro(fixas), despesas_variaveis: dinheiro(variaveis), despesas_total: dinheiro(fixas + variaveis),
        resultado_operacional: dinheiro(resultado), contas_pagas: "0.00", resultado_liquido: dinheiro(resultado),
        margem_bruta: dinheiro((lucroBruto / liquida) * 100), margem_liquida: dinheiro((resultado / liquida) * 100),
      });
    },
    async dre_fluxo_caixa(dias = 90) {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      if (typeof dias === "boolean" || (typeof dias === "number" && !Number.isInteger(dias)) || ![30, 60, 90].includes(Number(String(dias).trim()))) return fail("INVALID_INPUT", "Horizonte inválido (30, 60 ou 90 dias).");
      const n = Number(dias);
      const base = [];
      for (const c of contas.filter((x) => x.status === "Pendente")) {
        if (c.data_vencimento >= hojeISO() && c.data_vencimento <= somarDias(hojeISO(), n)) base.push({ data: c.data_vencimento, tipo: "saida", descricao: c.descricao, v: -c.valor });
      }
      base.push({ data: somarDias(hojeISO(), 7), tipo: "saida_fixa", descricao: "Aluguel da loja", v: -420 });
      for (let d = 1; d <= n; d += 7) base.push({ data: somarDias(hojeISO(), d), tipo: "projecao_vendas", descricao: "Projeção vendas (semana)", v: 980 });
      base.sort((a, b) => (a.data < b.data ? -1 : a.data > b.data ? 1 : 0));
      const rotulos = { saida: "Saída", saida_fixa: "Saída fixa", entrada: "Entrada", projecao_vendas: "Projeção de vendas" };
      let acc = saldo();
      return ok({
        dias: n, saldo_atual: dinheiro(saldo()), media_diaria_vendas: dinheiro(140),
        projecao: base.map((i) => { acc += i.v; return { data: i.data, tipo: i.tipo, tipo_rotulo: rotulos[i.tipo], descricao: i.descricao, valor: dinheiro(i.v), saldo_acumulado: dinheiro(acc) }; }),
      });
    },
    async dre_comissoes(periodo = "mes") {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const per = String(periodo || "mes");
      if (!["semana", "mes", "ano"].includes(per)) return fail("INVALID_INPUT", "Período inválido (semana, mes ou ano).");
      const k = { semana: 1, mes: 4, ano: 48 }[per];
      return ok({
        periodo: per, periodo_inicio: hojeISO(),
        vendas: [
          { vendedor: "Lucas", taxa_comissao: "5.00", num_vendas: 6 * k, faturamento: dinheiro(900 * k), lucro: dinheiro(380 * k), comissao: dinheiro(45 * k) },
          { vendedor: "Marina", taxa_comissao: "3.50", num_vendas: 4 * k, faturamento: dinheiro(700 * k), lucro: dinheiro(290 * k), comissao: dinheiro(24.5 * k) },
          { vendedor: "Beto (vendedor removido)", taxa_comissao: "0.00", num_vendas: 1, faturamento: "80.00", lucro: "30.00", comissao: "0.00" },
        ],
        servicos: [{ vendedor: "Marina", taxa_comissao: "3.50", num_servicos: 2 * k, faturamento: dinheiro(260 * k), comissao: dinheiro(9.1 * k) }],
        total_vendas: dinheiro(69.5 * k), total_servicos: dinheiro(9.1 * k), total: dinheiro(78.6 * k),
      });
    },

    // ---- RELATÓRIO (espelha bridge/relatorio_bridge.py e services/relatorio_service.py) ----
    async relatorio_dashboard() {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const abertas = fiadosMock.filter((f) => f.status === "Pendente");
      return ok({
        faturamento_hoje: dinheiro(vendasMock.filter((v) => v.data_venda.startsWith(hoje) && v.status === "Concluída").reduce((s, v) => s + v.valor_total, 0)),
        qtd_vendas_hoje: 2,
        lucro_mes: dinheiro(1280),
        faturamento_mes: dinheiro(3650),
        faturamento_mes_anterior: dinheiro(3100),
        variacao_mensal_pct: dinheiro(17.74),
        fiado_pendente: dinheiro(abertas.reduce((s, f) => s + f.valor, 0)),
        previsao_gastos: { valor: dinheiro(668.4), detalhes: "Média dos últimos 3 mês(es) com gastos." },
        alertas_estoque: [{ nome: "Linha 10 branca", quantidade: 2, estoque_minimo: 10 }, { nome: "Botão 15mm", quantidade: 0, estoque_minimo: 20 }],
        alertas_validade: [
          { nome: "Cola de tecido", quantidade: 6, data_validade: somarDias(hoje, -2), vencido: true },
          { nome: "Spray fixador", quantidade: 3, data_validade: somarDias(hoje, 4), vencido: false },
        ],
      });
    },
    async relatorio_vendas(periodo = "mes") {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const per = String(periodo || "mes").trim();
      if (!["hoje", "semana", "mes", "ano", "todos"].includes(per)) return fail("INVALID_INPUT", "Período inválido (hoje, semana, mes, ano ou todos).");
      const itens = vendasMock.filter((v) => v.status !== "Cancelada"); // totais/KPIs sem canceladas
      return ok({
        periodo: per,
        itens: vendasMock.map((v) => ({ ...v, valor_total: dinheiro(v.valor_total), lucro: dinheiro(v.lucro), cancelavel: v.status === "Concluída" && Boolean(v.transacao_id) })),
        truncado: false,
        total_valor: dinheiro(itens.reduce((s, v) => s + v.valor_total, 0)),
        total_lucro: dinheiro(itens.reduce((s, v) => s + v.lucro, 0)),
        qtd_vendas: new Set(itens.map((v) => v.transacao_id)).size,
        formas_pagamento_mes: [{ forma: "PIX", total: dinheiro(1900), qtd: 21 }, { forma: "Dinheiro", total: dinheiro(1250), qtd: 14 }, { forma: "Cartão Crédito", total: dinheiro(500), qtd: 6 }],
      });
    },
    async relatorio_lucro_ranking() {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const dias = Array.from({ length: 10 }, (_, i) => somarDias(hoje, i - 9));
      return ok({
        lucros_periodo: {
          hoje: { lucro: dinheiro(95), faturamento: dinheiro(260) },
          semana: { lucro: dinheiro(410), faturamento: dinheiro(1120) },
          mes: { lucro: dinheiro(1280), faturamento: dinheiro(3650) },
          ano: { lucro: dinheiro(9870), faturamento: dinheiro(28400) },
        },
        ranking_vendidos: [
          { nome: "Camisa Básica", quantidade: 42, faturamento: dinheiro(1680), lucro: dinheiro(620) },
          { nome: "Bermuda Jeans", quantidade: 18, faturamento: dinheiro(1260), lucro: dinheiro(410) },
          { nome: "Meia Esportiva", quantidade: 60, faturamento: dinheiro(720), lucro: dinheiro(250) },
        ],
        ranking_lucro: [
          { nome: "Camisa Básica", tamanho: "M", quantidade: 24, faturamento: dinheiro(960), lucro: dinheiro(380) },
          { nome: "Bermuda Jeans", tamanho: "42", quantidade: 18, faturamento: dinheiro(1260), lucro: dinheiro(410) },
        ],
        curva_abc: {
          itens: [
            { nome: "Camisa Básica", quantidade: 42, faturamento: dinheiro(1680), lucro: dinheiro(620), pct: dinheiro(46.03), pct_acum: dinheiro(46.03), classe: "A" },
            { nome: "Bermuda Jeans", quantidade: 18, faturamento: dinheiro(1260), lucro: dinheiro(410), pct: dinheiro(34.52), pct_acum: dinheiro(80.55), classe: "B" },
            { nome: "Meia Esportiva", quantidade: 60, faturamento: dinheiro(720), lucro: dinheiro(250), pct: dinheiro(19.73), pct_acum: dinheiro(100), classe: "C" },
          ],
          contagem: { A: 1, B: 1, C: 1 },
        },
        serie_diaria: dias.map((dia, i) => ({ dia, faturamento: dinheiro(180 + ((i * 53) % 190)), lucro: dinheiro(60 + ((i * 29) % 70)) })),
      });
    },
    async relatorio_fiados(status = "Pendente") {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const st = String(status || "Pendente").trim();
      if (!["Pendente", "Pago", "Todos"].includes(st)) return fail("INVALID_INPUT", "Status inválido (Pendente, Pago ou Todos).");
      const itens = fiadosMock.filter((f) => st === "Todos" || f.status === st);
      return ok({
        status: st,
        total_pendente: dinheiro(fiadosMock.filter((f) => f.status === "Pendente").reduce((s, f) => s + f.valor, 0)),
        itens: itens.map((f) => ({ ...f, valor: dinheiro(f.valor) })),
        truncado: false,
      });
    },
    relatorio_fiado_quitar: guarda(async (contaId) => {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const n = Number(contaId);
      if (!Number.isInteger(n) || String(contaId).trim() === "") return fail("INVALID_INPUT", "Selecione uma conta.");
      const f = fiadosMock.find((x) => x.id === n);
      if (!f) return fail("INVALID_INPUT", "Conta não encontrada.");
      if (f.status === "Pago") return fail("INVALID_INPUT", "Esta conta já consta como paga.");
      f.status = "Pago";
      avisar("fiados", "quitado");
      return ok({ mensagem: "Conta quitada!", conta_id: n });
    }),
    relatorio_fiado_cobranca: guarda(async (contaId, telefone = "") => {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const f = fiadosMock.find((x) => x.id === Number(contaId));
      if (!f) return fail("INVALID_INPUT", "Conta não encontrada.");
      if (f.status === "Pago") return fail("INVALID_INPUT", "Esta conta já consta como paga.");
      const dig = String(telefone || f.telefone || "").replace(/\D/g, "");
      if (!dig) return fail("INVALID_INPUT", `Cliente '${f.cliente}' não possui telefone cadastrado.\nDigite o WhatsApp com DDD (ex: 11999999999):`);
      if (dig.length < 8) return fail("INVALID_INPUT", "Número de telefone inválido ou incompleto.");
      const pix = "00020126360014BR.GOV.BCB.PIX0114pix@loja.com5204000053039865406" + dinheiro(f.valor).replace(".", "") + "5802BR5909Loja Mock6006BRASIL6304ABCD";
      return ok({
        conta_id: f.id, cliente: f.cliente, telefone: dig, telefone_whatsapp: dig.startsWith("55") || dig.length > 11 ? dig : `55${dig}`, valor: dinheiro(f.valor),
        mensagem: `Olá, *${f.cliente}*! Tudo bem?\n\nPassando para lembrar do lançamento em aberto na *Loja Mock*:\n• *Referência:* Conta #${f.id}\n• *Vencimento:* ${f.vencimento}\n• *Valor:* R$ ${dinheiro(f.valor)}\n\n💠 *Chave PIX:* pix@loja.com\n📋 *PIX Copia e Cola:*\n${pix}\n\nMuito obrigado!`,
        payload_pix: pix, origem_pix: "chave_estatica",
      });
    }),
    async relatorio_historico(periodo = "Histórico Completo", tipo = "Tudo") {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      if (!["Histórico Completo", "Hoje", "Últimos 7 dias", "Últimos 30 dias"].includes(periodo)) return fail("INVALID_INPUT", "Período inválido.");
      if (!["Tudo", "Venda", "Estoque", "Financeiro", "Sistema"].includes(tipo)) return fail("INVALID_INPUT", "Tipo inválido.");
      const termos = { Venda: ["venda", "saída"], Estoque: ["produto", "estoque", "kit"], Financeiro: ["gasto", "saldo", "pagamento"], Sistema: ["login", "config"] }[tipo];
      const itens = historicoMock.filter((r) => !termos || termos.some((t) => r.acao.toLowerCase().includes(t)));
      return ok({ periodo, tipo, total: itens.length, truncado: false, itens });
    },
    relatorio_historico_exportar: guarda(async (pastaId, periodo = "Histórico Completo", tipo = "Tudo") => {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      if (!ID_ARQUIVO.test(String(pastaId || ""))) return fail("PERMISSION_DENIED", "Seleção de arquivo inválida. Escolha o arquivo pelo seletor do aplicativo.");
      return ok({ arquivo: `historico_${hoje.replaceAll("-", "")}_101500.csv`, linhas: historicoMock.length, mensagem: "Relatório exportado!" });
    }),
    relatorio_pacote_contador: guarda(async (pastaId, competencia = "") => {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      if (!ID_ARQUIVO.test(String(pastaId || ""))) return fail("PERMISSION_DENIED", "Seleção de arquivo inválida. Escolha o arquivo pelo seletor do aplicativo.");
      const comp = String(competencia || "").trim() || hoje.slice(0, 7);
      if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(comp)) return fail("INVALID_INPUT", "Competência inválida. Use AAAA-MM (ex: 2026-03).");
      return ok({ arquivo: `pacote_contador_${comp}.zip`, competencia: comp, qtd_vendas: 35, qtd_entradas: 4, qtd_gastos: 9, qtd_xmls: 2, mensagem: "Arquivo ZIP gerado com sucesso." });
    }),
    async relatorio_fechamentos(periodo = "30") {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const per = String(periodo === "" || periodo == null ? "30" : periodo).trim();
      if (!["30", "90", "365", "todos"].includes(per)) return fail("INVALID_INPUT", "Período inválido (30, 90, 365 ou todos).");
      const fmt = (c) => ({ ...c, ...Object.fromEntries(["valor_abertura", "total_vendas", "total_dinheiro", "total_pix", "total_cartao", "total_fiado", "total_sangrias", "total_suprimentos", "esperado", "informado", "diferenca"].map((k) => [k, dinheiro(c[k])])), divergente: Number(c.diferenca) !== 0 });
      const itens = fechamentosMock.map(fmt);
      return ok({
        periodo: per, itens, truncado: false,
        total_vendas: dinheiro(fechamentosMock.reduce((s, c) => s + c.total_vendas, 0)),
        total_diferenca: dinheiro(fechamentosMock.reduce((s, c) => s + c.diferenca, 0)),
        qtd_divergentes: fechamentosMock.filter((c) => c.diferenca !== 0).length,
      });
    },
    relatorio_fechamento_pdf: guarda(async (caixaId, pastaId) => {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      if (!ID_ARQUIVO.test(String(pastaId || ""))) return fail("PERMISSION_DENIED", "Seleção de arquivo inválida. Escolha o arquivo pelo seletor do aplicativo.");
      const n = Number(caixaId);
      if (!Number.isInteger(n) || String(caixaId).trim() === "") return fail("INVALID_INPUT", "Selecione um fechamento.");
      if (!fechamentosMock.some((c) => c.id === n)) return fail("INVALID_INPUT", "Fechamento não encontrado.");
      return ok({ arquivo: `fechamento_caixa_${n}_${hoje.replaceAll("-", "")}_101500.pdf`, caixa_id: n, mensagem: "Relatório de fechamento gerado!" });
    }),

    // Cancelamento de venda: método do PDV (congelado). Só entra no preview se o mock-bridge ainda não o definir.
    ...(window.pywebview?.api?.pdv_cancelar_venda
      ? {}
      : {
          pdv_cancelar_venda: guarda(async (transacaoId, motivo, grantId = null) => {
            const err = guardarSimulado("vender"); if (err) return err;
            const tx = String(transacaoId || "").trim();
            if (!tx) return fail("INVALID_INPUT", "Informe o código da transação.");
            if (!String(motivo || "").trim()) return fail("INVALID_INPUT", "Informe o motivo do cancelamento.");
            if (!grantId) return fail("PERMISSION_DENIED", "Autorização de supervisor obrigatória.");
            const linhas = vendasMock.filter((v) => v.transacao_id === tx);
            if (!linhas.length) return fail("INVALID_INPUT", "Venda não encontrada.");
            linhas.forEach((v) => { v.status = "Cancelada"; });
            return ok({ cancelada: true, transacao_id: tx });
          }),
        }),
  };
}
