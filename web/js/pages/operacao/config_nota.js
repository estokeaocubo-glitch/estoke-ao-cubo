// Aba Nota/Recibo da Configuração. Segredos fiscais (token da API, CSC) nunca chegam aqui:
// a tela mostra "configurado: sim/não" e um campo para substituir (vazio = manter o atual).
import { h, toast, call, alertaErro, campo, entrada, mostrarErro, abrirModal, escolher, ocupado } from "./comum.js";

const CAMPOS = [
  ["empresa_nome", "Nome da empresa"],
  ["empresa_email", "E-mail"],
  ["empresa_telefone", "Telefone"],
  ["empresa_endereco", "Endereço"],
  ["empresa_cnpj", "CNPJ/CPF"],
  ["empresa_ie", "Inscrição estadual (IE)"],
  ["mp_point_device_id", "Device ID Pinpad (Point)"],
  ["mensagem_rodape", "Mensagem de rodapé"],
  ["id_csc", "ID do CSC"],
];
const SEGREDOS = [
  ["token_api", "Token API Fiscal"],
  ["csc", "CSC"],
];

export async function montarNota(pai, ciclo) {
  const res = await call("config_nota_obter");
  if (!ciclo.ativo()) return;
  if (!res.ok) return pai.append(alertaErro(res.error?.message || "Não foi possível carregar a configuração da nota."));
  const d = res.data;
  const err = h("div", { class: "alert alert-danger", role: "alert", hidden: true });
  const campos = Object.fromEntries(CAMPOS.map(([k]) => [k, entrada({ maxlength: "200" })]));
  CAMPOS.forEach(([k]) => (campos[k].value = d[k] || ""));
  const ambiente = h("select", { class: "select" }, d.ambientes.map((a) => h("option", { value: a, selected: a === d.ambiente }, a)));
  const auto = h("input", { type: "checkbox", id: "nota-auto", checked: d.emitir_nfce_automatico });
  const segredos = Object.fromEntries(SEGREDOS.map(([k]) => [k, entrada({ type: "password", autocomplete: "new-password", placeholder: "Deixe vazio para manter", maxlength: "400" })]));
  const logo = h("span", { class: "page-sub", id: "nota-logo" }, d.logo || "Nenhum logo selecionado");

  const corpo = () => ({
    ...Object.fromEntries(CAMPOS.map(([k]) => [k, campos[k].value])),
    ambiente: ambiente.value,
    emitir_nfce_automatico: auto.checked,
  });

  const escolherLogo = h("button", { class: "btn", type: "button", id: "nota-escolher-logo" }, "Selecionar Logo");
  escolherLogo.addEventListener("click", () =>
    ocupado(escolherLogo, async () => {
      const arq = await escolher("arquivo");
      if (!arq) return;
      const r = await call("config_nota_logo", arq.id);
      if (!r.ok) return mostrarErro(err, r, "Não foi possível copiar o logo.");
      logo.textContent = r.data.logo;
    })
  );

  const previa = h("button", { class: "btn", type: "button", id: "nota-previa" }, "Pré-visualizar Nota");
  previa.addEventListener("click", () =>
    ocupado(previa, async () => {
      err.hidden = true;
      const r = await call("config_nota_preview", corpo());
      if (!ciclo.ativo()) return;
      if (!r.ok) return mostrarErro(err, r, "Erro ao gerar pré-visualização.");
      abrirModal("Pré-visualização da nota", (fechar) =>
        h("div", { class: "stack pg-operacao-previa" }, h("img", { src: r.data.imagem, alt: "Pré-visualização da nota" }), h("div", { class: "modal-actions" }, h("button", { class: "btn", type: "button", onClick: fechar }, "Fechar")))
      );
    })
  );

  const salvar = h("button", { class: "btn btn-primary", type: "submit" }, "Salvar Configurações da Nota");
  const limpar = Object.fromEntries(SEGREDOS.map(([k]) => [k, h("input", { type: "checkbox", id: `nota-limpar-${k}` })]));
  const bloco = (k, rotulo) =>
    h(
      "div",
      { class: "stack" },
      campo(`${rotulo} (substituir)`, segredos[k], `nota-${k}`, `Configurado: ${d.segredos[k] ? "sim" : "não"}`),
      d.segredos[k] ? h("label", { class: "page-sub", for: `nota-limpar-${k}` }, limpar[k], ` Remover ${rotulo} salvo`) : null
    );

  pai.append(
    h(
      "form",
      {
        class: "card glass-content stack",
        id: "nota-form",
        novalidate: true,
        onsubmit: (ev) => {
          ev.preventDefault();
          return ocupado(salvar, async () => {
            err.hidden = true;
            const dados = corpo();
            SEGREDOS.forEach(([k]) => {
              if (limpar[k].checked) dados[`limpar_${k}`] = true; // limpeza explícita; vazio sem flag mantém
              else if (segredos[k].value.trim()) dados[k] = segredos[k].value;
            });
            const r = await call("config_nota_salvar", dados);
            SEGREDOS.forEach(([k]) => (segredos[k].value = ""));
            if (!ciclo.ativo()) return;
            if (!r.ok) return mostrarErro(err, r, "Não foi possível salvar.");
            toast(r.data.mensagem, "success");
            pai.replaceChildren();
            await montarNota(pai, ciclo); // recarrega para refletir "configurado: sim"
          });
        },
      },
      h("div", { class: "card-title" }, "Dados da empresa e nota fiscal"),
      err,
      h("div", { class: "grid-3" }, CAMPOS.slice(0, 6).map(([k, r]) => campo(r, campos[k], `nota-${k}`))),
      h("div", { class: "grid-3" }, CAMPOS.slice(6).map(([k, r]) => campo(r, campos[k], `nota-${k}`))),
      h("div", { class: "grid-3" }, campo("Ambiente NFC-e", ambiente, "nota-ambiente"), bloco("token_api", "Token API Fiscal"), bloco("csc", "CSC")),
      h("label", { class: "pg-operacao-check", for: "nota-auto" }, auto, " Emitir NFC-e automaticamente ao finalizar venda no PDV"),
      h("div", { class: "pg-operacao-acoes" }, escolherLogo, logo),
      h("div", { class: "row-end" }, previa, salvar)
    )
  );
}
