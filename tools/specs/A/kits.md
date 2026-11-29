<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
- `main.py:4482-4600` (método `open_kit_manager`)

## Ações do usuário
1. Abrir a janela "Gerenciador de Kits" (modal/topmost, 950x700).
2. Buscar produtos digitando no campo "Buscar produto..." (filtro em tempo real por nome).
3. Clicar no botão "+" ao lado de um produto listado à esquerda.
4. Informar a quantidade do componente no diálogo modal "Composição" (input livre, ex: "2", "1.5kg").
5. Visualizar o item adicionado na lista "Composição" à direita (formato "QTDun - Nome").
6. Remover itens da composição clicando no botão "X" vermelho.
7. Preencher "Nome do Kit" (texto livre).
8. Preencher "Preço Venda (Fixo/Promo)" (texto livre, numérico).
9. Clicar em "SALVAR KIT".
10. Receber feedback de sucesso ("Kit criado com sucesso!\nEle aparecerá no PDV.") ou erro (mensagem da `ValueError`).
11. Fechar a janela automaticamente apenas em caso de sucesso.

## Campos (nome, tipo, obrigatório, padrão)
| Nome (UI) | Nome Interno | Tipo | Obrigatório | Padrão/Valor Inicial |
| :--- | :--- | :--- | :--- | :--- |
| Buscar produto... | `e_search` | String (filtro) | Não | Vazio |
| Nome do Kit | `e_nome` | String | Sim (validado no service) | Vazio |
| Preço Venda (Fixo/Promo) | `e_preco` | String (parseado p/ float) | Sim (validado no service) | Vazio |
| Quantidade (diálogo) | `val_str` → `val` | Float/Int (via `EstoqueService.parse_qtd_componente`) | Sim (dialogo não fecha sem input válido) | N/A |
| Composição (lista) | `self.temp_kit_items` | List[Dict{'nome': str, 'quantidade': float}] | Sim (pelo menos 1 item para fazer sentido) | `[]` (linha 4489) |

## Validações e mensagens (texto exato das mensagens)
1. **Erro ao salvar kit** (origem: `ValueError` de `EstoqueService.criar_kit`):
   - Título: `"Erro"`
   - Mensagem: `str(e)` (conteúdo dinâmico vindo da exceção).
2. **Sucesso ao salvar kit**:
   - Título: `"Sucesso"`
   - Mensagem: `"Kit criado com sucesso!\nEle aparecerá no PDV."`
3. **Parse de quantidade inválida** (origem: `EstoqueService.parse_qtd_componente` dentro do `try/except` genérico na linha 4526):
   - Comportamento: Exceção silenciosa (`except Exception: pass`), o item **não** é adicionado e a UI **não** atualiza. Nenhuma mensagem ao usuário.

## Permissões
- Não há verificação de permissão/role no código fornecido. A tela é aberta diretamente pelo método `open_kit_manager`.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. **Leitura inicial (linha 4511)**:
   - Método: `self.db.listar_produtos()`
   - Retorno: `pd.DataFrame` com colunas `['id', 'nome', 'preco']` (fallback vazio se erro).
2. **Escrita ao salvar (linha 4593)**:
   - Método: `EstoqueService(self.db).criar_kit(nome, preco_str, temp_kit_items)`
   - Argumentos:
     - `nome`: `e_nome.get()` (string)
     - `preco_str`: `e_preco.get()` (string)
     - `temp_kit_items`: `self.temp_kit_items` (lista de dicts `{'nome': str, 'quantidade': float}`)

## Casos-limite
1. **Falha ao carregar produtos**: `df_prods` vira DataFrame vazio; lista à esquerda fica vazia, soma de custo fica R$ 0.00.
2. **Produto na composição não encontrado no `df_prods`**: Soma de custo ("Soma Produtos") ignora esse item (linha 4580-4582), mas item permanece na composição visual.
3. **Quantidade inválida no diálogo**: `parse_qtd_componente` lança exceção; `except Exception: pass` engole o erro; item não entra na lista; usuário não sabe por quê.
4. **Kit sem itens (`temp_kit_items` vazio)**: `criar_kit` é chamado com lista vazia; validação fica a cargo do service.
5. **Nome/Preço vazios**: Passados como string vazia para `criar_kit`; validação fica a cargo do service.
6. **Duplicidade de itens**: Permitido adicionar o mesmo produto múltiplas vezes (entradas separadas na lista).
7. **Índice de remoção desatualizado**: `remove_kit_item` usa `idx` capturado no lambda (linha 4576). Como `refresh_kit_ui` reconstrói tudo com `enumerate` atual, o índice está correto no momento do clique.

## Afirmações verificáveis
- L4489 | `self.temp_kit_items = []` | Prove que o estado da composição é reiniciado a cada abertura da janela
- L4511 | `df_prods = self.db.listar_produtos()` | Prove que a lista de produtos vem do banco via método listar_produtos
- L4523 | `val = EstoqueService.parse_qtd_componente(val_str)` | Prove que a quantidade é parseada por serviço dedicado aceitando formatos livres
- L4526 | `except Exception: pass` | Prove que erros de parse de quantidade são silenciados sem feedback ao usuário
- L4580 | `p = df_prods[df_prods['nome'] == item['nome']]` | Prove que a soma de custos busca preço pelo nome exato do produto no DataFrame original
- L4593 | `EstoqueService(self.db).criar_kit(e_nome.get(), e_preco.get(), self.temp_kit_items)` | Prove que a persistência delega para EstoqueService recebendo nome, preço string e lista de itens
- L4595 | `messagebox.showerror("Erro", str(e), parent=window)` | Prove que erros de validação do service exibem mensagem exata da exceção em modal de erro
- L4598 | `window.destroy()` | Prove que a janela fecha apenas após sucesso na criação do kit
