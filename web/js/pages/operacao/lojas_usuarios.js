// Lojas e Usuários (open_lojas_dialog / open_usuarios_dialog do legado, abertos a partir da CONFIG).
// `montarLojasUsuarios` desenha as abas dentro de qualquer contêiner (a Config embute a mesma peça).
// Senha só existe no campo do formulário: nunca é guardada no estado nem vem da ponte.
import { h, clear, toast, call, criarCiclo, cabecalho, abas, alertaErro, vazio, campo, entrada, mostrarErro, confirmar, abrirModal } from "./comum.js";

const ABAS = [
  ["lojas", "Lojas"],
  ["usuarios", "Usuários"],
  ["novo", "Novo Usuário"],
];
const TELA = { ciclo: null };

export function renderLojasUsuarios(content) {
  desmontarLojasUsuarios();
  TELA.ciclo = criarCiclo(content);
  TELA.ciclo.raiz.append(cabecalho("Lojas e Usuários", "Gestão de lojas/filiais e dos acessos ao sistema.", "users"));
  const corpo = h("div", { class: "stack" });
  TELA.ciclo.raiz.append(corpo);
  return montarLojasUsuarios(corpo, TELA.ciclo);
}

export function desmontarLojasUsuarios() {
  TELA.ciclo?.desmontar();
  TELA.ciclo = null;
}

export async function montarLojasUsuarios(pai, ciclo, abaInicial = "lojas") {
  const estado = { aba: abaInicial, lojas: [], usuarios: [], perfis: [], lojasCombo: [], erro: "" };

  async function recarregar() {
    const [l, u] = await Promise.all([call("loja_listar"), call("usuario_listar")]);
    if (!ciclo.ativo()) return;
    estado.erro = !l.ok ? l.error?.message : !u.ok ? u.error?.message : "";
    if (l.ok) estado.lojas = l.data.lojas;
    if (u.ok) Object.assign(estado, { usuarios: u.data.usuarios, perfis: u.data.perfis, lojasCombo: u.data.lojas });
    desenhar();
  }

  function desenhar() {
    clear(pai);
    pai.append(abas(ABAS, estado.aba, (id) => { estado.aba = id; desenhar(); }, "lu", "Lojas e usuários"));
    if (estado.erro) pai.append(alertaErro(estado.erro));
    const painel = h("div", { class: "stack", role: "tabpanel", "aria-labelledby": `lu-${estado.aba}` });
    painel.append(...(estado.aba === "lojas" ? painelLojas() : estado.aba === "usuarios" ? painelUsuarios() : painelNovo()));
    pai.append(painel);
  }

  // ---------------------------------------------------------------- lojas
  function painelLojas() {
    const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
    const f = { nome: entrada({ maxlength: "120" }), endereco: entrada({ maxlength: "200" }), telefone: entrada({ maxlength: "40" }), cnpj: entrada({ maxlength: "30" }) };
    const btn = h("button", { class: "btn btn-primary", type: "submit" }, "Adicionar");
    const form = h(
      "form",
      {
        class: "card glass-content stack",
        id: "lu-form-loja",
        novalidate: true,
        onsubmit: async (ev) => {
          ev.preventDefault();
          err.hidden = true;
          btn.disabled = true;
          const res = await call("loja_criar", Object.fromEntries(Object.entries(f).map(([k, e]) => [k, e.value])));
          btn.disabled = false;
          if (!res.ok) return mostrarErro(err, res, "Não foi possível adicionar a loja.");
          toast(res.data.mensagem, "success");
          await recarregar();
        },
      },
      h("div", { class: "card-title" }, "Nova loja"),
      err,
      h("div", { class: "grid-3" }, campo("Nome", f.nome, "lu-loja-nome"), campo("Endereço", f.endereco, "lu-loja-end"), campo("Telefone", f.telefone, "lu-loja-tel")),
      h("div", { class: "grid-3" }, campo("CNPJ", f.cnpj, "lu-loja-cnpj")),
      h("div", { class: "row-end" }, btn)
    );
    const lista = estado.lojas.length
      ? h(
          "section",
          { class: "card glass-content table-wrap" },
          h(
            "table",
            { class: "data-table", id: "lu-tab-lojas" },
            h("thead", {}, h("tr", {}, ["ID", "Nome", "Endereço", "Telefone", "CNPJ", "Ações"].map((t) => h("th", {}, t)))),
            h(
              "tbody",
              {},
              estado.lojas.map((l) =>
                h(
                  "tr",
                  { "data-loja-id": String(l.id) },
                  h("td", {}, String(l.id)),
                  h("td", {}, l.nome),
                  h("td", {}, l.endereco),
                  h("td", {}, l.telefone),
                  h("td", {}, l.cnpj),
                  h("td", {}, h("button", { class: "btn btn-danger", type: "button", "aria-label": `Desativar loja ${l.nome}`, onClick: () => desativarLoja(l) }, "Remover"))
                )
              )
            )
          )
        )
      : h("div", { class: "card glass-content" }, vazio("Nenhuma loja ativa", "Cadastre a primeira loja acima."));
    return [form, lista];
  }

  async function desativarLoja(l) {
    if (!(await confirmar({ titulo: "Confirmar", mensagem: "Desativar esta loja?", rotuloOk: "Desativar", perigo: true }))) return;
    const res = await call("loja_remover", l.id);
    if (!ciclo.ativo()) return;
    if (!res.ok) return toast(res.error?.message || "Não foi possível desativar a loja.", "danger");
    toast(res.data.mensagem, "success");
    await recarregar();
  }

  // ---------------------------------------------------------------- usuários
  function painelUsuarios() {
    if (!estado.usuarios.length) return [h("div", { class: "card glass-content" }, vazio("Nenhum usuário", "Use a aba Novo Usuário."))];
    return [
      h(
        "section",
        { class: "card glass-content table-wrap" },
        h(
          "table",
          { class: "data-table", id: "lu-tab-usuarios" },
          h("thead", {}, h("tr", {}, ["ID", "Nome", "Login", "Perfil", "Ativo", "Loja", "Ações"].map((t) => h("th", {}, t)))),
          h(
            "tbody",
            {},
            estado.usuarios.map((u) =>
              h(
                "tr",
                { "data-usuario-id": String(u.id) },
                h("td", {}, String(u.id)),
                h("td", {}, u.nome),
                h("td", {}, u.login),
                h("td", {}, u.perfil),
                h("td", {}, u.ativo ? "Sim" : "Não"),
                h("td", {}, u.loja),
                h(
                  "td",
                  { class: "pg-operacao-acoes" },
                  h("button", { class: "btn btn-ghost", type: "button", "aria-label": `Alterar senha de ${u.nome}`, onClick: () => alterarSenha(u) }, "Alterar Senha"),
                  u.ativo ? h("button", { class: "btn btn-danger", type: "button", "aria-label": `Desativar ${u.nome}`, onClick: () => desativarUsuario(u) }, "Desativar") : null
                )
              )
            )
          )
        )
      ),
    ];
  }

  async function desativarUsuario(u) {
    if (!(await confirmar({ titulo: "Confirmar", mensagem: "Desativar este usuário?", rotuloOk: "Desativar", perigo: true }))) return;
    const res = await call("usuario_desativar", u.id);
    if (!ciclo.ativo()) return;
    if (!res.ok) return toast(res.error?.code === "PERMISSION_DENIED" ? `Acesso negado: ${res.error.message}` : res.error?.message || "Não foi possível desativar.", "danger");
    toast(res.data.mensagem, "success");
    await recarregar();
  }

  function alterarSenha(u) {
    abrirModal(`Alterar senha de ${u.nome}`, (fechar) => {
      const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
      const senha = entrada({ type: "password", autocomplete: "new-password", maxlength: "128" });
      const btn = h("button", { class: "btn btn-primary", type: "submit" }, "Salvar");
      return h(
        "form",
        {
          class: "stack",
          novalidate: true,
          onsubmit: async (ev) => {
            ev.preventDefault();
            err.hidden = true;
            btn.disabled = true;
            const res = await call("usuario_alterar_senha", u.id, senha.value);
            senha.value = "";
            btn.disabled = false;
            if (!res.ok) return mostrarErro(err, res, "Não foi possível alterar a senha.");
            fechar();
            toast(res.data.mensagem, "success");
          },
        },
        err,
        campo("Nova senha", senha, "lu-nova-senha", "Mínimo de 8 caracteres, com maiúscula, minúscula, número e caractere especial."),
        h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: fechar }, "Cancelar"), btn)
      );
    });
    requestAnimationFrame(() => document.getElementById("lu-nova-senha")?.focus());
  }

  // ---------------------------------------------------------------- novo usuário
  function painelNovo() {
    const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
    const nome = entrada({ maxlength: "120" });
    const login = entrada({ maxlength: "60", autocapitalize: "off" });
    const senha = entrada({ type: "password", autocomplete: "new-password", maxlength: "128" });
    const perfil = h("select", { class: "select" }, estado.perfis.map((p) => h("option", { value: p, selected: p === "vendedor" }, p)));
    const loja = h("select", { class: "select" }, [h("option", { value: "" }, "Todas"), ...estado.lojasCombo.map((l) => h("option", { value: String(l.id) }, l.nome))]);
    const btn = h("button", { class: "btn btn-primary", type: "submit" }, "Criar Usuário");
    return [
      h(
        "form",
        {
          class: "card glass-content stack",
          id: "lu-form-usuario",
          novalidate: true,
          onsubmit: async (ev) => {
            ev.preventDefault();
            err.hidden = true;
            btn.disabled = true;
            const res = await call("usuario_criar", { nome: nome.value, login: login.value, senha: senha.value, perfil: perfil.value, loja: loja.value || null });
            btn.disabled = false;
            if (!res.ok) return mostrarErro(err, res, "Não foi possível criar o usuário.");
            toast(res.data.mensagem, "success");
            estado.aba = "usuarios";
            await recarregar();
          },
        },
        h("div", { class: "card-title" }, "Novo usuário"),
        err,
        h("div", { class: "grid-3" }, campo("Nome Completo", nome, "lu-u-nome"), campo("Login", login, "lu-u-login"), campo("Senha", senha, "lu-u-senha", "Mínimo de 8 caracteres, com maiúscula, minúscula, número e especial.")),
        h("div", { class: "grid-3" }, campo("Perfil", perfil, "lu-u-perfil"), campo("Loja", loja, "lu-u-loja")),
        h("div", { class: "row-end" }, btn)
      ),
    ];
  }

  await recarregar();
}
