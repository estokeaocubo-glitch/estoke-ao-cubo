<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 12 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:5283-5464

## Ações do usuário
1. Abrir a tela "Importador de Imagens em Lote" (CTkToplevel modal, 700x600, always on top).
2. Clicar em "Escolher Pasta" para selecionar diretório contendo arquivos de imagem.
3. Visualizar lista de arquivos escaneados com status de associação: "Associar", "Substituir Imagem" ou "Não Correspondido".
4. Clicar em "Confirmar Importação" (habilitado apenas se houver pelo menos uma correspondência) para gravar as associações.
5. Receber feedback de sucesso/erro via messagebox e fechar o diálogo automaticamente em caso de sucesso.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| selected_dir_var (caminho da pasta) | StringVar | Sim (para escanear) | "Nenhuma pasta selecionada" |
| file_name (nome do arquivo) | string (do filesystem) | Sim (para matching) | — |
| product_id | int | Não (apenas se match) | None |
| product_name | string | Não (apenas se match) | "Nenhum" |
| match_type | string | Não | "" (vazio se não correspondido) |
| status | string | Sim | "Não Correspondido" / "Associar" / "Substituir Imagem" |

## Validações e mensagens (texto exato das mensagens)
- **Erro sem produtos cadastrados**: "Não há produtos cadastrados no sistema para associar." (messagebox.showerror, título "Erro")
- **Nenhuma imagem válida na pasta**: "Nenhuma imagem válida encontrada nesta pasta." (label no scroll, cor #E74C3C)
- **Botão desabilitado sem correspondências**: Texto do botão "Nenhuma imagem correspondida", state="disabled"
- **Erro na transação**: "Erro ao importar imagens: {e}" (messagebox.showerror, título "Erro")
- **Sucesso**: "{count} imagens associadas aos produtos com sucesso!" (messagebox.showinfo, título "Sucesso")

## Permissões
- O código não verifica permissões explícitas (roles/claims). Assume que o usuário logado tem acesso ao `self.db` e à operação de escrita em `produtos.imagem` e log de alterações.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. `self.db.listar_produtos()` → retorna DataFrame com colunas `id`, `nome`, `codigo_barras`, `imagem`.
2. `self.db.importar_imagem_avulsa(file_path, product_name)` → copia/processa arquivo, retorna `img_name` (string) ou falsy.
3. `cursor.execute("UPDATE produtos SET imagem = ? WHERE id = ?", (img_name, match["product_id"]))` → executado dentro de transação (`BEGIN TRANSACTION` / `commit` / `rollback`).
4. `self.db.registrar_alteracao("Importar Imagens Lote", f"{count} imagens associadas aos produtos")` → log de auditoria.
5. `self.refresh_dashboard()` → chamado após sucesso para atualizar UI principal.

## Casos-limite
- Pasta selecionada vazia ou sem extensões válidas ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp'): exibe mensagem e mantém botão desabilitado.
- Arquivo corresponde a múltiplos produtos por nome parcial: pega o primeiro (`iloc[0]`).
- Produto já possui imagem: status muda para "Substituir Imagem" (cor laranja #F39C12), mas a importação sobrescreve normalmente.
- Usuário cancela seleção de pasta: `filedialog.askdirectory` retorna vazio, função retorna sem alterar estado.
- Exceção durante loop de importação: `rollback` da transação, exibe erro, não fecha diálogo.
- `importar_imagem_avulsa` retorna falsy: `UPDATE` não é executado para aquele item, `count` não incrementa.

## Afirmações verificáveis
- L5286 | dialog = ctk.CTkToplevel(self) | Prova que a tela abre como janela modal filha da janela principal
- L5288 | dialog.geometry("700x600") | Prova tamanho fixo da janela 700x600 pixels
- L5289 | dialog.attributes("-topmost", True) | Prova que a janela fica sempre no topo
- L5311 | selected_dir_var = ctk.StringVar(value="Nenhuma pasta selecionada") | Prova texto inicial do label de pasta
- L5348 | df_prods = self.db.listar_produtos() | Prova que busca produtos no banco antes de escanear
- L5350 | messagebox.showerror("Erro", "Não há produtos cadastrados no sistema para associar.", parent=dialog) | Prova mensagem exata quando não há produtos
- L5356 | valid_exts = ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp') | Prova extensões de imagem aceitas
- L5443 | cursor.execute("BEGIN TRANSACTION") | Prova uso de transação explícita no SQLite
- L5450 | img_name = self.db.importar_imagem_avulsa(match["file_path"], match["product_name"]) | Prova chamada do método de importação de arquivo
- L5452 | cursor.execute("UPDATE produtos SET imagem = ? WHERE id = ?", (img_name, match["product_id"])) | Prova SQL de atualização da coluna imagem
- L5461 | self.db.registrar_alteracao("Importar Imagens Lote", f"{count} imagens associadas aos produtos") | Prova registro de auditoria com contagem
- L5463 | dialog.destroy() | Prova que o diálogo fecha apenas após sucesso
