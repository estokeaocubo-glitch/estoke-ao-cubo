<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
- `main.py:1782-1934` (função `open_categorias_manager`)
- `main.py:1625-1630` (verificação de permissão em `sidebar_event`)
- `main.py:1645` (dispatch da ação `"categorias_manager"`)

## Ações do usuário
1. Abrir janela "Gerenciar Categorias" (750×750, always-on-top) a partir do menu lateral.
2. Alternar entre duas abas: **Categorias de Produto** e **Categorias de Gasto**.
3. Em cada aba:
   - Digitar nome de nova categoria no campo "Nova Categoria" (placeholder: "Ex: Camisa, Calça, Acessórios...").
   - Clicar em **Adicionar Categoria** para persistir.
   - Visualizar lista hierárquica expansível: Categoria → Subcategorias → Sub-subcategorias e Tamanhos.
   - Clicar em **✕** no cabeçalho da categoria para remover (com confirmação: "Remover categoria 'X' e todas suas subcategorias?").
   - Clicar em **✕** na subcategoria para remover (com confirmação: "Remover subcategoria 'X'?").
   - Clicar em **✕** na sub-subcategoria para remover **sem confirmação**.
   - Clicar em **✕** no tamanho para remover **sem confirmação**.
   - Clicar em **+ Subcategoria** → abre `CTkInputDialog` "Nova subcategoria em 'X':\n(Ex: Malha, Linho, Jeans...)".
   - Clicar em **+ Sub-Subcat** → abre `CTkInputDialog` "Nova sub-subcategoria em 'X':\n(Ex: Estampada, Lisa, Bordada...)".
   - Clicar em **+ Tamanho** → abre `CTkInputDialog` "Tamanho para 'X':\n(Ex: P, M, G, GG, 38, 40...)" (valor salvo em maiúsculas).
4. Fechar a janela.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| categoria_nome | string | Sim | — |
| subcategoria_nome | string | Sim | — |
| sub_subcategoria_nome | string | Sim | — |
| tamanho | string | Sim | — (convertido para UPPERCASE no envio) |

## Validações e mensagens (texto exato das mensagens)
- **Permissão negada**: `"Seu perfil não tem permissão para '{btn_text}'."` (via `sidebar_event`)
- **Erro de valor (ValueError do service)**: `messagebox.showerror("Erro", str(err))`
- **Categoria adicionada**: `messagebox.showinfo("Sucesso", f"Categoria '{nome}' adicionada!")`
- **Categoria duplicada**: `messagebox.showwarning("Aviso", f"Categoria '{nome}' já existe.")`
- **Subcategoria duplicada**: `messagebox.showwarning("Aviso", "Subcategoria já existe.")`
- **Sub-subcategoria duplicada**: `messagebox.showwarning("Aviso", "Sub-subcategoria já existe.")`
- **Confirmação exclusão categoria**: `messagebox.askyesno("Confirmar", f"Remover categoria '{n}' e todas suas subcategorias?")`
- **Confirmação exclusão subcategoria**: `messagebox.askyesno("Confirmar", f"Remover subcategoria '{sn}'?")`
- **Lista vazia**: `"Nenhuma categoria cadastrada."` (label cinza no scrollable frame)
- **Campos obrigatórios no InputDialog**: validação `if ss_str and ss_str.strip():` antes de chamar service.

## Permissões
- Acesso controlado por `sidebar_event` (linhas 1626-1630): exige `self.current_user` e `self._tem_permissao(btn_text)` onde `btn_text` é o rótulo do botão do menu lateral que dispara a ação `"categorias_manager"` (linha 1645).
- Se falhar: exibe `messagebox.showwarning("Acesso Negado", ...)` e aborta.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
Todos via `CadastroService(self.db)` instanciado na linha 1785 (`cad_svc`):
- `cad_svc.listar_categorias(tipo_key)` — `tipo_key` ∈ `{"produto", "gasto"}`
- `cad_svc.adicionar_categoria(nome_categoria, tipo_key)` — pode lançar `ValueError`; retorna `bool`
- `cad_svc.remover_categoria(nome_categoria, tipo_key)`
- `cad_svc.listar_subcategorias(nome_categoria, tipo_key)`
- `cad_svc.adicionar_subcategoria(nome_categoria, nome_subcategoria, tipo_key)` — retorna `bool`
- `cad_svc.remover_subcategoria(nome_categoria, nome_subcategoria, tipo_key)`
- `cad_svc.listar_sub_subcategorias(nome_categoria, nome_subcategoria, tipo_key)`
- `cad_svc.adicionar_sub_subcategoria(nome_categoria, nome_subcategoria, nome_sub_sub, tipo_key)` — retorna `bool`
- `cad_svc.remover_sub_subcategoria(nome_categoria, nome_subcategoria, nome_sub_sub, tipo_key)`
- `cad_svc.listar_tamanhos(nome_categoria, nome_subcategoria, tipo_key)`
- `cad_svc.adicionar_tamanho(nome_categoria, nome_subcategoria, tamanho_upper, tipo_key)`
- `cad_svc.remover_tamanho(nome_categoria, nome_subcategoria, tamanho, tipo_key)`

## Casos-limite
- Janela abre com duas abas independentes; estado (lista) é recarregado via `refresh_cats()` após cada mutação.
- Exclusão de categoria remove cascata (subcategorias, sub-subcategorias, tamanhos) — confirmado no diálogo.
- Exclusão de sub-subcategoria e tamanho **não** pedem confirmação.
- `CTkInputDialog` retorna `None` se cancelado; código protege com `if ss_str and ss_str.strip():`.
- Tamanhos são armazenados em maiúsculas (`.upper()` na linha 1902).
- Placeholder do entry de categoria sugere exemplos; não há validação de comprimento no front.
- Serviço `listar_categorias` pode retornar lista vazia → exibe label "Nenhuma categoria cadastrada.".
- `adicionar_categoria` usa `entry.get()` **sem strip** na chamada (linha 1918), mas `nome = entry.get().strip()` na mensagem (linha 1922).
- `adicionar_tamanho` não verifica retorno do service (assume sucesso).

## Afirmações verificáveis
- L1787 | `window = ctk.CTkToplevel(self)` | Prova que a janela é um Toplevel modal sobre a aplicação principal
- L1798 | `tabview = ctk.CTkTabview(main_frame, width=700, height=650)` | Prova a existência de duas abas (Produto/Gasto) com dimensões fixas
- L1809 | `entry_cat = ctk.CTkEntry(add_frame, placeholder_text="Ex: Camisa, Calça, Acessórios...", height=35)` | Prova o campo de entrada de categoria com placeholder e altura definida
- L1819 | `cats = cad_svc.listar_categorias(tk)` | Prova que o serviço lista categorias filtrando por tipo (produto/gasto)
- L1834 | `if messagebox.askyesno("Confirmar", f"Remover categoria '{n}' e todas suas subcategorias?", parent=window):` | Prova que exclusão de categoria exige confirmação e avisa sobre cascade
- L1877 | `if cad_svc.adicionar_sub_subcategoria(cn, sn, ss_str.strip(), t):` | Prova que adição de sub-subcategoria retorna booleano para duplicidade
- L1902 | `cad_svc.adicionar_tamanho(cn, sn, tam_str.strip().upper(), t)` | Prova que tamanhos são normalizados para maiúsculas ao salvar
- L1928 | `messagebox.showwarning("Aviso", f"Categoria '{nome}' já existe.", parent=window)` | Prova mensagem exata de duplicidade de categoria
