<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
views/financeiro_view.py:360-492

## Ações do usuário
- Abrir o diálogo "DRE - Demonstrativo de Resultado" (janela modal 800x750).
- Selecionar período via RadioButtons: "Mês Atual" (valor `mes`), "Trimestre" (valor `trimestre`), "Ano" (valor `ano`). A seleção dispara re-renderização automática do DRE.
- Clicar em "Ver Fluxo de Caixa Futuro" → abre diálogo de fluxo de caixa (`open_fluxo_caixa_dialog`).
- Clicar em "Ver Comissões" → abre diálogo de comissões (`open_comissoes_dialog`).
- Fechar a janela (comportamento padrão de `CTkToplevel`).

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão | Observação |
|------|------|-------------|--------|------------|
| periodo_var | String (radio) | Sim | "mes" | Valores permitidos: `mes`, `trimestre`, `ano`. |

## Validações e mensagens (texto exato das mensagens)
- Nenhuma validação explícita de entrada do usuário no trecho fornecido. O período é controlado por RadioButtons (valores fixos).
- Não há mensagens de erro, aviso ou sucesso codificadas neste trecho.

## Permissões
- Não há verificações de permissão (role/claim) no trecho. A tela assume que o usuário autenticado tem acesso ao financeiro.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
- **Serviço**: `FinanceiroService(self.db).gerar_dre(periodo)`
- **Argumento**: `periodo` = string vinda de `periodo_var.get()` (`"mes"` | `"trimestre"` | `"ano"`).
- **Retorno esperado (dict)**: chaves utilizadas no render:
  - `periodo`, `inicio`, `fim`
  - `receita_bruta`, `receita_vendas`, `receita_servicos`
  - `deducoes`
  - `receita_liquida`
  - `cmv`, `custo_servicos`
  - `lucro_bruto`, `margem_bruta`
  - `despesas_fixas`, `despesas_variaveis`
  - `resultado_operacional`
  - `resultado_liquido`, `margem_liquida`

## Casos-limite
- `gerar_dre` pode retornar valores negativos para lucro/resultado; a UI aplica cor vermelha (`#dc3545`) para negativos e verde (`#28a745`) para positivos nas linhas de Lucro Bruto, Resultado Operacional e Resultado Líquido.
- Valores numéricos formatados via `_format_currency_br` (função externa não mostrada). Valores não numéricos são convertidos com `str()`.
- Se `dre["periodo"]` não estiver em `{"mes","trimestre","ano"}`, o label de período cai no fallback `"Período"`.
- A re-renderização (`_render_dre`) destrói todos os filhos de `dre_container` antes de reconstruir.
- Janela usa `focus_mode="set"` no `_new_dialog` (comportamento de foco não detalhado aqui).

## Afirmações verificáveis
- L361 | `window = self._new_dialog("DRE - Demonstrativo de Resultado", "800x750", focus_mode="set")` | prova que o título da janela e tamanho fixo são definidos na abertura
- L376 | `periodo_var = ctk.StringVar(value="mes")` | prova que o período padrão selecionado é "mes"
- L377 | `for txt, val in [("Mês Atual", "mes"), ("Trimestre", "trimestre"), ("Ano", "ano")]:` | prova os três valores permitidos para o filtro de período
- L384 | `command=lambda: _render_dre()` | prova que a troca de rádio dispara re-render imediato
- L402 | `dre = FinanceiroService(self.db).gerar_dre(periodo_var.get())` | prova a chamada de serviço com o período selecionado
- L421 | `if isinstance(valor, (int, float)):` | prova que a formatação monetária só se aplica a numéricos
- L423 | `if valor < 0: val_color = "#dc3545"` | prova que valores negativos ficam vermelhos nas linhas de valor
- L447 | `cor_lb = "#28a745" if dre["lucro_bruto"] >= 0 else "#dc3545"` | prova a regra de cor condicional para Lucro Bruto
