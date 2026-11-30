import { criarMockCatalogo } from "./mock/catalogo.js";
import { criarMockFinanceiro } from "./mock/financeiro.js";
import { criarMockOperacao } from "./mock/operacao.js";

// Ponte falsa para preview local da SPA (somente desenvolvimento — fora do build).
// Permite escolher perfil, tema, nicho e modo de resposta via barra de preview ou query string.

const params = new URLSearchParams(location.search);
const STORAGE_KEY = "estoke.preview.cfg";

function readCfg() {
  let salvo = {};
  try {
    salvo = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || "{}") || {};
  } catch {
    salvo = {};
  }
  return {
    perfil: params.get("perfil") || salvo.perfil || "admin",
    theme: params.get("theme") || salvo.theme || "light",
    efeitos: params.get("efeitos") ?? salvo.efeitos ?? "",
    nicho: params.get("nicho") || salvo.nicho || "variados",
    modoErro: params.get("modo_erro") || salvo.modoErro || "normal",
    rotaInicial: params.get("route") || "",
    clean: params.get("clean") === "1",
    tefMode: params.get("tef_mode") || salvo.tefMode || "aprovado",
    // tef=0 simula loja sem Point configurada (só pela URL; não persiste na sessão)
    tefConfigurado: params.get("tef") !== "0",
    nfceMode: params.get("nfce_mode") || salvo.nfceMode || "autorizado",
    mpOffline: params.get("mp_offline") === "1" || salvo.mpOffline === true,
    caixaModo: params.get("caixa") || salvo.caixaModo || "auto",
  };
}

export const previewCfg = readCfg();

export function savePreviewCfg(patch) {
  Object.assign(previewCfg, patch);
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(previewCfg));
  } catch {
    /* ignora */
  }
}

const PERFIS_INFO = {
  admin: { id: 1, nome: "Brian (Admin)", perfil: "admin", loja_id: 1, emoji: "👑" },
  gerente: { id: 2, nome: "Marina (Gerente)", perfil: "gerente", loja_id: 1, emoji: "📊" },
  vendedor: { id: 3, nome: "Lucas (Vendedor)", perfil: "vendedor", loja_id: 1, emoji: "🛒" },
  caixa: { id: 4, nome: "Carla (Caixa)", perfil: "caixa", loja_id: 1, emoji: "💰" },
};

const PERMISSOES = {
  admin: new Set(["tudo"]),
  gerente: new Set([
    "ver_relatorio", "ver_config", "vender", "editar", "remover", "adicionar",
    "gastos", "caixa", "kits", "clientes", "fornecedores", "vendedores",
    "categorias", "insumos", "producao", "mesas", "contas_pagar", "etiquetas", "chat_ia",
  ]),
  vendedor: new Set(["vender", "adicionar", "clientes", "kits", "chat_ia", "etiquetas"]),
  caixa: new Set(["vender", "caixa", "clientes"]),
};

const NICHO_TITLES = {
  variados: "Comércio Geral",
  restaurante: "Restaurante & Bar",
  padaria_acougue: "Padaria & Açougue",
  loja_roupa: "Loja de Roupas Geral",
  artesanato: "Artesanato & Handmade",
};

const NICHOS_OS = {
  restaurante: {
    title: "Pedidos",
    titulo_limpo: "Pedidos",
    status_inicial_padrao: "Concluído",
    equip_label: "Prato / Pedido:",
    equip_placeholder: "Ex: X-Burguer, Pizza Calabresa, Combo 1...",
    statuses: ["Recebido", "Preparando", "Pronto", "Entregue", "Concluído"],
    colors: { "Recebido": "#3498DB", "Preparando": "#F39C12", "Pronto": "#27AE60", "Entregue": "#2ECC71", "Concluído": "#28a745" },
    icons: { "Recebido": "", "Preparando": "", "Pronto": "", "Entregue": "", "Concluído": "" },
  },
  padaria_acougue: {
    title: "Encomendas",
    titulo_limpo: "Encomendas",
    status_inicial_padrao: "Concluído",
    equip_label: "Produto / Encomenda:",
    equip_placeholder: "Ex: Bolo de Aniversário, 5kg Picanha, Pão Encomenda...",
    statuses: ["Recebido", "Em Preparo", "Pronto p/ Retirada", "Entregue", "Concluído"],
    colors: { "Recebido": "#3498DB", "Em Preparo": "#F39C12", "Pronto p/ Retirada": "#27AE60", "Entregue": "#2ECC71", "Concluído": "#28a745" },
    icons: { "Recebido": "", "Em Preparo": "", "Pronto p/ Retirada": "", "Entregue": "", "Concluído": "" },
  },
  loja_roupa: {
    title: "Ajustes e Costuras",
    titulo_limpo: "Ajustes e Costuras",
    status_inicial_padrao: "Concluído",
    equip_label: "Peça / Item:",
    equip_placeholder: "Ex: Vestido Longo, Calça Jeans (barra), Terno...",
    statuses: ["Recebido", "Em Ajuste", "Pronto p/ Retirada", "Entregue", "Concluído"],
    colors: { "Recebido": "#3498DB", "Em Ajuste": "#9B59B6", "Pronto p/ Retirada": "#27AE60", "Entregue": "#2ECC71", "Concluído": "#28a745" },
    icons: { "Recebido": "", "Em Ajuste": "", "Pronto p/ Retirada": "", "Entregue": "", "Concluído": "" },
  },
  artesanato: {
    title: "Encomendas",
    titulo_limpo: "Encomendas",
    status_inicial_padrao: "Concluído",
    equip_label: "Peça / Encomenda:",
    equip_placeholder: "Ex: Quadro Personalizado, Vaso Cerâmica, Kit Presente...",
    statuses: ["Recebido", "Em Produção", "Acabamento", "Pronto", "Entregue", "Concluído"],
    colors: { "Recebido": "#3498DB", "Em Produção": "#F39C12", "Acabamento": "#9B59B6", "Pronto": "#27AE60", "Entregue": "#2ECC71", "Concluído": "#28a745" },
    icons: { "Recebido": "", "Em Produção": "", "Acabamento": "", "Pronto": "", "Entregue": "", "Concluído": "" },
  },
  variados: {
    title: "Ordens de Serviço",
    titulo_limpo: "Ordens de Serviço",
    status_inicial_padrao: "Concluído",
    equip_label: "Equipamento / Item:",
    equip_placeholder: "Ex: iPhone 14, Notebook Dell, Motor X...",
    statuses: ["Recebido", "Em Análise", "Aguardando Peça", "Em Execução", "Pronto", "Entregue", "Concluído"],
    colors: { "Recebido": "#3498DB", "Em Análise": "#F39C12", "Aguardando Peça": "#E67E22", "Em Execução": "#9B59B6", "Pronto": "#27AE60", "Entregue": "#2ECC71", "Concluído": "#28a745" },
    icons: { "Recebido": "", "Em Análise": "", "Aguardando Peça": "", "Em Execução": "", "Pronto": "", "Entregue": "", "Concluído": "" },
  },
};

function temChave(chave) {
  const s = PERMISSOES[previewCfg.perfil] || new Set();
  return s.has("tudo") || s.has(chave);
}

const ok = (data = null) => ({ ok: true, data, error: null });
const fail = (code, message) => ({ ok: false, data: null, error: { code, message } });

function guardarSimulado(chave) {
  if (previewCfg.modoErro === "internal_error") return fail("INTERNAL_ERROR", "Erro interno. Consulte o log.");
  if (previewCfg.modoErro === "permission_denied") return fail("PERMISSION_DENIED", "Simulação: acesso negado pelo servidor.");
  if (chave && !temChave(chave)) return fail("PERMISSION_DENIED", `Seu perfil não possui permissão (${chave}).`);
  return null;
}

const LOJAS = [
  { id: 1, nome: "Matriz Centro", cnpj: "12.345.678/0001-90", endereco: "Av. Brasil, 100" },
  { id: 2, nome: "Filial Zona Sul", cnpj: "12.345.678/0002-71", endereco: "Rua das Flores, 45" },
];
let lojaAtiva = 1;
let logado = params.get("route") !== "/login" && params.get("logado") !== "0";
const metas = [
  { id: 1, titulo: "Fechar meta semanal de vendas", descricao: "", status: "Pendente", prazo: "2026-12-05", concluida: false },
];

// Estado mockado em memória para smokes de Caixa, OS e PDV
const rotaInit = previewCfg.rotaInicial || "";
const abrirCaixaInicial = previewCfg.caixaModo === "aberto" || (previewCfg.caixaModo === "auto" && rotaInit.includes("/t/vender"));
let caixaAtual = abrirCaixaInicial
  ? { id: 10, data_abertura: new Date().toISOString(), valor_abertura: "150.00", operador_nome: "Operador Preview", loja_id: 1 }
  : null;
let proximoCaixaId = 11;
const movimentacoes = { sangrias: [], suprimentos: [] };
const historicoCaixa = [
  {
    id: 9, data_abertura: "2026-11-27T08:00:00", data_fechamento: "2026-11-27T19:30:00",
    valor_abertura: 200.0, valor_fechamento: 1450.0, total_vendas: 1250.0,
    total_dinheiro: 1250.0, total_pix: 480.0, total_cartao: 620.0, diferenca: 0.0,
  },
];
let proximoOsId = 102;
const servicos = [
  {
    id: 101, data: "2026-11-28T08:30:00", cliente: "Marcos Oliveira", contato_cliente: "(11) 99999-1234",
    descricao: "Troca de tela e revisão completa", valor: "280.00", custo: "95.00",
    forma_pagamento: "PIX", observacao: "Prazo 2h", vendedor: "Ana Souza",
    status_os: "Em Execução", equipamento: "Notebook Lenovo IdeaPad",
  },
];

// Catálogo e estado PDV em memória
const CATALOGO_PDV = [
  { id: 1, type: "produto", nome: "Café Especial 500g", codigo_barras: "7890001", categoria: "Bebidas", unidade_medida: "un", preco: "25.00", preco_compra: "12.00", estoque: "20", preco_por_peso: false },
  { id: 2, type: "produto", nome: "Biscoito Integral", codigo_barras: "7890002", categoria: "Alimentos", unidade_medida: "un", preco: "10.00", preco_compra: "4.00", estoque: "30", preco_por_peso: false },
  { id: 3, type: "produto", nome: "Queijo Minas Frescal", codigo_barras: "7890003", categoria: "Laticínios", unidade_medida: "kg", preco: "42.00", preco_compra: "24.00", estoque: "12", preco_por_peso: true },
  { id: 4, type: "produto", nome: "Água Mineral 500ml", codigo_barras: "7890004", categoria: "Bebidas", unidade_medida: "un", preco: "4.50", preco_compra: "1.20", estoque: "60", preco_por_peso: false },
  { id: 5, type: "produto", nome: "Caderno Universitário 10M", codigo_barras: "7890005", categoria: "Papelaria", unidade_medida: "un", preco: "32.90", preco_compra: "18.00", estoque: "15", preco_por_peso: false },
];
const checkoutsPdv = new Map();
const tefTimersPdv = new Map();
let proximoVendaId = 501;
let rascunhoPdv = null;
let proximoSuspId = 1;
const suspensasPdv = [];
let ultimoCupomPdv = null;

function emitMock(evento, payload) {
  setTimeout(() => window.__estokeEmit && window.__estokeEmit(evento, payload), 0);
}

function hashHex64Mock(texto) {
  const seeds = [0x811c9dc5, 0x9e3779b1, 0x85ebca6b, 0xc2b2ae35, 0x27d4eb2f, 0x165667b1, 0xd3a2646c, 0xfd7046c5];
  for (let i = 0; i < texto.length; i += 1) {
    const ch = texto.charCodeAt(i);
    for (let j = 0; j < seeds.length; j += 1) {
      seeds[j] = Math.imul(seeds[j] ^ ((ch + i + j) & 0xff), 0x01000193) >>> 0;
    }
  }
  return seeds.map((s) => s.toString(16).padStart(8, "0")).join("");
}

// Misto (mais de uma forma) aceita no máximo 1 parcela de cartão — mesma regra de PdvVendaService.parcela_cartao_misto.
const MSG_MISTO_UMA_PARCELA_CARTAO = "O pagamento misto aceita só uma parcela de cartão por venda.";
function parcelaCartaoMistoMock(pagamentos) {
  if (!Array.isArray(pagamentos) || pagamentos.length < 2) return { parcela: null };
  const cartoes = pagamentos.filter((p) => p && (p.forma === "Cartão Débito" || p.forma === "Cartão Crédito"));
  if (cartoes.length > 1) return { erro: MSG_MISTO_UMA_PARCELA_CARTAO };
  if (!cartoes.length) return { parcela: null };
  return { parcela: { forma: cartoes[0].forma, cents: Math.round(Number(String(cartoes[0].valor).replace(",", ".")) * 100) } };
}

// Point configurada no preview (previewCfg.tefConfigurado === false simula loja sem maquininha integrada).
const pointConfiguradaMock = () => previewCfg.tefConfigurado !== false;

function calcularTotaisMock(itens, desconto = "0.00", tipoDesconto = "R$", pagamentos = null) {
  let subCents = 0;
  const itensHash = [];
  for (const it of (itens || [])) {
    const precoCents = Math.round(Number(String(it.preco || "0").replace(",", ".")) * 100);
    const qtdNum = Number(String(it.qtd || "0").replace(",", "."));
    subCents += Math.round(precoCents * qtdNum);
    itensHash.push({
      id: Number(it.id || 0),
      nome: String(it.nome || "").trim(),
      qtd: qtdNum.toFixed(3),
      preco: (precoCents / 100).toFixed(2),
    });
  }
  const dIn = Number(String(desconto || "0").replace(",", "."));
  let descCents = tipoDesconto === "%" ? Math.round(subCents * dIn / 100) : Math.round(dIn * 100);
  descCents = Math.min(subCents, Math.max(0, descCents));
  const totCents = subCents - descCents;
  const pct = subCents > 0 ? ((descCents / subCents) * 100) : 0;
  const subStr = (subCents / 100).toFixed(2);
  const descStr = (descCents / 100).toFixed(2);
  // Comparação exata em base 10.000 (equivalente a Decimal > 10.00%)
  const exigeSup = subCents > 0 && (descCents * 10000) > (subCents * 1000);
  const hashPayload = JSON.stringify({
    itens: itensHash,
    desconto: Number.isFinite(dIn) ? dIn.toFixed(2) : "0.00",
    tipo_desconto: tipoDesconto === "%" ? "%" : "R$",
  });
  const res = {
    subtotal: subStr,
    desconto_itens: "0.00",
    desconto_geral: descStr,
    desconto_total: descStr,
    desconto_pct: pct.toFixed(2),
    total: (totCents / 100).toFixed(2),
    limite_desc_pct: "10.00",
    exige_supervisor_desconto: exigeSup,
    hash_carrinho: hashHex64Mock(hashPayload),
  };
  if (Array.isArray(pagamentos)) {
    let somaCents = 0;
    for (const p of pagamentos) {
      const val = Number(String(p?.valor ?? "0").replace(",", "."));
      if (Number.isFinite(val) && val > 0) somaCents += Math.round(val * 100);
    }
    const faltaCents = Math.max(0, totCents - somaCents);
    res.soma_pagamentos = (somaCents / 100).toFixed(2);
    res.falta_pagar = (faltaCents / 100).toFixed(2);
    res.pagamentos_suficientes = somaCents >= totCents;
  }
  return res;
}

function qrSvgMock() {
  return '<svg viewBox="0 0 21 21" role="img" aria-label="QR Code PIX"><path d="M1,1h7v7h-7zM2,2v5h5v-5zM3,3h3v3h-3zM13,1h7v7h-7zM14,2v5h5v-5zM15,3h3v3h-3zM1,13h7v7h-7zM2,14v5h5v-5zM3,15h3v3h-3zM10,3h2v2h-2zM9,7h4v2h-4zM3,10h5v2h-5zM10,10h3v3h-3zM15,10h5v2h-5zM11,15h3v2h-3zM16,14h4v6h-4z" fill="currentColor"/></svg>';
}

function slugify(t) {
  return String(t || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-|-$/g, "").toLowerCase();
}

// Espelha BOTAO_ACAO_MAP (services/nicho_service.py) e PERMISSAO_MAP (services/auth_service.py):
// [texto do botão, chave de permissão, ação]. As telas das frentes são registradas pela ação.
function menuParaPerfil() {
  const itens = [
    ["Operação", [["CAIXA", "caixa", "caixa_dialog"], ["ANOTA TUDO", "vender", "anota_tudo_dialog"], ["MESAS", "mesas", "mesas_manager"],
      ["COMANDAS", "mesas", "comandas_dialog"], ["COZINHA", "mesas", "cozinha_dialog"], ["TROCAS", "vender", "trocas_dialog"], ["ETIQUETAS", "etiquetas", "etiquetas_dialog"]]],
    ["Catálogo", [["REPOSIÇÃO", "adicionar", "lista_reposicao"], ["KITS", "kits", "kit_manager"], ["INVENTÁRIO", "editar", "inventario_dialog"],
      ["COMPRAS", "adicionar", "sugestao_compras_dialog"], ["CATEGORIAS", "categorias", "categorias_manager"], ["FORNECEDORES", "fornecedores", "fornecedores_manager"],
      ["INSUMOS", "insumos", "insumos_manager"], ["PRODUÇÃO", "producao", "producao_dialog"], ["CLIENTES", "clientes", "clientes_manager"], ["VENDEDORES", "vendedores", "vendedores_dialog"]]],
    ["Financeiro", [["SALDO", "gastos", "saldo_dialog"], ["GASTOS", "gastos", "gastos_dialog"], ["CONTAS PAGAR", "contas_pagar", "contas_pagar_dialog"]]],
    ["Sistema & IA", [["CONFIG", "ver_config", "config_dialog"], ["CHAT IA", "chat_ia", "chat_ai"]]],
  ];
  const secoes = itens.map(([titulo, list]) => ({
    id: slugify(titulo),
    titulo,
    itens: list.map(([texto, chave, acao]) => ({ id: slugify(texto), texto, acao, permitido: temChave(chave) })),
  }));
  const topbar = [
    ["ADICIONAR", "adicionar"], ["VENDER", "vender"], ["SERVIÇO", "vender"],
    ["LISTA", "editar"], ["RELATORIO", "ver_relatorio"], ["DRE", "ver_relatorio"],
  ].map(([texto, chave]) => ({ id: slugify(texto), texto, acao: null, permitido: temChave(chave) }));
  return { nicho: previewCfg.nicho, secoes, topbar };
}

window.pywebview = {
  api: {
    async ping() { return ok({ pong: true }); },
    async get_bootstrap() {
      const u = PERFIS_INFO[previewCfg.perfil] || PERFIS_INFO.admin;
      return ok({
        app: "Estoke ao Cubo (Preview)",
        version: "4.6.1-dev",
        ui: "web",
        theme: previewCfg.theme,
        nicho: previewCfg.nicho,
        nicho_info: {
          key: previewCfg.nicho,
          title: NICHO_TITLES[previewCfg.nicho] || "Comércio Geral",
          icon: "",
          color: "#0A4174",
        },
        first_access_required: false,
        senha_padrao_ativa: false,
        trial: false,
        debug: false,
        efeitos_visuais: ["completo", "leve", "desligado"].includes(previewCfg.efeitos) ? previewCfg.efeitos : null,
        session: { autenticado: logado, usuario: logado ? u : null, loja_ativa_id: lojaAtiva },
      });
    },
    async get_theme() { return ok(previewCfg.theme); },
    async set_theme(t) {
      savePreviewCfg({ theme: t });
      const selTema = document.getElementById("pv-tema");
      if (selTema) selTema.value = t;
      return ok(t);
    },
    async get_efeitos_visuais() {
      // Público (r2), como na ponte real: a tela de login aplica a preferência.
      const ef = ["completo", "leve", "desligado"].includes(previewCfg.efeitos) ? previewCfg.efeitos : null;
      return ok({ efeitos_visuais: ef });
    },
    async set_efeitos_visuais(nivel) {
      if (!logado) return fail("NOT_AUTHENTICATED", "Faça login para continuar.");
      // Estrito (r2), como na ponte real: sem normalizar espaços ou maiúsculas.
      const alvo = nivel;
      if (typeof alvo !== "string" || !["completo", "leve", "desligado"].includes(alvo)) {
        return fail("INVALID_INPUT", "Nível de efeitos visuais inválido.");
      }
      savePreviewCfg({ efeitos: alvo });
      const selEf = document.getElementById("pv-efeitos");
      if (selEf) selEf.value = alvo;
      return ok({ efeitos_visuais: alvo });
    },
    async toggle_fullscreen() { return ok({ fullscreen: false }); },
    async check_updates_status() { return ok({ available: false, current_version: "4.6.1" }); },
    async get_first_access_catalog() { return ok({ nichos: [], termos: "Preview local.", ja_configurado: true }); },
    async complete_first_access() { return fail("PERMISSION_DENIED", "O primeiro acesso já foi concluído."); },
    async login(login) {
      logado = true;
      const u = PERFIS_INFO[previewCfg.perfil] || PERFIS_INFO.admin;
      return ok({ autenticado: true, usuario: { ...u, nome: login || u.nome }, loja_ativa_id: lojaAtiva, trocar_senha: false });
    },
    async logout() {
      logado = false;
      checkoutsPdv.clear();
      ultimoCupomPdv = null;
      return ok({ autenticado: false });
    },
    async get_current_session() {
      return ok({ autenticado: logado, usuario: logado ? PERFIS_INFO[previewCfg.perfil] : null, loja_ativa_id: lojaAtiva });
    },
    async get_sidebar_menu() { return ok(menuParaPerfil()); },
    async list_lojas() {
      const err = guardarSimulado("vender"); if (err) return err;
      return ok({ lojas: LOJAS, loja_ativa_id: lojaAtiva, pode_trocar: temChave("ver_config") });
    },
    async set_loja_ativa(id) {
      const err = guardarSimulado("ver_config"); if (err) return err;
      if (tefTimersPdv.size > 0) {
        emitMock("tef_close_blocked", { mensagem: "Existe pagamento na maquininha em andamento." });
        return fail("TEF_ACTIVE", "Existe pagamento na maquininha em andamento. Cancele antes de trocar a loja.");
      }
      lojaAtiva = Number(id);
      checkoutsPdv.clear();
      ultimoCupomPdv = null;
      return ok({ loja_ativa_id: lojaAtiva });
    },
    async get_resumo(p = "30d") {
      const err = guardarSimulado("vender"); if (err) return err;
      return ok({
        periodo: p, loja_id: lojaAtiva, inicio: "2026-11-01", fim: "2026-11-28",
        faturamento: "4280.50", faturamento_vendas: "3500.00", faturamento_servicos: "780.50",
        lucro_bruto: "1640.20", gastos: "410.00", resultado: "1230.20",
        qtd_vendas: 28, qtd_vendas_anterior: 22, ticket_medio: "125.00", servicos_concluidos: 5,
        faturamento_anterior: "3200.00", variacao_pct: "33.8", fiado_pendente: "150.00", vazio: false,
      });
    },
    async get_graficos(p = "30d") {
      const err = guardarSimulado("vender"); if (err) return err;
      return ok({
        periodo: p, loja_id: lojaAtiva, passo: "dia",
        serie: { rotulos: ["2026-11-26", "2026-11-27", "2026-11-28"], faturamento: ["1100.00", "1450.00", "1730.50"], lucro: ["420.00", "550.00", "670.20"] },
        pagamentos: [{ rotulo: "PIX", valor: "1800.00" }, { rotulo: "Dinheiro", valor: "1400.00" }, { rotulo: "Cartão", valor: "1080.50" }],
        categorias: [{ rotulo: "Geral", valor: "3500.00" }],
        gastos_categorias: [{ rotulo: "Operacional", valor: "410.00" }], vazio: false,
      });
    },
    async get_alertas() {
      const err = guardarSimulado("vender"); if (err) return err;
      return ok({ loja_id: lojaAtiva, validade: [], validade_total: 0, vencidos_total: 0, estoque_baixo: [], estoque_baixo_total: 0, outbox_nfce: { pendentes: 0, falhas: 0, total: 0 } });
    },
    async list_metas() {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      return ok([...metas]);
    },
    async create_meta(titulo, prazo = null) {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const m = { id: Date.now(), titulo, descricao: "", status: "Pendente", prazo, concluida: false };
      metas.unshift(m);
      return ok(m);
    },
    async toggle_meta(id) {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const m = metas.find((x) => x.id === id);
      if (m) m.concluida = !m.concluida;
      return ok(m || {});
    },
    async delete_meta(id) {
      const err = guardarSimulado("ver_relatorio"); if (err) return err;
      const idx = metas.findIndex((x) => x.id === id);
      if (idx >= 0) metas.splice(idx, 1);
      return ok({ deleted: true });
    },
    async autorizar_supervisor(login, senha, acao, contexto) {
      const err = guardarSimulado("vender"); if (err) return err;
      if (!login || !senha) return fail("INVALID_INPUT", "Preencha login e senha do supervisor.");
      if (senha === "errada") return fail("PERMISSION_DENIED", "Credenciais inválidas ou sem perfil Admin/Gerente.");
      return ok({ grant_id: `mock-grant-${acao}-${Date.now()}`, contexto });
    },
    // Caixa (Commit 1)
    async caixa_obter_estado() {
      const err = guardarSimulado("caixa"); if (err) return err;
      return ok({
        aberto: Boolean(caixaAtual),
        caixa: caixaAtual ? { ...caixaAtual } : null,
        movimentacoes: { sangrias: [...movimentacoes.sangrias], suprimentos: [...movimentacoes.suprimentos] },
        historico: [...historicoCaixa],
        isento_supervisor: temChave("ver_config"),
      });
    },
    async caixa_abrir(valorInicial) {
      const err = guardarSimulado("caixa"); if (err) return err;
      const v = Number(String(valorInicial || "0").replace(",", "."));
      caixaAtual = { id: ++proximoCaixaId, data_abertura: new Date().toISOString(), valor_abertura: v.toFixed(2), operador_nome: PERFIS_INFO[previewCfg.perfil].nome, loja_id: lojaAtiva };
      movimentacoes.sangrias = [];
      movimentacoes.suprimentos = [];
      return ok({ caixa: { ...caixaAtual }, mensagem: "Caixa aberto." });
    },
    async caixa_registrar_suprimento(valor, motivo = "Reforço de troco", observacao = "") {
      const err = guardarSimulado("caixa"); if (err) return err;
      const v = Number(String(valor || "0").replace(",", "."));
      movimentacoes.suprimentos.unshift({ id: Date.now(), data_hora: new Date().toISOString(), valor: v.toFixed(2), motivo, observacao });
      return ok({ mensagem: "Suprimento registrado com sucesso." });
    },
    async caixa_registrar_sangria(valor, motivo, observacao = "", grantId = null) {
      const err = guardarSimulado("caixa"); if (err) return err;
      if (!temChave("ver_config") && !grantId) return fail("PERMISSION_DENIED", "Autorização de supervisor obrigatória.");
      const v = Number(String(valor || "0").replace(",", "."));
      movimentacoes.sangrias.unshift({ id: Date.now(), data_hora: new Date().toISOString(), valor: v.toFixed(2), motivo, observacao });
      return ok({ mensagem: "Sangria registrada com sucesso." });
    },
    async caixa_abrir_gaveta(grantId = null) {
      const err = guardarSimulado("caixa"); if (err) return err;
      if (!temChave("ver_config") && !grantId) return fail("PERMISSION_DENIED", "Autorização de supervisor obrigatória.");
      return ok({ enviado: true, supervisor_nome: "Gerente Preview" });
    },
    async caixa_fechar(dinheiro = null, pix = null, cartao = null) {
      const err = guardarSimulado("caixa"); if (err) return err;
      for (const v of [dinheiro, pix, cartao]) {
        if (v === null || v === undefined || String(v).trim() === "") {
          return fail("INVALID_INPUT", "Informe o valor contado (digite 0 se não houver)");
        }
      }
      const d = Number(String(dinheiro).replace(",", "."));
      const p = Number(String(pix).replace(",", "."));
      const c = Number(String(cartao).replace(",", "."));
      const abertura = Number(caixaAtual?.valor_abertura || 0);
      const espDin = abertura + 150.0;
      const dif = d - espDin;
      const fechado = {
        id: caixaAtual?.id || 10, data_abertura: caixaAtual?.data_abertura || new Date().toISOString(),
        data_fechamento: new Date().toISOString(), valor_abertura: abertura, valor_fechamento: d,
        total_vendas: 150.0, total_dinheiro: 150.0, total_pix: p, total_cartao: c, diferenca: dif,
      };
      historicoCaixa.unshift(fechado);
      caixaAtual = null;
      return ok({
        esperado_dinheiro: espDin.toFixed(2), informado_dinheiro: d.toFixed(2), diferenca_dinheiro: dif.toFixed(2),
        esperado_pix: p.toFixed(2), conferido_pix: p.toFixed(2),
        esperado_cartao: c.toFixed(2), conferido_cartao: c.toFixed(2),
        resumo_texto: `Esperado: R$ ${espDin.toFixed(2)} | Contado: R$ ${d.toFixed(2)} | Diferença: R$ ${dif.toFixed(2)}`,
      });
    },
    // Serviço / OS (Commit 2)
    async servico_carregar_config_e_auxiliares() {
      const err = guardarSimulado("vender"); if (err) return err;
      return ok({
        nicho: previewCfg.nicho,
        os_config: NICHOS_OS[previewCfg.nicho] || NICHOS_OS.variados,
        clientes: [
          { nome: "Consumidor Final", contato: "" },
          { nome: "Marcos Oliveira", contato: "(11) 99999-1234" },
          { nome: "Fernanda Costa", contato: "(11) 98888-4321" },
        ],
        vendedores: ["", "Ana Souza", "Carlos Silva"],
        vendedor_turno: "Ana Souza",
        formas_pagamento: ["Dinheiro", "PIX", "Cartão Débito", "Cartão Crédito", "Transferência", "Fiado"],
      });
    },
    async servico_listar(dias = 90, status = "", busca = "") {
      const err = guardarSimulado("vender"); if (err) return err;
      let lista = [...servicos];
      if (status) lista = lista.filter((s) => s.status_os === status);
      if (busca) {
        const q = busca.toLowerCase();
        lista = lista.filter((s) => `${s.cliente} ${s.descricao} ${s.equipamento}`.toLowerCase().includes(q));
      }
      return ok({ servicos: lista });
    },
    async servico_registrar(payload) {
      const err = guardarSimulado("vender"); if (err) return err;
      const cfg = NICHOS_OS[previewCfg.nicho] || NICHOS_OS.variados;
      const item = {
        id: ++proximoOsId, data: new Date().toISOString(),
        cliente: payload.cliente || "Consumidor Final",
        contato_cliente: payload.contato_cliente || "",
        descricao: payload.descricao || "Serviço",
        valor: Number(String(payload.valor || "0").replace(",", ".")).toFixed(2),
        custo: Number(String(payload.custo || "0").replace(",", ".")).toFixed(2),
        forma_pagamento: payload.forma_pagamento || "Dinheiro",
        observacao: payload.observacao || "",
        vendedor: payload.vendedor || "",
        status_os: payload.status_os || cfg.statuses[cfg.statuses.length - 1],
        equipamento: payload.equipamento || "",
      };
      servicos.unshift(item);
      return ok({ servico_id: item.id, valor: item.valor });
    },
    async servico_avancar_status(servicoId) {
      const err = guardarSimulado("vender"); if (err) return err;
      const cfg = NICHOS_OS[previewCfg.nicho] || NICHOS_OS.variados;
      const s = servicos.find((x) => x.id === Number(servicoId));
      if (!s) return fail("INVALID_INPUT", "OS não encontrada.");
      const idx = cfg.statuses.indexOf(s.status_os);
      s.status_os = cfg.statuses[Math.min((idx < 0 ? 0 : idx) + 1, cfg.statuses.length - 1)];
      return ok({ servico_id: s.id, status_os: s.status_os });
    },
    async servico_gerar_nota(servicoId) {
      const err = guardarSimulado("vender"); if (err) return err;
      const s = servicos.find((x) => x.id === Number(servicoId));
      if (!s) return fail("INVALID_INPUT", "OS não encontrada.");
      const txt = `NOTA DE SERVIÇO #${s.id}\nCliente: ${s.cliente}\nServiço: ${s.descricao}\nValor: R$ ${s.valor}\nPagamento: ${s.forma_pagamento}`;
      return ok({ servico_id: s.id, text_content: txt, wpp_content: `*Estoke ao Cubo*\n${txt}` });
    },
    // PDV (Commit 2 — Marco 3 Parte 2)
    async pdv_carregar_auxiliares() {
      const err = guardarSimulado("vender"); if (err) return err;
      return ok({
        caixa_aberto: Boolean(caixaAtual),
        caixa: caixaAtual,
        pode_abrir_caixa: temChave("caixa"),
        clientes: [
          { id: null, nome: "Consumidor Final", contato: "" },
          { id: 1, nome: "Marcos Oliveira", contato: "(11) 99999-1234" },
          { id: 2, nome: "João Fiado", contato: "(11) 98888-7777" },
        ],
        vendedores: ["", "Ana Souza", "Carlos Silva"],
        vendedor_turno: "Ana Souza",
        formas_pagamento: ["Dinheiro", "PIX", "Cartão Débito", "Cartão Crédito", "Fiado"],
        config_pdv: {
          desconto_max_sem_senha: "10.00",
          emitir_nfce_automatico: previewCfg.nfceMode === "pendente",
          nfce_configurada: true,
          tef_configurado: pointConfiguradaMock(),
          mp_point_device_id: pointConfiguradaMock() ? "PAX_A910_DEV" : "",
          pix_estatico_configurado: true,
          imprimir_direto: false,
        },
        rascunho: rascunhoPdv,
        suspensas_count: suspensasPdv.length,
        ultimo_cupom_disponivel: Boolean(ultimoCupomPdv),
        isento_supervisor: temChave("ver_config"),
        loja_id: lojaAtiva,
      });
    },
    async pdv_buscar_produtos(termo = "", limite = 50) {
      const err = guardarSimulado("vender"); if (err) return err;
      let bruto = String(termo || "").trim();
      let qtdDet = "1";
      let mult = false;
      const m = bruto.match(/^([0-9]+(?:[.,][0-9]+)?)\*(.+)$/);
      if (m) { qtdDet = m[1].replace(",", "."); bruto = m[2].trim(); mult = true; }
      const q = bruto.toLowerCase();
      if (q === "__xss__") {
        return ok({
          itens: [{
            id: 99,
            type: "produto",
            nome: '<img src=x onerror="window.__xss=1"> Cabo Blindado', // csp-ok: carga de teste de XSS (o texto nunca vira HTML)
            codigo_barras: "7890000000999",
            categoria: "Geral",
            unidade_medida: "un",
            preco: "15.00",
            preco_compra: "7.00",
            estoque: "10",
            preco_por_peso: false,
          }],
          quantidade_detectada: qtdDet,
          multiplicador_explicito: mult,
          termo_busca: bruto,
          loja_id: lojaAtiva,
        });
      }
      const lim = Math.max(1, Math.min(50, Number(limite || 50)));
      const lista = q ? CATALOGO_PDV.filter((p) => `${p.nome} ${p.codigo_barras} ${p.categoria}`.toLowerCase().includes(q)) : CATALOGO_PDV;
      return ok({ itens: lista.slice(0, lim), quantidade_detectada: qtdDet, multiplicador_explicito: mult, termo_busca: bruto, loja_id: lojaAtiva });
    },
    async pdv_calcular_totais(itens, desconto = "0.00", tipoDesconto = "R$", pagamentos = null) {
      const err = guardarSimulado("vender"); if (err) return err;
      return ok(calcularTotaisMock(itens, desconto, tipoDesconto, pagamentos));
    },
    async pdv_remover_item(itens, indice, grantId = null, _checkoutId = null) {
      const err = guardarSimulado("vender"); if (err) return err;
      if (!Array.isArray(itens) || !itens.length) return fail("INVALID_INPUT", "Carrinho vazio.");
      const idx = Number(indice);
      if (!Number.isInteger(idx) || idx < 0 || idx >= itens.length) return fail("INVALID_INPUT", "Índice do item fora do carrinho.");
      if (!temChave("ver_config") && !grantId) return fail("PERMISSION_DENIED", "Autorização de supervisor obrigatória para remover item.");
      const alvo = itens[idx];
      const novaLista = itens.filter((_, i) => i !== idx);
      return ok({ itens: novaLista, removido: { id: alvo.id, nome: alvo.nome, qtd: String(alvo.qtd) } });
    },
    async pdv_iniciar_checkout() {
      const err = guardarSimulado("vender"); if (err) return err;
      const cid = `chk-dev-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      checkoutsPdv.set(cid, { checkout_id: cid, finalized: null, invalidado: false, tefAprovados: [] });
      return ok({ checkout_id: cid, expira_em_segundos: 900 });
    },
    async pdv_gerar_pix_pdv(checkoutId, valor) {
      const err = guardarSimulado("vender"); if (err) return err;
      const valStr = Number(String(valor || "0").replace(",", ".")).toFixed(2);
      const offline = previewCfg.mpOffline;
      const copia = `00020126330014br.gov.bcb.pix01111234567890152040000530398654${String(valStr.length).padStart(2, "0")}${valStr}5802BR5909ESTOKE_V26009SAO_PAULO6304MOCK`;
      return ok({
        checkout_id: checkoutId,
        modo: offline ? "estatico_fallback" : "dinamico",
        copia_e_cola: copia,
        qr_svg: qrSvgMock(),
        payment_id: offline ? "" : `PIX-${Date.now()}`,
        valor: valStr,
        aviso: offline ? "Mercado Pago offline — QR PIX estático com valor gerado." : "",
      });
    },
    async pdv_iniciar_tef_point(checkoutId, valor, tipoCartao = "credit_card", parcelas = 1, _poll = 1.0, _to = null, dadosVenda = null) {
      const err = guardarSimulado("vender"); if (err) return err;
      if (!caixaAtual) return fail("INVALID_INPUT", "Abra o caixa para vender.");
      const ch = checkoutsPdv.get(checkoutId);
      if (!ch || ch.invalidado) return fail("INVALID_INPUT", "Checkout inválido ou expirado.");
      if (typeof valor === "number" && !Number.isInteger(valor)) return fail("INVALID_INPUT", "'valor' deve ser enviado como texto decimal.");
      const valNum = Number(String(valor || "").replace(",", "."));
      if (!Number.isFinite(valNum) || valNum <= 0) return fail("INVALID_INPUT", "'valor' deve ser maior que zero.");
      if (dadosVenda && typeof dadosVenda === "object") {
        if (!Array.isArray(dadosVenda.itens) || !dadosVenda.itens.length) return fail("INVALID_INPUT", "Carrinho vazio.");
        const totRes = calcularTotaisMock(dadosVenda.itens, dadosVenda.desconto, dadosVenda.tipo_desconto);
        if (totRes.exige_supervisor_desconto && !temChave("ver_config") && !dadosVenda.grant_desconto_id) {
          return fail("PERMISSION_DENIED", "Autorização de supervisor obrigatória para esta operação.");
        }
        // Misto: 1 parcela de cartão, valor da cobrança == parcela, tipo == forma e sem TEF prévio aprovado
        const mistoTef = pointConfiguradaMock() ? parcelaCartaoMistoMock(dadosVenda.pagamentos) : { parcela: null };
        if (mistoTef.erro) return fail("INVALID_INPUT", mistoTef.erro);
        if (mistoTef.parcela) {
          if (Math.round(valNum * 100) !== mistoTef.parcela.cents) {
            return fail("INVALID_INPUT", `O valor da cobrança na maquininha (R$ ${valNum.toFixed(2)}) deve ser igual à parcela de cartão do pagamento misto (R$ ${(mistoTef.parcela.cents / 100).toFixed(2)}).`);
          }
          if (String(tipoCartao || "").toLowerCase().includes("deb") !== (mistoTef.parcela.forma === "Cartão Débito")) {
            return fail("INVALID_INPUT", `O tipo de cartão da maquininha não corresponde à forma ${mistoTef.parcela.forma} do pagamento misto.`);
          }
          if (ch.tefAprovados.length) return fail("INVALID_INPUT", "A parcela de cartão deste pagamento misto já foi aprovada na maquininha.");
        }
      }
      const jobId = `tef-job-${Date.now()}`;
      const valStr = valNum.toFixed(2);
      const tefEntry = { cancelled: false, timers: [] };
      tefTimersPdv.set(jobId, tefEntry);

      emitMock("job_progress", { job_id: jobId, nome: "pdv_tef_point", data: { checkout_id: checkoutId, estado: "aguardando", mensagem: `Enviando R$ ${valStr} para a maquininha...` } });
      tefEntry.timers.push(setTimeout(() => {
        if (!tefEntry.cancelled) emitMock("job_progress", { job_id: jobId, nome: "pdv_tef_point", data: { checkout_id: checkoutId, estado: "processando", mensagem: "Aproxime ou insira o cartão na maquininha Point..." } });
      }, 1000));
      tefEntry.timers.push(setTimeout(() => {
        if (tefEntry.cancelled) return;
        tefTimersPdv.delete(jobId);
        if (previewCfg.tefMode === "recusado") {
          emitMock("job_done", { job_id: jobId, nome: "pdv_tef_point", ok: true, data: { aprovado: false, recusado: true, mensagem: "Cartão recusado na maquininha Point." }, error: null });
        } else if (previewCfg.tefMode === "cancelado") {
          emitMock("job_done", { job_id: jobId, nome: "pdv_tef_point", ok: true, data: { aprovado: false, cancelado: true, mensagem: "Transação cancelada no terminal." }, error: null });
        } else {
          if (ch) ch.tefAprovados.push({ payment_id: `PAY-${Date.now()}`, nsu: "NSU-DEV", valor: valStr });
          emitMock("job_done", { job_id: jobId, nome: "pdv_tef_point", ok: true, data: { aprovado: true, payment_id: "PAY-DEV", nsu: "NSU-DEV", valor: valStr }, error: null });
        }
      }, 5000));
      return ok({ job_id: jobId, checkout_id: checkoutId });
    },
    async pdv_cancelar_tef_point(jobId) {
      const err = guardarSimulado("vender"); if (err) return err;
      const entry = tefTimersPdv.get(jobId);
      if (entry) {
        entry.cancelled = true;
        entry.timers.forEach((t) => clearTimeout(t));
        tefTimersPdv.delete(jobId);
        emitMock("job_done", { job_id: jobId, nome: "pdv_tef_point", ok: true, data: { aprovado: false, cancelado: true, mensagem: "Cobrança cancelada na maquininha." }, error: null });
      }
      return ok({ job_id: jobId, cancelamento_solicitado: true });
    },
    async pdv_finalizar_venda(payload) {
      const err = guardarSimulado("vender"); if (err) return err;
      if (!caixaAtual) return fail("INVALID_INPUT", "Abra o caixa para vender.");
      if (!payload || typeof payload !== "object") return fail("INVALID_INPUT", "Payload da venda inválido.");
      const ch = checkoutsPdv.get(payload.checkout_id);
      if (!ch) return fail("INVALID_INPUT", "Checkout inválido ou expirado.");
      if (ch.invalidado) return fail("INVALID_INPUT", "Checkout invalidado após estorno. Inicie um novo checkout.");
      if (ch.finalized) return ok({ ...ch.finalized, idempotente: true });
      if (!Array.isArray(payload.itens) || !payload.itens.length) return fail("INVALID_INPUT", "Carrinho vazio.");
      for (const it of payload.itens) {
        if (!it || !it.id || !it.nome) return fail("INVALID_INPUT", "Item inválido no carrinho.");
        if (typeof it.qtd === "number" && !Number.isInteger(it.qtd)) return fail("INVALID_INPUT", "'qtd' deve ser texto decimal.");
        if (typeof it.preco === "number" && !Number.isInteger(it.preco)) return fail("INVALID_INPUT", "'preco' deve ser texto decimal.");
        if (!(Number(String(it.qtd).replace(",", ".")) > 0) || !(Number(String(it.preco).replace(",", ".")) > 0)) {
          return fail("INVALID_INPUT", "Quantidade e preço devem ser maiores que zero.");
        }
      }

      const totRes = calcularTotaisMock(payload.itens, payload.desconto, payload.tipo_desconto);
      if (totRes.exige_supervisor_desconto && !temChave("ver_config") && !payload.grant_desconto_id) {
        return fail("PERMISSION_DENIED", "Autorização de supervisor obrigatória para desconto.");
      }
      if (!Array.isArray(payload.pagamentos) || !payload.pagamentos.length) {
        return fail("INVALID_INPUT", "Informe ao menos uma forma de pagamento.");
      }
      const totalCents = Math.round(Number(totRes.total) * 100);
      let somaCents = 0;
      let outrosCents = 0;
      let hasDin = false;
      for (const p of payload.pagamentos) {
        if (!p || !p.forma) return fail("INVALID_INPUT", "Forma de pagamento inválida.");
        const vC = (p.valor === null || p.valor === undefined || String(p.valor).trim() === "") && payload.pagamentos.length === 1
          ? totalCents
          : Math.round(Number(String(p.valor).replace(",", ".")) * 100);
        if (!Number.isFinite(vC) || vC <= 0) return fail("INVALID_INPUT", `Valor inválido em pagamento(${p.forma}).`);
        somaCents += vC;
        if (p.forma === "Dinheiro") hasDin = true;
        else outrosCents += vC;
      }
      if (somaCents < totalCents) {
        const falta = ((totalCents - somaCents) / 100).toFixed(2);
        return fail("INVALID_INPUT", `Valor pago insuficiente. Faltam R$ ${falta}.`);
      }
      const clienteNome = String(payload.cliente || "Consumidor Final").trim() || "Consumidor Final";
      if (payload.pagamentos.some((p) => p.forma === "Fiado") && clienteNome === "Consumidor Final") {
        return fail("INVALID_INPUT", "Cliente obrigatório para venda fiado.");
      }
      // Misto com parcela de cartão: só grava com 1 TEF aprovado deste checkout de valor igual (nada é invalidado/estornado)
      // Sem Point o Misto grava manual (sem exigência de TEF nem limite de parcelas de cartão)
      // D8: com o interruptor "usar Point" desligado (usar_point === false) e sem TEF aprovado, o Misto é manual
      const pointNoMisto = pointConfiguradaMock() && !(payload.usar_point === false && !ch.tefAprovados.length);
      const mistoFin = pointNoMisto ? parcelaCartaoMistoMock(payload.pagamentos) : { parcela: null };
      if (mistoFin.erro) return fail("INVALID_INPUT", mistoFin.erro);
      if (mistoFin.parcela && (ch.tefAprovados.length !== 1 || Math.round(Number(ch.tefAprovados[0].valor) * 100) !== mistoFin.parcela.cents)) {
        return fail("INVALID_INPUT", `Pagamento misto: aprove na maquininha a parcela de cartão de R$ ${(mistoFin.parcela.cents / 100).toFixed(2)} antes de finalizar.`);
      }
      const esperadoDinCents = Math.max(0, totalCents - outrosCents);
      let trocoCents = 0;
      if (hasDin && payload.valor_recebido_dinheiro !== null && payload.valor_recebido_dinheiro !== undefined) {
        if (typeof payload.valor_recebido_dinheiro === "number" && !Number.isInteger(payload.valor_recebido_dinheiro)) {
          return fail("INVALID_INPUT", "'valor_recebido_dinheiro' deve ser texto decimal.");
        }
        const vrStr = String(payload.valor_recebido_dinheiro).trim();
        if (vrStr === "") return fail("INVALID_INPUT", "Informe um valor recebido em dinheiro válido ou envie null.");
        const recCents = Math.round(Number(vrStr.replace(",", ".")) * 100);
        if (!Number.isFinite(recCents) || recCents < 0) return fail("INVALID_INPUT", "Valor recebido em dinheiro inválido.");
        if (recCents < esperadoDinCents) {
          return fail("INVALID_INPUT", "Valor recebido em dinheiro menor que o total a pagar em dinheiro.");
        }
        trocoCents = Math.max(0, recCents - esperadoDinCents);
      }
      if (ch.tefAprovados.length && previewCfg.tefMode === "estorno_pendente") {
        ch.invalidado = true;
        ch.tefAprovados = [];
        emitMock("tef_estorno_pendente", {
          transacao_id: "tx-est-pend",
          pendencias: [{ nsu: "NSU-DEV", valor: (totalCents / 100).toFixed(2) }],
          mensagem: "Estorno pendente — não refaça a cobrança; acompanhe em Alertas",
        });
        return fail("INVALID_INPUT", "Erro ao gravar venda e falha no estorno TEF (estorno manual necessário): NSU-DEV");
      }
      const trocoStr = (trocoCents / 100).toFixed(2);
      const vid = proximoVendaId++;
      const txId = `txdev${vid}`;
      const pendente = Boolean(payload.emitir_nfce && previewCfg.nfceMode === "pendente");
      const cupomTxt = `=== CUPOM ESTOKE V2 ===\nVenda #${vid} (${txId})\nCliente: ${payload.cliente || "Consumidor Final"}\nTotal: R$ ${totRes.total}\nTroco: R$ ${trocoStr}\nNFC-e: ${pendente ? "PENDENTE OUTBOX" : (payload.emitir_nfce ? "AUTORIZADA" : "NAO EMITIDA")}`;
      ultimoCupomPdv = cupomTxt;
      rascunhoPdv = null;

      const res = {
        checkout_id: payload.checkout_id,
        venda_id: vid,
        transacao_id: txId,
        token_recibo: `tok-${txId}`,
        subtotal: totRes.subtotal,
        desconto: totRes.desconto_geral,
        total: totRes.total,
        troco: trocoStr,
        forma_pagamento: (payload.pagamentos || []).map((p) => p.forma).join(" + "),
        tef_integrado: ch.tefAprovados.length > 0,
        nfce: payload.emitir_nfce ? { status: pendente ? "pendente_emissao" : "autorizado", mensagem_sefaz: pendente ? "SEFAZ em contingência — aguardando worker Outbox." : "Autorizado" } : null,
        impressao_ok: true,
        impressao_erro: "",
        reimpressao_disponivel: true,
        cupom_texto: cupomTxt,
        loja_id: lojaAtiva,
        idempotente: false,
      };
      ch.finalized = res;
      return ok(res);
    },
    async pdv_salvar_rascunho(payload) { rascunhoPdv = payload?.itens?.length ? payload : null; return ok({ salvo: true }); },
    async pdv_limpar_rascunho() { rascunhoPdv = null; return ok({ limpo: true }); },
    async pdv_suspender_venda(payload) {
      const err = guardarSimulado("vender"); if (err) return err;
      const tot = calcularTotaisMock(payload.itens, payload.desconto, payload.tipo_desconto);
      const s = { id: proximoSuspId++, codigo: `SUS-${100 + proximoSuspId}`, tipo: "suspensa", cliente: payload.cliente || "Consumidor Final", total: tot.total, itens: payload.itens };
      suspensasPdv.unshift(s);
      return ok({ id: s.id, codigo: s.codigo, tipo: s.tipo, total: s.total });
    },
    async pdv_listar_suspensas() {
      const err = guardarSimulado("vender"); if (err) return err;
      return ok({ suspensas: suspensasPdv.map(({ id, codigo, tipo, cliente, total }) => ({ id, codigo, tipo, cliente, total })), loja_id: lojaAtiva });
    },
    async pdv_retomar_suspensa(id) {
      const err = guardarSimulado("vender"); if (err) return err;
      const idx = suspensasPdv.findIndex((x) => x.id === Number(id));
      if (idx < 0) return fail("INVALID_INPUT", "Suspensa não encontrada.");
      const [s] = suspensasPdv.splice(idx, 1);
      return ok(s);
    },
    async pdv_excluir_suspensa(id) {
      const idx = suspensasPdv.findIndex((x) => x.id === Number(id));
      if (idx >= 0) suspensasPdv.splice(idx, 1);
      return ok({ excluida: true, id });
    },
    async pdv_ler_peso_balanca() {
      const jobId = `bal-${Date.now()}`;
      setTimeout(() => emitMock("job_done", { job_id: jobId, nome: "pdv_balanca", ok: true, data: { peso_kg: "1.250" }, error: null }), 120);
      return ok({ job_id: jobId });
    },
    async pdv_decodificar_barcode_imagem() { return ok({ codigo: null }); },
    async pdv_reimprimir_ultimo_cupom() {
      if (!ultimoCupomPdv) return fail("INVALID_INPUT", "Nenhum cupom recente disponível para reimprimir.");
      return ok({ ok: true, origem: "sessao", mensagem: "Último cupom reenviado para impressão!" });
    },
  },
};

// Marco 4: métodos comuns (seleção de arquivo com identificador opaco, D4) e mocks por frente.
{
  const ctxMock = { ok, fail, previewCfg, emitMock, guardarSimulado };
  const comuns = {
    async selecionar_arquivo(tipos) {
      const lista = typeof tipos === "string" ? [tipos] : tipos || [];
      if (!lista.length || lista.some((t) => !["csv", "pdf", "xml", "imagem"].includes(t))) return fail("INVALID_INPUT", "Tipos de arquivo aceitos: csv, imagem, pdf, xml.");
      return ok({ id: `arq_mock${Date.now()}aaaaaaaaaaaaaaaa`, nome: `exemplo.${lista[0] === "imagem" ? "png" : lista[0]}`, tipo: "arquivo" });
    },
    async selecionar_pasta() { return ok({ id: `arq_mock${Date.now()}bbbbbbbbbbbbbbbb`, nome: "imagens", tipo: "pasta" }); },
  };
  Object.assign(window.pywebview.api, comuns, criarMockCatalogo(ctxMock), criarMockFinanceiro(ctxMock), criarMockOperacao(ctxMock));
}

window.__chamadas = [];
window.__cenarioAtual = "default";
{
  const apiBruta = window.pywebview.api;
  const apiGravada = {};
  for (const [metodo, fn] of Object.entries(apiBruta)) {
    apiGravada[metodo] = async function (...args) {
      const argsCopia = JSON.parse(JSON.stringify(args, (_k, v) => (v === undefined ? null : v)));
      const res = await fn.apply(apiBruta, args);
      window.__chamadas.push({
        cenario: window.__cenarioAtual || "default",
        perfil: previewCfg.perfil,
        metodo,
        args: argsCopia,
        ok: Boolean(res?.ok),
        error_code: res?.error?.code || null,
        retorno: res?.ok && res?.data && typeof res.data === "object"
          ? {
              checkout_id: res.data.checkout_id || null,
              grant_id: res.data.grant_id || null,
              hash_carrinho: res.data.hash_carrinho || null,
              id: res.data.id || null,
            }
          : null,
      });
      return res;
    };
  }
  window.pywebview.api = apiGravada;
}

if (previewCfg.rotaInicial) {
  location.hash = previewCfg.rotaInicial.startsWith("#") ? previewCfg.rotaInicial : `#${previewCfg.rotaInicial}`;
}

window.addEventListener("DOMContentLoaded", () => {
  window.dispatchEvent(new Event("pywebviewready"));
  const bar = document.getElementById("preview-bar");
  if (!bar || previewCfg.clean) {
    if (bar) bar.hidden = true;
    return;
  }
  const sPerfil = document.getElementById("pv-perfil");
  const sTema = document.getElementById("pv-tema");
  const sEfeitos = document.getElementById("pv-efeitos");
  const sNicho = document.getElementById("pv-nicho");
  const sErro = document.getElementById("pv-erro");
  if (sPerfil) sPerfil.value = previewCfg.perfil;
  if (sTema) sTema.value = previewCfg.theme;
  if (sEfeitos) sEfeitos.value = previewCfg.efeitos || "";
  if (sNicho) sNicho.value = previewCfg.nicho;
  if (sErro) sErro.value = previewCfg.modoErro;
  const recarregar = () => location.reload();
  sPerfil?.addEventListener("change", (e) => { savePreviewCfg({ perfil: e.target.value }); recarregar(); });
  sTema?.addEventListener("change", (e) => { savePreviewCfg({ theme: e.target.value }); recarregar(); });
  sEfeitos?.addEventListener("change", (e) => { savePreviewCfg({ efeitos: e.target.value }); recarregar(); });
  sNicho?.addEventListener("change", (e) => { savePreviewCfg({ nicho: e.target.value }); recarregar(); });
  sErro?.addEventListener("change", (e) => { savePreviewCfg({ modoErro: e.target.value }); recarregar(); });
});
