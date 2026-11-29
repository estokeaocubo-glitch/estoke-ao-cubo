<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 10 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
- main.py:1936-2547 (método `open_config_dialog`)

## Ações do usuário
### Aba "Impressora"
- Alternar checkbox **Usar impressora física** (habilita/desabilita impressão).
- Selecionar **Tipo de Impressora** entre `text`, `windows`, `escpos` (ComboBox readonly).
- Se tipo `windows`: selecionar **Impressora Windows** em lista dinâmica (carregada via `ImpressaoService.listar_impressoras`).
- Se tipo `escpos`: selecionar **Interface** entre `file`, `usb`, `network`, `serial` e editar **Parâmetros (JSON)**.
- Clicar **Salvar** → persiste configuração via `ImpressaoService.salvar_config_impressora`.
- Clicar **Testar** → executa `ImpressaoService.testar_impressora` e exibe resultado em messagebox.

### Aba "Backup"
- Clicar **Criar Backup Agora** → chama `db.criar_backup()`, exibe sucesso/erro e atualiza lista.
- Clicar **Exportar Kit de Recuperação** → abre diálogo de pasta, chama `db.exportar_backup_externo(dest)`, exibe resultado e atualiza lista.
- Visualizar lista de backups (data, tamanho) em `CTkScrollableFrame`.
- Clicar **Restaurar** em um backup → confirmação com aviso de substituição total + backup de segurança → chama `db.restaurar_backup(path)` → em sucesso fecha a aplicação (`_on_closing(confirmar=False)`).

### Aba "Exportar"
- Selecionar **Tipo** (`vendas`, `estoque`, `financeiro`) e **Período** (`hoje`, `semana`, `mes`, `ano`, `todos`).
- Clicar **Exportar Relatório** → chama `db.exportar_relatorio_pdf(tipo, periodo)` → em sucesso abre o PDF gerado (`os.startfile`).

### Aba "Nota/Recibo"
- Editar campos de empresa (nome, e-mail, telefone, endereço, CNPJ/CPF, IE, Device ID Pinpad, mensagem rodapé) em `CTkEntry`.
- Selecionar **Ambiente NFC-e** (`homologacao`/`producao`).
- Editar segredos fiscais: **Token API Fiscal** (mascarado), **ID do CSC**, **CSC** (mascarado).
- Alternar **Emitir NFC-e automaticamente ao finalizar venda no PDV** (Checkbox).
- Clicar **Selecionar Logo** → abre seletor de imagem, copia para `appdata/product_images/logo_empresa{ext}`, atualiza label.
- Clicar **Salvar Configurações da Nota** → agrega todos os campos + `ambiente` + `emitir_nfce_automatico` (0/1) + `empresa_logo` → chama `db.salvar_config_nota(new_cfg)`.
- Clicar **Pré-visualizar Nota** → monta `preview_cfg`, chama `imp_svc.gerar_preview_cupom(preview_cfg)` → abre PNG gerado; trata `ImportError` (Pillow), `RuntimeError` e exceções genéricas com mensagens específicas.

### Aba "Calc. Lucro"
- Informar **Preço de Custo** e **Preço de Venda** em entries.
- Clicar **CALCULAR MARGEM DE LUCRO** → chama `PrecificacaoService().calcular_margem(custo, venda)` → atualiza labels com lucro, markup, margem, retorno por real; trata `ValueError` ("Custo deve ser > 0" ou "Valores inválidos!").

### Aba "Tipo Negócio"
- Selecionar um **RadioButton** entre 18 nichos (ex.: `pet_shop_agro`, `oficina_mecanica`, … `variados`).
- Clicar **Salvar Tipo de Negócio** → chama `set_business_type(new_type)`, atualiza `self.business_type`, exibe info com label do nicho.

### Aba "Administração"
- Editar **Novo Usuário** (pré-preenchido com atual), **Nova Senha**, **Confirmar Senha** (ambas mascaradas).
- Clicar **Salvar Credenciais** → valida: usuário não vazio, senha ≥ 4 chars, senhas coincidem → chama `set_admin_credentials(novo_user, nova_senha)` → exibe status verde.

### Aba "Lojas"
- Clicar **Abrir Gerenciador de Lojas** → chama `self.open_lojas_dialog()`.

### Aba "Usuários"
- Clicar **Abrir Gerenciador de Usuários** → chama `self.open_usuarios_dialog()`.

### Aba "API Mobile"
- Visualizar status da API (disponível/indisponível), estado do servidor (rodando/parado), IP local detectado (fallback 127.0.0.1).
- Selecionar **Usuário** ativo em ComboBox (formato `login (perfil)`).
- Digitar **Senha** do usuário selecionado (mascarada).
- Clicar **Gerar QR Code para App** → valida seleção e senha → autentica via `AuthService.autenticar(login, senha)` → cria sessão de pareamento via `api_server.criar_sessao_pareamento(user, ip_local)` → gera QR code (biblioteca `qrcode` + `Pillow`) e exibe no label → mostra texto orientativo verde.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão / Origem |
|------|------|-------------|-----------------|
| enabled | bool | Não | `cfg.get("enabled", False)` |
| tipo | string (enum: text, windows, escpos) | Não | `cfg.get("type", "text")` |
| printer_name | string | Condicional (tipo=windows) | `cfg.get("settings", {}).get("printer_name", "")` |
| interface | string (enum: file, usb, network, serial) | Condicional (tipo=escpos) | `cfg.get("interface", "file")` |
| params_json | string (JSON) | Condicional (tipo=escpos) | `json.dumps(cfg.get("settings", {}))` |
| empresa_nome | string | Não | `nota_cfg.get("empresa_nome", "")` |
| empresa_email | string | Não | `nota_cfg.get("empresa_email", "")` |
| empresa_telefone | string | Não | `nota_cfg.get("empresa_telefone", "")` |
| empresa_endereco | string | Não | `nota_cfg.get("empresa_endereco", "")` |
| empresa_cnpj | string | Não | `nota_cfg.get("empresa_cnpj", "")` |
| empresa_ie | string | Não | `nota_cfg.get("empresa_ie", "")` |
| mp_point_device_id | string | Não | `nota_cfg.get("mp_point_device_id", "")` |
| mensagem_rodape | string | Não | `nota_cfg.get("mensagem_rodape", "")` |
| ambiente | string (enum: homologacao, producao) | Não | `str(nota_cfg.get("ambiente") or "homologacao")` |
| token_api | string (mascarado) | Não | `nota_cfg.get("token_api", "")` |
| id_csc | string | Não | `nota_cfg.get("id_csc", "")` |
| csc | string (mascarado) | Não | `nota_cfg.get("csc", "")` |
| emitir_nfce_automatico | bool (0/1) | Não | `bool(nota_cfg.get("emitir_nfce_automatico", 0))` |
| empresa_logo | string (caminho/arquivo) | Não | `nota_cfg.get("empresa_logo", "")` |
| tipo_relatorio | string (enum: vendas, estoque, financeiro) | Não | `"vendas"` |
| periodo_relatorio | string (enum: hoje, semana, mes, ano, todos) | Não | `"mes"` |
| custo_calc | string (numérico) | Sim (para calcular) | — |
| venda_calc | string (numérico) | Sim (para calcular) | — |
| business_type | string (chave do dict `btype_labels`) | Não | `self.business_type or "variados"` |
| admin_user | string | Sim (ao salvar) | `get_admin_credentials()[0]` |
| admin_pass | string | Sim (ao salvar, ≥4) | — |
| admin_pass_confirm | string | Sim (ao salvar) | — |
| api_user_login | string (seleção) | Sim (para QR) | Primeiro usuário ativo |
| api_user_senha | string (mascarada) | Sim (para QR) | — |

## Validações e mensagens (texto exato das mensagens)
- **Impressora → Testar**:  
  - Sucesso: `messagebox.showinfo("Teste", res["mensagem"], parent=dialog)`  
  - Falha: `messagebox.showerror("Teste", f"Falha: {e}", parent=dialog)`
- **Impressora → Salvar**: `messagebox.showinfo("Configurações", "Configurações salvas!", parent=dialog)`
- **Backup → Criar**:  
  - Sucesso: `messagebox.showinfo("Backup", f"Backup criado com sucesso!\n{result}", parent=dialog)`  
  - Erro: `messagebox.showerror("Erro", f"Erro ao criar backup: {result}", parent=dialog)`
- **Backup → Exportar Kit**:  
  - Sucesso: `messagebox.showinfo("Backup Externo Exportado", msg, parent=dialog)`  
  - Erro: `messagebox.showerror("Erro ao Exportar", msg, parent=dialog)`
- **Backup → Restaurar (confirmação)**:  
  `"ATENÇÃO: Isso substituirá TODOS os dados atuais pelo backup selecionado.\n\nUm backup de segurança será criado antes.\n\nDeseja continuar?"`
- **Backup → Restaurar (sucesso)**:  
  `messagebox.showinfo("Backup Restaurado", "Backup restaurado. O Estoke será fechado para concluir a restauração — abra novamente em seguida.", parent=dialog)`
- **Backup → Restaurar (erro)**: `messagebox.showerror("Erro", msg, parent=dialog)`
- **Backup → Lista vazia**: `ctk.CTkLabel(..., text="Nenhum backup encontrado.", text_color="gray")`
- **Exportar → Sucesso**: `messagebox.showinfo("Exportado", f"Relatório salvo em:\n{result}", parent=dialog)`
- **Exportar → Erro**: `messagebox.showerror("Erro", result, parent=dialog)`
- **Nota → Salvar**: `messagebox.showinfo("Sucesso", "Configuração da nota salva!", parent=dialog)`
- **Nota → Pré-visualizar (Pillow faltando)**:  
  `messagebox.showwarning("Aviso", "Biblioteca Pillow não instalada.\nInstale com: pip install Pillow", parent=dialog)`
- **Nota → Pré-visualizar (RuntimeError)**: `messagebox.showwarning("Aviso", str(exc), parent=dialog)`
- **Nota → Pré-visualizar (genérico)**: `messagebox.showwarning("Aviso", f"Erro ao gerar pré-visualização:\n{e}", parent=dialog)`
- **Calc. Lucro → Erro custo**: `lbl_resultado_calc.configure(text="Custo deve ser > 0", text_color="#FF6B6B")` (quando `ValueError` contém "Custo deve ser > 0")
- **Calc. Lucro → Valores inválidos**: `lbl_resultado_calc.configure(text="Valores inválidos!", text_color="#FF6B6B")` e `lbl_detalhes_calc.configure(text="")`
- **Admin → Usuário vazio**: `lbl_admin_status.configure(text="Usuário não pode ser vazio.", text_color="#FF6B6B")`
- **Admin → Senha curta**: `lbl_admin_status.configure(text="Senha deve ter pelo menos 4 caracteres.", text_color="#FF6B6B")`
- **Admin → Senhas divergem**: `lbl_admin_status.configure(text="As senhas não coincidem!", text_color="#FF6B6B")`
- **Admin → Sucesso**: `lbl_admin_status.configure(text="✅ Credenciais atualizadas com sucesso!", text_color="#28a745")`
- **API Mobile → Usuário inválido**: `messagebox.showwarning("QR Code", "Selecione um usuário válido.", parent=dialog)`
- **API Mobile → Senha vazia**: `messagebox.showwarning("QR Code", "Digite a senha do usuário para gerar o QR Code.", parent=dialog)`
- **API Mobile → Autenticação falha (ValueError)**: `messagebox.showwarning("QR Code", str(err), parent=dialog)`
- **API Mobile → Senha incorreta**: `messagebox.showerror("QR Code", "Senha incorreta para o usuário selecionado.", parent=dialog)`
- **API Mobile → API indisponível**: `messagebox.showerror("QR Code", "Servidor API local indisponível.", parent=dialog)`
- **API Mobile → Erro gerar QR**: `messagebox.showerror("Erro", f"Erro ao gerar QR Code: {e}", parent=dialog)`

## Permissões
- Não há verificações de permissão explícitas no trecho; assume-se que o diálogo só é aberto para usuários autorizados (admin), pois a aba "Administração" altera credenciais globais e abas "Lojas"/"Usuários" abrem gerenciadores sensíveis.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
| Ação | Método | Argumentos |
|------|--------|------------|
| Salvar config impressora | `ImpressaoService.salvar_config_impressora` | `enabled=bool, tipo=str, printer_name=str, interface=str, params_json=str` |
| Testar impressora | `ImpressaoService.testar_impressora` | (nenhum) |
| Listar impressoras Windows | `ImpressaoService.listar_impressoras` | (nenhum) |
| Criar backup | `db.criar_backup` | (nenhum) → retorna `(ok, result)` |
| Exportar backup externo | `db.exportar_backup_externo` | `dest: str` → retorna `(ok, msg)` |
| Listar backups | `db.listar_backups` | (nenhum) → retorna `list[dict{data, tamanho, path}]` |
| Restaurar backup | `db.restaurar_backup` | `path: str` → retorna `(ok, msg)` |
| Exportar relatório PDF | `db.exportar_relatorio_pdf` | `tipo: str, periodo: str` → retorna `(ok, result_path)` |
| Obter config nota | `db.get_config_nota` | (nenhum) → retorna `dict` |
| Salvar config nota | `db.salvar_config_nota` | `new_cfg: dict` (chaves: campos empresa, ambiente, token_api, id_csc, csc, emitir_nfce_automatico, empresa_logo) |
| Gerar preview cupom | `ImpressaoService.gerar_preview_cupom` | `preview_cfg: dict` → retorna `dict{png_path: str}` |
| Calcular margem | `PrecificacaoService.calcular_margem` | `custo_str: str, venda_str: str` → retorna `dict{lucro, markup_pct, margem_pct, retorno_por_real}` |
| Obter credenciais admin | `get_admin_credentials` | (nenhum) → retorna `(user, _)` |
| Salvar credenciais admin | `set_admin_credentials` | `novo_user: str, nova_senha: str` |
| Listar usuários ativos | `CadastroService.listar_usuarios` | (nenhum) → filtra `u.get('ativo') == 1` |
| Autenticar usuário (QR) | `AuthService.autenticar` | `login: str, senha: str` → retorna `user` ou levanta `ValueError` |
| Criar sessão pareamento | `api_server.criar_sessao_pareamento` | `user: dict, ip_local: str` → retorna `dict{qr_payload: str}` |
| Definir tipo negócio | `set_business_type` | `new_type: str` |

## Casos-limite
- **Impressora**: se `listar_impressoras()` retorna vazio, ComboBox fica com `values=[""]` e `printer_name_var` vazio; ao mudar tipo para `windows`/`escpos` campos aparecem/desaparecem via `pack_forget`/`pack`.
- **Backup restaurar**: em sucesso chama `self._on_closing(confirmar=False)` → fecha a aplicação inteira; mensagem avisa que app deve ser reaberto.
- **Exportar relatório**: `os.startfile(result)` falha silenciosamente (`try/except Exception: pass`).
- **Logo nota**: cópia para `appdata/product_images/logo_empresa{ext}`; erro de cópia loga `logger.warning` e não interrompe fluxo.
- **Pré-visualizar nota**: trata `ImportError` (Pillow), `RuntimeError` (do serviço) e exceção genérica com mensagens dedicadas; não propaga erro.
- **Calc. Lucro**: `ValueError` com texto "Custo deve ser > 0" é distinguido de outros `ValueError` (mostra mensagem específica vs "Valores inválidos!").
- **Tipo Negócio**: `set_business_type` é função global (não método de `db`); atualiza `self.business_type` e mostra label amigável do dict `btype_labels`.
- **Admin credenciais**: validações apenas client-side (vazio, length≥4, match); não há verificação de senha atual nem política de complexidade além de comprimento.
- **API Mobile IP**: detecção via socket UDP para 8.8.8.8; falha → `127.0.0.1`.
- **API Mobile usuários**: se nenhum usuário ativo, ComboBox mostra `["Nenhum usuário"]` e `user_logins=[]`; geração de QR bloqueia com warning.
- **API Mobile QR**: exige autenticação bem-sucedida via `AuthService` antes de criar sessão; token expira em 8h (conforme texto exibido).

## Afirmações verificáveis
- L1954 | `enabled_var = ctk.BooleanVar(value=cfg.get("enabled", False))` | Prova que o checkbox "Usar impressora física" carrega o valor salvo em cfg["enabled"] com padrão False.
- L2007 | `imp_svc.salvar_config_impressora(` | Prova que ao salvar config da impressora chama o serviço com 5 parâmetros nomeados.
- L2038 | `ok, result = self.db.criar_backup()` | Prova que criar backup invoca db.criar_backup sem argumentos e recebe tupla (ok, result).
- L2087 | `def restaurar_backup(path):` | Prova que restaurar backup recebe path, pede confirmação, chama db.restaurar_backup e em sucesso fecha app via _on_closing.
- L2125 | `ok, result = self.db.exportar_relatorio_pdf(tipo, periodo)` | Prova que exportar relatório chama db.exportar_relatorio_pdf com tipo e período selecionados.
- L2217 | `def salvar_nota_config():` | Prova que salvar config da nota agrega todos os entries, ambiente, emissão automática e logo em new_cfg e chama db.salvar_config_nota.
- L2333 | `def calcular_margem():` | Prova que calculadora usa PrecificacaoService.calcular_margem e trata ValueError distinguindo "Custo deve ser > 0".
- L2390 | `if not novo_user:` | Prova que alterar credenciais valida usuário não vazio, senha >= 4 chars, confirmação e chama set_admin_credentials.
- L2513 | `user = self._get_auth_service().autenticar(login_val, senha_val)` | Prova que gerar QR valida credenciais via AuthService antes de criar sessão de pareamento.
- L2528 | `pareamento = self.api_server.criar_sessao_pareamento(user, ip_local=ip_local)` | Prova que QR code usa api_server.criar_sessao_pareamento com user e ip_local e extrai qr_payload.
