<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 15 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:3745-4480 (método `open_add_product_dialog`)

## Ações do usuário
- Abre diálogo modal (`CTkToplevel`) com título "Adicionar Novo Produto", tamanho 750x850, `topmost=True` e `grab_set()`.
- Clica em **"Importar Produtos (CSV/PDF)"** → fecha o diálogo e chama `self.open_importar_csv()`.
- Clica em **"Importar NF-e (XML)"** → fecha o diálogo e chama `self.open_importar_nfe_xml()`.
- Clica em **"Importar Imagens Lote"** → fecha o diálogo e chama `self.open_importar_imagens_lote()`.
- Filtra produtos existentes por **Categoria** (ComboBox com "Todas" + categorias do BD), **Subcategoria** (ComboBox dinâmica) e **Busca** (Entry com filtro por nome/código de barras).
- Seleciona um produto da lista filtrada (clica no botão do item) → destaca visualmente e preenche `selected_exist_product`.
- Informa **Qtd a adicionar** (Entry) e clica em **"ADICIONAR AO ESTOQUE"** → valida seleção e quantidade > 0, chama `self.db.atualizar_produto` somando ao estoque atual, mostra mensagem de sucesso, recarrega lista e dashboard.
- Preenche dados do **novo produto** (cards: Informações Básicas, Precificação Inteligente, condicionais por `business_type`):
  - **Informações Básicas**: Nome (obrigatório), Código de Barras, Lote/Nº Série, Quantidade, Categoria, Estoque Mínimo, Preço de Compra, Preço de Venda, Tipo de Produto (para padaria_acougue/artesanato), Sob Encomenda (para artesanato), Subcategoria, Tamanho, Sub-Subcategoria (cascata dinâmica).
  - **Calculadora de Lucro ao Vivo**: atualiza label com lucro, margem e markup ao digitar em Preço de Compra ou Preço de Venda (usa `PrecificacaoService.calcular_margem`).
  - **Imagem**: botão "Selecionar Imagem" abre file dialog (desliga `topmost` temporariamente), copia arquivo para `product_images` com nome `prod_{safe_name}_{timestamp}{ext}`.
  - **Unidade / Peso / Medida** (para padaria_acougue, casa_construcao, pet_shop_agro, farmacia_suplementos): ComboBox de unidades e Entry de preço por unidade/kg.
  - **Estoque por Tamanho P/M/G/GG** (para loja_roupa, moda_customizacao): quatro Entries numéricas.
  - **Sapatos / Calças** (para loja_roupa, moda_customizacao): linhas dinâmicas (Nº + Qtd) com botão "+ Tamanho" e "✕" para remover.
  - **Precificação Inteligente (IA)**: preenche Horas Trabalho, Valor Hora, Margem Lucro (%), Risco (%) → clica **"CALCULAR RECOMENDAÇÃO (IA)"** → chama `PrecificacaoService.sugerir_preco`, preenche Preço de Venda, atualiza margem ao vivo e exibe messagebox com detalhes.
- Clica em **"CONFIRMAR CADASTRO"** → valida trial (`check_trial_limits`), campos obrigatórios (Nome) e numéricos → salva imagem se houver → `self.db.adicionar_produto` com todos os parâmetros → obtém `id` do produto inserido → executa UPDATEs SQL diretos para estoque mínimo, subcategoria, tamanho, sub-subcategoria, lote_serie, unidade_medida, preco_por_peso, tipo_produto, sob_encomenda → `self.db.atualizar_estoque_tamanhos` se houver tamanhos P/M/G/GG → para cada linha de Sapato/Calça com qtd>0 cria novo produto via `adicionar_produto` (variação) → commit → messagebox sucesso → `refresh_dashboard` → destrói diálogo.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão / Observação |
|------|------|-------------|---------------------|
| **Fluxo Produto Existente** | | | |
| Filtro Categoria | string (combo) | não | "Todas" |
| Filtro Subcategoria | string (combo) | não | "Todas" |
| Busca | string | não | "" |
| Produto Selecionado | dict (id, nome, row) | sim (para adicionar) | `{id:None, nome:None, row:None}` |
| Qtd a adicionar | int | sim | — (valida >0) |
| **Novo Produto – Básico** | | | |
| Nome | string | **sim** | — |
| Código de Barras | string | não | placeholder "Scaneie aqui..." |
| Lote/Nº Série | string | não | placeholder "Lote, IMEI, SIF..." |
| Quantidade | int | **sim** | — |
| Categoria | string (combo) | **sim** | primeira de `db.listar_categorias('produto')` ou lista fixa |
| Estoque Mínimo | int | não | "5" (placeholder e insert) |
| Preço de Compra | float | não | 0.0 (placeholder "0.00") |
| Preço de Venda | float | **sim** | 0.0 (placeholder "0.00") |
| Tipo de Produto | string (combo: "produto","insumo") | não (condicional) | "produto" (apenas padaria_acougue, artesanato) |
| Sob Encomenda | string (combo: "Não","Sim") | não (condicional) | "Não" (apenas artesanato) |
| Subcategoria | string (combo dinâmico) | não | "(nenhuma)" |
| Tamanho | string (combo dinâmico) | não | "(nenhum)" |
| Sub-Subcategoria | string (combo dinâmico) | não | "(nenhuma)" |
| Imagem | file (path) | não | `self.temp_image_path = None` |
| **Unidade / Peso** (condicional) | | | |
| Unidade de Medida | string (combo) | não | "un" (lista varia por business_type) |
| Preço por Unid/Kg | float | não | 0.0 (placeholder "0.00") |
| **Estoque P/M/G/GG** (condicional) | | | |
| Qtd P, M, G, GG | int | não | 0 (insert "0") |
| **Sapatos** (condicional) | | | |
| Linhas: Nº (int), Qtd (int) | dinâmico | não | linha inicial: Nº=26, Qtd=0 |
| **Calças** (condicional) | | | |
| Linhas: Nº (int), Qtd (int) | dinâmico | não | linha inicial: Nº=34, Qtd=0 |
| **Precificação IA** | | | |
| Horas Trabalho | float | não | "0" |
| Valor Hora (R$) | float | não | "0.00" |
| Margem Lucro (%) | float | não | "20" |
| Risco (%) | float | não | "10" |

## Validações e mensagens (texto exato das mensagens)
- `messagebox.showerror("Erro", "Selecione um produto da lista.", parent=dialog)` (linha 3915)
- `messagebox.showerror("Erro", "Informe uma quantidade válida.", parent=dialog)` (linha 3922)
- `messagebox.showerror("Erro", f"Falha ao atualizar: {e}", parent=dialog)` (linha 3946)
- `messagebox.showinfo("Sucesso", f"+{qtd_add} unidades adicionadas a '{selected_exist_product['nome']}'!\nNovo estoque: {nova_qtd}", parent=dialog)` (linha 3935)
- `messagebox.showerror("Erro", "Preencha o Preço de Compra e os valores corretamente.", parent=dialog)` (linha 4325)
- `messagebox.showerror("Erro", "Nome é obrigatório", parent=dialog)` (linha 4337)
- `messagebox.showerror("Erro", "Verifique os campos numéricos.", parent=dialog)` (linha 4377)
- `messagebox.showinfo("Sucesso", "Produto cadastrado com sucesso!", parent=dialog)` (linha 4472)
- `messagebox.showinfo("Cálculo Detalhado", f"Preço Sugerido: R$ {res['preco_sugerido']:.2f}\n\nCusto Base: R$ {res['custo_base']:.2f}\nFórmula: {res['detalhes']}", parent=dialog)` (linhas 4320-4323)

## Permissões
- Nenhuma verificação de papel/permissão explícita no trecho. Apenas `self.check_trial_limits('produto', dialog)` que pode abortar o salvamento (retorna `True` para bloquear).

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
| Operação | Método / SQL | Argumentos principais |
|----------|--------------|----------------------|
| Listar categorias produto | `self.db.listar_categorias('produto')` | — |
| Listar subcategorias | `self.db.listar_subcategorias(cat, 'produto')` | categoria selecionada |
| Listar tamanhos | `self.db.listar_tamanhos(cat, sub, 'produto')` | categoria, subcategoria |
| Listar sub-subcategorias | `self.db.listar_sub_subcategorias(cat, sub, 'produto')` | categoria, subcategoria |
| Listar produtos (existente) | `self.db.listar_produtos()` | — |
| Atualizar estoque produto existente | `self.db.atualizar_produto(id, nome, nova_qtd, preco, categoria, horas_trabalho, valor_hora, margem_lucro, fator_risco, fator_raridade, imagem, codigo_barras)` | todos os campos do produto + nova quantidade |
| Inserir produto principal | `self.db.adicionar_produto(nome, qtd, preco, cat, preco_compra=custo, imagem=img_name, horas_trabalho=horas, valor_hora=v_hora, margem_lucro=margem, fator_risco=risco, fator_raridade=raridade, codigo_barras=barcode)` | todos os campos do formulário |
| Definir estoque mínimo | `self.db.set_estoque_minimo(prod_id, min_val)` | id, int |
| UPDATE subcategoria | `cursor.execute("UPDATE produtos SET subcategoria = ? WHERE id = ?", (subcat_val, prod_id))` | — |
| UPDATE tamanho | `cursor.execute("UPDATE produtos SET tamanho = ? WHERE id = ?", (tamanho_val, prod_id))` | — |
| UPDATE sub_subcategoria | `cursor.execute("UPDATE produtos SET sub_subcategoria = ? WHERE id = ?", (sub_subcat_val, prod_id))` | — |
| UPDATE lote_serie | `cursor.execute("UPDATE produtos SET lote_serie = ? WHERE id = ?", (lote_serie, prod_id))` | — |
| Atualizar estoque por tamanhos | `self.db.atualizar_estoque_tamanhos(prod_id, ep, em, eg, egg)` | id, quatro inteiros |
| UPDATE unidade_medida | `cursor.execute("UPDATE produtos SET unidade_medida = ? WHERE id = ?", (un, prod_id))` | — |
| UPDATE preco_por_peso | `cursor.execute("UPDATE produtos SET preco_por_peso = ? WHERE id = ?", (pp, prod_id))` | — |
| UPDATE tipo_produto | `cursor.execute("UPDATE produtos SET tipo_produto = ? WHERE id = ?", (tp, prod_id))` | — |
| UPDATE sob_encomenda | `cursor.execute("UPDATE produtos SET sob_encomenda = ? WHERE id = ?", (se, prod_id))` | se = 1 ou 0 |
| Commit transação | `self.db.conn.commit()` | — |
| Inserir variação Sapato | `self.db.adicionar_produto(nome_var, qtd_s, preco, cat, preco_compra=custo, imagem=img_name, horas_trabalho=horas, valor_hora=v_hora, margem_lucro=margem, fator_risco=risco, fator_raridade=raridade, codigo_barras=barcode)` | nome_var = f"{nome} - Nº {tam}" |
| Inserir variação Calça | `self.db.adicionar_produto(nome_var, qtd_c, preco, cat, preco_compra=custo, imagem=img_name, horas_trabalho=horas, valor_hora=v_hora, margem_lucro=margem, fator_risco=risco, fator_raridade=raridade, codigo_barras=barcode)` | nome_var = f"{nome} - Tam {tam}" |
| Calcular margem ao vivo | `PrecificacaoService().calcular_margem(custo_v, venda_v)` | strings dos entries |
| Sugerir preço (IA) | `PrecificacaoService().sugerir_preco(custo_material, horas_trabalho, valor_hora, margem_lucro, fator_risco, fator_raridade)` | valores dos entries avançados |
| Atualizar dashboard | `self.refresh_dashboard()` | — |

## Casos-limite
- `df_exist` vazio ou exceção em `listar_produtos()` → mostra "Nenhum produto cadastrado.".
- Filtros resultam em lista vazia → "Nenhum produto encontrado com esses filtros.".
- Usuário clica "ADICIONAR AO ESTOQUE" sem selecionar produto → erro "Selecione um produto da lista.".
- Quantidade inválida (não int ou ≤0) → erro "Informe uma quantidade válida.".
- Exceção em `atualizar_produto` → erro genérico com mensagem da exceção.
- Trial expirado (`check_trial_limits` retorna True) → save aborta silenciosamente.
- Nome vazio no cadastro → erro "Nome é obrigatório".
- Conversão numérica falha (ValueError) em qualquer campo → erro "Verifique os campos numéricos.".
- Falha ao copiar imagem → `logger.warning`, continua sem imagem.
- `PrecificacaoService.calcular_margem` ou `sugerir_preco` levanta `ValueError` → messagebox de erro correspondente.
- Linhas de Sapato/Calça com tamanho vazio ou qtd ≤ 0 → ignoradas (não criam variação).
- Subcategoria/Tamanho/Sub-Subcategoria resetam para "(nenhuma)/(nenhum)" ao mudar categoria/subcategoria.
- Produto recém-inserido buscado por `SELECT id FROM produtos WHERE nome = ? ORDER BY id DESC LIMIT 1` → assume nome único ou pega o último.

## Afirmações verificáveis
- `L3745` | `def open_add_product_dialog(self):` | prova que o método existe e inicia o diálogo de adição de produto
- `L3749` | `dialog.attributes("-topmost", True)` | prova que o diálogo fica sempre acima das outras janelas
- `L3761` | `command=lambda: (dialog.destroy(), self.open_importar_csv())` | prova que botão de importar CSV fecha o diálogo e abre outra tela
- `L3792` | `exist_cats = ["Todas"] + (self.db.listar_categorias('produto') or [])` | prova que categorias vêm do banco com opção "Todas"
- `L3868` | `def _selecionar(pid=prod_row['id'], pnome=prod_row['nome'], prow=prod_row, frame=item_frame):` | prova que seleção captura id, nome, linha e frame do produto
- `L3914` | `if not selected_exist_product["id"]:` | prova validação obrigatória de produto selecionado antes de adicionar estoque
- `L3927` | `self.db.atualizar_produto(` | prova chamada de atualização com todos os campos do produto incluindo nova quantidade
- `L4064` | `e_tamanho.configure(values=["(nenhum)"])` | prova reset do combo Tamanho ao mudar categoria
- `L4115` | `e_preco_compra.bind("<KeyRelease>", _calcular_margem_live)` | prova recálculo de margem a cada tecla no preço de compra
- `L4124` | `dialog.attributes("-topmost", False)` | prova desligamento temporário de topmost para file dialog
- `L4332` | `if self.check_trial_limits('produto', dialog):` | prova verificação de limite de trial antes de salvar
- `L4369` | `self.db.adicionar_produto(` | prova inserção do produto principal com 12 parâmetros nomeados
- `L4436` | `self.db.conn.commit()` | prova commit explícito após Updates SQL diretos
- `L4445` | `self.db.adicionar_produto(` | prova criação de variação de sapato como produto separado
- `L4479` | `ctk.CTkButton(main_frame, text="CONFIRMAR CADASTRO", command=save` | prova botão final que dispara rotina completa de salvamento
