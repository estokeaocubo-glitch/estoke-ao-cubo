// Tela ETIQUETAS ("etiquetas_dialog"): escolhe produtos, opções de impressão e cópias; o arquivo (PNG ou PDF) é
// gravado pelo Python na pasta escolhida no seletor do app (o JS nunca recebe nem envia caminho).
import { h, clear, toast, call, on, cabecalho, campo, entrada, selecao, alerta, mostrar, msgErro, vazio, tabela, debounce, fmtNum, escolherArquivo, icone } from "./ui.js";

let est = null; // { raiz, produtos, sel:Set, ui, cancelar[] }

export function renderEtiquetas(content) {
  const raiz = h("div", { class: "page pg-catalogo-etiquetas" });
  clear(content);
  content.append(raiz);
  est = { raiz, produtos: [], sel: new Set(), ui: null, disponivel: true, cancelar: [] };
  est.cancelar.push(on("catalogo_changed", (ev) => est?.raiz.isConnected && ev?.entidade === "produto" && carregar()));
  montar();
  carregar();
}

export function desmontarEtiquetas() {
  est?.cancelar.forEach((f) => f());
  est = null;
}

const caixa = (id, rotulo, marcado) => {
  const input = h("input", { type: "checkbox", id, checked: marcado });
  return { input, el: h("label", { class: "checkbox", for: id }, input, h("span", {}, rotulo)) };
};

function montar() {
  const busca = entrada({ id: "pg-etq-busca", type: "search", placeholder: "Nome ou código de barras" });
  busca.addEventListener("input", debounce(() => carregar(), 300));
  const preco = caixa("pg-etq-preco", "Mostrar preço", true);
  const codigo = caixa("pg-etq-codigo", "Código de barras", true);
  const qr = caixa("pg-etq-qr", "QR Code", false);
  const copias = entrada({ id: "pg-etq-copias", inputmode: "numeric", value: "1" });
  const formato = selecao([["png", "PNG (uma imagem por etiqueta)"], ["pdf", "PDF (uma página por etiqueta)"]], "png", { id: "pg-etq-formato" });
  const contagem = h("p", { class: "page-sub", id: "pg-etq-contagem", "aria-live": "polite" }, "Nenhum produto selecionado.");
  const aviso = h("div", { class: "alert alert-danger pg-catalogo-preline", role: "alert", hidden: true });
  const erro = alerta();
  const gerar = h("button", { class: "btn btn-primary", type: "button", id: "pg-etq-gerar" }, icone("tag", 18), "Gerar Etiquetas");
  gerar.addEventListener("click", () => gerarEtiquetas());
  const corpo = h("div", { id: "pg-etq-tabela" });
  est.ui = { busca, preco: preco.input, codigo: codigo.input, qr: qr.input, copias, formato, contagem, aviso, erro, gerar, corpo };
  est.raiz.append(
    cabecalho({ titulo: "Gerador de Etiquetas", sub: "Marque os produtos, escolha o que aparece na etiqueta e gere os arquivos em uma pasta.", icon: "tag" }),
    aviso,
    h("div", { class: "pg-catalogo-cols" },
      h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Produtos"), campo("Buscar", busca), corpo),
      h("section", { class: "card glass-content stack" }, h("div", { class: "card-title" }, "Opções de impressão"),
        preco.el, codigo.el, qr.el, h("div", { class: "grid-2" }, campo("Cópias por produto", copias), campo("Formato", formato)), contagem, erro, h("div", { class: "row-end" }, gerar)))
  );
}

async function carregar() {
  if (!est) return;
  const res = await call("etiqueta_produtos", est.ui.busca.value.trim());
  if (!est) return;
  if (!res.ok) return mostrar(est.ui.erro, msgErro(res, "Erro ao listar produtos."));
  est.produtos = res.data.produtos;
  est.disponivel = res.data.disponivel;
  est.ui.aviso.textContent = res.data.aviso;
  est.ui.aviso.hidden = res.data.disponivel;
  est.ui.gerar.disabled = !res.data.disponivel;
  pintar();
}

function atualizarContagem() {
  const n = est.sel.size;
  est.ui.contagem.textContent = n ? `${n} produto(s) selecionado(s).` : "Nenhum produto selecionado.";
}

function pintar() {
  const { corpo } = est.ui;
  clear(corpo);
  atualizarContagem();
  if (!est.produtos.length) return corpo.append(vazio("Nenhum produto encontrado."));
  const todos = h("input", { type: "checkbox", id: "pg-etq-todos", "aria-label": "Selecionar todos os produtos listados", checked: est.produtos.every((p) => est.sel.has(p.id)) });
  todos.addEventListener("change", () => {
    for (const p of est.produtos) todos.checked ? est.sel.add(p.id) : est.sel.delete(p.id);
    pintar();
  });
  const tb = tabela(
    [
      { rotulo: "Selecionar", render: (p) => {
        const c = h("input", { type: "checkbox", checked: est.sel.has(p.id), "aria-label": `Selecionar ${p.nome}`, dataset: { prodId: String(p.id) } });
        c.addEventListener("change", () => {
          c.checked ? est.sel.add(p.id) : est.sel.delete(p.id);
          atualizarContagem();
        });
        return c;
      } },
      { rotulo: "ID", num: true, render: (p) => String(p.id) },
      { rotulo: "Nome", render: (p) => p.nome },
      { rotulo: "Preço (R$)", num: true, render: (p) => fmtNum(p.preco) },
      { rotulo: "Código", render: (p) => p.codigo_barras || "—" },
    ],
    est.produtos,
    { rotulo: "Produtos para etiqueta" }
  );
  tb.querySelector("thead th")?.append(" ", todos);
  corpo.append(tb);
}

async function gerarEtiquetas() {
  const u = est.ui;
  mostrar(u.erro, "");
  if (!est.sel.size) return mostrar(u.erro, "Selecione ao menos um produto.");
  const pasta = await escolherArquivo("pasta");
  if (!pasta || !est) return;
  u.gerar.disabled = true;
  const res = await call("etiqueta_gerar", {
    produto_ids: [...est.sel], copias: u.copias.value.trim(), formato: u.formato.value,
    mostrar_preco: u.preco.checked, mostrar_codigo: u.codigo.checked, mostrar_qr: u.qr.checked,
  }, pasta.id);
  if (!est) return;
  u.gerar.disabled = !est.disponivel;
  if (!res.ok) return mostrar(u.erro, msgErro(res));
  toast(res.data.mensagem, "success");
}
