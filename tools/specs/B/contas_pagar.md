<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
- `views/financeiro_view.py:58-358` (método `open_contas_pagar_dialog`)

## Ações do usuário
1. Abrir o diálogo "Contas a Pagar" (janela modal 950x720).
2. Alternar entre duas abas via botões no topo: **Contas** (lista) e **+ Nova Conta** (formulário).
3. Na aba **Contas**:
   - Filtrar a lista por status: "Pendente" (padrão), "Pago" ou "Todos" (RadioButtons).
   - Visualizar total pendente no canto superior direito.
   - Selecionar uma linha na tabela (Treeview) com colunas: ID, Descrição, Valor, Vencimento, Fornecedor, Status, Parcela.
   - Clicar em **Pagar Selecionada** → confirmação → marcar como paga.
   - Clicar em **Cancelar Conta** → confirmação → cancelar conta.
   - Clicar em **Atualizar** → recarregar lista com filtro atual.
4. Na aba **+ Nova Conta**:
   - Preencher campos: Descrição, Valor (R$), Vencimento (DatePicker com mindate=hoje), Categoria (padrão "Outro"), Parcelas (padrão "1"), Observação, Fornecedor (ComboBox com "Nenhum" + lista do service).
   - Clicar em **Salvar Conta** → validação → persistência → limpar formulário → voltar para aba **Contas** → recarregar lista.
5. Receber notificações toast (sucesso/erro) via `self.notifier` (se existente).

## Campos (nome, tipo, obrigatório, padrão)
| Nome (chave interna) | Tipo | Obrigatório | Padrão / Observação |
|----------------------|------|-------------|---------------------|
| `desc` (Descrição) | string (Entry) | Sim (implícito pelo service) | — |
| `valor` (Valor) | string/decimal (Entry) | Sim | — |
| `venc` (Vencimento) | date (DateEntry) | Sim | `mindate=hoje`, formato `yyyy-mm-dd` |
| `cat` (Categoria) | string (Entry) | Não | `"Outro"` |
| `parcelas` (Parcelas) | int (Entry) | Não | `"1"` |
| `obs` (Observação) | string (Entry) | Não | — |
| `forn_var` (Fornecedor) | string (OptionMenu) | Não | `"Nenhum"` (mapeia para `fornecedor_id=None`) |

## Validações e mensagens (texto exato das mensagens)
- **Linha 171**: `"Selecione uma conta."` (warning, ao clicar Pagar/Cancelar sem seleção)
- **Linha 174**: `"Marcar esta conta como PAGA?"` (askyesno)
- **Linha 187**: `"Cancelar esta conta?"` (askyesno)
- **Linha 111**: `"Data de vencimento inválida (use AAAA-MM-DD)."` (showerror, ValueError no `get_date()`)
- **Linha 332**: `str(exc)` (showerror, ValueError vindo de `FinanceiroService.adicionar_conta_pagar`)
- **Linha 335**: `"Conta registrada!"` (showinfo, sucesso ao salvar)
- **Linha 178**: `"Conta quitada com sucesso!"` (notifier toast, tipo="success")

## Permissões
- Não há verificações de permissão/role no código fornecido. A tela assume que o usuário logado tem acesso total a Contas a Pagar (listar, pagar, cancelar, criar).

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. **Listagem (refresh)**: `FinanceiroService(self.db).listar_contas_pagar(status=filtro_var.get())` → retorna `{"contas": [...], "total_pendente": float}`.
2. **Pagar**: `FinanceiroService(self.db).pagar_conta(conta_id)` onde `conta_id` = `tree.item(sel[0])["values"][0]`.
3. **Cancelar**: `FinanceiroService(self.db).cancelar_conta_pagar(conta_id)` mesmo `conta_id` acima.
4. **Fornecedores (combo)**: `FinanceiroService(self.db).listar_fornecedores()` → lista de dicts `{"id", "nome"}`.
5. **Inserir**: `FinanceiroService(self.db).adicionar_conta_pagar(descricao, valor, data_vencimento, fornecedor_id, categoria, total_parcelas, observacao)` com:
   - `descricao=entries["desc"].get()`
   - `valor=entries["valor"].get()`
   - `data_vencimento=venc` (ISO string `YYYY-MM-DD`)
   - `fornecedor_id=forn_id` (int ou None)
   - `categoria=entries["cat"].get()`
   - `total_parcelas=entries["parcelas"].get()`
   - `observacao=entries["obs"].get()`

## Casos-limite
- **DateEntry import falha**: cai para `_FallbackDateEntry` (linha 280).
- **DateEntry locale falha**: segundo `try/except` remove `locale="pt_BR"` (linhas 268-278).
- **Vencimento inválido**: `ValueError` no `get_date()` bloqueia salvamento com mensagem específica.
- **Fornecedor "Nenhum"**: `forn_id` permanece `None`.
- **Valor/Parcelas não numéricos**: delega validação ao service (`ValueError` propagado).
- **Seleção vazia em Pagar**: aviso e retorno sem chamar service.
- **Seleção vazia em Cancelar**: retorno silencioso (sem aviso, linha 184-185).
- **Total pendente**: calculado pelo service (`res['total_pendente']`) e exibido independentemente do filtro.

## Afirmações verificáveis
- `L59` | `window = self._new_dialog("Contas a Pagar", "950x720", focus_mode="force")` | Prova que o diálogo abre com tamanho fixo 950x720 e foco forçado
- `L107` | `filtro_var = ctk.StringVar(value="Pendente")` | Prova que o filtro padrão é "Pendente"
- `L149` | `res = FinanceiroService(self.db).listar_contas_pagar(status=filtro_var.get())` | Prova que a listagem usa o service com filtro de status dinâmico
- `L164` | `total_label.configure(text=f"Total Pendente: R$ {res['total_pendente']:.2f}")` | Prova que o total pendente vem do service e é formatado com 2 casas decimais
- `L171` | `messagebox.showwarning("Alerta", "Selecione uma conta.", parent=window)` | Prova a mensagem exata de aviso quando nenhuma conta selecionada para pagar
- `L175` | `FinanceiroService(self.db).pagar_conta(conta_id)` | Prova que pagar conta chama service com ID da linha selecionada
- `L253` | `from tkcalendar import DateEntry` | Prova dependência de tkcalendar para seletor de data
- `L322` | `FinanceiroService(self.db).adicionar_conta_pagar(` | Prova que criação de conta chama service com 7 argumentos nomeados
