<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
- `main.py:8446-8473` (método `open_importar_nfe_xml`)
- `views/nfe_preview_view.py:18-277` (classe `NFePreviewDialog`)

## Ações do usuário
1. Abrir diálogo de seleção de arquivo para escolher um XML de NF-e (SEFAZ).
2. Visualizar prévia da NF-e em janela modal (`NFePreviewDialog`) com dados do cabeçalho (número, fornecedor, CNPJ, totais) e tabela de itens.
3. Selecionar um item na tabela (Treeview) para editar seu vínculo.
4. Escolher no ComboBox um produto do catálogo existente ou a opção "🆕 Criar Novo Produto".
5. Clicar em "Aplicar Vínculo ao Item" para registrar o mapeamento (atualiza a tabela mantendo a seleção).
6. Marcar ou desmarcar a opção "Lançar X duplicata(s) em Contas a Pagar" (Checkbox, padrão marcado).
7. Alterar o valor de "Margem padrão (%)" (Entry, padrão "35").
8. Clicar em "✅ Confirmar e Importar NF-e" para disparar a importação assíncrona.
9. Clicar em "Cancelar" para fechar a janela sem importar.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão / Origem |
|------|------|-------------|-----------------|
| `filepath` | string (caminho arquivo) | Sim (na abertura) | `filedialog.askopenfilename` |
| `dados_nfe` | dict | Sim (para dialog) | Retorno de `db.parse_nfe_xml` |
| `mapeamentos` | dict[int, int \| None] | Sim (interno) | `{index: matched_produto_id}` dos itens parseados |
| `catalogo_produtos` | list[dict] | Não | `dados_nfe.get("catalogo_produtos")` |
| `vinculo_selecionado` | string (label) | Sim (por item) | `"🆕 Criar Novo Produto"` |
| `margem_padrao` | float (porcentagem) | Não | `35` (→ 0.35) |
| `lancar_dups` | boolean | Não | `True` |
| `usuario_id` | int \| None | Não | `getattr(self.db, "current_user_id", None)` |

## Validações e mensagens (texto exato das mensagens)
- **Cancelamento de arquivo**: sem mensagem (retorno silencioso).
- **Erro no parse do XML**: `messagebox.showerror("Erro ao Analisar NF-e", str(dados_ou_erro), parent=self)`
- **Notificação de processamento**: `self.notifier.notify("NF-e XML", "Analisando itens do XML em segundo plano...", tipo="info", duracao=3000)` (exceções ignoradas).
- **Sem item selecionado para vínculo**: `messagebox.showwarning("Seleção", "Selecione um item na tabela primeiro.", parent=self)`
- **Margem inválida**: fallback silencioso para `0.35` (35%).
- **Sucesso na importação**: `messagebox.showinfo("Importação NF-e Concluída", msg, parent=self)` onde `msg` contém:
  ```
  ✅ NF-e #{numero_nfe ou 'S/N'} importada com sucesso!

  • Fornecedor: {fornecedor}
  • Produtos novos cadastrados: {produtos_criados}
  • Produtos vinculados/atualizados: {produtos_atualizados}
  • Contas a pagar lançadas: {contas_lancadas}
  • Valor total da nota: R$ {valor_total:.2f}
  ```
- **Erro na importação**: `messagebox.showerror("Erro ao Importar NF-e", str(resumo), parent=self)`

## Permissões
O código não implementa verificações de permissão (RBAC) explícitas. A execução depende de acesso ao método `open_importar_nfe_xml` e à instância `self.db`. O `usuario_id` é obtido dinamicamente de `self.db.current_user_id` (pode ser `None`) e passado para `aplicar_nfe` para auditoria.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. **`self.db.parse_nfe_xml(filepath, margem_padrao=0.35)`**  
   Chamado em *thread* secundária (`EstokeParseNFe`). Retorna tupla `(ok, dados_ou_erro)`. `dados_ou_erro` (quando `ok=True`) contém: `numero_nfe`, `fornecedor`, `itens` (lista com `index`, `c_ean`, `x_prod`, `qtd_int`, `v_un`, `match_type`, `matched_produto_id`), `duplicatas`, `valor_total`, `catalogo_produtos`.

2. **`self.db.aplicar_nfe(dados_nfe, mapeamentos=self.mapeamentos, margem_padrao=margem, lancar_conta_pagar=lancar_dups, usuario_id=usuario_id)`**  
   Chamado em *thread* secundária (`daemon=True`) ao confirmar. Retorna tupla `(ok, resumo)`. `resumo` (quando `ok=True`) contém: `numero_nfe`, `fornecedor`, `produtos_criados`, `produtos_atualizados`, `contas_lancadas`, `valor_total`.

## Casos-limite
- Usuário cancela o diálogo de arquivo → método retorna sem ação.
- Janela principal destruída antes de `_done` / `_worker` terminar → verificação `if not self.winfo_exists(): return` impede erro.
- XML malformado ou parse falha → exibe erro na messagebox, não abre prévia.
- Itens da NF-e sem `matched_produto_id` → status "⚠️ Novo", vínculo padrão "🆕 Criar Novo Produto".
- `catalogo_produtos` vazio ou ausente → ComboBox contém apenas "🆕 Criar Novo Produto".
- Seleção na Treeview perdida após `_popular_tabela` → código tenta restaurar via `selection_set(str(idx))` (exceções ignoradas).
- Valor de margem não numérico ou vazio → `ValueError` capturado, usa `0.35`.
- `current_user_id` não existe em `self.db` → `getattr` retorna `None`, passado para `aplicar_nfe`.
- `on_imported_callback` lança exceção → capturada e ignorada (`try/except pass`).
- Importação falha (`ok=False`) → botão reabilitado, erro exibido, janela permanece aberta.

## Afirmações verificáveis
- `L8460` | `ok, dados_ou_erro = self.db.parse_nfe_xml(filepath, margem_padrao=0.35)` | prova que o parse usa margem padrão 0.35 e roda em background
- `L8469` | `messagebox.showerror("Erro ao Analisar NF-e", str(dados_ou_erro), parent=self)` | prova o texto exato do título e conteúdo do erro de parse
- `L121` | `self.combo_vinculo.set("🆕 Criar Novo Produto")` | prova que o vínculo default do ComboBox é "Criar Novo Produto"
- `L138` | `self.var_lancar_dups = ctk.BooleanVar(value=True)` | prova que o checkbox de duplicatas inicia marcado (True)
- `L148` | `self.entry_margem.insert(0, "35")` | prova que a margem default no campo é "35" (string)
- `L226` | `self.mapeamentos[idx] = self._catalogo_labels.get(lbl, None)` | prova que o mapeamento do item recebe o produto_id do label selecionado ou None
- `L243` | `ok, resumo = self.db.aplicar_nfe(` | prova a chamada de persistência com dados_nfe, mapeamentos, margem, duplicatas e usuario_id
- `L273` | `messagebox.showerror("Erro ao Importar NF-e", str(resumo), parent=self)` | prova o texto exato do título e conteúdo do erro de importação
