<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 7 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:2682-2740

## Ações do usuário
1. Abrir o diálogo "Gestão de Saldo" (janela modal *topmost* 450x450).
2. Visualizar o saldo atual formatado em BRL (vírgula como separador decimal).
3. Preencher **Valor da Entrada** (campo numérico, placeholder "Ex: 1000,00").
4. Preencher **Descrição** (campo texto livre, placeholder "Ex: Venda de produtos").
5. Clicar em **Adicionar**:
   - Verifica limite de trial para 'transacao'; se excedido, aborta e mantém diálogo aberto.
   - Chama serviço `adicionar_entrada` com os valores brutos dos campos.
   - Em sucesso: exibe *messagebox* "Sucesso / Saldo adicionado!" e fecha o diálogo.
   - Em `ValueError`: exibe *messagebox* "Erro / <mensagem da exceção>" e mantém diálogo aberto.
6. Clicar em **Limpar**: apaga o conteúdo dos dois campos de entrada.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| entry_valor | String (entrada livre, esperado numérico com vírgula) | Sim (implícito pela validação do service) | — |
| entry_desc | String (texto livre) | Não (UI não impede envio vazio) | — |

## Validações e mensagens (texto exato das mensagens)
- **Limite de trial**: se `check_trial_limits('transacao', dialog)` retornar truthy, ação "Adicionar" é cancelada silenciosamente (sem mensagem visível no código).
- **Sucesso**: `messagebox.showinfo("Sucesso", "Saldo adicionado!", parent=dialog)`
- **Erro de valor**: `messagebox.showerror("Erro", str(exc), parent=dialog)` onde `exc` é `ValueError` lançado por `fin_svc.adicionar_entrada`.

## Permissões
- Gato de trial: `self.check_trial_limits('transacao', dialog)` bloqueia a inclusão de entrada se o limite for atingido.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. `fin_svc.saldo()` → chamado na abertura para exibir saldo atual (linha 2686).
2. `fin_svc.adicionar_entrada(valor_str, desc_str)` → chamado no clique "Adicionar" com `entry_valor.get()` e `entry_desc.get()` (linha 2725).

## Casos-limite
- Usuário digita valor com ponto (ex: "1000.00") — o service deve lidar ou lançar `ValueError`.
- Descrição vazia — service decide se aceita.
- Diálogo fechado pelo "X" da janela — não há handler explícito; apenas destrói a `CTkToplevel`.
- Limite de trial atingido — botão "Adicionar" não executa nada, diálogo permanece aberto.

## Afirmações verificáveis
- L2686 | `saldo_atual = fin_svc.saldo()` | Prova que o saldo inicial é buscado do service ao abrir o diálogo
- L2691 | `dialog.attributes("-topmost", True)` | Prova que a janela fica sempre acima das demais
- L2701 | `text=f"Saldo Atual: R$ {saldo_atual:.2f}".replace('.', ',')` | Prova formatação BRL com vírgula decimal no label
- L2710 | `entry_valor = ctk.CTkEntry(card_frame, placeholder_text="Ex: 1000,00", height=35)` | Prova placeholder e altura do campo valor
- L2722 | `if self.check_trial_limits('transacao', dialog):` | Prova verificação de trial antes de adicionar entrada
- L2725 | `fin_svc.adicionar_entrada(entry_valor.get(), entry_desc.get())` | Prova chamada do service com strings brutas dos campos
- L2726 | `messagebox.showinfo("Sucesso", "Saldo adicionado!", parent=dialog)` | Prova mensagem exata de sucesso ao adicionar
