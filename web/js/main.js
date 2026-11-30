// Entrada do frontend v2.0: bootstrap, guarda de rotas e atalhos globais.
import { h, mount, toast } from "./dom.js";
import { call, on } from "./bridge-client.js";
import { getState, setState, applyTheme } from "./state.js";
import { inicializarEfeitos, persistirEfeitosPendentes } from "./effects.js";
import { route, setGuard, start, navigate, resolve } from "./router.js";
import { bind, getScope, setScope, isEditable } from "./hotkeys.js";
import { renderLogin } from "./pages/login.js";
import { renderFirstAccess } from "./pages/first-access.js";
import { refreshDashboard, isDashboardMounted, initDashboardEvents } from "./pages/dashboard.js";
import { renderCaixa } from "./pages/caixa.js";
import { renderPdv, unmountPdv } from "./pages/pdv.js";
import { renderServico } from "./pages/servico.js";
import {
  mountShell, isShellMounted, unmountShell, renderHome, renderPlaceholder, toggleFullscreen, marcarAtivo,
} from "./pages/shell.js";
import { montarTela, desmontarTelaAtual, registrarTela } from "./telas/registro.js";
// Marco 4: cada frente registra suas telas ao ser importada (ver web/js/telas/registro.js).
import "./pages/catalogo/index.js";
import "./pages/financeiro/index.js";
import "./pages/operacao/index.js";

const app = document.getElementById("app");

async function carregarBootstrap() {
  const res = await call("get_bootstrap");
  if (!res.ok) {
    mount(
      app,
      h("div", { class: "boot" }, h("div", { class: "alert alert-danger" }, res.error?.message || "Falha ao iniciar o sistema."))
    );
    return false;
  }
  applyTheme(res.data.theme);
  setState({ bootstrap: res.data, session: res.data.session, theme: res.data.theme });
  await inicializarEfeitos(res.data.efeitos_visuais, Boolean(res.data.session?.autenticado));
  return true;
}

function autenticado() {
  return Boolean(getState().session?.autenticado);
}

async function logout() {
  const res = await call("logout");
  if (!res.ok) {
    toast(res.error?.message || "Não foi possível sair.", "warning");
    return;
  }
  desmontarTelaAtual();
  unmountShell();
  setState({ session: { autenticado: false, usuario: null, loja_ativa_id: null }, menu: null, lojas: null });
  await carregarBootstrap(); // reavalia dica de senha padrão
  navigate("/login");
}

async function comShell(render, manterEscopoPdv = false) {
  desmontarTelaAtual();
  if (!manterEscopoPdv && getScope() === "pdv") {
    unmountPdv();
    setScope(null);
  }
  if (!isShellMounted()) {
    mount(app, h("div", { class: "boot" }, "Abrindo…"));
    await mountShell(app, { onLogout: logout });
  }
  render();
}

// Guarda: primeiro acesso > login > shell.
setGuard((path) => {
  const { bootstrap } = getState();
  if (bootstrap?.first_access_required) return "/primeiro-acesso";
  if (path === "/primeiro-acesso") return autenticado() ? "/inicio" : "/login";
  if (!autenticado()) return "/login";
  if (path === "/login" || path === "/") return "/inicio";
  return null;
});

route("/primeiro-acesso", () => {
  unmountShell();
  renderFirstAccess(app, {
    onDone: async () => {
      await carregarBootstrap();
      navigate("/login");
    },
  });
});

route("/login", () => {
  unmountShell();
  renderLogin(app, {
    onLogged: (data) => {
      setState({ session: { autenticado: true, usuario: data.usuario, loja_ativa_id: data.loja_ativa_id } });
      persistirEfeitosPendentes();
      navigate("/inicio");
    },
  });
});

route("/inicio", () => comShell(renderHome));
// Núcleo registrado por ação: botões de nicho (ORDEM SERVIÇO, AJUSTES / ATELIÊ, BANHO & TOSA, LEITOR RÁPIDO...)
// caem nas mesmas telas que CAIXA, SERVIÇO e VENDER (BOTAO_ACAO_MAP em services/nicho_service.py).
registrarTela("caixa_dialog", { render: (content) => renderCaixa(content) });
registrarTela("servico_dialog", { render: (content) => renderServico(content) });
registrarTela("sell_product_dialog", { render: () => navigate("/t/vender", { replace: true }) });

// Pedido C6: trocar o tipo de negócio na Config muda o menu; remonta o shell na rota atual.
on("config_changed", (dados) => {
  if (dados?.dominio !== "nicho" || !isShellMounted()) return;
  desmontarTelaAtual();
  unmountShell();
  resolve();
});

route("/m/:slug", ({ slug }) => {
  if (slug === "caixa") {
    return comShell(() => {
      marcarAtivo("#/m/caixa");
      renderCaixa(document.getElementById("content"));
    });
  }
  return comShell(() => {
    // Tela registrada por uma frente (pela ação do item do menu); sem registro, segue o placeholder.
    const item = (getState().menu?.secoes || []).flatMap((s) => s.itens).find((i) => i.id === slug);
    if (item?.permitido && item.acao) {
      marcarAtivo(`#/m/${slug}`);
      if (montarTela(item.acao, document.getElementById("content"), { slug, acao: item.acao, item })) return;
    }
    renderPlaceholder("m", slug);
  });
});
route("/t/:slug", ({ slug }) => {
  if (slug === "vender") {
    return comShell(() => {
      marcarAtivo("#/t/vender");
      renderPdv(document.getElementById("content"));
    }, true);
  }
  if (slug === "servico") {
    return comShell(() => {
      marcarAtivo("#/t/servico");
      renderServico(document.getElementById("content"));
    });
  }
  return comShell(() => {
    const item = (getState().menu?.topbar || []).find((i) => i.id === slug);
    if (item?.permitido) {
      marcarAtivo(`#/t/${slug}`);
      if (montarTela(`t:${slug}`, document.getElementById("content"), { slug, item })) return;
    }
    renderPlaceholder("t", slug);
  });
});

// Atalhos globais (paridade com main.py do legado).
function irPara(path) {
  return () => {
    if (autenticado() && isShellMounted()) navigate(path);
  };
}
bind("Ctrl+N", irPara("/t/adicionar"));
bind("Ctrl+Shift+V", irPara("/t/vender"));
bind("Ctrl+E", irPara("/t/lista"));
bind("Ctrl+R", irPara("/t/relatorio"));
bind("Ctrl+G", irPara("/m/gastos"));
bind("Ctrl+K", irPara("/m/kits"));
bind("F5", async () => {
  if (!(autenticado() && isShellMounted() && location.hash === "#/inicio")) return;
  if (!isDashboardMounted()) {
    renderHome();
    return;
  }
  if (await refreshDashboard({ skeleton: true })) toast("Painel atualizado.", "success", 1500);
});
initDashboardEvents();
bind("F11", () => toggleFullscreen());
bind("Escape", () => {
  // Esc só sai da tela cheia (como no legado); fora dela não faz nada.
  if (getState().fullscreen) toggleFullscreen();
});

on("session_changed", (payload) => {
  if (payload && payload.autenticado === false && isShellMounted()) {
    unmountShell();
    setState({ session: { autenticado: false, usuario: null, loja_ativa_id: null } });
    navigate("/login");
  }
});

on("tef_close_blocked", (payload) => {
  toast(
    payload?.message || "Há um pagamento em andamento na maquininha. Cancele ou aguarde antes de fechar.",
    "warning",
    5000
  );
});

document.addEventListener("contextmenu", (ev) => {
  if (getState().bootstrap?.debug) return;
  if (!isEditable(ev.target)) ev.preventDefault();
});

function syncVisibilidadeAnimacoes() {
  const oculta = document.hidden || document.visibilityState === "hidden";
  document.documentElement.dataset.bgPaused = oculta ? "true" : "false";
  if (typeof document.getAnimations !== "function") return;
  for (const anim of document.getAnimations()) {
    try {
      if (oculta) {
        if (anim.playState === "running") anim.pause();
      } else if (anim.playState === "paused" && document.getElementById("bg-scene")?.dataset.pdvBusy !== "true") {
        anim.play();
      }
    } catch {
      /* ignora animações já finalizadas */
    }
  }
}

document.addEventListener("visibilitychange", syncVisibilidadeAnimacoes);
syncVisibilidadeAnimacoes();

(async function boot() {
  if (await carregarBootstrap()) start();
})();

