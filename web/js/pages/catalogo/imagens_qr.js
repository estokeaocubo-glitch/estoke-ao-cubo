// Ações extras do catálogo: importar imagens em lote (tela ADICIONAR) e QR do produto (tela LISTA).
// A pasta vem do seletor do app (id opaco); o Python lê e grava. O SVG do QR é reconstruído no DOM só com
// elementos/atributos de apresentação da lista branca (nada de innerHTML, style ou atributo de evento).
import { h, clear, toast, call, alerta, mostrar, msgErro, tabela, vazio, escolherArquivo, modal, icone } from "./ui.js";

const ELEMENTOS = { svg: ["viewBox", "width", "height", "shape-rendering"], rect: ["width", "height", "fill"], path: ["d", "fill"] };

/** Converte o texto SVG da ponte em elemento SVG seguro; devolve null se algo fugir da lista branca. */
export function svgSeguro(texto) {
  const doc = new DOMParser().parseFromString(String(texto || ""), "image/svg+xml");
  const raiz = doc.documentElement;
  if (!raiz || raiz.localName !== "svg" || doc.querySelector("parsererror")) return null;
  const NS = raiz.namespaceURI; // namespace vem do próprio documento; só aceita o do SVG
  if (!String(NS).endsWith("www.w3.org/2000/svg")) return null;
  const copiar = (no) => {
    const permitidos = ELEMENTOS[no.localName];
    if (!permitidos) return null;
    const el = document.createElementNS(NS, no.localName);
    for (const a of Array.from(no.attributes)) if (permitidos.includes(a.name)) el.setAttribute(a.name, a.value);
    for (const filho of Array.from(no.children)) {
      const c = copiar(filho);
      if (!c) return null;
      el.append(c);
    }
    return el;
  };
  const svg = copiar(raiz);
  if (svg) {
    svg.setAttribute("role", "img");
    svg.setAttribute("class", "pg-catalogo-qr");
  }
  return svg;
}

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

// ---------------------------------------------------------------- QR do produto
export async function abrirQrProduto(produto) {
  const area = h("div", { class: "pg-catalogo-qr-area", id: "pg-qr-area" });
  const erro = alerta();
  const salvar = h("button", { class: "btn btn-primary", type: "button", id: "pg-qr-salvar", disabled: true }, icone("imagem", 18), "Salvar PNG");
  const titulo = h("strong", {}, produto.nome);
  const preco = h("span", { class: "page-sub tabular-nums" }, "");
  const m = modal({
    titulo: "QR Code do produto",
    largura: "420px",
    corpo: h("div", { class: "stack" }, titulo, preco, erro, area),
    acoes: [h("button", { class: "btn", type: "button", onClick: () => m.fechar() }, "Fechar"), salvar],
  });
  const res = await call("produto_qr", produto.id);
  if (!res.ok) return mostrar(erro, msgErro(res, "Não foi possível gerar o QR Code."));
  const svg = svgSeguro(res.data.svg);
  if (!svg) return mostrar(erro, "Não foi possível exibir o QR Code.");
  titulo.textContent = res.data.nome;
  preco.textContent = `Preço: R$ ${Number(res.data.preco).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  area.append(svg);
  salvar.disabled = false;
  salvar.addEventListener("click", async () => {
    mostrar(erro, "");
    const pasta = await escolherArquivo("pasta");
    if (!pasta) return;
    salvar.disabled = true;
    const r = await call("produto_qr_salvar_png", produto.id, pasta.id);
    salvar.disabled = false;
    if (!r.ok) return mostrar(erro, msgErro(r, "Erro ao salvar o QR Code."));
    toast(r.data.mensagem, "success");
  });
}
