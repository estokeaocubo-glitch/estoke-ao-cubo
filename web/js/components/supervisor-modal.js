// Modal reutilizável de Autorização de Supervisor (Marco 3: Caixa e PDV).
// Chama `autorizar_supervisor(login, senha, acao, contexto, motivo, exigirMotivo)`
// e retorna Promise<string | null> com apenas `grant_id` (ou null ao cancelar).
import { h, clear } from "../dom.js";
import { call } from "../bridge-client.js";

export function solicitarSupervisor({
  titulo = "Autorização de Supervisor",
  descricao = "Informe as credenciais de um Gerente ou Administrador para autorizar esta operação.",
  acao,
  contexto = null,
  exigirMotivo = false,
} = {}) {
  const host = document.getElementById("modal-root");
  if (!host) return Promise.resolve(null);

  return new Promise((resolve) => {
    let finalizado = false;
    const encerrar = (grantId) => {
      if (finalizado) return;
      finalizado = true;
      document.removeEventListener("keydown", onEsc, true);
      clear(host);
      resolve(grantId);
    };

    const erroBox = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
    const inpLogin = h("input", {
      class: "input",
      id: "sup-login",
      type: "text",
      autocomplete: "username",
      placeholder: "Login do gerente/admin",
      required: true,
    });
    const inpSenha = h("input", {
      class: "input",
      id: "sup-senha",
      type: "password",
      autocomplete: "current-password",
      placeholder: "Senha do supervisor",
      required: true,
    });
    const inpMotivo = exigirMotivo
      ? h("input", {
          class: "input",
          id: "sup-motivo",
          type: "text",
          placeholder: "Informe o motivo obrigatório",
          required: true,
        })
      : null;

    const btnCancelar = h("button", { class: "btn", type: "button", onClick: () => encerrar(null) }, "Cancelar");
    const btnAutorizar = h("button", { class: "btn btn-primary", type: "submit" }, "Autorizar");

    const onEsc = (ev) => {
      if (ev.key === "Escape") {
        ev.preventDefault();
        ev.stopPropagation();
        encerrar(null);
      }
    };
    document.addEventListener("keydown", onEsc, true);

    const form = h(
      "form",
      {
        class: "stack",
        onsubmit: async (ev) => {
          ev.preventDefault();
          erroBox.hidden = true;
          const login = inpLogin.value.trim();
          const senha = inpSenha.value;
          const motivo = inpMotivo ? inpMotivo.value.trim() : "";
          if (!login || !senha) {
            erroBox.textContent = "Preencha login e senha do supervisor.";
            erroBox.hidden = false;
            return;
          }
          if (exigirMotivo && !motivo) {
            erroBox.textContent = "Informe o motivo obrigatório da operação.";
            erroBox.hidden = false;
            inpMotivo.focus();
            return;
          }
          btnAutorizar.disabled = true;
          btnAutorizar.textContent = "Validando…";
          const res = await call("autorizar_supervisor", login, senha, acao, contexto, motivo, exigirMotivo);
          btnAutorizar.disabled = false;
          btnAutorizar.textContent = "Autorizar";
          if (!res.ok) {
            erroBox.textContent = res.error?.message || "Não foi possível autorizar.";
            erroBox.hidden = false;
            inpSenha.value = "";
            inpSenha.focus();
            return;
          }
          encerrar(res.data?.grant_id || null);
        },
      },
      erroBox,
      h("div", { class: "field" }, h("label", { for: "sup-login" }, "Supervisor"), inpLogin),
      h("div", { class: "field" }, h("label", { for: "sup-senha" }, "Senha"), inpSenha),
      inpMotivo ? h("div", { class: "field" }, h("label", { for: "sup-motivo" }, "Motivo obrigatório"), inpMotivo) : null,
      h("div", { class: "modal-actions" }, btnCancelar, btnAutorizar)
    );

    const modal = h(
      "div",
      {
        class: "modal glass-modal",
        role: "dialog",
        "aria-modal": "true",
        "aria-labelledby": "sup-modal-title",
      },
      h("h2", { id: "sup-modal-title" }, titulo),
      h("p", { class: "page-sub" }, descricao),
      form
    );

    const backdrop = h(
      "div",
      {
        class: "modal-backdrop",
        onClick: (ev) => {
          if (ev.target === backdrop) encerrar(null);
        },
      },
      modal
    );

    clear(host);
    host.append(backdrop);
    requestAnimationFrame(() => inpLogin.focus());
  });
}
