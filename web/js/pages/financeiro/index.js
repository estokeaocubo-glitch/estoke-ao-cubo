// Telas da Frente B — financeiro/relatórios (Marco 4). Só a frente dona edita a pasta pages/financeiro/.
// Sidebar: chave = `acao` do menu (BOTAO_ACAO_MAP). Topbar: "t:<slug>".
import { registrarTela } from "../../telas/registro.js";
import { renderGastos, desmontarGastos } from "./gastos.js";
import { renderDre, desmontarDre } from "./dre.js";
import { renderContasPagar, desmontarContasPagar } from "./contas_pagar.js";
import { renderSaldo, desmontarSaldo } from "./saldo.js";
import { renderRelatorio, desmontarRelatorio } from "./relatorio.js";

registrarTela("gastos_dialog", { render: renderGastos, unmount: desmontarGastos });
registrarTela("saldo_dialog", { render: renderSaldo, unmount: desmontarSaldo });
registrarTela("contas_pagar_dialog", { render: renderContasPagar, unmount: desmontarContasPagar });
registrarTela("t:dre", { render: renderDre, unmount: desmontarDre });
registrarTela("t:relatorio", { render: renderRelatorio, unmount: desmontarRelatorio });
