// Importações da tela ADICIONAR: produtos por CSV/PDF e NF-e XML. O arquivo vem do seletor do app (id opaco);
// validar e confirmar são duas chamadas e o Python relê o arquivo em cada uma (nada de prévia guardada no servidor).
import { h, clear, toast, call, alerta, mostrar, msgErro, campo, entrada, selecao, tabela, vazio, fmtNum, fmtQtd, escolherArquivo, modal, icone } from "./ui.js";

const MODELO_CSV = "nome,quantidade,preco,categoria,preco_compra,codigo_barras\nCamiseta Básica,10,49.90,Roupas,22.00,7891234567890\n";

async function copiar(texto, aviso) {
  try {
    await navigator.clipboard.writeText(texto);
    toast(aviso, "success");
  } catch {
    toast("Não foi possível copiar para a área de transferência.", "warning");
  }
}

// ---------------------------------------------------------------- CSV / PDF
export function abrirImportarCsv() {
  let arquivo = null;
  const nome = h("span", { class: "page-sub", id: "pg-imp-arquivo" }, "Nenhum arquivo selecionado");
  const status = h("div", { id: "pg-imp-status", role: "status", "aria-live": "polite", class: "stack" });
  const erro = alerta();
  const confirmar = h("button", { class: "btn btn-primary", type: "button", id: "pg-imp-confirmar", disabled: true }, "Confirmar Importação");
  const procurar = h("button", { class: "btn", type: "button", id: "pg-imp-procurar" }, icone("arquivo", 18), "Procurar Arquivo");

  procurar.addEventListener("click", async () => {
    mostrar(erro, "");
    const a = await escolherArquivo(["csv", "pdf"]);
    if (!a) return;
    arquivo = a;
    nome.textContent = a.nome;
    clear(status);
    confirmar.disabled = true;
    confirmar.textContent = "Confirmar Importação";
    const res = await call("importar_csv_validar", a.id);
    if (!res.ok) return mostrar(erro, msgErro(res, "Erro ao processar arquivo"));
    pintar(res.data);
  });

  function pintar(d) {
    clear(status);
    const erros = d.erros_total;
    status.append(h("strong", {}, erros ? `Concluído com ${erros} inconsistência(s)` : "Arquivo 100% válido!"));
    if (erros) {
      status.append(h("p", { class: "page-sub" }, "Estes itens serão ignorados ou devem ser corrigidos:"),
        h("ul", { class: "mov-list pg-catalogo-rolagem", "aria-label": "Inconsistências do arquivo" }, d.erros.map((e) => h("li", { class: "mov-item" }, h("span", {}, `Linha ${e.linha} | Produto: ${e.produto}`), h("span", { class: "pg-catalogo-muted" }, e.erro)))));
      if (erros > d.erros.length) status.append(h("p", { class: "page-sub" }, `Mostrando as primeiras ${d.erros.length} de ${erros}.`));
    } else {
      status.append(h("p", { class: "page-sub" }, `Tudo certo! Todas as ${d.total_linhas} linhas estão em formato correto.`));
    }
    if (d.preview.length) {
      status.append(h("p", { class: "page-sub" }, "Primeiros registros para importação:"),
        h("ul", { class: "mov-list" }, d.preview.map((r) => h("li", { class: "mov-item" }, h("span", {}, r.nome), h("span", { class: "tabular-nums" }, `R$ ${fmtNum(r.preco)} · Qtd: ${fmtQtd(r.quantidade)}`)))));
    }
    confirmar.disabled = !d.pode_importar;
    confirmar.textContent = !d.pode_importar ? "Nenhum item válido para importar" : erros ? `Importar apenas ${d.total_validos} válidos (desconsiderar erros)` : `Confirmar Importação de ${d.total_linhas} itens`;
  }

  confirmar.addEventListener("click", async () => {
    mostrar(erro, "");
    confirmar.disabled = true;
    const res = await call("importar_csv_confirmar", arquivo.id);
    if (!res.ok) {
      confirmar.disabled = false;
      return mostrar(erro, msgErro(res));
    }
    toast(res.data.mensagem, "success");
    m.fechar();
  });

  const instrucoes = h("div", { class: "stack" },
    h("p", { class: "page-sub" }, "Colunas obrigatórias: nome, quantidade (inteiro) e preco. Opcionais: categoria, subcategoria, sub_subcategoria, tamanho, preco_compra, codigo_barras, data_validade, lote_serie. A coluna imagem é ignorada."),
    h("div", { class: "row-end" }, h("button", { class: "btn btn-ghost", type: "button", id: "pg-imp-modelo", onClick: () => copiar(MODELO_CSV, "Modelo CSV copiado para a área de transferência!") }, "Copiar Modelo CSV")));
  const m = modal({
    titulo: "Importador de Produtos (CSV/PDF)", largura: "720px",
    corpo: h("div", { class: "stack" }, instrucoes, h("div", { class: "pg-catalogo-linha" }, procurar, nome), erro, status),
    acoes: [h("button", { class: "btn", type: "button", onClick: () => m.fechar() }, "Cancelar"), confirmar],
  });
}

// ---------------------------------------------------------------- NF-e XML
export function abrirImportarNfe() {
  let arquivo = null;
  let dados = null;
  let mapa = {}; // index -> produto_id | null
  let selecionado = null;
  const nome = h("span", { class: "page-sub", id: "pg-nfe-arquivo" }, "Nenhum arquivo selecionado");
  const resumo = h("div", { id: "pg-nfe-resumo", class: "stack", "aria-live": "polite" });
  const lista = h("div", { id: "pg-nfe-itens" });
  const vinculo = h("div", { class: "stack", hidden: true });
  const opcoes = h("div", { class: "stack", hidden: true });
  const erro = alerta();
  const margem = entrada({ id: "pg-nfe-margem", inputmode: "decimal", value: "35" });
  const dups = h("input", { type: "checkbox", id: "pg-nfe-dups", checked: true });
  const confirmar = h("button", { class: "btn btn-primary", type: "button", id: "pg-nfe-confirmar", disabled: true }, icone("check", 18), "Confirmar e Importar NF-e");
  const procurar = h("button", { class: "btn", type: "button", id: "pg-nfe-procurar" }, icone("arquivo", 18), "Procurar XML");

  const rotuloVinculo = (it) => {
    const id = mapa[it.index];
    if (id === null || id === undefined) return h("span", { class: "badge badge-warning" }, "Novo");
    return h("span", { class: "badge badge-success" }, dados.catalogo.find((c) => c.id === id)?.nome || it.produto_nome || "Vinculado");
  };

  function pintarItens() {
    clear(lista);
    lista.append(tabela(
      [
        { rotulo: "Descrição", render: (i) => i.descricao },
        { rotulo: "Qtd", num: true, render: (i) => fmtQtd(i.quantidade) },
        { rotulo: "Vlr unit. (R$)", num: true, render: (i) => fmtNum(i.valor_unitario) },
        { rotulo: "Vínculo", render: rotuloVinculo },
        { rotulo: "Ação", render: (i) => h("button", { class: "btn btn-ghost", type: "button", dataset: { itemIdx: String(i.index) }, onClick: () => editar(i) }, "Alterar vínculo") },
      ],
      dados.itens,
      { rotulo: "Itens da NF-e" }
    ));
  }

  function editar(it) {
    selecionado = it;
    clear(vinculo);
    vinculo.hidden = false;
    const combo = selecao([["", "Criar Novo Produto"], ...dados.catalogo.map((c) => [String(c.id), c.codigo_barras ? `${c.nome} (${c.codigo_barras})` : c.nome])], mapa[it.index] ?? "", { id: "pg-nfe-vinculo" });
    const aplicar = h("button", { class: "btn", type: "button", id: "pg-nfe-aplicar" }, "Aplicar Vínculo ao Item");
    aplicar.addEventListener("click", () => {
      mapa[selecionado.index] = combo.value ? Number(combo.value) : null;
      pintarItens();
      vinculo.hidden = true;
    });
    vinculo.append(h("div", { class: "pg-catalogo-linha" }, campo(`Vínculo de “${it.descricao}”`, combo), aplicar));
    combo.focus();
  }

  procurar.addEventListener("click", async () => {
    mostrar(erro, "");
    const a = await escolherArquivo(["xml"]);
    if (!a) return;
    arquivo = a;
    nome.textContent = a.nome;
    confirmar.disabled = true;
    const res = await call("importar_nfe_analisar", a.id);
    if (!res.ok) return mostrar(erro, `Erro ao Analisar NF-e: ${msgErro(res)}`);
    dados = res.data;
    mapa = Object.fromEntries(dados.itens.map((i) => [i.index, i.produto_id]));
    clear(resumo);
    resumo.append(h("div", { class: "grid-3" },
      h("div", {}, h("div", { class: "page-sub" }, "Número"), h("strong", {}, dados.numero_nfe)),
      h("div", {}, h("div", { class: "page-sub" }, "Fornecedor"), h("strong", {}, dados.fornecedor.nome), h("div", { class: "page-sub" }, dados.fornecedor.cnpj ? `CNPJ ${dados.fornecedor.cnpj}` : "")),
      h("div", {}, h("div", { class: "page-sub" }, "Valor total"), h("strong", { class: "tabular-nums" }, `R$ ${fmtNum(dados.valor_total)}`))));
    if (dados.ja_importada) resumo.append(h("div", { class: "alert alert-danger", role: "alert" }, `Esta NF-e já foi importada em ${dados.ja_importada}.`));
    if (!dados.itens.length) lista.replaceChildren(vazio("Nenhum item encontrado na NF-e."));
    else pintarItens();
    clear(opcoes);
    opcoes.hidden = false;
    const n = dados.duplicatas.length;
    opcoes.append(h("div", { class: "pg-catalogo-linha" },
      h("label", { class: "checkbox", for: "pg-nfe-dups" }, dups, h("span", {}, `Lançar ${n} duplicata(s) em Contas a Pagar`)),
      campo("Margem padrão (%)", margem)));
    confirmar.disabled = Boolean(dados.ja_importada) || !dados.itens.length;
  });

  confirmar.addEventListener("click", async () => {
    mostrar(erro, "");
    confirmar.disabled = true;
    const res = await call("importar_nfe_confirmar", arquivo.id, { mapeamentos: mapa, margem_pct: margem.value.trim(), lancar_duplicatas: dups.checked });
    if (!res.ok) {
      confirmar.disabled = false;
      return mostrar(erro, `Erro ao Importar NF-e: ${msgErro(res)}`);
    }
    const r = res.data;
    toast(r.mensagem, "success");
    clear(corpo);
    corpo.append(h("div", { class: "stack", id: "pg-nfe-sucesso" }, h("strong", {}, r.mensagem), h("ul", { class: "mov-list" },
      [["Fornecedor", r.fornecedor], ["Produtos novos cadastrados", r.produtos_criados], ["Produtos vinculados/atualizados", r.produtos_atualizados], ["Contas a pagar lançadas", r.contas_lancadas], ["Valor total da nota", `R$ ${fmtNum(r.valor_total)}`]]
        .map(([k, v]) => h("li", { class: "mov-item" }, h("span", {}, k), h("span", { class: "tabular-nums" }, String(v)))))));
    confirmar.hidden = true;
  });

  const corpo = h("div", { class: "stack" }, h("div", { class: "pg-catalogo-linha" }, procurar, nome), erro, resumo, lista, vinculo, opcoes);
  const m = modal({
    titulo: "Importar NF-e (XML)", largura: "880px", corpo,
    acoes: [h("button", { class: "btn", type: "button", onClick: () => m.fechar() }, "Fechar"), confirmar],
  });
}
