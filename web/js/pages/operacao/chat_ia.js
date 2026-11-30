// Chat IA (ação "chat_ai"): a pergunta roda como job na ponte (eventos job_done/job_failed), com cancelamento.
// Imagem só pelo seletor da ponte ({id, nome}); textos entram sempre por textContent (via h()).
import { h, toast, call, on, criarCiclo, cabecalho, escolher } from "./comum.js";

const BOAS_VINDAS = [
  "Olá! Sou seu assistente inteligente. Pergunte qualquer coisa!",
  "CONSULTAS: 'Resumo do dia' / 'Resumo do mês' · 'Quanto vendi hoje?' / 'Vendas da semana' · 'Qual meu lucro do mês?' · 'Quanto de fiado pendente?' · 'Contas a pagar vencendo' · 'Ranking de mais vendidos' · 'Produtos com estoque baixo' · 'Produtos vencendo'",
  "COMANDOS: 'Registre um gasto de 50 em Material' · 'Adicione produto Tinta com 10 un a 25 reais' · 'Venda 3 unidades de Tinta' · use o botão de imagem para anexar uma foto ao adicionar produto.",
  "ANÁLISES: 'Me dê sugestões' / 'DRE' / 'Fluxo de caixa' · 'Previsão de gastos' / 'Comparativo mensal'",
  "Digite 'ajuda' para ver todos os comandos!",
];
const COMANDO_CHAVE = /^\s*(chave\s+para\s+ia|api\s+key)\s*:/i;

let ciclo = null;
let estado = null;

export function renderChatIa(content) {
  desmontarChatIa();
  ciclo = criarCiclo(content);
  estado = { pendente: false, jobId: null, adiantados: new Map(), imagem: null, ultimo: null };
  const c = ciclo;
  const { raiz } = c;
  raiz.append(cabecalho("Assistente IA", "Pergunte ou dê comandos: consultas, gastos, produtos e vendas.", "spark"));

  const historico = h("div", { class: "card glass-content pg-operacao-chat", id: "chat-historico", role: "log", "aria-live": "polite", "aria-label": "Conversa com a IA" });
  BOAS_VINDAS.forEach((t) => historico.append(mensagem("ia", t)));
  const pergunta = h("input", { class: "input", type: "text", id: "chat-pergunta", autocomplete: "off", maxlength: "2000", placeholder: "Digitar pergunta ou comando...", "aria-label": "Pergunta ou comando" });
  const imagemInfo = h("span", { class: "page-sub", id: "chat-imagem" });
  const anexar = h("button", { class: "btn", type: "button", id: "chat-anexar", "aria-label": "Anexar imagem" }, "Anexar imagem");
  const enviar = h("button", { class: "btn btn-primary", type: "submit", id: "chat-enviar" }, "Enviar");
  const cancelar = h("button", { class: "btn btn-danger", type: "button", id: "chat-cancelar", hidden: true }, "Cancelar");
  const ui = { historico, pergunta, imagemInfo, enviar, cancelar, anexar };

  anexar.addEventListener("click", async () => {
    const arq = await escolher("arquivo");
    if (!arq || !c.ativo()) return;
    estado.imagem = arq;
    imagemInfo.textContent = `Imagem anexada: ${arq.nome.length > 20 ? `${arq.nome.slice(0, 20)}…` : arq.nome}`;
  });
  cancelar.addEventListener("click", async () => {
    if (!estado.jobId) return;
    const res = await call("chat_ia_cancelar", estado.jobId);
    if (!res.ok) toast(res.error?.message || "Não foi possível cancelar.", "danger");
  });

  raiz.append(
    historico,
    h(
      "form",
      {
        class: "card glass-content stack",
        id: "chat-form",
        novalidate: true,
        onsubmit: (ev) => {
          ev.preventDefault();
          return enviarPergunta(ui);
        },
      },
      h("div", { class: "pg-operacao-acoes" }, pergunta, anexar, enviar, cancelar),
      imagemInfo
    )
  );

  // Uma única assinatura por evento; limpa ao sair da tela.
  c.aoDesmontar(on("job_done", (ev) => aoTerminar(ev, ui)));
  c.aoDesmontar(on("job_failed", (ev) => aoTerminar(ev, ui)));
  requestAnimationFrame(() => pergunta.focus());
}

export function desmontarChatIa() {
  ciclo?.desmontar();
  ciclo = null;
  estado = null;
}

function mensagem(quem, texto, id = null) {
  const m = h("p", { class: `pg-operacao-msg pg-operacao-msg-${quem}` }, h("strong", {}, quem === "voce" ? "Você: " : "IA: "), h("span", { class: "pg-operacao-msg-texto" }, texto));
  if (id) m.id = id;
  return m;
}

function rolar(historico) {
  historico.scrollTop = historico.scrollHeight;
}

function ocupar(ui, ocupado) {
  estado.pendente = ocupado;
  ui.enviar.disabled = ocupado;
  ui.enviar.textContent = ocupado ? "..." : "Enviar";
  ui.cancelar.hidden = !ocupado;
}

async function enviarPergunta(ui) {
  const texto = ui.pergunta.value.trim();
  if (!texto || estado.pendente) return;
  const imagem = estado.imagem;
  ocupar(ui, true);
  // a chave da API digitada no chat nunca fica visível no histórico
  ui.historico.append(mensagem("voce", COMANDO_CHAVE.test(texto) ? "Chave para IA: ••••••••" : texto));
  ui.historico.append(mensagem("ia", "⏳ IA analisando...", "chat-analisando"));
  rolar(ui.historico);
  ui.pergunta.value = "";
  estado.imagem = null;
  ui.imagemInfo.textContent = "";
  const res = await call("chat_ia_enviar", { pergunta: texto, imagem: imagem ? imagem.id : null });
  if (!ciclo?.ativo()) return;
  if (!res.ok) return concluir(ui, `❌ ${res.error?.message || "Erro ao consultar IA."}`);
  estado.jobId = res.data.job_id;
  const adiantado = estado.adiantados.get(estado.jobId); // o evento pode chegar antes da resposta da chamada
  if (adiantado) aoTerminar(adiantado, ui);
}

function aoTerminar(ev, ui) {
  if (!ciclo?.ativo() || ev?.nome !== "chat_ia") return;
  if (!estado.jobId) {
    estado.adiantados.set(ev.job_id, ev);
    return;
  }
  if (ev.job_id !== estado.jobId) return;
  const texto = ev.ok ? ev.data?.resposta || "" : `❌ ${ev.error?.message || "Erro ao consultar IA."}`;
  concluir(ui, texto);
}

function concluir(ui, texto) {
  document.getElementById("chat-analisando")?.remove();
  ui.historico.append(mensagem("ia", texto));
  rolar(ui.historico);
  estado.jobId = null;
  estado.adiantados.clear();
  ocupar(ui, false);
  ui.pergunta.focus();
}
