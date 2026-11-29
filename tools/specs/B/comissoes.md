<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
views/financeiro_view.py:582-716

## Ações do usuário
- Abre o diálogo "Controle de Comissões" (janela modal 850x680).
- Seleciona período via Radio Buttons: "Semana" (valor `semana`), "Mês" (valor `mes`), "Ano" (valor `ano`). A seleção dispara recálculo e re-renderização imediata.
- Visualiza duas tabelas (Treeviews): "Comissões de Vendas" e "Comissões de Serviços".
- Visualiza rótulo de totais consolidados (Vendas, Serviços, Total Geral).

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão | Observação |
|------|------|-------------|--------|------------|
| periodo_var | StringVar (radio) | Sim | `mes` | Valores permitidos: `semana`, `mes`, `ano`. |
| loja_id | int/None (contexto) | Não | `None` | Obtido de `self.app.current_user["loja_id"]` se dict. |

## Validações e mensagens (texto exato das mensagens)
- Não há validações de entrada nem mensagens de erro/exceção exibidas ao usuário no trecho fornecido.
- Tratamento defensivo: `row.get("comissao_vendas", 0) or 0` e `row.get("comissao_servicos", 0) or 0` garantem numérico.
- Exibição de vendedor removido: concatena ` (vendedor removido)` ao nome se `row.get("sem_cadastro")` truthy.

## Permissões
- Não há verificação de permissão explícita no trecho.
- O escopo dos dados é filtrado por `loja_id` do usuário logado (`cur_user.get("loja_id")`), implicando isolamento por loja.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
- **Serviço**: `services.financeiro_service.FinanceiroService(self.db).calcular_comissoes`
- **Argumentos**:
  1. `periodo` (str): valor de `periodo_var.get()` (`"semana"`, `"mes"` ou `"ano"`).
  2. `loja_id` (int/None): `cur_user.get("loja_id")` se `cur_user` for dict, senão `None`.
- **Retorno esperado** (dict `dados`):
  - `vendas`: lista de dicts com chaves `vendedor`, `taxa_comissao`, `num_vendas`, `faturamento`, `lucro`, `comissao_vendas`, `sem_cadastro` (opcional).
  - `servicos`: lista de dicts com chaves `vendedor`, `taxa_comissao`, `num_servicos`, `faturamento_servicos`, `comissao_servicos`, `sem_cadastro` (opcional).
  - `total_comissoes_vendas` (float), `total_comissoes_servicos` (float), `total_comissoes` (float).

## Casos-limite
- Usuário logado sem `loja_id` ou `current_user` não dict → `loja_id = None` (service recebe None).
- Linhas de venda/serviço sem `vendedor` → string vazia.
- `sem_cadastro` true → sufixo ` (vendedor removido)` no nome.
- Valores nulos/ausentes em campos numéricos → tratados como 0 via `or 0` e `.get(..., 0)`.
- Janela redimensionável? Código fixa geometria `850x680` no `_new_dialog`; Treeviews têm `height` fixo (8 e 6) mas `pack(fill="both", expand=True)`.

## Afirmações verificáveis
- `L598` | `periodo_var = ctk.StringVar(value="mes")` | Define período padrão como Mês
- `L606` | `command=lambda: _render_comissoes()` | Troca de rádio dispara recálculo imediato
- `L668` | `dados = FinanceiroService(self.db).calcular_comissoes(` | Chama service com período e loja_id
- `L669` | `periodo_var.get(), loja_id=loja_id` | Passa período selecionado e loja do usuário
- `L674` | `if row.get("sem_cadastro"):` | Detecta vendedor removido nas vendas
- `L692` | `if row.get("sem_cadastro"):` | Detecta vendedor removido nos serviços
- `L707` | `total_label.configure(` | Atualiza totais consolidados no rodapé
- `L715` | `_render_comissoes()` | Executa renderização inicial ao abrir diálogo
