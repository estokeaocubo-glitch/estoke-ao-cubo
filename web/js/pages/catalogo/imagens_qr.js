// Importar imagens em lote (ação da tela ADICIONAR). A pasta vem do seletor do app (id opaco); o Python lê, casa e grava.
import { h, clear, toast, call, alerta, mostrar, msgErro, tabela, vazio, escolherArquivo, modal, icone } from "./ui.js";

// ---------------------------------------------------------------- imagens em lote
export function abrirImagensLote(aoGravar = null) {
  let pasta = null;
  const rotulo = h("span", { class: "page-sub", id: "pg-img-pasta" }, "Nenhuma pasta selecionada");
  const resumo = h("p", { class: "page-sub", id: "pg-img-resumo", role: "status", "aria-live": "polite" });
  const lista = h("div", { id: "pg-img-itens" });
  const erro = alerta();
  const confirmar = h("button", { class: "btn btn-primary", type: "button", id: "pg-img-confirmar", disabled: true }, "Nenhuma imagem correspondida");
  const procurar = h("button", { class: "btn", type: "button", id: "pg-img-procurar" }, icone("imagem", 18), "Escolher Pasta");

  procurar.addEventListener("click", async () => {
    mostrar(erro, "");
    const p = await escolherArquivo("pasta");
    if (!p) return;
    pasta = p;
    rotulo.textContent = p.nome;
    clear(lista);
    resumo.textContent = "";
    confirmar.disabled = true;
    confirmar.textContent = "Nenhuma imagem correspondida";
    const res = await call("imagens_lote_analisar", p.id);
    if (!res.ok) return mostrar(erro, msgErro(res, "Erro ao ler a pasta."));
    const d = res.data;
    if (!d.itens.length) return lista.append(vazio(d.mensagem));
    resumo.textContent = `${d.total} imagem(ns) encontrada(s); ${d.correspondidos} com produto correspondente.`;
    lista.append(tabela(
      [
        { rotulo: "Arquivo", render: (i) => h("span", { class: "tabular-nums" }, i.arquivo) },
        { rotulo: "Produto", render: (i) => (i.produto_id ? `${i.produto_nome} (${i.tipo_match})` : i.motivo || "Sem correspondência") },
        { rotulo: "Situação", render: (i) => h("span", { class: `badge ${i.status === "Associar" ? "badge-success" : i.status === "Substituir Imagem" ? "badge-warning" : ""}` }, i.status) },
      ],
      d.itens,
      { rotulo: "Imagens da pasta" }
    ));
    if (d.correspondidos > 0) {
      confirmar.disabled = false;
      confirmar.textContent = `Associar ${d.correspondidos} Imagens`;
    }
  });

  confirmar.addEventListener("click", async () => {
    if (!pasta) return;
    mostrar(erro, "");
    confirmar.disabled = true;
    const res = await call("imagens_lote_confirmar", pasta.id);
    if (!res.ok) {
      confirmar.disabled = false;
      return mostrar(erro, msgErro(res, "Erro ao importar imagens."));
    }
    toast(res.data.mensagem, "success");
    m.fechar();
    if (aoGravar) aoGravar();
  });

  const m = modal({
    titulo: "Importar imagens em lote",
    largura: "720px",
    corpo: h("div", { class: "stack" },
      h("p", { class: "page-sub" }, "O nome do arquivo deve ser o código de barras ou o nome do produto (exato ou parte dele). Formatos: PNG, JPG e WEBP."),
      h("div", { class: "pg-catalogo-linha" }, procurar, rotulo), erro, resumo, lista),
    acoes: [h("button", { class: "btn", type: "button", onClick: () => m.fechar() }, "Cancelar"), confirmar],
  });
}
