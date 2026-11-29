<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 7 afirmações literais confirmadas, 1 não verificadas. -->
## Origem (arquivo:linhas)
main.py:6484-6609

## Ações do usuário
- Abrir dialog "Trocas e Devoluções" (topmost, 800x600).
- Alternar entre abas "Nova Troca/Devolução" e "Histórico".
- Selecionar Tipo: "Troca" ou "Devolução" (radio buttons, padrão "troca").
- Selecionar Cliente via ComboBox (opções: "Consumidor Final" + lista de clientes do banco).
- Selecionar Produto Devolvido via ComboBox (readonly, lista de produtos do banco).
- Informar Qtd Devolvida via Entry (padrão "1").
- Selecionar Produto Novo via ComboBox (readonly, opções: "(nenhum)" + lista de produtos, padrão "(nenhum)").
- Informar Qtd Nova via Entry (padrão "1").
- Informar Diferença de Valor (R$) via Entry (padrão "0", placeholder "0.00").
- Informar Observação via Entry (opcional, placeholder "(opcional)").
- Clicar botão "CONFIRMAR" para registrar.
- Visualizar histórico de trocas/devoluções dos últimos 90 dias filtrado por loja do usuário logado.
- Atualização automática do histórico e dashboard após registro bem-sucedido.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| tipo | string (enum: "troca", "devolucao") | Sim | "troca" |
| cliente | string | Sim | "Consumidor Final" (primeiro item da lista) |
| produto_devolvido_nome | string | Sim | (primeiro item da lista de produtos) |
| qtd_devolvida | string (entrada numérica) | Sim | "1" |
| produto_novo_nome | string | Não (apenas se tipo=="troca") | "(nenhum)" |
| qtd_nova | string (entrada numérica) | Não | "1" |
| diferenca_valor | string (entrada numérica) | Não | "0" |
| observacao | string | Não | "" |
| loja_id | int/None | Sim (contexto) | current_user["loja_id"] |

## Validações e mensagens (texto exato das mensagens)
- **ValueError do TrocaService.registrar**: mensagem da exceção exibida em `messagebox.showerror("Erro", str(e), parent=window)`.
- **Sucesso**: mensagem retornada pelo service exibida em `messagebox.showinfo("Sucesso", msg, parent=window)`.
- **Histórico vazio**: label "Nenhuma troca/devolução registrada." (cor gray).

## Permissões
- Acesso restrito ao `current_user` logado (obtém `loja_id` para filtro de produtos, clientes, registro e histórico).
- Janela modal (`-topmost=True`) sobre a aplicação principal.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
- **Leitura inicial**:
  - `self.db.listar_produtos()` → popula combos de produtos.
  - `self.db.listar_clientes()` → popula combo de clientes.
- **Registro (botão CONFIRMAR)**:
  - `TrocaService(self.db).registrar(cliente, dev_id, qtd_dev, tipo, produto_novo_id=novo_id, qtd_nova=qtd_nova, diferenca=diferenca, observacao=obs, loja_id=loja_id)`
  - Argumentos extraídos dos controles: `combo_cliente.get()`, `prods_map[dev_nome]['id']`, `e_qtd_dev.get()`, `tipo_var.get()`, `prods_map[novo_nome]['id']` (se aplicável), `e_qtd_nova.get()`, `e_diferenca.get()`, `e_obs_troca.get()`, `current_user.get("loja_id")`.
- **Histórico (refresh)**:
  - `self.db.listar_trocas(90, loja_id=loja_id)` → 90 dias, filtro por loja.

## Casos-limite
- Sem produtos cadastrados: combos exibem `["(nenhum)"]`; `prods_map` vazio; `dev_id` e `novo_id` ficam `None`.
- Sem clientes cadastrados: combo cliente apenas com `["Consumidor Final"]`.
- Tipo "Devolução": campos "Produto Novo" e "Qtd Nova" ficam visíveis mas ignorados (service recebe `novo_id=None`).
- Quantidades e diferença aceitam strings; conversão para numérico delegada ao service.
- Histórico vazio: exibe label informativo.
- Erro de conversão `int(prods_map[...]['id'])` se mapa vazio ou chave ausente (protegido por `if ... in prods_map`).
- `current_user` pode ser `None` → `loja_id = None`.

## Afirmações verificáveis
- `L6486` | `window = ctk.CTkToplevel(self)` | Cria janela dialog filha da janela principal
- `L6489` | `window.attributes("-topmost", True)` | Define janela sempre no topo das demais
- `L6507` | `df_prods = self.db.listar_produtos()` | Carrega lista de produtos do banco para popular combos
- `L6524` | `df_clientes = self.db.listar_clientes()` | Carrega lista de clientes do banco para popular combo
- `L6569` | `msg = TrocaService(self.db).registrar(` | Chama service de registro passando todos campos do formulário
- `L6574` | `messagebox.showerror("Erro", str(e), parent=window)` | Exibe erro de validação do service em modal
- `L6592` | `df_t = self.db.listar_trocas(90, loja_id=loja_id)` | Busca histórico dos últimos 90 dias filtrado pela loja do usuário
- `L6601` | `tipo_icon = "🔄" if r['tipo'] == 'troca' else "↩️"` | Define ícone visual conforme tipo de registro no histórico  **(não verificado: trecho não encontrado nessa linha)**
