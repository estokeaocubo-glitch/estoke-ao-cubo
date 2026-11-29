<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:8301-8402

## Ações do usuário
1. Abrir o painel da cozinha (janela modal `CTkToplevel` com `-topmost`).
2. Clicar no botão **"🔄 Atualizar"** para recarregar a lista manualmente.
3. Visualizar cards de itens agrupados em três colunas por status: **Recebido**, **Preparando**, **Pronto**.
4. Clicar no botão de avanço no card (ex.: **"→ Preparando"**, **"→ Pronto"**, **"→ Entregue"**) para transicionar o status do item.
5. Aguardar recarga automática a cada 15 segundos enquanto a janela estiver aberta.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão / Observação |
|------|------|-------------|---------------------|
| `loja_id` (contexto) | int / None | Sim (para filtro) | `self.current_user.get("loja_id")` |
| `item.id` | any | Sim | Identificador usado na atualização de status |
| `item.status` | str | Sim | Valores esperados: "Recebido", "Preparando", "Pronto" |
| `item.mesa_numero` | int / float / None | Não | Se nulo/NaN, usa `tipo_atendimento` |
| `item.tipo_atendimento` | str / None | Não | Fallback para exibição de localização |
| `item.quantidade` | int | Sim | Exibido como "Qtdx" |
| `item.produto_nome` | str | Sim | Nome do produto |
| `item.observacao` | str / None | Não | Exibido apenas se truthy |
| `item.data_hora` | datetime / str | Sim | Formatado HH:MM via slice `[11:16]` |

## Validações e mensagens (texto exato das mensagens)
- **Lista vazia**: `"Nenhum pedido pendente! 🎉"` (exibido na coluna "Recebido" quando `itens` vazio).
- **Status desconhecido**: Itens com `status` fora de `["Recebido", "Preparando", "Pronto"]` são ignorados silenciosamente (não renderizados).
- **Exceções no auto-refresh**: Capturadas e ignoradas (`except Exception: pass`).

## Permissões
- Requer `self.current_user` definido (usuário logado).
- Filtra itens por `loja_id` do usuário atual; se `current_user` for `None`, `loja_id` passa como `None` para o service.
- Não há verificação de roles/perfis explícita no trecho.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. `RestauranteService.itens_cozinha_pendentes(loja_id=loja_id)` — chamado em `_refresh()` para popular as colunas.
2. `RestauranteService.atualizar_status_item_comanda(iid, ns)` — chamado ao clicar no botão de avanço do card.
   - `iid`: `item['id']` do card clicado.
   - `ns`: próximo status conforme `next_map` (`"Preparando"`, `"Pronto"` ou `"Entregue"`).

## Casos-limite
- `mesa_numero` nulo ou `NaN` (verificado com `pd.isna`) → exibe `tipo_atendimento` capitalizado ou string vazia.
- `item['observacao']` falsy (None, vazio) → label não renderizada.
- Janela fechada durante `_auto_refresh` → `winfo_exists()` evita erro; exceção residual engolida.
- Status do item não mapeado em `col_scrolls` → item descartado da UI.
- Status final `"Entregue"` não possui botão de avanço (não está em `next_map`).
- `_refresh` destrói **todos** widgets filhos de cada scroll antes de reconstruir (padrão "destroy & recreate").

## Afirmações verificáveis
- L8306 | `window = ctk.CTkToplevel(self)` | prova que o painel abre como janela top-level filha da janela principal
- L8318 | `ctk.CTkButton(header, text="🔄 Atualizar", width=100, height=30, fg_color="#E07B56"` | prova a existência e estilo do botão de refresh manual no header
- L8330 | `status_config = [` | prova a definição estática das três colunas de status e suas cores/próximos status
- L8350 | `itens = rest_svc.itens_cozinha_pendentes(loja_id=loja_id)` | prova a chamada de serviço para buscar itens pendentes filtrados por loja
- L8352 | `text="Nenhum pedido pendente! 🎉"` | prova a mensagem exata exibida quando não há itens retornados
- L8383 | `next_map = {"Recebido": "Preparando", "Preparando": "Pronto", "Pronto": "Entregue"}` | prova o fluxo unidirecional de transição de status permitidos
- L8389 | `command=lambda iid=item['id'], ns=next_st: [` | prova que o botão de avanço captura id e próximo status e encadeia service + refresh
- L8395 | `def _auto_refresh():` | prova a existência de rotina de recarga automática agendada via `after`
