// Utilitários de moeda BRL (tabular-nums) — sempre serializa para string decimal ("123.45"), nunca float.

const fmtBRL = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Converte número/string em string formatada "1.234,56" (sem prefixo). */
export function formatNumeroBR(valor) {
  const n = Number(String(valor ?? "0").replace(/\s+/g, "").replace(",", ".")) || 0;
  return fmtBRL.format(n);
}

/** Formata como "R$ 1.234,56". */
export function formatBRL(valor) {
  const dec = normalizarParaDecimalString(valor);
  const n = Number(dec);
  const abs = fmtBRL.format(Math.abs(n));
  return n < 0 ? `-R$ ${abs}` : `R$ ${abs}`;
}

/**
 * Converte input do usuário ("1.234,50", "1234.5", "50") para string decimal "1234.50".
 * Retorna "" se vazio ou null se inválido.
 */
export function normalizarParaDecimalString(valor) {
  if (valor === null || valor === undefined) return "0.00";
  let s = String(valor).trim().replace(/^R\$\s*/i, "");
  if (!s) return "";
  const neg = s.startsWith("-");
  if (neg) s = s.slice(1).trim();
  if (s.includes(",")) {
    s = s.replace(/\./g, "").replace(",", ".");
  }
  if (!/^\d+(?:\.\d{0,4})?$/.test(s)) return null;
  const [intPart, fracPart = ""] = s.split(".");
  const normInt = String(Number(intPart || "0"));
  const frac2 = `${fracPart}00`.slice(0, 2);
  return `${neg ? "-" : ""}${normInt}.${frac2}`;
}

/** Aplica máscara pt-BR ao desfocar mantendo entrada fluida durante digitação por teclado. */
export function applyMoneyInput(input, valorInicial = "") {
  input.classList.add("tabular-nums");
  input.setAttribute("inputmode", "decimal");
  if (valorInicial !== "") input.value = valorInicial;
  input.addEventListener("blur", () => {
    const raw = input.value.trim();
    if (!raw) return;
    const dec = normalizarParaDecimalString(raw);
    if (dec !== null && dec !== "") {
      input.value = formatNumeroBR(dec);
    }
  });
  return input;
}
