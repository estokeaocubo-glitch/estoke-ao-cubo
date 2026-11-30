// Aba "Fiados": contas a receber, quitar e cobrança (só gera o texto/PIX; o envio pelo WhatsApp é pedido da frente).
import { h, clear, toast } from "../../dom.js";
import { call } from "../../bridge-client.js";
import { formatBRL } from "../../money.js";
import { caixaErro, confirmar, estadoVazio, falhaCarregar, formatarData, seletor, tabela } from "./comum.js";

const STATUS = [["Pendente", "Pendente"], ["Pago", "Pago"], ["Todos", "Todos"]];
let statusAtual = "Pendente";

async function quitar(conta, recarregar) {
  const sim = await confirmar({ titulo: "Quitar fiado", mensagem: `Marcar conta #${conta.id} como paga?`, confirmarTexto: "Quitar" });
  if (!sim) return;
  const res = await call("relatorio_fiado_quitar", conta.id);
  if (!res.ok) return toast(res.error?.message || "Não foi possível quitar a conta.", "danger");
  toast(res.data?.mensagem || "Conta quitada!", "success");
  recarregar();
}

/** Modal da cobrança: telefone (cadastro ou digitado) -> texto pronto + PIX copia e cola para copiar. */
function cobrar(conta) {
  const host = document.getElementById("modal-root");
  if (!host) return;
  const fechar = () => {
    document.removeEventListener("keydown", onEsc, true);
    clear(host);
  };
  const onEsc = (ev) => {
    if (ev.key === "Escape") {
      ev.preventDefault();
      ev.stopPropagation();
      fechar();
    }
  };
  document.addEventListener("keydown", onEsc, true);
  const erro = caixaErro();
  const inpTel = h("input", { class: "input", id: "pgf-rel-cobr-tel", type: "tel", inputmode: "numeric", maxlength: "20", autocomplete: "off", placeholder: "DDD + número (ex: 11999999999)", value: conta.telefone });
  const resultado = h("div", { class: "stack", id: "pgf-rel-cobr-resultado", "aria-live": "polite" });
  const copiar = async (texto, rotulo) => {
    try {
      await navigator.clipboard.writeText(texto);
      toast(`${rotulo} copiado.`, "success");
    } catch {
      toast("Não foi possível copiar. Selecione o texto e use Ctrl+C.", "warning");
    }
  };
  const btnGerar = h("button", { class: "btn btn-primary", type: "submit", id: "pgf-rel-cobr-gerar" }, "Gerar cobrança");
  const form = h(
    "form",
    {
      class: "stack",
      novalidate: true,
      onSubmit: async (ev) => {
        ev.preventDefault();
        erro.hide();
        clear(resultado);
        btnGerar.disabled = true;
        const res = await call("relatorio_fiado_cobranca", conta.id, inpTel.value.trim());
        btnGerar.disabled = false;
        if (!res.ok) return erro.show(res.error?.message || "Não foi possível gerar a cobrança.");
        const c = res.data;
        resultado.append(
          h("div", { class: "field" }, h("label", { for: "pgf-rel-cobr-msg" }, `Mensagem para ${c.cliente} (${c.telefone_whatsapp})`), h("textarea", { class: "input pg-financeiro-cobranca-texto", id: "pgf-rel-cobr-msg", readonly: true, rows: "9" }, c.mensagem)),
          c.payload_pix ? h("div", { class: "field" }, h("label", { for: "pgf-rel-cobr-pix" }, "PIX Copia e Cola"), h("textarea", { class: "input pg-financeiro-cobranca-texto", id: "pgf-rel-cobr-pix", readonly: true, rows: "3" }, c.payload_pix)) : h("p", { class: "page-sub" }, "A loja não tem chave PIX configurada: a mensagem segue sem o código."),
          h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: () => copiar(c.mensagem, "Mensagem") }, "Copiar mensagem"), c.payload_pix ? h("button", { class: "btn", type: "button", onClick: () => copiar(c.payload_pix, "PIX") }, "Copiar PIX") : null),
          h("p", { class: "page-sub" }, "O envio pelo WhatsApp não é feito pelo sistema: cole a mensagem na conversa do cliente.")
        );
      },
    },
    h("p", { class: "page-sub" }, `${conta.cliente} · ${formatBRL(conta.valor)} · vence em ${formatarData(conta.vencimento)}`),
    h("div", { class: "field" }, h("label", { for: "pgf-rel-cobr-tel" }, "WhatsApp do cliente"), inpTel),
    erro,
    h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: fechar }, "Fechar"), btnGerar)
  );
  const backdrop = h(
    "div",
    { class: "modal-backdrop", onClick: (ev) => ev.target === backdrop && fechar() },
    h("div", { class: "modal glass-modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "pgf-rel-cobr-titulo" }, h("h2", { id: "pgf-rel-cobr-titulo" }, "Cobrar via WhatsApp"), form, resultado)
  );
  clear(host);
  host.append(backdrop);
  requestAnimationFrame(() => inpTel.focus());
}

export async function painelFiados(painel, ctx) {
  const res = await call("relatorio_fiados", statusAtual);
  if (!ctx.ativo()) return;
  if (!res.ok) return falhaCarregar(painel, res, "Não foi possível carregar os fiados.");
  const d = res.data;
  const recarregar = () => {
    clear(painel);
    return painelFiados(painel, ctx);
  };
  painel.append(
    h(
      "div",
      { class: "row-between" },
      seletor(STATUS, statusAtual, "Status dos fiados", (v) => {
        statusAtual = v;
        recarregar();
      }),
      h("div", { class: "kpi-valor tabular-nums", id: "pgf-rel-fiado-total", "aria-label": "Total pendente" }, `Total pendente: ${formatBRL(d.total_pendente)}`)
    )
  );
  if (!d.itens.length) {
    painel.append(h("section", { class: "card glass-content" }, estadoVazio("Sem fiados", "Nenhuma conta com este status.")));
    return;
  }
  painel.append(
    h(
      "section",
      { class: "card glass-content stack" },
      tabela(
        [
          ["ID", (c) => String(c.id)],
          ["Cliente", (c) => c.cliente],
          ["Valor", (c) => formatBRL(c.valor), true],
          ["Data Venda", (c) => formatarData(c.data_venda)],
          ["Vencimento", (c) => formatarData(c.vencimento)],
          ["Status", (c) => h("span", { class: c.status === "Pago" ? "badge badge-success" : "badge badge-warning" }, c.status)],
          [
            "Ações",
            (c) =>
              c.status === "Pago"
                ? "—"
                : h(
                    "div",
                    { class: "pg-financeiro-linha-acao" },
                    h("button", { class: "btn", type: "button", dataset: { quitar: String(c.id) }, "aria-label": `Quitar conta ${c.id}`, onClick: () => quitar(c, recarregar) }, "Quitar"),
                    h("button", { class: "btn", type: "button", dataset: { cobrar: String(c.id) }, "aria-label": `Cobrar conta ${c.id} por WhatsApp`, onClick: () => cobrar(c) }, "Cobrar")
                  ),
          ],
        ],
        d.itens,
        { caption: "Contas a receber (fiados)", id: "pgf-rel-fiados-tabela" }
      ),
      d.truncado ? h("p", { class: "page-sub" }, "Mostrando as 500 contas mais recentes.") : null
    )
  );
}
