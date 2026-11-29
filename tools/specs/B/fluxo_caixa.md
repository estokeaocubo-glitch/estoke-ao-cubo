<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
views/financeiro_view.py:494-580

## Ações do usuário
- Abrir o diálogo "Fluxo de Caixa Futuro" (janela modal 900x650).
- Selecionar período de projeção via Radio Buttons: "30 dias", "60 dias" ou "90 dias" (padrão "90 dias").
- Ao alterar o período, a tabela e o card de saldo são recarregados automaticamente.
- Visualizar card de resumo com "Saldo Atual" e "Média Diária Vendas".
- Visualizar tabela (Treeview) com colunas: Data, Tipo, Descrição, Valor, Saldo Projetado.
- Fechar a janela (comportamento padrão de Toplevel).

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão | Origem no código |
|------|------|-------------|--------|------------------|
| dias_var | StringVar (inteiro como string) | Sim | "90" | L510 |
| período (UI) | RadioButton group (valores "30", "60", "90") | Sim | "90" | L512-520 |

## Validações e mensagens (texto exato das mensagens)
- Nenhuma validação explícita de entrada do usuário no trecho fornecido.
- Conversão `int(dias_var.get())` assume valor numérico válido (garantido pelos Radio Buttons).
- Nenhuma mensagem de erro ou toast presente no trecho.

## Permissões
- Não há verificação de permissão/role no trecho fornecido. O método `open_fluxo_caixa_dialog` é público na classe da view.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
- **Serviço:** `services.financeiro_service.FinanceiroService`
- **Método:** `projetar_fluxo(dias: int)`
- **Argumentos:** `dias` (inteiro vindo de `dias_var.get()`, valores possíveis: 30, 60, 90).
- **Instanciação:** `FinanceiroService(self.db)` onde `self.db` é a conexão/pool do banco injetada na view.
- **Retorno esperado (consumido no código):** Dicionário com chaves:
  - `saldo_atual` (numérico)
  - `media_diaria_vendas` (numérico)
  - `projecao` (lista de dicionários com chaves: `data`, `tipo`, `descricao`, `valor`, `saldo_acumulado`)

## Casos-limite
- `dados["projecao"]` vazia: tabela fica vazia, card mostra apenas saldo atual e média.
- `item["tipo"]` não presente em `tipo_labels`: exibe o valor bruto do tipo (fallback no `.get`).
- Valores negativos em `valor`: formatação `:+,.2f` mostra sinal de menos (ex: `R$ -1.234,56`).
- Janela aberta múltiplas vezes: cada chamada cria novo `CTkToplevel` independente.
- `FinanceiroService` levanta exceção: não há `try/except`; a exceção propagará e quebrará a UI.

## Afirmações verificáveis
- `L495` | `window = self._new_dialog("Fluxo de Caixa Futuro", "900x650", focus_mode="set")` | Prova que o título da janela é "Fluxo de Caixa Futuro" e tamanho fixo 900x650
- `L510` | `dias_var = ctk.StringVar(value="90")` | Prova que o período padrão selecionado é 90 dias
- `L512` | `for txt, val in [("30 dias", "30"), ("60 dias", "60"), ("90 dias", "90")]:` | Prova que as opções de período são exatamente 30, 60 e 90 dias
- `L519` | `command=lambda: _render_fluxo(),` | Prova que trocar o rádio dispara re-render imediato da projeção
- `L551` | `dados = FinanceiroService(self.db).projetar_fluxo(dias)` | Prova que o service chamado é FinanceiroService.projetar_fluxo com argumento dias
- `L553` | `text=f"Saldo Atual: R$ {dados['saldo_atual']:,.2f}  |  "` | Prova que o card exibe "Saldo Atual" e "Média Diária Vendas" com formatação brasileira
- `L557` | `tipo_labels = {` | Prova que os tipos mapeados são saida, saida_fixa, entrada, projecao_vendas
- `L574` | `f"R$ {valor:+,.2f}",` | Prova que valores na tabela mostram sinal explícito (+/-) e separador de milhares
