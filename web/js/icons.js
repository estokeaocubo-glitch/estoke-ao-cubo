// Ícones SVG inline da mesma família visual (stroke 1.75, currentColor).
// Criados via <template> sem atributo xmlns para respeitar integralmente a política offline (CSP / sem URLs).

const ICONES = {
  fullscreen: `<path d="M4 9V5a1 1 0 0 1 1-1h4M20 9V5a1 1 0 0 0-1-1h-4M4 15v4a1 1 0 0 0 1 1h4M20 15v4a1 1 0 0 1-1 1h-4"/>`,
  "fullscreen-exit": `<path d="M9 4v4a1 1 0 0 1-1 1H4M15 4v4a1 1 0 0 0 1 1h4M9 20v-4a1 1 0 0 0-1-1H4M15 20v-4a1 1 0 0 1 1-1h4"/>`,
  lock: `<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>`,
  "cash-register": `<rect x="3" y="11" width="18" height="9" rx="2"/><path d="M7 11V7a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v4"/><path d="M7 15h2M11 15h2M15 15h2M12 18v2"/>`,
  wrench: `<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>`,
  "shopping-cart": `<circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/><path d="M2 3h3l2.2 11a2 2 0 0 0 2 1.6h8.6a2 2 0 0 0 2-1.5L21 7H6"/>`,
  search: `<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>`,
  barcode: `<path d="M3 6v12M7 6v12M10 6v12M14 6v12M17 6v12M21 6v12"/>`,
  scale: `<rect x="4" y="8" width="16" height="12" rx="2"/><path d="M9 12h6M12 12v-4M7 5h10"/>`,
  pause: `<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>`,
  printer: `<path d="M6 9V4h12v5M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="6" rx="1"/>`,
  "credit-card": `<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20M6 15h4"/>`,
  "qr-code": `<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM18 14h3v7h-7v-3"/>`,
  x: `<path d="M18 6 6 18M6 6l12 12"/>`,
  check: `<path d="m5 12 5 5L20 7"/>`,
  "alert-triangle": `<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><path d="M12 9v4M12 17h.01"/>`,
};

/** Retorna um elemento <svg> inline seguro para ser montado diretamente no DOM. */
export function svgIcon(nome, { size = 18, className = "" } = {}) {
  const paths = ICONES[nome] || ICONES.search;
  const tpl = document.createElement("template");
  const cls = className ? ` class="${className}"` : "";
  tpl.innerHTML = `<svg viewBox="0 0 24 24" width="${Number(size)}" height="${Number(size)}" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"${cls}>${paths}</svg>`;
  return tpl.content.firstElementChild;
}
