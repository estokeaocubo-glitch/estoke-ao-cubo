// Configurações (ação "config_dialog"): abas como no legado. Arquivos e pastas só pelo seletor da ponte
// ({id, nome}); segredos nunca chegam à tela (só "configurado: sim/não" e o campo "substituir").
import { h, clear, toast, call, criarCiclo, cabecalho, abas, alertaErro, campo, entrada, mostrarErro, escolher, ocupado } from "./comum.js";
import { montarBackup } from "./config_backup.js";
import { montarNota } from "./config_nota.js";
import { montarLojasUsuarios } from "./lojas_usuarios.js";

const ABAS = [
  ["impressora", "Impressora"],
  ["backup", "Backup"],
  ["exportar", "Exportar"],
  ["nota", "Nota/Recibo"],
  ["calculo", "Calc. Lucro"],
  ["nicho", "Tipo Negócio"],
  ["admin", "Administração"],
  ["lojas", "Lojas e Usuários"],
];

let ciclo = null;
let aba = "impressora";

export function renderConfig(content) {
  desmontarConfig();
  ciclo = criarCiclo(content);
  return desenhar();
}

export function desmontarConfig() {
  ciclo?.desmontar();
  ciclo = null;
}

async function desenhar() {
  const { raiz } = ciclo;
  clear(raiz);
  raiz.append(cabecalho("Configurações", "Impressora, backup, nota fiscal, tipo de negócio e acessos.", "gear"));
  raiz.append(abas(ABAS, aba, (id) => { aba = id; desenhar(); }, "cfg", "Configurações"));
  const painel = h("div", { class: "stack", role: "tabpanel", "aria-labelledby": `cfg-${aba}` });
  raiz.append(painel);
  const vivo = ciclo;
  const montar = { impressora: montarImpressora, backup: montarBackup, exportar: montarExportar, nota: montarNota, calculo: montarCalculo, nicho: montarNicho, admin: montarAdmin };
  if (aba === "lojas") return montarLojasUsuarios(painel, vivo);
  return montar[aba](painel, vivo);
}

// ------------------------------------------------------------------ impressora
async function montarImpressora(pai, cic) {
  const res = await call("config_impressora_obter");
  if (!cic.ativo()) return;
  if (!res.ok) return pai.append(alertaErro(res.error?.message || "Não foi possível carregar a impressora."));
  const d = res.data;
  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const ligada = h("input", { type: "checkbox", id: "imp-enabled", checked: d.enabled });
  const tipo = h("select", { class: "select" }, d.tipos.map((t) => h("option", { value: t, selected: t === d.tipo }, t)));
  const nome = h("select", { class: "select" }, [h("option", { value: "" }, "—"), ...d.impressoras.map((n) => h("option", { value: n, selected: n === d.printer_name }, n))]);
  const interf = h("select", { class: "select" }, d.interfaces.map((t) => h("option", { value: t, selected: t === d.interface }, t)));
  const params = h("textarea", { class: "input", rows: "4", spellcheck: "false" });
  params.value = d.params_json;
  const blocoWin = campo("Impressora Windows", nome, "imp-nome");
  const blocoEsc = h("div", { class: "grid-3" }, campo("Interface", interf, "imp-interface"), campo("Parâmetros (JSON)", params, "imp-params"));
  const ajustar = () => {
    blocoWin.hidden = tipo.value !== "windows";
    blocoEsc.hidden = tipo.value !== "escpos";
  };
  tipo.addEventListener("change", ajustar);
  const corpo = () => ({ enabled: ligada.checked, tipo: tipo.value, printer_name: nome.value, interface: interf.value, params_json: params.value });
  const salvar = h("button", { class: "btn btn-primary", type: "submit" }, "Salvar");
  const testar = h("button", { class: "btn", type: "button", id: "imp-testar" }, "Testar");
  testar.addEventListener("click", () =>
    ocupado(testar, async () => {
      err.hidden = true;
      const r = await call("config_impressora_testar");
      if (!r.ok) return mostrarErro(err, r, "Falha ao testar a impressora.");
      toast(r.data.mensagem, "success");
    })
  );
  const form = h(
    "form",
    {
      class: "card glass-content stack",
      id: "imp-form",
      novalidate: true,
      onsubmit: (ev) => {
        ev.preventDefault();
        return ocupado(salvar, async () => {
          err.hidden = true;
          const r = await call("config_impressora_salvar", corpo());
          if (!r.ok) return mostrarErro(err, r, "Não foi possível salvar.");
          toast(r.data.mensagem, "success");
        });
      },
    },
    h("div", { class: "card-title" }, "Impressora"),
    err,
    h("label", { class: "pg-operacao-check", for: "imp-enabled" }, ligada, " Usar impressora física"),
    campo("Tipo de Impressora", tipo, "imp-tipo"),
    blocoWin,
    blocoEsc,
    h("div", { class: "row-end" }, testar, salvar)
  );
  ajustar();
  pai.append(form);
}

// ------------------------------------------------------------------ exportar relatório
function montarExportar(pai, cic) {
  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const tipo = h("select", { class: "select" }, ["vendas", "estoque", "financeiro"].map((t) => h("option", { value: t }, t)));
  const periodo = h("select", { class: "select" }, ["hoje", "semana", "mes", "ano", "todos"].map((t) => h("option", { value: t, selected: t === "mes" }, t)));
  let pasta = null;
  const rotulo = h("span", { class: "page-sub", id: "exp-pasta" }, "Pasta padrão do Estoke");
  const escolherBtn = h("button", { class: "btn", type: "button", id: "exp-escolher" }, "Escolher pasta…");
  escolherBtn.addEventListener("click", async () => {
    const p = await escolher("pasta");
    if (!p) return;
    pasta = p;
    rotulo.textContent = `Pasta: ${p.nome}`;
  });
  const btn = h("button", { class: "btn btn-primary", type: "submit" }, "Exportar Relatório");
  pai.append(
    h(
      "form",
      {
        class: "card glass-content stack",
        id: "exp-form",
        novalidate: true,
        onsubmit: (ev) => {
          ev.preventDefault();
          return ocupado(btn, async () => {
            err.hidden = true;
            const r = await call("config_relatorio_exportar", tipo.value, periodo.value, pasta ? pasta.id : null);
            if (!cic.ativo()) return;
            if (!r.ok) return mostrarErro(err, r, "Não foi possível exportar.");
            toast(`${r.data.mensagem} (${r.data.arquivo})`, "success");
          });
        },
      },
      h("div", { class: "card-title" }, "Exportar relatório"),
      err,
      h("div", { class: "grid-3" }, campo("Tipo", tipo, "exp-tipo"), campo("Período", periodo, "exp-periodo")),
      h("div", { class: "pg-operacao-acoes" }, escolherBtn, rotulo),
      h("div", { class: "row-end" }, btn)
    )
  );
}

// ------------------------------------------------------------------ calculadora de margem
function montarCalculo(pai, cic) {
  const custo = entrada({ placeholder: "Ex: 50.00", inputmode: "decimal" });
  const venda = entrada({ placeholder: "Ex: 80.00", inputmode: "decimal" });
  const saida = h("p", { class: "pg-operacao-total", id: "calc-resultado", "aria-live": "polite" });
  const detalhes = h("p", { class: "page-sub", id: "calc-detalhes", "aria-live": "polite" });
  const btn = h("button", { class: "btn btn-primary", type: "submit" }, "CALCULAR MARGEM DE LUCRO");
  pai.append(
    h(
      "form",
      {
        class: "card glass-content stack",
        id: "calc-form",
        novalidate: true,
        onsubmit: (ev) => {
          ev.preventDefault();
          return ocupado(btn, async () => {
            const r = await call("config_calc_margem", custo.value, venda.value);
            if (!cic.ativo()) return;
            if (!r.ok) {
              saida.textContent = r.error?.message || "Valores inválidos!";
              detalhes.textContent = "";
              return;
            }
            const d = r.data;
            saida.textContent = `Lucro: R$ ${d.lucro.replace(".", ",")}`;
            detalhes.textContent = `Markup: ${d.markup_pct.replace(".", ",")}% | Margem: ${d.margem_pct.replace(".", ",")}% | Retorno por real: R$ ${d.retorno_por_real.replace(".", ",")}`;
          });
        },
      },
      h("div", { class: "card-title" }, "Calculadora de Margem de Lucro"),
      h("div", { class: "grid-3" }, campo("Preço de Custo (R$)", custo, "calc-custo"), campo("Preço de Venda (R$)", venda, "calc-venda")),
      h("div", { class: "row-end" }, btn),
      saida,
      detalhes
    )
  );
}

// ------------------------------------------------------------------ tipo de negócio
async function montarNicho(pai, cic) {
  const res = await call("config_nicho_obter");
  if (!cic.ativo()) return;
  if (!res.ok) return pai.append(alertaErro(res.error?.message || "Não foi possível carregar os tipos de negócio."));
  let escolhido = res.data.atual;
  const btn = h("button", { class: "btn btn-primary", type: "submit", id: "nicho-salvar" }, "Salvar Tipo de Negócio");
  const grupo = h(
    "fieldset",
    { class: "pg-operacao-nichos" },
    h("legend", { class: "card-title" }, "Tipo de negócio"),
    res.data.nichos.map((n) =>
      h(
        "label",
        { class: "pg-operacao-check" },
        h("input", { type: "radio", name: "nicho", value: n.key, checked: n.key === escolhido, onChange: () => { escolhido = n.key; } }),
        ` ${n.icon} ${n.title}`
      )
    )
  );
  pai.append(
    h(
      "form",
      {
        class: "card glass-content stack",
        id: "nicho-form",
        novalidate: true,
        onsubmit: (ev) => {
          ev.preventDefault();
          return ocupado(btn, async () => {
            const r = await call("config_nicho_salvar", escolhido);
            if (!cic.ativo()) return;
            if (!r.ok) return toast(r.error?.message || "Não foi possível salvar.", "danger");
            toast(r.data.mensagem, "success");
          });
        },
      },
      grupo,
      h("div", { class: "row-end" }, btn)
    )
  );
}

// ------------------------------------------------------------------ credencial administrativa
async function montarAdmin(pai, cic) {
  const res = await call("config_admin_obter");
  if (!cic.ativo()) return;
  if (!res.ok) return pai.append(alertaErro(res.error?.message || "Não foi possível carregar a credencial."));
  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const usuario = entrada({ maxlength: "60" });
  usuario.value = res.data.usuario;
  const senha = entrada({ type: "password", autocomplete: "new-password", maxlength: "128" });
  const confirma = entrada({ type: "password", autocomplete: "new-password", maxlength: "128" });
  const btn = h("button", { class: "btn btn-primary", type: "submit" }, "Salvar Credenciais");
  pai.append(
    h(
      "form",
      {
        class: "card glass-content stack",
        id: "adm-form",
        novalidate: true,
        onsubmit: (ev) => {
          ev.preventDefault();
          return ocupado(btn, async () => {
            err.hidden = true;
            const r = await call("config_admin_salvar", { usuario: usuario.value, senha: senha.value, confirmacao: confirma.value });
            senha.value = "";
            confirma.value = "";
            if (!cic.ativo()) return;
            if (!r.ok) return mostrarErro(err, r, "Não foi possível salvar as credenciais.");
            toast(r.data.mensagem, "success");
          });
        },
      },
      h("div", { class: "card-title" }, "Credencial administrativa"),
      h("p", { class: "page-sub" }, `Senha configurada: ${res.data.senha_configurada ? "sim" : "não"}. Digite uma nova senha para substituí-la.`),
      err,
      h("div", { class: "grid-3" }, campo("Novo Usuário", usuario, "adm-usuario"), campo("Nova Senha", senha, "adm-senha"), campo("Confirmar Senha", confirma, "adm-confirma")),
      h("div", { class: "row-end" }, btn)
    )
  );
}
