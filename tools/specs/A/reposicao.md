<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:6613-6668

## Ações do usuário
1. Visualizar janela modal "Lista de Reposição" (700x500, always on top) com título e subtítulo.
2. Consultar lista de produtos com estoque abaixo do mínimo configurado, exibidos em cards com indicador de urgência (🔴 estoque zero, 🟡 abaixo do mínimo), nome, quantidade atual, mínimo, quantidade a repor e categoria (se houver).
3. Clicar em "📈 Sugestão Compra (30/60/90d)" para abrir diálogo de sugestão de compras (`open_sugestao_compras_dialog`).
4. Clicar em "📋 Copiar para WhatsApp" para gerar texto formatado via `EstoqueService.texto_reposicao_whatsapp`, copiar para área de transferência e receber confirmação via messagebox.
5. Clicar em "🔄 Atualizar" para fechar a janela atual e reabrir a mesma tela (recarregar dados).

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão | Observação |
|------|------|-------------|--------|------------|
| nome | string | Sim | - | Nome do produto (vem de `r['nome']`). |
| quantidade | int | Sim | - | Estoque atual (vem de `r['quantidade']`). |
| estoque_minimo | int | Sim | - | Mínimo configurado (vem de `r['estoque_minimo']`). |
| qtd_repor | int | Sim | - | Quantidade sugerida para reposição (vem de `r['qtd_repor']`). |
| categoria | string | Não | - | Categoria do produto (vem de `r.get('categoria')`, opcional). |

## Validações e mensagens (texto exato das mensagens)
- **Lista vazia (linha 6631):** `✅ Todos os produtos estão acima do estoque mínimo!` (exibido em label verde na área de rolagem).
- **Exportar WhatsApp com lista vazia (linha 6649):** Título: `Info` | Texto: `Nenhum produto para repor.` (messagebox).
- **Sucesso ao copiar para WhatsApp (linha 6655):** Título: `Copiado!` | Texto: `Lista copiada para a área de transferência!\nCole no WhatsApp para enviar ao fornecedor.` (messagebox).

## Permissões
Não há verificação de permissão explícita no trecho. A tela assume que o usuário autenticado na instância `self` tem acesso à visualização de reposição de estoque e às ações de exportação e sugestão de compra.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. `EstoqueService(self.db).itens_reposicao()` (linha 6629) — Consulta itens abaixo do estoque mínimo. Retorna lista de dicionários com chaves `nome`, `quantidade`, `estoque_minimo`, `qtd_repor`, `categoria`.
2. `EstoqueService.texto_reposicao_whatsapp(itens_repor)` (linha 6651) — Método estático/classe que formata a lista para texto de WhatsApp. Não persiste no banco.
3. `self.open_sugestao_compras_dialog(parent=window)` (linha 6660) — Navegação para outra tela; efeitos no banco dependem da implementação daquele método (fora do escopo).

## Casos-limite
- **Nenhum item para repor:** Exibe mensagem de sucesso verde na área da lista e desabilita funcionalidade de exportação (mostra messagebox "Info" se clicado).
- **Estoque zerado (`quantidade == 0`):** Exibe ícone 🔴 (vermelho); caso contrário 🟡 (amarelo).
- **Categoria ausente:** O campo `categoria` é opcional (`r.get('categoria')`); se não existir, não é renderizado no card.
- **Atualização da tela:** O botão "Atualizar" destrói a `CTkToplevel` atual e invoca `open_lista_reposicao` recursivamente, recarregando dados do serviço.
- **Clipboard:** Usa `window.clipboard_clear()` e `window.clipboard_append(texto)` da instância Tkinter da janela modal.

## Afirmações verificáveis
- L6615 | `window = ctk.CTkToplevel(self)` | Prova que a tela é uma janela modal (Toplevel) filha da janela principal.
- L6620 | `text="Lista de Reposição Automática"` | Prova o texto exato do título principal exibido no topo da janela.
- L6629 | `itens_repor = EstoqueService(self.db).itens_reposicao()` | Prova a chamada de serviço que busca os dados de reposição passando a conexão `self.db`.
- L6631 | `text="✅ Todos os produtos estão acima do estoque mínimo!"` | Prova a mensagem exata exibida quando não há itens para repor.
- L6639 | `urgencia = "🔴" if r['quantidade'] == 0 else "🟡"` | Prova a regra de negócio visual: ícone vermelho para estoque zero, amarelo para demais.
- L6640 | `txt = f"{urgencia}  {r['nome']}  |  Estoque: {r['quantidade']}  |  Mínimo: {r['estoque_minimo']}  |  Repor: {r['qtd_repor']}un"` | Prova o formato exato de exibição de cada card de produto na lista.
- L6651 | `texto = EstoqueService.texto_reposicao_whatsapp(itens_repor)` | Prova a geração do texto para WhatsApp via método estático do service recebendo a lista bruta.
- L6666 | `command=lambda: (window.destroy(), self.open_lista_reposicao())` | Prova que o botão Atualizar destrói a janela atual e reabre a tela recursivamente.
