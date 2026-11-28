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
    nicho: params.get("nicho") || salvo.nicho || "variados",
    modoErro: params.get("modo_erro") || salvo.modoErro || "normal",
    rotaInicial: params.get("route") || "",
    clean: params.get("clean") === "1",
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
let logado = true;
const metas = [
  { id: 1, titulo: "Fechar meta semanal de vendas", descricao: "", status: "Pendente", prazo: "2026-12-05", concluida: false },
];

// Estado mockado em memória para smokes de Caixa e OS
let caixaAtual = null;
let proximoCaixaId = 10;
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

function slugify(t) {
  return String(t || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-|-$/g, "").toLowerCase();
}

function menuParaPerfil() {
  const itens = [
    ["Operação", [["CAIXA", "caixa"], ["ANOTA TUDO", "vender"], ["MESAS", "mesas"], ["ETIQUETAS", "etiquetas"]]],
    ["Catálogo", [["KITS", "kits"], ["INVENTÁRIO", "editar"], ["COMPRAS", "adicionar"], ["CLIENTES", "clientes"], ["VENDEDORES", "vendedores"]]],
    ["Financeiro", [["SALDO", "gastos"], ["GASTOS", "gastos"], ["CONTAS PAGAR", "contas_pagar"]]],
    ["Sistema & IA", [["CONFIG", "ver_config"], ["CHAT IA", "chat_ia"]]],
  ];
  const secoes = itens.map(([titulo, list]) => ({
    id: slugify(titulo),
    titulo,
    itens: list.map(([texto, chave]) => ({ id: slugify(texto), texto, acao: slugify(texto), permitido: temChave(chave) })),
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
    async toggle_fullscreen() { return ok({ fullscreen: false }); },
    async check_updates_status() { return ok({ available: false, current_version: "4.6.1" }); },
    async get_first_access_catalog() { return ok({ nichos: [], termos: "Preview local.", ja_configurado: true }); },
    async complete_first_access() { return fail("PERMISSION_DENIED", "O primeiro acesso já foi concluído."); },
    async login(login) {
      logado = true;
      const u = PERFIS_INFO[previewCfg.perfil] || PERFIS_INFO.admin;
      return ok({ autenticado: true, usuario: { ...u, nome: login || u.nome }, loja_ativa_id: lojaAtiva, trocar_senha: false });
    },
    async logout() { logado = false; return ok({ autenticado: false }); },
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
      lojaAtiva = Number(id);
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
  },
};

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
  const sNicho = document.getElementById("pv-nicho");
  const sErro = document.getElementById("pv-erro");
  if (sPerfil) sPerfil.value = previewCfg.perfil;
  if (sTema) sTema.value = previewCfg.theme;
  if (sNicho) sNicho.value = previewCfg.nicho;
  if (sErro) sErro.value = previewCfg.modoErro;
  const recarregar = () => location.reload();
  sPerfil?.addEventListener("change", (e) => { savePreviewCfg({ perfil: e.target.value }); recarregar(); });
  sTema?.addEventListener("change", (e) => { savePreviewCfg({ theme: e.target.value }); recarregar(); });
  sNicho?.addEventListener("change", (e) => { savePreviewCfg({ nicho: e.target.value }); recarregar(); });
  sErro?.addEventListener("change", (e) => { savePreviewCfg({ modoErro: e.target.value }); recarregar(); });
});
