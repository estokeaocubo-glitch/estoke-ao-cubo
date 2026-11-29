<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:4638-4781

## Ações do usuário
- Abrir janela "Gerenciador de Clientes" (modal/topmost, 900x650).
- **Aba "Clientes"**:
  - Preencher campos: Nome, Contato, Observações.
  - Clicar "Adicionar" para criar cliente.
  - Selecionar linha na tabela e clicar "Remover" para excluir (com confirmação).
  - Visualizar lista paginada/rolável com colunas: ID, Nome, Contato, Observações, Compras.
- **Aba "Histórico de Compras"**:
  - Selecionar cliente no ComboBox (populado com nomes dos clientes cadastrados).
  - Clicar "Ver Histórico" para carregar vendas desse cliente.
  - Visualizar tabela: Data, Produto, Qtd, Valor, Lucro, Pagamento.
  - Ver label de totais: "Total gasto: R$ X.XX | N compras".
- **Aba "Fidelidade"**:
  - Visualizar lista de cards com: Nome, Pontos (⭐), Total acumulado (R$), Compras recorrentes.
  - Regra exibida: "A cada R$ 10 em compras = 1 ponto. 100 pontos = R$ 10 de desconto."

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| nome | string | Sim (validado no service) | "" |
| contato | string | Não | "" |
| observacoes | string | Não | "" |
| cliente_selecionado_hist (ComboBox) | string (nome) | Sim para carregar histórico | Primeiro cliente da lista ou vazio |

## Validações e mensagens (texto exato das mensagens)
- **ValueError ao adicionar**: `messagebox.showerror("Erro", str(err), parent=window)` — mensagem vem do service (`cad_svc.adicionar_cliente`).
- **Remoção sem seleção**: Nenhuma mensagem (retorno silencioso em `remover_cliente`).
- **Confirmação de remoção**: `messagebox.askyesno("Confirmar", "Remover este cliente?", parent=window)`.
- **Erro ao listar clientes**: Log `logger.warning("Erro listar clientes: %s", e)` — sem aviso ao usuário.
- **Erro ao carregar histórico**: Log `logger.warning("Erro hist cliente: %s", e)` — sem aviso ao usuário.
- **Erro ao carregar fidelidade**: Log `logger.warning("Erro fidelidade: %s", e)` — sem aviso ao usuário.
- **Lista de fidelidade vazia**: Label "Nenhum cliente cadastrado." (cinza).

## Permissões
- Não há verificações de permissão/role no trecho. A janela abre direto (`open_clientes_manager` chamado sem guards).

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
| Ação | Service / Método | Argumentos |
|------|------------------|------------|
| Listar clientes (aba 1 e preenchimento combo) | `cad_svc.listar_clientes()` | nenhum |
| Adicionar cliente | `cad_svc.adicionar_cliente(nome, contato, obs)` | `e_nome.get()`, `e_contato.get()`, `e_obs.get()` |
| Remover cliente | `cad_svc.remover_cliente(c_id)` | `tree_cli.item(sel[0])['values'][0]` (ID) |
| Vendas por cliente (histórico) | `cad_svc.vendas_por_cliente(nome)` | `var_cli.get()` (nome do cliente) |
| Listar fidelidade | `cad_svc.listar_fidelidade_clientes()` | nenhum |

## Casos-limite
- ComboBox de histórico vazio se `listar_clientes()` retornar lista vazia/None (`var_cli` recebe `""`).
- `remover_cliente` ignora clique se nada selecionado (`if not sel: return`).
- `carregar_historico_cliente` retorna cedo se `var_cli.get()` vazio.
- Campos de entrada não limpam se `adicionar_cliente` lançar `ValueError`.
- `r.get('contato', '')`, `r.get('observacoes', '')`, `r.get('compras_recorrentes', 0)` — chaves opcionais no dict retornado pelo service.
- `r.get('lucro', 0)`, `r.get('forma_pagamento', 'N/A')`, `r.get('produto_nome', 'N/A')` — chaves opcionais em vendas.
- `int(r.get('pontos', 0) or 0)`, `float(r.get('total_acumulado', 0.0) or 0.0)` — tratamento de None/0 em fidelidade.
- Janela `attributes("-topmost", True)` — fica acima de outras.

## Afirmações verificáveis
- L4639 | from services.cadastro_service import CadastroService | Importa service de cadastro usado em todas as abas
- L4640 | cad_svc = CadastroService(self.db) | Instancia service com conexão do banco da aplicação principal
- L4680 | tree_cli.insert("", "end", values=(r['id'], r['nome'], r.get('contato', ''), r.get('observacoes', ''), r.get('compras_recorrentes', 0))) | Preenche tabela com chaves obrigatórias e opcionais do dict retornado
- L4686 | cad_svc.adicionar_cliente(e_nome.get(), e_contato.get(), e_obs.get()) | Chama service para inserir cliente com três campos da UI
- L4699 | if messagebox.askyesno("Confirmar", "Remover este cliente?", parent=window): | Exige confirmação antes de remover cliente selecionado
- L4712 | lista_c = cad_svc.listar_clientes() | Recarrega lista de clientes para popular ComboBox do histórico
- L4737 | vendas_c = cad_svc.vendas_por_cliente(nome) | Busca vendas filtrando pelo nome do cliente selecionado
- L4765 | lista_fid = cad_svc.listar_fidelidade_clientes() | Obtém dados de fidelidade para renderizar cards na terceira aba
