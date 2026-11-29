<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 81 afirmações literais confirmadas, 2 não verificadas. -->
## Origem (arquivo:linhas)
- main.py:2871-3148 (open_lista_dialog)
- main.py:3156-3194 (open_selection_dialog)
- main.py:3196-3289 (list_items_for_action)
- main.py:3291-3304 (perform_remove)
- main.py:3306-3651 (perform_edit)

## Ações do usuário
- Abrir lista unificada com abas (Produtos, Gastos, Tarefas)
- Trocar de aba (atualiza filtro de categoria/status e limpa busca)
- Buscar em tempo real (debounce 300ms) por nome/descrição e, conforme aba, também por categoria e área/local
- Filtrar por categoria (Produtos/Gastos) ou status (Tarefas) via ComboBox
- Visualizar contador de itens no header
- Clicar em "✏️ Editar" para abrir formulário de edição do item selecionado
- Clicar em "🗑️" para remover item com confirmação
- Em Produtos: clicar em "QR" para visualizar QR Code do produto
- Em Tarefas: filtrar por status (Todos, Pendente, Em Progresso, Concluído)
- Fechar janela (FocusIn na janela dispara refresh_list)
- Abrir diálogo de seleção de tipo (Produto/Gasto/Tarefa) para ação específica
- Selecionar item na lista de ação para executar callback
- Editar campos de Produto: nome, quantidade, categoria, horas_trabalho, valor_hora, margem_lucro, preco_compra (custo material), preco_venda, codigo_barras, lote_serie, imagem
- Editar campos de Gasto: valor, categoria, descricao, data
- Editar campos de Tarefa: area_local, tarefa, prioridade, status
- Calcular preço sugerido (PricingEngine) em edição de Produto
- Alterar imagem do produto (abre file dialog, copia para product_images)
- Salvar alterações (dispara atualização no banco, registro de alteração financeira, gasto de reposição se quantidade aumentou)
- Atualizar dashboard após operações (refresh_dashboard)

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão | Contexto |
|------|------|-------------|--------|----------|
| search | string | não | "" | Busca em tempo real (todas abas) |
| cat_filter | string | não | "Todas" (produto/gasto) / "Todos" (tarefa) | Filtro categoria/status |
| current_tab | string | sim | "produto" | Aba ativa: produto, gasto, tarefa |
| nome | string | sim | — | Produto: nome do produto |
| quantidade | int | sim | 0 | Produto: estoque |
| categoria | string | sim | — | Produto/Gasto: categoria (vem de listar_categorias) |
| preco | float | sim | 0.0 | Produto: preço de venda |
| preco_compra | float | não | 0.0 | Produto: custo material (campo "Custo Material") |
| horas_trabalho | float | não | 0 | Produto: horas de trabalho |
| valor_hora | float | não | 0.0 | Produto: valor da hora |
| margem_lucro | float | não | 0.20 | Produto: margem de lucro (0-1) |
| codigo_barras | string | não | "" | Produto: código de barras |
| lote_serie | string | não | "" | Produto: lote/nº de série |
| imagem | string | não | "" | Produto: nome do arquivo de imagem |
| valor | float | sim | — | Gasto: valor |
| descricao | string | sim | — | Gasto: descrição |
| data | string (YYYY-MM-DD) | sim | — | Gasto: data |
| area_local | string | sim | — | Tarefa: área/local |
| tarefa | string | sim | — | Tarefa: descrição da tarefa |
| prioridade | enum | sim | — | Tarefa: Baixa, Média, Alta |
| status | enum | sim | — | Tarefa: Pendente, Em Progresso, Concluído |

## Validações e mensagens (texto exato das mensagens)
- "Nenhum item cadastrado." (lista vazia inicial)
- "Nenhum resultado para a busca." (filtro resulta vazio)
- "Confirmar" / "Remover este {t}?" (confirmação remoção na lista unificada)
- "Confirmar" / "Tem certeza que deseja remover este {type_}?" (confirmação remoção em perform_remove)
- "Sucesso" / "Item removido!" (após remoção)
- "Erro" / "Valor inválido." (valor de gasto inválido)
- "Erro" / "Valores inválidos." (validação genérica ao salvar produto)
- "Erro" / "{str(err)}" (ValueError de CadastroService.atualizar_tarefa_estabelecimento)
- "Sucesso" / "Tarefa atualizada!" (após editar tarefa)
- "Sucesso" / "Gasto atualizado!" (após editar gasto)
- "Sucesso" / "Produto atualizado!" (após editar produto)
- "Erro" / "Verifique se todos os campos numéricos estão preenchidos corretamente." (calcular_sugestão)
- "Cálculo Realizado" / "Preço Sugerido: R$ {preco:.2f}\n\nDetalhes:\n{detalhes}" (resultado PricingEngine)
- Lucro live: "Lucro unitário: R$ {venda_f:.2f} (sem custo informado)" (custo <= 0 e venda > 0)
- Lucro live: "Lucro unit: R$ {lucro_un:.2f} ({margem_pct:.1f}%)  |  Total estoque: R$ {lucro_total:.2f}" (custo > 0)
- Contador: "{total} item" (se total==1) ou "{total} itens"

## Permissões
- Não há verificação explícita de permissões no código fornecido.
- Acesso a `self.current_user.get("loja_id")` para filtrar tarefas do estabelecimento.
- Operações de escrita (remover, editar) chamam diretamente `self.db` ou `CadastroService` sem guardas de role.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
| Operação | Método | Argumentos |
|----------|--------|------------|
| Listar produtos | `self.db.listar_produtos()` | — |
| Listar gastos | `self.db.listar_gastos()` | — |
| Listar tarefas | `self.db.listar_tarefas_estabelecimento(loja_id=loja_id)` | loja_id do current_user |
| Remover produto | `self.db.remover_produto(id)` | row["id"] |
| Remover gasto | `self.db.remover_gasto(id)` | row["id"] |
| Remover tarefa | `CadastroService(self.db).remover_tarefa_estabelecimento(id)` | row["id"] |
| Atualizar tarefa | `CadastroService(self.db).atualizar_tarefa_estabelecimento(id, area_local, tarefa, prioridade, status)` | row['id'], entry_area.get(), entry_tarefa.get(), prioridade_var.get(), status_var.get() |
| Atualizar gasto | `self.db.atualizar_gasto(id, data, valor_float, categoria, descricao)` | row['id'], data, valor_float, categoria, descricao |
| Atualizar produto | `self.db.atualizar_produto(id, nome, qtd_int, preco_float, categoria, horas, v_hora, margem, 0.0, 1.0, imagem=imagem_final, codigo_barras=codigo_barras_final, lote_serie=lote_serie_final)` | row['id'], nome, qtd_int, preco_float, categoria, horas, v_hora, margem, 0.0, 1.0, imagem=..., codigo_barras=..., lote_serie=... |
| Atualizar preco_compra (produto) | `cursor.execute("UPDATE produtos SET preco_compra = ? WHERE id = ?", (novo_custo, row['id']))` | novo_custo, row['id'] |
| Registrar alteração financeira | `self.db.registrar_alteracao("Editar Produto (Financeiro)", f"'{nome}': {'; '.join(mudancas)}")` | tipo, descrição |
| Adicionar gasto de reposição | `self.db.adicionar_gasto(data, gasto_reposicao, "Reposição de Estoque", descricao)` | today.isoformat(), qtd_adicionada * novo_custo, "Reposição de Estoque", f"Reposição: +{qtd_adicionada}x {nome} (R$ {novo_custo:.2f}/un)" |
| Listar categorias | `CadastroService(self.db).listar_categorias(tab_name)` | "produto" ou "gasto" |
| Listar categorias (fallback gasto) | `self.db.listar_categorias('gasto')` | 'gasto' |
| Listar categorias (fallback produto) | `self.db.listar_categorias('produto')` | 'produto' |

## Casos-limite
- Busca vazia: mostra todos os itens (sem filtro)
- DataFrame None ou vazio: exibe "Nenhum item cadastrado." e contador "0 itens"
- Filtro de categoria/status "Todas"/"Todos": não aplica filtro
- Coluna "categoria" ausente no DataFrame: ignora filtro de categoria e busca por categoria
- Coluna "area_local" ausente: ignora busca por área
- Quantidade <= 0: cor vermelha (#E74C3C); < 5: laranja (#F39C12); >=5: cinza
- Prioridade "Alta": vermelho; "Média": laranja; demais: cinza
- Status "Concluído": verde; "Em Progresso": laranja; demais: cinza
- Imagem produto: se `_get_cached_thumbnail` retorna None, não exibe imagem
- Edição de produto: se `self.temp_image_path` não definido, mantém imagem antiga (`row.get('imagem')`)
- Cálculo lucro live: se custo <= 0 e venda > 0 mostra "sem custo informado"; se custo <= 0 e venda <= 0 limpa label; erros de parse limpam label
- `perform_edit` destrói `window` passada (placeholder) antes de criar novo dialog
- `list_items_for_action` tipo "meta": código presente mas não usado nas abas principais (aparece no loop com display_col e descricao truncada)
- Exceção ao criar item na lista: loga warning e continua
- FocusIn na janela principal dispara `refresh_list` (pode disparar múltiplas vezes)
- Debounce de busca: 300ms via `window.after`
- ComboBox de categoria/status: `state="readonly"` impede digitação livre

## Afirmações verificáveis
- L2873 | `window = ctk.CTkToplevel(self)` | Cria janela top-level para a lista unificada
- L2898 | `current_tab = {"value": "produto"}` | Estado da aba ativa inicia em "produto"
- L2913 | `search_var = ctk.StringVar()` | Variável de busca vinculada ao entry
- L2919 | `cat_var = ctk.StringVar(value="Todas")` | Variável de filtro categoria/status inicia em "Todas"
- L2933 | `_search_timer = {"id": None}` | Timer para debounce da busca (300ms)
- L2946 | `df = self.db.listar_produtos()` | Lista produtos ao refrescar aba produto
- L2952 | `loja_id = self.current_user.get("loja_id") if self.current_user else None` | Obtém loja_id do usuário logado para filtrar tarefas
- L2964 | `if search:` | Aplica filtro de busca apenas se termo não vazio
- L2973 | `if tab in ("produto", "gasto") and cat_filter != "Todas" and "categoria" in df.columns:` | Filtra por categoria nas abas produto/gasto
- L2975 | `elif tab == "tarefa" and cat_filter != "Todos" and "status" in df.columns:` | Filtra por status na aba tarefa
- L3005 | `if messagebox.askyesno("Confirmar", f"Remover este {t}?", parent=window):` | Confirma remoção na lista unificada
- L3007 | `self.db.remover_produto(r["id"])` | Remove produto pelo id
- L3011 | `CadastroService(self.db).remover_tarefa_estabelecimento(r["id"])` | Remove tarefa via service
- L3013 | `refresh_list()` | Atualiza lista após remoção
- L3014 | `self.refresh_dashboard()` | Atualiza dashboard após remoção
- L3018 | `if tab == "produto":` | Bloco específico para botão QR Code em produtos
- L3020 | `self.show_product_qrcode_dialog(r)` | Abre dialog de QR Code do produto
- L3040 | `ctk_img = self._get_cached_thumbnail(row["imagem"], size=(40, 40))` | Carrega thumbnail cached da imagem do produto
- L3053 | `qtd_color = "#E74C3C" if qtd <= 0 else "#F39C12" if qtd < 5 else ("#777777", "#AAAAAA")` | Define cor da quantidade por estoque
- L3088 | `prio_color = "#E74C3C" if prio == "Alta" else "#F39C12" if prio == "Média" else ("#777777", "#AAAAAA")` | Define cor da prioridade
- L3089 | `status_color = "#28a745" if status == "Concluído" else "#F39C12" if status == "Em Progresso" else ("#777777", "#AAAAAA")` | Define cor do status
- L3106 | `def switch_tab(tab_name):` | Função de troca de aba
- L3114 | `search_var.set("")` | Limpa busca ao trocar aba
- L3117 | `def _update_filter_options(tab_name):` | Atualiza opções do combo de filtro conforme aba
- L3122 | `cat_list = CadastroService(self.db).listar_categorias(tab_name)` | Busca categorias dinâmicas para produto/gasto
- L3130 | `cat_combo.configure(values=["Todos", "Pendente", "Em Progresso", "Concluído"])` | Opções fixas de status para tarefa
- L3134 | `if _search_timer["id"]: window.after_cancel(_search_timer["id"])` | Cancela timer anterior do debounce
- L3136 | `_search_timer["id"] = window.after(300, refresh_list)` | Agenda refresh_list com 300ms debounce
- L3141 | `def _on_focus(event):` | Handler de foco na janela
- L3143 | `refresh_list()` | Refresh ao receber foco
- L3157 | `dialog = ctk.CTkToplevel(self)` | Cria dialog de seleção de tipo
- L3182 | `def select_type(type_):` | Callback de seleção de tipo
- L3184 | `self.list_items_for_action(type_, action_name, callback)` | Chama listagem para ação específica
- L3197 | `list_window = ctk.CTkToplevel(self)` | Cria janela de listagem para ação
- L3206 | `df = self.db.listar_produtos()` | Lista produtos para ação
- L3210 | `df = self.db.listar_gastos()` | Lista gastos para ação
- L3215 | `df = self.db.listar_tarefas_estabelecimento(loja_id=loja_id)` | Lista tarefas para ação
- L3222 | `if df is None or df.empty:` | Trata lista vazia
- L3254 | `for index, row in df.iterrows():` | Itera itens para criar botões
- L3286 | `command=lambda r=row: callback(type_, r, list_window)` | Passa item selecionado para callback
- L3292 | `if messagebox.askyesno("Confirmar", f"Tem certeza que deseja remover este {type_}?", parent=window):` | Confirma remoção em perform_remove
- L3294 | `self.db.remover_produto(row['id'])` | Remove produto em perform_remove
- L3299 | `CadastroService(self.db).remover_tarefa_estabelecimento(row['id'])` | Remove tarefa em perform_remove
- L3300 | `window.destroy()` | Fecha janela após remoção
- L3302 | `self.refresh_dashboard()` | Atualiza dashboard após remoção
- L3307 | `window.destroy()` | Destroi placeholder window no perform_edit
- L3324 | `card_frame = ctk.CTkScrollableFrame(main_frame, fg_color=("white", "#2B2B2B"), corner_radius=15)` | Frame scrollável do formulário de edição
- L3330 | `entry_area = ctk.CTkEntry(card_frame, height=35)` | Campo área/local da tarefa
- L3341 | `prioridade_combo = ctk.CTkComboBox(card_frame, values=["Baixa", "Média", "Alta"], variable=prioridade_var, state="readonly", height=35)` | Combo prioridade tarefa
- L3347 | `status_combo = ctk.CTkComboBox(card_frame, values=["Pendente", "Em Progresso", "Concluído"], variable=status_var, state="readonly", height=35)` | Combo status tarefa
- L3353 | `CadastroService(self.db).atualizar_tarefa_estabelecimento(row['id'], entry_area.get(), entry_tarefa.get(), prioridade_var.get(), status_var.get())` | Atualiza tarefa via service  **(não verificado: trecho não encontrado nessa linha)**
- L3374 | `entry_valor.insert(0, str(row['valor']).replace('.', ','))` | Formata valor com vírgula
- L3378 | `cat_options = self.db.listar_categorias('gasto') or ["Material", "Transporte", "Serviços", "Aluguel", "Outro"]` | Categorias de gasto com fallback
- L3400 | `valor_clean = valor.replace("R$", "").replace(" ", "").replace(",", ".")` | Limpa valor para float
- L3403 | `self.db.atualizar_gasto(row['id'], data, valor_float, categoria, descricao)` | Atualiza gasto no banco
- L3414 | `entry_nome = ctk.CTkEntry(card_frame, height=35)` | Campo nome produto
- L3424 | `categoria_options = self.db.listar_categorias('produto') or ["Material", "Produto Pronto", "Insumo", "Outro"]` | Categorias de produto com fallback
- L3440 | `entry_horas.insert(0, str(row.get('horas_trabalho', 0)))` | Preenche horas_trabalho com default 0
- L3445 | `entry_valor_hora.insert(0, str(row.get('valor_hora', 0.0)))` | Preenche valor_hora com default 0.0
- L3451 | `entry_margem.insert(0, str(row.get('margem_lucro', 0.20)))` | Preenche margem_lucro com default 0.20
- L3455 | `entry_preco.insert(0, str(row['preco']).replace('.', ','))` | Preenche preço formatado
- L3462 | `def _atualizar_lucro_edit(*args):` | Atualiza indicador de lucro em tempo real
- L3489 | `entry_preco.bind("<KeyRelease>", _atualizar_lucro_edit)` | Bind keyrelease no preço
- L3490 | `entry_qtd.bind("<KeyRelease>", _atualizar_lucro_edit)` | Bind keyrelease na quantidade
- L3497 | `current_code = row.get('codigo_barras', '') or row.get('codigo', '')` | Código de barras fallback
- L3505 | `current_lote = row.get('lote_serie', '') or ''` | Lote/série com default vazio
- L3513 | `self.temp_image_path = None` | Variável para nova imagem na edição
- L3522 | `file_path = filedialog.askopenfilename(title="Selecionar Imagem", filetypes=[("Imagens", "*.png *.jpg *.jpeg *.bmp *.gif")])` | Abre file dialog para imagem
- L3533 | `def calcular_sugestao():` | Calcula preço sugerido via PricingEngine
- L3540 | `engine = ai_module.PricingEngine()` | Instancia engine de precificação
- L3541 | `resultado = engine.calcular_preco_etico(custo_mat, horas, v_hora, margem, 0.0, 1.0)` | Chama cálculo ético
- L3553 | `entry_custo_mat.insert(0, str(row.get('preco_compra', 0.0) or 0.0))` | Preenche custo material (preco_compra)
- L3556 | `entry_custo_mat.bind("<KeyRelease>", _atualizar_lucro_edit)` | Bind keyrelease no custo
- L3562 | `def salvar_produto():` | Função de salvar produto editado
- L3572 | `preco_float = float(preco.replace(',', '.'))` | Converte preço para float
- L3573 | `novo_custo = float(entry_custo_mat.get().replace(',', '.'))` | Converte custo para float
- L3600 | `old_custo = float(row.get('preco_compra', 0) or 0)` | Captura custo antigo
- L3604 | `self.db.atualizar_produto(row['id'], nome, qtd_int, preco_float, categoria, horas, v_hora, margem, 0.0, 1.0, imagem=imagem_final, codigo_barras=codigo_barras_final, lote_serie=lote_serie_final)` | Atualiza produto com todos campos
- L3609 | `cursor.execute("UPDATE produtos SET preco_compra = ? WHERE id = ?", (novo_custo, row['id']))` | Atualiza preco_compra separadamente
- L3624 | `self.db.registrar_alteracao("Editar Produto (Financeiro)", f"'{nome}': {'; '.join(mudancas)}")` | Registra alteração financeira
- L3630 | `self.db.adicionar_gasto(datetime.date.today().isoformat(), gasto_reposicao, "Reposição de Estoque", f"Reposição: +{qtd_adicionada}x {nome} (R$ {novo_custo:.2f}/un)")` | Adiciona gasto de reposição se qtd aumentou  **(não verificado: trecho não encontrado nessa linha)**
- L3638 | `dialog.destroy()` | Fecha dialog após salvar
- L3639 | `self.refresh_dashboard()` | Atualiza dashboard após salvar
