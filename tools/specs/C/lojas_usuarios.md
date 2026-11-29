<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 16 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
- `views/admin_view.py:179-282` (método `open_lojas_dialog`)
- `views/admin_view.py:284-490` (método `open_usuarios_dialog`)

## Ações do usuário
### Gestão de Lojas/Filiais (`open_lojas_dialog`)
1. Visualizar lista de lojas em tabela (colunas: ID, Nome, Endereço, Telefone, CNPJ).
2. Preencher formulário com Nome, Endereço, Telefone, CNPJ.
3. Clicar em **Adicionar** para cadastrar nova loja.
4. Selecionar uma linha na tabela e clicar em **Remover**.
5. Confirmar desativação em modal "Confirmar" com texto "Desativar esta loja?".
6. Ver mensagem de erro se validação falhar (ValueError do service).
7. Ver limpeza automática dos campos após adição bem-sucedida.

### Gestão de Usuários (`open_usuarios_dialog`)
#### Aba "Usuários"
1. Visualizar lista de usuários (colunas: ID, Nome, Login, Perfil, Ativo, Loja).
2. Selecionar usuário e clicar **Desativar**.
3. Confirmar em modal "Confirmar" com texto "Desativar este usuário?".
4. Impedir desativação de si mesmo (regra no service, trata PermissionError/ValueError).
5. Selecionar usuário e clicar **Alterar Senha**.
6. Informar nova senha em modal dedicado e salvar.
7. Ver feedback de sucesso/erro na alteração de senha.

#### Aba "Novo Usuário"
1. Preencher: Nome Completo, Login, Senha.
2. Selecionar Perfil: admin, gerente, vendedor, caixa (padrão: vendedor).
3. Selecionar Loja: "Todas" ou uma loja específica (carregada do service).
4. Clicar **Criar Usuário**.
5. Ver validação de campos (ValueError do service) e mensagens de sucesso/erro retornadas pelo service (tupla `ok, msg`).
6. Limpeza dos campos de entrada após sucesso.
7. Atualização automática da lista na aba "Usuários".

## Campos (nome, tipo, obrigatório, padrão)
### Loja
| Nome (chave) | Tipo | Obrigatório | Padrão | Observação |
|---|---|---|---|---|
| `nome` | string | Sim (implícito pelo service) | "" | Entry width 150 |
| `end` (endereco) | string | Não | "" | Entry width 180 |
| `tel` (telefone) | string | Não | "" | Entry width 100 |
| `cnpj` | string | Não | "" | Entry width 130 |

### Usuário (Novo)
| Nome (chave) | Tipo | Obrigatório | Padrão | Observação |
|---|---|---|---|---|
| `nome` | string | Sim | "" | Label "Nome Completo" |
| `login` | string | Sim | "" | |
| `senha` | string | Sim | "" | Entry com `show="*"` |
| `perfil` | enum[string] | Sim | "vendedor" | OptionMenu: admin, gerente, vendedor, caixa |
| `loja_id` | int/null | Não | null ("Todas") | OptionMenu populado via `cad_svc.listar_lojas()` |

## Validações e mensagens (texto exato das mensagens)
> **Nota:** As mensagens de validação de negócio (ex: duplicidade, formato) vêm do `CadastroService` como `ValueError` ou tupla `(False, msg)`. O front apenas repassa `str(err)` ou `msg`.

| Contexto | Trigger | Tipo | Texto Exato / Origem |
|---|---|---|---|
| Adicionar Loja | `ValueError` em `cad_svc.adicionar_loja` | `messagebox.showerror` | Título: **"Erro"**, Mensagem: `str(err)` |
| Remover Loja | Nenhuma seleção | Silencioso | Retorna sem ação (linha 253-254) |
| Remover Loja | Confirmação | `messagebox.askyesno` | Título: **"Confirmar"**, Mensagem: **"Desativar esta loja?"** |
| Desativar Usuário | Nenhuma seleção | Silencioso | Retorna sem ação (linha 332-333) |
| Desativar Usuário | Confirmação | `messagebox.askyesno` | Título: **"Confirmar"**, Mensagem: **"Desativar este usuário?"** |
| Desativar Usuário | `PermissionError` ou `ValueError` em `remover_usuario` | `messagebox.showerror` | Título: **"Acesso negado"**, Mensagem: `str(err)` |
| Alterar Senha | `ValueError` em `alterar_senha_usuario` | `messagebox.showerror` | Título: **"Erro"**, Mensagem: `str(err)` |
| Alterar Senha | Sucesso | `messagebox.showinfo` | Título: **"Sucesso"**, Mensagem: **"Senha alterada!"** |
| Criar Usuário | `ValueError` em `adicionar_usuario` | `messagebox.showerror` | Título: **"Erro"**, Mensagem: `str(err)` |
| Criar Usuário | Retorno `ok=False` | `messagebox.showerror` | Título: **"Erro"**, Mensagem: `msg` (retorno do service) |
| Criar Usuário | Retorno `ok=True` | `messagebox.showinfo` | Título: **"Sucesso"**, Mensagem: `msg` (retorno do service) |

## Permissões
- **Acesso aos diálogos**: Controlado externamente (quem chama `open_lojas_dialog` / `open_usuarios_dialog`).
- **Desativar Usuário (`remover_usuario`)**:
  - Requer `operador_id` (obtido de `self.app.current_user.id`).
  - Service lança `PermissionError` se tentar desativar a si mesmo ou sem permissão.
  - Interface trata `PermissionError` e `ValueError` como "Acesso negado".
- **Perfis de usuário (cadastro)**: Apenas definição de perfil no OptionMenu (`admin`, `gerente`, `vendedor`, `caixa`). Não há verificação de permissão do *operador logado* para *criar* perfis específicos no front (delegado ao service).

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
| Ação | Service / Método | Argumentos |
|---|---|---|
| Listar Lojas | `cad_svc.listar_lojas()` | `(self)` |
| Adicionar Loja | `cad_svc.adicionar_loja(nome, endereco, telefone, cnpj)` | `entries["nome"].get()`, `entries["end"].get()`, `entries["tel"].get()`, `entries["cnpj"].get()` |
| Remover Loja | `cad_svc.remover_loja(lid)` | `lid` (int, valor da coluna ID da treeview) |
| Listar Usuários | `cad_svc.listar_usuarios()` | `(self)` |
| Remover Usuário | `cad_svc.remover_usuario(uid, operador_id=operador_id)` | `uid` (int, ID da treeview), `operador_id` (int, ID do usuário logado) |
| Alterar Senha | `cad_svc.alterar_senha_usuario(uid, nova_senha)` | `uid` (int), `e_pw.get()` (string) |
| Listar Lojas (para combo) | `cad_svc.listar_lojas()` | `(self)` |
| Adicionar Usuário | `cad_svc.adicionar_usuario(nome, login, senha, perfil, loja_id)` | `entries_u["nome"].get()`, `entries_u["login"].get()`, `entries_u["senha"].get()`, `perfil_var.get()`, `loja_id` (int ou None) |

## Casos-limite
1. **Lista de lojas vazia**: Combo "Loja" no cadastro de usuário exibe apenas `["Todas"]` (linha 433).
2. **Remoção sem seleção**: Botões "Remover" (loja) e "Desativar" (usuário) não fazem nada se `tree.selection()` vazio.
3. **Auto-desativação**: `remover_usuario` recebe `operador_id`; service deve bloquear se `uid == operador_id` (tratado como `PermissionError`).
4. **Campos opcionais de loja**: Endereço, Telefone, CNPJ usam `.get()` com fallback `""` no insert da treeview (`row.get("endereco", "")`), mas service recebe strings vazias.
5. **Conversão `loja_id`**: No `_criar_usuario`, `loja_id` vira `int(l["id"])` se loja selecionada != "Todas" (linha 459).
6. **Retorno `adicionar_usuario`**: Retorna tupla `(bool, str)`. Front trata `ok=True` como sucesso (limpa campos, refresh) e `ok=False` como erro de negócio (mostra `msg`).
7. **Janela modal de senha**: `CTkToplevel` com `grab_set()` e `-topmost`, bloqueia interação com janela pai até fechar.
8. **Atualização de UI**: `_refresh()` reconstrói treeview inteira (delete all + insert) após mutações.

## Afirmações verificáveis
- `L195` | `cols = ("id", "nome", "endereco", "telefone", "cnpj")` | Define as 5 colunas da Treeview de lojas e ordem dos valores no insert
- `L211` | `for row in cad_svc.listar_lojas():` | Lista lojas chama service sem argumentos e itera resultado para popular treeview
- `L215` | `values=(row["id"], row["nome"], row.get("endereco", ""), row.get("telefone", ""), row.get("cnpj", ""))` | Usa .get com fallback vazio para campos opcionais ao exibir na treeview
- `L238` | `cad_svc.adicionar_loja(` | Chama service passar 4 argumentos na ordem: nome, end, tel, cnpj vindos dos entries
- `L255` | `lid = tree.item(sel[0])["values"][0]` | Obtém ID da loja selecionada na primeira coluna (index 0) da treeview
- `L256` | `if messagebox.askyesno("Confirmar", "Desativar esta loja?", parent=window):` | Exibe confirmação com texto exato "Desativar esta loja?" antes de remover
- `L296` | `cols = ("id", "nome", "login", "perfil", "ativo", "loja")` | Define 6 colunas da Treeview de usuários incluindo status ativo como texto
- `L322` | `"Sim" if row["ativo"] else "Não",` | Converte booleano ativo em string "Sim"/"Não" para exibição na coluna Ativo
- `L335` | `operador_id = (getattr(self.app, "current_user", None) or {}).get("id")` | Extrai ID do usuário logado de self.app.current_user com fallback seguro
- `L338` | `cad_svc.remover_usuario(uid, operador_id=operador_id)` | Passa operador_id nomeado para service validar auto-desativação e permissão
- `L363` | `cad_svc.alterar_senha_usuario(uid, e_pw.get())` | Chama service com ID do usuário e texto puro do entry de senha (sem hash no front)
- `L432` | `lojas_lista = cad_svc.listar_lojas()` | Carrega lojas uma vez ao abrir aba Novo Usuário para popular OptionMenu
- `L433` | `loja_nomes = ["Todas"] + [l["nome"] for l in lojas_lista] if lojas_lista else ["Todas"]` | Constrói lista do OptionMenu prefixando "Todas" e extraindo apenas nomes das lojas
- `L459` | `loja_id = int(l["id"])` | Converte ID da loja selecionada para inteiro ao cadastrar usuário
- `L462` | `ok, msg = cad_svc.adicionar_usuario(` | Recebe tupla (bool, str) do service para decidir fluxo de sucesso ou erro
- `L474` | `for e in entries_u.values(): e.delete(0, "end")` | Limpa todos os entries do formulário apenas quando ok=True
