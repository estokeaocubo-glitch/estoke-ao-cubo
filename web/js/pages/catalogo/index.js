// Telas da Frente A — catálogo/estoque (Marco 4). Só a frente dona edita a pasta pages/catalogo/.
// Registre cada tela pela ação do menu (sidebar) ou por "t:<slug>" (topbar).
// Em produção a chave é a `acao` de BOTAO_ACAO_MAP (services/nicho_service.py); o mock-bridge usa as mesmas.
import { registrarTela } from "../../telas/registro.js";
import { renderAdicionar, desmontarAdicionar } from "./adicionar.js";
import { renderKits, desmontarKits } from "./kits.js";
import { renderReposicao, desmontarReposicao } from "./reposicao.js";
import { renderLista, desmontarLista } from "./lista.js";
import { renderCategorias, desmontarCategorias, renderFornecedores, desmontarFornecedores } from "./categorias.js";
import { renderTrocas, desmontarTrocas } from "./trocas.js";
import { renderInsumos, desmontarInsumos } from "./insumos.js";
import { renderProducao, desmontarProducao } from "./producao.js";
import { renderInventario, desmontarInventario } from "./inventario.js";
import { renderCompras, desmontarCompras } from "./compras.js";
import { renderEtiquetas, desmontarEtiquetas } from "./etiquetas.js";

/** Registra a mesma tela para a ação real e para os apelidos do preview. */
function registrar(chaves, tela) {
  for (const chave of chaves) registrarTela(chave, tela);
}

registrar(["t:adicionar"], { render: renderAdicionar, unmount: desmontarAdicionar });
registrar(["t:lista"], { render: renderLista, unmount: desmontarLista });
registrar(["kit_manager"], { render: renderKits, unmount: desmontarKits });
registrar(["lista_reposicao"], { render: renderReposicao, unmount: desmontarReposicao });
registrar(["categorias_manager"], { render: renderCategorias, unmount: desmontarCategorias });
registrar(["fornecedores_manager"], { render: renderFornecedores, unmount: desmontarFornecedores });
registrar(["trocas_dialog"], { render: renderTrocas, unmount: desmontarTrocas });
registrar(["insumos_manager"], { render: renderInsumos, unmount: desmontarInsumos });
registrar(["producao_dialog"], { render: renderProducao, unmount: desmontarProducao });
registrar(["inventario_dialog"], { render: renderInventario, unmount: desmontarInventario });
registrar(["sugestao_compras_dialog"], { render: renderCompras, unmount: desmontarCompras });
registrar(["etiquetas_dialog"], { render: renderEtiquetas, unmount: desmontarEtiquetas });
