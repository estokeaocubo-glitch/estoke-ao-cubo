// Controle de níveis de efeito visual (completo | leve | desligado) com detecção
// automática de hardware/quadros no primeiro acesso e persistência por máquina via bridge.
import { call } from "./bridge-client.js";
import { setState } from "./state.js";

export const EFEITOS_VALIDOS = ["completo", "leve", "desligado"];
const CACHE_KEY = "estoke.efeitos_visuais";

let nivelPendentePersistir = null;

function normalizarNivel(nivel) {
  const n = String(nivel || "").trim().toLowerCase();
  return EFEITOS_VALIDOS.includes(n) ? n : null;
}

export function applyEfeitos(nivel, { salvarCache = true } = {}) {
  const valido = normalizarNivel(nivel) || "completo";
  document.documentElement.dataset.efeitos = valido;
  setState({ efeitos: valido });
  if (salvarCache) {
    try {
      localStorage.setItem(CACHE_KEY, valido);
    } catch {
      /* storage opcional */
    }
  }
  return valido;
}

function lerCacheLocal() {
  try {
    return normalizarNivel(localStorage.getItem(CACHE_KEY));
  } catch {
    return null;
  }
}

function medirFrameMedio60() {
  if (typeof requestAnimationFrame !== "function" || typeof performance === "undefined") {
    return Promise.resolve(0);
  }
  return new Promise((resolve) => {
    const amostras = [];
    let ultimo = 0;
    const inicio = performance.now();
    const passo = (agora) => {
      if (ultimo > 0) amostras.push(agora - ultimo);
      ultimo = agora;
      if (amostras.length >= 60 || agora - inicio > 1600) {
        if (!amostras.length) {
          resolve(0);
          return;
        }
        const soma = amostras.reduce((acc, v) => acc + v, 0);
        resolve(soma / amostras.length);
        return;
      }
      requestAnimationFrame(passo);
    };
    requestAnimationFrame(passo);
  });
}

export async function detectarNivelInicial() {
  const cores = Number(navigator?.hardwareConcurrency || 0);
  if (cores > 0 && cores <= 4) {
    return "leve";
  }
  const mediaMs = await medirFrameMedio60();
  return mediaMs > 20 ? "leve" : "completo";
}

export async function inicializarEfeitos(bootstrapEfeito, autenticado = false) {
  const doServidor = normalizarNivel(bootstrapEfeito);
  if (doServidor) {
    nivelPendentePersistir = null;
    return applyEfeitos(doServidor);
  }
  const cache = lerCacheLocal();
  const escolhido = cache || await detectarNivelInicial();
  applyEfeitos(escolhido);
  if (autenticado) {
    const r = await call("set_efeitos_visuais", escolhido);
    nivelPendentePersistir = r.ok ? null : escolhido;
  } else {
    nivelPendentePersistir = escolhido;
  }
  return escolhido;
}

export async function persistirEfeitosPendentes() {
  if (!nivelPendentePersistir) return;
  const alvo = nivelPendentePersistir;
  const r = await call("set_efeitos_visuais", alvo);
  if (r.ok) nivelPendentePersistir = null;
}

export async function alterarEfeitosVisuais(nivel, autenticado = true) {
  const valido = normalizarNivel(nivel);
  if (!valido) return { ok: false, error: { message: "Nível inválido." } };
  applyEfeitos(valido);
  if (!autenticado) {
    nivelPendentePersistir = valido;
    return { ok: true, data: { efeitos_visuais: valido } };
  }
  const res = await call("set_efeitos_visuais", valido);
  if (res.ok) nivelPendentePersistir = null;
  return res;
}
