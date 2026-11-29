<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:2549-2680

## Ações do usuário
- Abrir a janela "Gestão de Estabelecimento" (modal topmost 750x650).
- Preencher **Área/Local** (texto livre, placeholder "Ex: Cozinha, Estoque...").
- Preencher **Tarefa** (texto livre, placeholder "Ex: Limpar prateleiras...").
- Selecionar **Prioridade** via ComboBox readonly: "Baixa", "Média" (padrão), "Alta".
- Clicar em **Adicionar Tarefa** → valida, persiste, limpa campos, recarrega lista e dashboard.
- Visualizar lista de tarefas pendentes em área scrollável.
- Para cada tarefa: ver prioridade colorida, área/local, descrição, status.
- Clicar botão de transição de status (Pendente → Em Progresso → Concluído → Pendente) → persiste novo status, recarrega metas.
- Clicar **Remover** → confirmação modal → persiste exclusão, recarrega lista e dashboard.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| area_local | string (entry) | Sim (validado no service) | "" |
| tarefa | string (entry) | Sim (validado no service) | "" |
| prioridade | string (combo) | Não (readonly com default) | "Média" |
| loja_id | integer (contexto) | Sim (derivado de current_user) | current_user["loja_id"] |

## Validações e mensagens (texto exato das mensagens)
- **ValueError do service** (`adicionar_tarefa_estabelecimento`): `messagebox.showerror("Erro", str(err), parent=window)` — mensagem vem da exceção.
- **Sucesso ao adicionar**: `messagebox.showinfo("Sucesso", "Tarefa adicionada!", parent=window)`.
- **Confirmação de exclusão**: `messagebox.askyesno("Confirmar", "Remover esta tarefa?", parent=window)`.
- **Lista vazia**: label "Nenhuma tarefa encontrada." (texto cinza).

## Permissões
- Requer `self.current_user` autenticado com chave `loja_id` (linha 2592, 2625). Sem usuário → `loja_id = None` (service decide se permite).

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
| Ação | Service / Método | Argumentos |
|------|------------------|------------|
| Adicionar tarefa | `cad_svc.adicionar_tarefa_estabelecimento` | `(area_local, tarefa, prioridade, loja_id=loja_id)` |
| Listar tarefas | `cad_svc.listar_tarefas_estabelecimento` | `(loja_id=loja_id)` |
| Atualizar status | `cad_svc.atualizar_status_estabelecimento` | `(id_val, novo_status)` |
| Remover tarefa | `cad_svc.remover_tarefa_estabelecimento` | `(id_val)` |
| Refresh dashboard | `self.refresh_dashboard` | `()` |
| Refresh metas | `self.refresh_metas_list` | `()` |

## Casos-limite
- `current_user` ausente → `loja_id = None` passado ao service.
- Service lança `ValueError` na adição → erro mostrado, fluxo interrompido (`return`).
- Lista vazia → mostra label informativa, sem botões.
- Transição de status cíclica: Pendente → Em Progresso → Concluído → Pendente (linha 2660).
- Closure em loop captura `row['id']` e `proximo_status` via default args (linhas 2663, 2671).
- Exclusão recarrega lista **e** dashboard; mudança de status recarrega **metas** (linha 2665).

## Afirmações verificáveis
- L2592 | loja_id = self.current_user.get("loja_id") if self.current_user else None | Prova que loja_id vem do usuário logado e pode ser None
- L2594 | cad_svc.adicionar_tarefa_estabelecimento( | Prova que o service recebe quatro argumentos posicionais/nomeados
- L2598 | messagebox.showerror("Erro", str(err), parent=window) | Prova que erros de validação do service são exibidos em modal
- L2626 | tarefas = cad_svc.listar_tarefas_estabelecimento(loja_id=loja_id) | Prova que a listagem é filtrada por loja_id
- L2660 | proximo_status = "Em Progresso" if status_atual == "Pendente" else "Concluído" if status_atual == "Em Progresso" else "Pendente" | Prova a máquina de estados cíclica de três status
- L2664 | cad_svc.atualizar_status_estabelecimento(id_val, novo_status) | Prova que atualização de status chama service com id e novo status
- L2673 | cad_svc.remover_tarefa_estabelecimento(id_val) | Prova que exclusão chama service apenas com id da tarefa
- L2674 | refresh_list() | Prova que após exclusão a lista é recarregada localmente
