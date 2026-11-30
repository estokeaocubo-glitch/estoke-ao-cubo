// Mock da Frente B — financeiro/relatórios (Marco 4; somente desenvolvimento, fora do build).
// Só a frente dona edita este arquivo. Cada método espelha o contrato e as validações da ponte real
// e devolve o envelope { ok, data, error } pelos helpers recebidos em `ctx`.

const VALOR_MAXIMO = 999999999.99;
const CATEGORIAS_GASTO = ["Material", "Transporte", "Serviços", "Aluguel", "Outro"];
const TIPOS_GASTO = ["Variável", "Fixo"];
const ACOES_SIDEBAR = { SALDO: "saldo_dialog", GASTOS: "gastos_dialog", "CONTAS PAGAR": "contas_pagar_dialog" };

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

  // No preview o menu falso usa slug como `acao`; aqui ele passa a usar a ação real do BOTAO_ACAO_MAP
  // (as chaves registradas em pages/financeiro/index.js). Veja o pedido em tools/pedidos/B.md.
  const menuBase = window.pywebview?.api?.get_sidebar_menu;
  const menu = menuBase
    ? {
        async get_sidebar_menu() {
          const res = await menuBase();
          if (!res?.ok) return res;
          for (const secao of res.data.secoes || []) {
            for (const item of secao.itens || []) {
              const acao = ACOES_SIDEBAR[item.texto];
              if (acao) item.acao = acao;
            }
          }
          return res;
        },
      }
    : {};

  return {
    ...menu,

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
  };
}
