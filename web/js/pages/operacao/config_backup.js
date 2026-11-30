// Aba Backup da Configuração: criar, exportar kit de recuperação (pasta pelo seletor) e restaurar com confirmação dupla.
import { h, clear, toast, call, alertaErro, vazio, campo, entrada, mostrarErro, confirmar, abrirModal, escolher, ocupado } from "./comum.js";

const TEXTO_RESTAURAR =
  "ATENÇÃO: Isso substituirá TODOS os dados atuais pelo backup selecionado. Um backup de segurança será criado antes. Deseja continuar?";

export async function montarBackup(pai, ciclo) {
  const estado = { backups: [], erro: "", aviso: "" };

  async function recarregar() {
    const res = await call("config_backup_listar");
    if (!ciclo.ativo()) return;
    estado.erro = res.ok ? "" : res.error?.message || "Não foi possível listar os backups.";
    if (res.ok) estado.backups = res.data.backups;
    desenhar();
  }

  function desenhar() {
    clear(pai);
    if (estado.aviso) pai.append(h("div", { class: "alert alert-warning", role: "status", id: "bk-aviso" }, estado.aviso));
    if (estado.erro) pai.append(alertaErro(estado.erro));
    const criar = h("button", { class: "btn btn-primary", type: "button", id: "bk-criar" }, "Criar Backup Agora");
    criar.addEventListener("click", () =>
      ocupado(criar, async () => {
        const r = await call("config_backup_criar");
        if (!r.ok) return toast(r.error?.message || "Não foi possível criar o backup.", "danger");
        toast(r.data.mensagem, "success");
        await recarregar();
      })
    );
    const exportar = h("button", { class: "btn", type: "button", id: "bk-exportar" }, "Exportar Kit de Recuperação (Nuvem / Pendrive)");
    exportar.addEventListener("click", () =>
      ocupado(exportar, async () => {
        const pasta = await escolher("pasta");
        if (!pasta) return;
        const r = await call("config_backup_exportar", pasta.id);
        if (!r.ok) return toast(r.error?.message || "Não foi possível exportar o kit.", "danger");
        toast(`${r.data.mensagem} (${r.data.arquivo})`, "success");
        await recarregar();
      })
    );
    pai.append(
      h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Backup"), h("div", { class: "pg-operacao-acoes" }, criar, exportar)),
      lista()
    );
  }

  function lista() {
    if (!estado.backups.length) return h("div", { class: "card glass-content" }, vazio("Nenhum backup encontrado.", "Crie o primeiro backup acima."));
    return h(
      "section",
      { class: "card glass-content table-wrap" },
      h("div", { class: "card-title" }, "Backups Disponíveis"),
      h(
        "table",
        { class: "data-table", id: "bk-lista" },
        h("thead", {}, h("tr", {}, ["Data", "Tamanho", "Criptografado", "Ações"].map((t) => h("th", {}, t)))),
        h(
          "tbody",
          {},
          estado.backups.map((b) =>
            h(
              "tr",
              { "data-backup": b.nome },
              h("td", {}, b.data),
              h("td", {}, b.tamanho),
              h("td", {}, b.criptografado),
              h("td", {}, h("button", { class: "btn btn-danger", type: "button", "aria-label": `Restaurar o backup de ${b.data}`, onClick: () => restaurar(b) }, "Restaurar"))
            )
          )
        )
      )
    );
  }

  async function restaurar(b) {
    // 1ª confirmação: o aviso do legado
    if (!(await confirmar({ titulo: "Restaurar Backup", mensagem: TEXTO_RESTAURAR, rotuloOk: "Continuar", perigo: true }))) return;
    // 2ª confirmação: digitar a palavra (a ponte recusa sem ela)
    abrirModal("Confirme a restauração", (fechar) => {
      const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
      const palavra = entrada({ autocomplete: "off", placeholder: "RESTAURAR" });
      const btn = h("button", { class: "btn btn-danger", type: "submit", id: "bk-restaurar-ok" }, "Restaurar agora");
      return h(
        "form",
        {
          class: "stack",
          novalidate: true,
          onsubmit: (ev) => {
            ev.preventDefault();
            return ocupado(btn, async () => {
              err.hidden = true;
              const r = await call("config_backup_restaurar", b.nome, palavra.value);
              if (!r.ok) return mostrarErro(err, r, "Não foi possível restaurar o backup.");
              fechar();
              estado.aviso = r.data.reiniciando ? "Reiniciando…" : r.data.mensagem; // com reinício automático a janela fecha e o app reabre sozinho
              if (ciclo.ativo()) await recarregar(); // redesenha com o aviso (o reinício só começa depois de uma folga)
            });
          },
        },
        err,
        h("p", { class: "page-sub" }, `Backup de ${b.data}. Para confirmar, digite RESTAURAR.`),
        campo("Confirmação", palavra, "bk-palavra"),
        h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: fechar }, "Cancelar"), btn)
      );
    });
    requestAnimationFrame(() => document.getElementById("bk-palavra")?.focus());
  }

  await recarregar();
}
