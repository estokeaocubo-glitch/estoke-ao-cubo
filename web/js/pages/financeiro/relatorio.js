// RELATÓRIO (topbar "t:relatorio"): abas Dashboard & IA, Vendas, Lucro & Ranking, Fiados, Histórico e
// Fechamentos de caixa. Cada aba vive no seu módulo e recebe `ctx` ({ graficos, ativo(), recarregar() }).
import { h, clear } from "../../dom.js";
import { abas, cabecalho } from "./comum.js";
import { painelDashboard } from "./relatorio_dashboard.js";
import { painelVendas } from "./relatorio_vendas.js";
import { painelLucro } from "./relatorio_lucro.js";
import { painelFiados } from "./relatorio_fiados.js";
import { painelHistorico } from "./relatorio_historico.js";
import { painelFechamentos } from "./relatorio_fechamentos.js";

const ABAS = [
  ["dashboard", "Dashboard & IA", painelDashboard],
  ["vendas", "Vendas", painelVendas],
  ["lucro", "Lucro & Ranking", painelLucro],
  ["fiados", "Fiados", painelFiados],
  ["historico", "Histórico", painelHistorico],
  ["fechamentos", "Fechamentos de caixa", painelFechamentos],
];

let tela = null; // { root, aba, graficos[] }

export function renderRelatorio(content) {
  const root = h("div", { class: "page pg-financeiro-pagina pg-financeiro-relatorio" });
  clear(content);
  content.append(root);
  tela = { root, aba: "dashboard", graficos: [] };
  return desenhar();
}

export function desmontarRelatorio() {
  destruirGraficos();
  tela = null;
}

function destruirGraficos() {
  if (!tela) return;
  for (const g of tela.graficos) g.destroy();
  tela.graficos = [];
}

function desenhar() {
  const alvo = tela;
  const { root, aba } = alvo;
  destruirGraficos();
  clear(root);
  root.append(
    cabecalho({
      titulo: "Relatórios",
      sub: "Resultados da loja, vendas, fiados, histórico e fechamentos de caixa.",
      icon: "chart",
      direita: abas({
        itens: ABAS.map(([id, texto]) => [id, texto]),
        atual: aba,
        prefixo: "pgf-rel-aba",
        rotulo: "Seções do relatório",
        onTroca: (id) => {
          alvo.aba = id;
          desenhar();
        },
      }),
    })
  );
  const painel = h("div", { role: "tabpanel", "aria-labelledby": `pgf-rel-aba-${aba}`, class: "stack" });
  root.append(painel);
  const ctx = {
    graficos: alvo.graficos,
    ativo: () => tela === alvo && alvo.aba === aba && painel.isConnected,
    recarregar: () => desenhar(),
  };
  const montar = ABAS.find(([id]) => id === aba)[2];
  return montar(painel, ctx);
}
