<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
- main.py:8526-8528
- views/admin_view.py:34-177

## Ações do usuário
1. Abrir o diálogo "Gerador de Etiquetas" a partir da tela principal (main.py:8526-8528).
2. Visualizar lista de produtos em tabela (Treeview) com colunas: seleção (☐/☑), ID, Nome, Preço, Código.
3. Alternar seleção de produtos clicando na linha da tabela (toggle).
4. Marcar/desmarcar opções de impressão: "Mostrar preço" (default true), "Código de barras" (default true), "QR Code" (default false).
5. Informar "Cópias por produto" num campo numérico (default "1").
6. Clicar no botão "Gerar Etiquetas".
7. Receber feedback via messagebox: aviso se nenhum produto selecionado, sucesso com quantidade e caminho, ou erro se nenhuma etiqueta gerada.
8. Ao sucesso, o sistema tenta abrir automaticamente a pasta de saída no explorador de arquivos.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| var_preco (Mostrar preço) | boolean | não | true |
| var_codigo (Código de barras) | boolean | não | true |
| var_qr (QR Code) | boolean | não | false |
| e_qty (Cópias por produto) | integer (string input) | não | "1" |
| selected_ids (conjunto de IDs de produtos selecionados) | set[int] | sim (pelo menos 1) | vazio |

## Validações e mensagens (texto exato das mensagens)
- **Bibliotecas ausentes** (label_generator.etiquetas_disponiveis() retorna False):  
  `"Bibliotecas de imagem não disponíveis.\nInstale: pip install pillow python-barcode qrcode"` (exibido em label vermelho, janela retorna sem gerar).
- **Nenhum produto selecionado** ao clicar Gerar:  
  `messagebox.showwarning("Alerta", "Selecione ao menos um produto.", parent=window)`
- **Cópias por produto inválido** (não inteiro):  
  Tratamento silencioso: `except ValueError: qty = 1`
- **Sucesso** (gerados > 0):  
  `messagebox.showinfo("Sucesso", f"{gerados} etiqueta(s) gerada(s) em:\n{output_dir}", parent=window)`
- **Falha total** (gerados == 0):  
  `messagebox.showerror("Erro", "Nenhuma etiqueta gerada.", parent=window)`

## Permissões
- O código não verifica permissões/roles explicitamente. Apenas chama `self.db.listar_produtos()` e `self.db.get_config_nota()`. Assume que o usuário logado tem acesso à view AdminView.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. `self.db.listar_produtos()` → chamado sem argumentos na linha 99. Retorna DataFrame com colunas: id, nome, preco, codigo_barras (opcional).
2. `self.db.get_config_nota()` → chamado sem argumentos na linha 138. Retorna dict; usa chave `empresa_nome` (default "").

## Casos-limite
- `label_generator.etiquetas_disponiveis()` retorna False → janela abre mas só mostra aviso de dependências faltantes; botão "Gerar Etiquetas" não existe.
- DataFrame de produtos vazio → tabela vazia; seleção impossível; ao clicar Gerar mostra "Selecione ao menos um produto".
- Produto selecionado não encontrado no DataFrame original (linha 149-151) → `continue` silencioso, não conta como gerado.
- `label_generator.gerar_etiqueta` retorna None/False → não incrementa `gerados`; se todos falharem, mostra "Nenhuma etiqueta gerada".
- `os.startfile` falha (ex.: Linux/macOS) → `except Exception: pass` silencioso.
- Pasta de saída: `~/Documents/EstokeAoCubo_Etiquetas` (criada implicitamente pelo label_generator).

## Afirmações verificáveis
- `L34` | `def open_etiquetas_dialog(self) -> ctk.CTkToplevel:` | prova que o método retorna uma instância de CTkToplevel
- `L49` | `if not label_generator.etiquetas_disponiveis():` | prova que a geração depende de verificação de dependências externas
- `L68` | `var_preco = ctk.BooleanVar(value=True)` | prova que a opção Mostrar preço inicia marcada por padrão
- `L99` | `df = self.db.listar_produtos()` | prova que a lista de produtos vem do método listar_produtos do banco
- `L113` | `tree.bind("<Button-1>", _toggle)` | prova que a seleção de produtos ocorre via clique esquerdo na Treeview
- `L134` | `qty = int(e_qty.get())` | prova que a quantidade de cópias é lida do campo de entrada e convertida para inteiro
- `L147` | `output_dir = os.path.join(os.path.expanduser("~"), "Documents", "EstokeAoCubo_Etiquetas")` | prova que o diretório de saída é fixo na pasta Documents do usuário
- `L154` | `path = label_generator.gerar_etiqueta(prod, cfg, output_dir)` | prova que a geração de cada etiqueta delega para label_generator.gerar_etiqueta com produto, config e diretório
