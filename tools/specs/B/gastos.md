<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
- main.py:1692-1693 (open_gastos_dialog)
- main.py:3653-3743 (open_gasto_manager)

## Ações do usuário
1. Abre a janela modal "Gestão de Gastos" (700x650, always-on-top, grab_set).
2. Preenche **Valor (R$)** (campo numérico, entrada livre).
3. Preenche/altera **Data (YYYY-MM-DD)** (preenchida com data de hoje por padrão).
4. Seleciona **Categoria** via ComboBox (carregada de `FinanceiroService.listar_categorias_gasto()`, default "Material").
5. Preenche **Descrição** (texto livre, opcional).
6. Clica em **Adicionar Gasto** → dispara validação de limite de trial (`check_trial_limits('transacao')`), depois `FinanceiroService.adicionar_gasto`.
7. Visualiza lista de gastos em área rolável (ordem invertida, mais recentes primeiro), formato: `YYYY-MM-DD - Categoria: R$ Valor (Descrição)`.
8. Clica no botão **X** (vermelho) de uma linha → confirmação "Deletar gasto?" → `FinanceiroService.remover_gasto(id)` → lista e dashboard atualizados.

## Campos (nome, tipo, obrigatório, padrão)
| nome | tipo | obrigatório | padrão |
|------|------|-------------|--------|
| valor | string (entrada numérica) | sim | — |
| data | string (YYYY-MM-DD) | sim | data de hoje (`datetime.date.today().isoformat()`) |
| categoria | string (seleção em ComboBox) | sim | "Material" |
| descricao | string | não | "" |

## Validações e mensagens (texto exato das mensagens)
- **Limite de trial excedido**: `check_trial_limits('transacao', window)` retorna True → fluxo abortado silenciosamente (sem mensagem explícita no trecho).
- **ValueError do service**: `messagebox.showerror("Erro", str(exc), parent=window)`.
- **Sucesso ao adicionar**: `messagebox.showinfo("Sucesso", "Gasto registrado!", parent=window)`.
- **Confirmação de exclusão**: `messagebox.askyesno("Confirmar", "Deletar gasto?", parent=window)`.
- **Lista vazia**: label "Nenhum gasto registrado.".

## Permissões
- Não há verificação de roles/permissões no trecho; apenas limite de trial (`check_trial_limits('transacao')`).

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
| ação | service/método | argumentos |
|------|----------------|------------|
| Carregar categorias | `FinanceiroService(self.db).listar_categorias_gasto()` | — |
| Listar gastos (invertido) | `fin_svc.listar_gastos(invertido=True)` | — |
| Adicionar gasto | `fin_svc.adicionar_gasto(data, valor, categoria, descricao)` | `data=entry_date.get()`, `valor=entry_val.get()`, `categoria=cat_var.get()`, `descricao=entry_desc.get()` |
| Remover gasto | `fin_svc.remover_gasto(gasto_id)` | `gasto_id=row['id']` |

## Casos-limite
1. `listar_categorias_gasto()` retorna lista vazia → ComboBox fica só com valor default "Material".
2. `listar_gastos(invertido=True)` retorna vazio → exibe label "Nenhum gasto registrado.".
3. `check_trial_limits` retorna True → `add_gasto` retorna sem persistir nem limpar campos.
4. `adicionar_gasto` lança `ValueError` (ex.: data inválida, valor não numérico) → mostra erro e não limpa campos nem atualiza lista.
5. Usuário cancela confirmação de exclusão → `remover_gasto` não é chamado.
6. Janela modal (`grab_set`) impede interação com a janela pai até fechar.

## Afirmações verificáveis
- L3654 | window = ctk.CTkToplevel(self) | Janela aberta como Toplevel modal filha da janela principal
- L3657 | window.attributes("-topmost", True) | Janela permanece sempre acima das demais
- L3658 | window.grab_set() | Janela captura foco e bloqueia interação com a janela pai
- L3683 | entry_date.insert(0, datetime.date.today().isoformat()) | Data pré-preenchida com hoje no formato ISO
- L3690 | cat_var = ctk.StringVar(value="Material") | Categoria default definida como "Material"
- L3691 | gasto_cats = fin_svc.listar_categorias_gasto() | Categorias carregadas dinamicamente do service
- L3700 | if self.check_trial_limits('transacao', window): return | Limite de trial verificado antes de inserir gasto
- L3735 | def del_g(gasto_id=row['id']): | Closure captura id do gasto para exclusão específica
