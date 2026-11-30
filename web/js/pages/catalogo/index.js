// Telas da Frente A — catálogo/estoque (Marco 4). Só a frente dona edita a pasta pages/catalogo/.
// Registre cada tela pela ação do menu (sidebar) ou por "t:<slug>" (topbar).
// Em produção a chave é a `acao` de BOTAO_ACAO_MAP (services/nicho_service.py). O preview (mock-bridge.js)
// monta o menu com `acao` = slug do texto do botão; os apelidos abaixo só existem para esse preview
// e nunca colidem com ação real (as reais terminam em _manager/_dialog ou são "lista_reposicao").
import { registrarTela } from "../../telas/registro.js";
import { renderAdicionar, desmontarAdicionar } from "./adicionar.js";
import { renderKits, desmontarKits } from "./kits.js";
import { renderReposicao, desmontarReposicao } from "./reposicao.js";
import { renderLista, desmontarLista } from "./lista.js";

/** Registra a mesma tela para a ação real e para os apelidos do preview. */
function registrar(chaves, tela) {
  for (const chave of chaves) registrarTela(chave, tela);
}

registrar(["t:adicionar"], { render: renderAdicionar, unmount: desmontarAdicionar });
registrar(["t:lista"], { render: renderLista, unmount: desmontarLista });
registrar(["kit_manager", "kits"], { render: renderKits, unmount: desmontarKits });
registrar(["lista_reposicao"], { render: renderReposicao, unmount: desmontarReposicao });
