// Telas da Frente C — operação/config/IA (Marco 4). Só a frente dona edita a pasta pages/operacao/.
// Chave = `acao` do item do menu (BOTAO_ACAO_MAP em services/nicho_service.py); o unmount para timers/polling.
import { registrarTela } from "../../telas/registro.js";
import { renderClientes, desmontarClientes } from "./clientes.js";
import { renderVendedores, desmontarVendedores } from "./vendedores.js";
import { renderAnotaTudo, desmontarAnotaTudo } from "./anota_tudo.js";
import { renderMesas, desmontarMesas } from "./mesas.js";
import { renderComandas, desmontarComandas } from "./comandas.js";
import { renderCozinha, desmontarCozinha } from "./cozinha.js";
import { renderEstabelecimento, desmontarEstabelecimento } from "./estabelecimento.js";
import { renderConfig, desmontarConfig } from "./config.js";
import { renderChatIa, desmontarChatIa } from "./chat_ia.js";
import { renderLojasUsuarios, desmontarLojasUsuarios } from "./lojas_usuarios.js";

registrarTela("mesas_manager", { render: renderMesas, unmount: desmontarMesas });
registrarTela("comandas_dialog", { render: renderComandas, unmount: desmontarComandas });
registrarTela("cozinha_dialog", { render: renderCozinha, unmount: desmontarCozinha });
registrarTela("estabelecimento_manager", { render: renderEstabelecimento, unmount: desmontarEstabelecimento });
registrarTela("anota_tudo_dialog", { render: renderAnotaTudo, unmount: desmontarAnotaTudo });
registrarTela("clientes_manager", { render: renderClientes, unmount: desmontarClientes });
registrarTela("vendedores_dialog", { render: renderVendedores, unmount: desmontarVendedores });
registrarTela("lojas_usuarios_dialog", { render: renderLojasUsuarios, unmount: desmontarLojasUsuarios });
registrarTela("config_dialog", { render: renderConfig, unmount: desmontarConfig });
registrarTela("chat_ai", { render: renderChatIa, unmount: desmontarChatIa });
