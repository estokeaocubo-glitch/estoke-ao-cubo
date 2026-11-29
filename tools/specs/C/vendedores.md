<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:7038-7171

## Ações do usuário
- Abrir dialog "Vendedores / Funcionários" (modal topmost 850x600).
- Alternar entre abas "Equipe" e "Desempenho".
- Na aba Equipe:
  - Preencher Nome (texto livre), Entrada (HH:MM, default 08:00), Saída (HH:MM, default 18:00), Comissão % (numérico, default 0).
  - Clicar "Adicionar" para cadastrar vendedor.
  - Selecionar linha na Treeview e clicar "Desativar Selecionado" → confirmação "Desativar este vendedor?" → desativar.
  - Visualizar indicador "No turno agora: <nome>" se houver vendedor no turno atual da loja do usuário.
- Na aba Desempenho:
  - Visualizar cards de desempenho dos últimos 30 dias (vendedor, qtd vendas, faturamento, lucro, comissão calculada).
  - Ver mensagem "Nenhuma venda com vendedor identificado nos últimos 30 dias." se lista vazia.

## Campos (nome, tipo, obrigatório, padrão)
| nome | tipo | obrigatório | padrão |
|---|---|---|---|
| e_nome | string | sim | "" |
| e_h_ini | string (HH:MM) | não | "08:00" |
| e_h_fim | string (HH:MM) | não | "18:00" |
| e_comissao | string (numérico) | não | "0" |

## Validações e mensagens (texto exato das mensagens)
- `ValueError` lançada por `cad_svc.adicionar_vendedor` → `messagebox.showerror("Erro", str(err), parent=window)`.
- Confirmação remoção: `messagebox.askyesno("Confirmar", "Desativar este vendedor?", parent=window)`.
- Lista vazia desempenho: "Nenhuma venda com vendedor identificado nos últimos 30 dias.".

## Permissões
- Não há verificação de permissão explícita no trecho; dialog acessível a partir do contexto `self` (provavelmente usuário logado). `loja_vend` derivado de `self.current_user.get("loja_id")` filtra listagens e turno.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
- `CadastroService(self.db)` instanciado na linha 7041.
- `cad_svc.vendedor_no_turno(loja_id=loja_vend)` (linha 7096) → leitura turno atual.
- `cad_svc.listar_vendedores(loja_id=loja_vend)` (linhas 7104, 7152) → lista vendedores da loja.
- `cad_svc.adicionar_vendedor(e_nome.get(), h_ini, h_fim, e_comissao.get())` (linha 7116) → insere vendedor.
- `cad_svc.remover_vendedor(vid)` (linha 7129) → desativa vendedor por id.
- `cad_svc.vendas_por_vendedor(30)` (linha 7143) → agregado de vendas últimos 30 dias.

## Casos-limite
- Entrada/Saída vazios → defaults "08:00" / "18:00" aplicados no `_add` (linhas 7113-7114).
- Comissão vazia → default "0" inserido no widget (linha 7079), mas `_add` passa string bruta; serviço deve converter.
- Seleção vazia ao clicar "Desativar Selecionado" → retorna sem ação (linhas 7124-7126).
- `turno_atual` None → label não exibido.
- `perf_lista` vazio → label informativo, sem scrollable frame.
- `comissao_map` usa nome como chave; nomes duplicados sobrescrevem último.

## Afirmações verificáveis
- L7043 | window = ctk.CTkToplevel(self) | Cria janela modal filha da aplicação principal
- L7046 | window.attributes("-topmost", True) | Garante que o dialog permaneça acima das demais janelas
- L7051 | tab_lista = tabview.add("Equipe") | Cria aba "Equipe" no Tabview
- L7064 | e_nome = ctk.CTkEntry(fields_f, width=150, placeholder_text="Nome do vendedor") | Campo nome com placeholder e largura fixa
- L7068 | e_h_ini = ctk.CTkEntry(fields_f, width=60, placeholder_text="08:00") | Campo entrada com placeholder 08:00
- L7079 | e_comissao.insert(0, "0") | Define comissão padrão 0 no widget
- L7116 | cad_svc.adicionar_vendedor(e_nome.get(), h_ini, h_fim, e_comissao.get()) | Chama service para inserir vendedor com 4 argumentos
- L7129 | cad_svc.remover_vendedor(vid) | Chama service para desativar vendedor pelo id selecionado
