// Registro de telas do Marco 4: cada frente registra as suas por AÇÃO (não por slug), porque
// botões de nicho diferentes caem na mesma ação (BOTAO_ACAO_MAP em services/nicho_service.py).
// Sidebar: chave = `acao` do item do menu (ex.: "kit_manager"). Topbar: chave = `t:<slug>` (ex.: "t:adicionar").
// Nenhuma frente edita este arquivo nem o main.js; cada uma só chama registrarTela no seu pages/<frente>/index.js.

const telas = new Map();
let atual = null;

/**
 * @param {string} chave  ação do menu ou "t:<slug>" da topbar
 * @param {{ render: (content: HTMLElement, ctx: object) => any, unmount?: () => void }} tela
 */
export function registrarTela(chave, tela) {
  if (!chave || typeof tela?.render !== "function") throw new Error(`Tela inválida para "${chave}".`);
  if (telas.has(chave)) throw new Error(`Tela já registrada para "${chave}".`);
  telas.set(chave, tela);
}

export function telaRegistrada(chave) {
  return telas.get(chave) || null;
}

/** Desmonta a tela registrada que estiver montada (troca de rota ou logout). */
export function desmontarTelaAtual() {
  if (atual?.unmount) {
    try { atual.unmount(); } catch (e) { console.error(e); }
  }
  atual = null;
}

export function montarTela(chave, content, ctx) {
  const tela = telas.get(chave);
  if (!tela) return false;
  desmontarTelaAtual();
  atual = tela;
  tela.render(content, ctx);
  return true;
}

export function chavesRegistradas() {
  return [...telas.keys()];
}
