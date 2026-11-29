<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 7 afirmações literais confirmadas, 1 não verificadas. -->
## Origem (arquivo:linhas)
main.py:5466-5535

## Ações do usuário
- Visualizar QR Code do produto em janela modal (CTkToplevel).
- Clicar no botão "💾 Salvar QR Code" para abrir diálogo de salvamento de arquivo.
- Escolher local e nome do arquivo (padrão: `qrcode_{nome_do_produto}.png`).
- Confirmar salvamento ou cancelar.
- Fechar a janela do diálogo.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| product_row['nome'] | string | Sim | — |
| product_row['preco'] | numeric (float/Decimal) | Sim | — |
| product_row['codigo_barras'] | string | Não | "" (string vazia) |

## Validações e mensagens (texto exato das mensagens)
- **Biblioteca ausente**: "A biblioteca 'qrcode' não está instalada." (messagebox.showerror, título "Erro")
- **Sucesso ao salvar**: "QR Code salvo com sucesso!" (messagebox.showinfo, título "Sucesso")
- **Diálogo de arquivo**: Filtro "Imagens PNG (*.png)", extensão padrão ".png".

## Permissões
- Não há verificação de permissão/role no trecho. A exibição depende apenas da chamada `show_product_qrcode_dialog(product_row)`.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
- **Nenhum**. O trecho apenas lê `product_row` (já carregado) e gera/salva imagem localmente. Não há chamadas a `self.db`, `cursor`, `execute`, `commit` ou services de persistência.

## Casos-limite
1. `qrcode` não instalado: exibe erro e retorna sem abrir janela.
2. `product_row['codigo_barras']` ausente ou `None`: payload usa string vazia (linha 5494).
3. Usuário cancela `asksaveasfilename`: `dest_file` vazio/falsy, não salva nem mostra mensagem de sucesso.
4. Janela modal mantida no topo (`-topmost` True) e restaurada após diálogo de arquivo (linhas 5480, 5521, 5528).
5. Redimensionamento da imagem do QR para 250x250 com `NEAREST` (linha 5511).
6. Payload JSON usa `ensure_ascii=False` (linha 5496).

## Afirmações verificáveis
- L5474 | messagebox.showerror("Erro", "A biblioteca 'qrcode' não está instalada.", parent=self) | Prova que erro de importação mostra messagebox com texto exato e parent=self
- L5478 | dialog.title(f"QR Code - {product_row['nome']}") | Prova que título da janela inclui nome do produto
- L5494 | "codigo_barras": product_row.get("codigo_barras") or "" | Prova que código de barras ausente vira string vazia no payload
- L5496 | qr_data = json.dumps(payload, ensure_ascii=False) | Prova que JSON é gerado com ensure_ascii=False
- L5511 | qr_img_resized = qr_img.resize((250, 250), Image.Resampling.NEAREST) | Prova que imagem é redimensionada para 250x250 com NEAREST
- L5522 | dest_file = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("Imagens PNG", "*.png")], initialfile=f"qrcode_{product_row['nome']}.png", parent=dialog) | Prova que diálogo de salvar usa filtro PNG, extensão padrão e nome inicial com nome do produto  **(não verificado: trecho não encontrado nessa linha)**
- L5532 | qr_img.save(dest_file) | Prova que salvamento usa imagem original (qr_img) não a redimensionada
- L5533 | messagebox.showinfo("Sucesso", "QR Code salvo com sucesso!", parent=dialog) | Prova que mensagem de sucesso usa texto exato e parent=dialog
