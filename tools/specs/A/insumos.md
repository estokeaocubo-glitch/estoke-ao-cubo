<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 10 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:6110-6279

## Ações do usuário
- Abrir janela modal "Gerenciador de Insumos" com três abas: "Estoque de Insumos", "Baixa de Insumos", "Fichas Técnicas".
- **Aba Estoque de Insumos**: visualizar lista de insumos com nome, quantidade, unidade, categoria e indicador visual "⚠ BAIXO" quando quantidade ≤ estoque_mínimo (padrão 5). Atualizar lista automaticamente após ações nas outras abas.
- **Aba Baixa de Insumos**: selecionar insumo via ComboBox (somente leitura), informar quantidade (entrada livre), informar motivo (entrada livre, padrão "Uso diário"), clicar em "REGISTRAR BAIXA". Ver histórico de baixas dos últimos 30 dias.
- **Aba Fichas Técnicas**: visualizar fichas cadastradas (nome da ficha, produto final, rendimento). Clicar em "Ver" para ver itens da ficha (insumo, quantidade, unidade, estoque atual). Clicar em "✕" para remover ficha após confirmação. Clicar em "+ NOVA FICHA TÉCNICA" para abrir diálogo de criação (método `self._open_criar_ficha_dialog`).

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| insumo (combo_insumo) | string (seleção de lista) | Sim | — |
| quantidade (e_qtd_baixa) | string (numérico, ex: "2.5") | Sim | — |
| motivo (e_motivo) | string | Não | "Uso diário" |
| ficha_id (para ver/remover) | int (vindo do banco) | Sim (ações de ver/remover) | — |

## Validações e mensagens (texto exato das mensagens)
- `ValueError` lançada por `ProducaoService.baixar_insumo`: mensagem do erro exibida em `messagebox.showerror("Erro", str(e))`.
- Sucesso na baixa: `messagebox.showinfo("Sucesso", msg)` onde `msg` é retornada pelo service.
- Confirmação de remoção de ficha: `messagebox.askyesno("Confirmar", "Remover esta ficha técnica?")`.
- Ficha sem insumos: `messagebox.showinfo("Ficha Técnica", f"'{ficha_nome}' não tem insumos vinculados.")`.
- Lista vazia de insumos (aba Estoque): "Nenhum insumo cadastrado.\nCadastre um produto com Tipo = 'insumo' na tela Adicionar."
- Lista vazia de baixas (aba Baixa): "Nenhuma baixa registrada."
- Lista vazia de fichas (aba Fichas): "Nenhuma ficha técnica cadastrada."

## Permissões
- A janela exige `self.current_user` para obter `loja_id` (usado em `listar_baixas_insumos`, `listar_fichas_tecnicas`, `baixar_insumo`). Se `self.current_user` for None, `loja_id` passa como `None`.
- Não há verificação de papel (role) no trecho; assume-se que qualquer usuário logado pode acessar.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
- `self.db.listar_insumos()` — listar todos insumos (abas Estoque e Baixa).
- `ProducaoService(self.db).baixar_insumo(ins_id, qtd_str, motivo, loja_id=loja_id)` — registrar baixa de insumo.
- `self.db.listar_baixas_insumos(30, loja_id=loja_id)` — histórico de baixas (últimos 30 dias).
- `self.db.listar_fichas_tecnicas(loja_id=loja_id)` — listar fichas técnicas da loja.
- `self.db.get_ficha_tecnica_itens(ficha_id)` — obter itens de uma ficha técnica.
- `ProducaoService(self.db).remover_ficha(ficha_id)` — remover ficha técnica.
- `self.refresh_dashboard()` — chamado após baixa para atualizar dashboard principal.

## Casos-limite
- `df_insumos.empty` na aba Estoque: exibe label informativo.
- `df_ins_all.empty` na aba Baixa: `insumos_nomes = ["(nenhum)"]`, `insumos_map = {}`; seleção inválida resulta em `ins_id = None`.
- `row.get('unidade_medida')` ou `row.get('categoria')` ou `row.get('estoque_minimo')` ausentes/None: usa fallback `'un'`, sem categoria, `5` respectivamente.
- `e_qtd_baixa.get()` vazio ou não numérico: `ProducaoService.baixar_insumo` lança `ValueError` capturado.
- `combo_insumo.get()` não está em `insumos_map`: `ins_id = None` (service deve validar).
- Ficha técnica sem itens: abre messagebox informativa, não falha.
- `self.current_user` None: `loja_id = None` passado aos métodos de banco/service.

## Afirmações verificáveis
- `L6112` | `window = ctk.CTkToplevel(self)` | Janela modal filha da aplicação principal
- `L6120` | `tab_lista = tabview.add("Estoque de Insumos")` | Cria aba Estoque de Insumos no Tabview
- `L6121` | `tab_baixa = tabview.add("Baixa de Insumos")` | Cria aba Baixa de Insumos no Tabview
- `L6122` | `tab_fichas = tabview.add("Fichas Técnicas")` | Cria aba Fichas Técnicas no Tabview
- `L6128` | `df_insumos = self.db.listar_insumos()` | Busca lista de insumos do banco para popular aba Estoque
- `L6166` | `df_ins_all = self.db.listar_insumos()` | Busca insumos novamente para popular ComboBox da aba Baixa
- `L6192` | `msg = ProducaoService(self.db).baixar_insumo(ins_id, e_qtd_baixa.get(), e_motivo.get(), loja_id=loja_id)` | Chama service de baixa com id, quantidade, motivo e loja_id
- `L6216` | `df_b = self.db.listar_baixas_insumos(30, loja_id=loja_id)` | Busca histórico de baixas dos últimos 30 dias filtrado por loja
- `L6239` | `df_fichas = self.db.listar_fichas_tecnicas(loja_id=loja_id)` | Lista fichas técnicas da loja do usuário logado
- `L6270` | `ProducaoService(self.db).remover_ficha(ficha_id)` | Remove ficha técnica via service após confirmação do usuário
