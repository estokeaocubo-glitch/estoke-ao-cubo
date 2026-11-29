<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 4 afirmações literais confirmadas, 4 não verificadas. -->
## Origem (arquivo:linhas)
- `main.py:8436-8439`
- `views/inventario_view.py:22-402`

## Ações do usuário
1. Abrir o diálogo de Inventário via `open_inventario_dialog`.
2. Selecionar uma sessão existente no `ComboBox` (carrega itens e status da sessão).
3. Criar nova sessão de contagem clicando em "➕ Nova Contagem".
4. Ler código de barras ou digitar entrada no campo "Leitura" (suporta `qtd*código`) e pressionar Enter ou clicar "Registrar".
5. Alternar checkbox "Somar leituras repetidas" (define `modo_somar` no registro).
6. Clicar em "📊 Revelar Divergências" para sair do modo cego e exibir quantidades do sistema, divergências e impacto financeiro.
7. Clicar em "📄 Exportar CSV" para baixar relatório completo (bloqueado no modo cego).
8. Clicar em "✅ Aplicar Ajuste no Estoque" para confirmar ajustes (exige autorização de supervisor com motivo; se no modo cego, força revelação e confirmação prévia).
9. Fechar o diálogo (grab/transient manejados no `build_ui`).

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão / Observação |
|------|------|-------------|---------------------|
| `combo_sessao` (seleção) | string (label mapeado em `_sessoes_map`) | Sim (para operar) | Primeira sessão carregada ou "Nenhuma sessão" |
| `entry_scan` | string (entrada livre) | Sim (para registrar bipe) | Placeholder: `"Bipe o código de barras ou digite ex: 5*7891234567895"` |
| `var_somar` | boolean | Não | `True` (checkbox "Somar leituras repetidas") |
| `sessao_atual_id` | int \| None | Sim (estado interno) | `None` |
| `modo_cego` | boolean | Sim (estado interno) | `True` (inicia cego; fica `False` se sessão concluída ou ao revelar) |
| `sessao_status` | string | Sim (estado interno) | `"aberto"` |
| `_sessoes_map` | dict[label, dict] | Sim (estado interno) | `{}` |
| `tree` (itens) | Treeview (colunas: codigo, produto, contada, sistema, divergencia, impacto, hora) | Não (visualização) | — |
| `lbl_resumo` | string | Não (visualização) | `"Itens contados: 0"` |
| `lbl_feedback` | string | Não (visualização) | `""` |
| `btn_aplicar` | button | Não (ação) | Estado `normal`/`disabled` conforme regras |
| `btn_revelar` | button | Não (ação) | Estado `normal`/`disabled` conforme regras |

## Validações e mensagens (texto exato das mensagens)
- **Erro ao criar sessão**: `messagebox.showerror("Erro", str(res), parent=self)` (linha 233)
- **Sem sessão selecionada ao registrar**: `messagebox.showwarning("Atenção", "Crie ou selecione uma sessão de inventário.", parent=self)` (linha 240)
- **Sessão encerrada ao registrar**: `messagebox.showwarning("Sessão Encerrada", "Inicie uma nova sessão para continuar contando.", parent=self)` (linha 243)
- **Feedback sucesso no bipe**: `lbl_feedback.configure(text=f"✓ {res['nome_produto'][:24]} -> Contado: {res['qtd_contada']:g}", text_color="#059669")` (linhas 258-261)
- **Feedback falha no bipe**: `lbl_feedback.configure(text=f"✗ {res}", text_color="#DC2626")` (linha 264)
- **Exportar em modo cego**: `messagebox.showinfo("Modo Cego", "Clique em 'Revelar Divergências' antes de exportar o relatório completo.", parent=self)` (linha 321)
- **Exportar vazio**: `messagebox.showwarning("Vazio", "Nenhum item contado para exportar.", parent=self)` (linha 325)
- **Exportado com sucesso**: `messagebox.showinfo("Exportado", f"Relatório salvo em:\n{path}", parent=self)` (linha 350)
- **Confirmação aplicar ajuste (após revelar)**: `messagebox.askyesno("Conferir Divergências", "As divergências foram reveladas na tabela. Deseja prosseguir e aplicar os ajustes no estoque agora?", parent=self)` (linhas 358-360)
- **Ajuste aplicado com sucesso**: `messagebox.showinfo("Inventário Aplicado", f"Ajuste concluído com sucesso! {res.get('itens_ajustados', 0)} item(ns) atualizado(s) no estoque.", parent=self)` (linhas 391-394)
- **Erro ao aplicar ajuste**: `messagebox.showerror("Erro", str(res), parent=self)` (linha 398)

## Permissões
- **Autorização de supervisor obrigatória** para "Aplicar Ajuste no Estoque" (`solicitar_autorizacao_supervisor` com `exigir_motivo=True`).
- Botões `btn_aplicar` e `btn_revelar` ficam `disabled` se `sessao_status != "aberto"`.
- `btn_revelar` fica `disabled` se `modo_cego == False` (já revelado).
- `btn_aplicar` fica `disabled` durante execução do worker (thread).
- Exportação CSV bloqueada (`showinfo`) se `modo_cego == True`.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. `self.db.listar_sessoes_inventario(limit=25)` — Linhas 180, 184, 203 (via `_carregar_sessoes`).
2. `self.db.criar_sessao_inventario(observacoes="Contagem automática inicial")` — Linha 182 (auto-criação na carga inicial).
3. `self.db.criar_sessao_inventario(observacoes="Nova contagem física")` — Linha 231 (botão Nova Contagem).
4. `self.db.registrar_contagem_inventario(self.sessao_atual_id, termo, qtd_contada=qtd, modo_somar=bool(self.var_somar.get()))` — Linhas 250-255 (registrar bipe).
5. `self.db.listar_itens_inventario(self.sessao_atual_id, ocultar_sistema=self.modo_cego)` — Linhas 278, 323 (atualizar tabela e exportar).
6. `self.db.aplicar_ajuste_inventario(self.sessao_atual_id, motivo=motivo, supervisor_id=sup_id, usuario_id=getattr(self.db, "current_user_id", None))` — Linhas 378-383 (worker thread de aplicar ajuste).

## Casos-limite
- Primeira abertura sem sessões: cria sessão automática ("Contagem automática inicial") e carrega.
- Troca de sessão para label inexistente no `_sessoes_map`: `_ao_trocar_sessao` retorna sem alterar estado.
- Entrada de leitura vazia: `_registrar_bipe` retorna silenciosamente.
- Parsing de `qtd*código` delegado a `parse_scan_input` (não mostrado, mas usado na linha 249).
- Sessão com status != "aberto": bloqueia registro de bipe e desabilita botões de ação.
- Modo cego (`ocultar_sistema=True`): tabela exibe "🔒 Cego" nas colunas Sistema, Divergência, Impacto; resumo oculta saldo do sistema.
- Exportação CSV usa delimitador `;` e encoding `utf-8-sig`; cabeçalho fixo: `["Codigo Barras", "Produto", "Qtd Sistema", "Qtd Contada", "Divergencia", "Impacto R$"]`.
- Aplicar ajuste em modo cego: força `_revelar_divergencias` e exige confirmação explícita via `askyesno`.
- Worker de ajuste roda em thread `daemon`; UI atualizada via `after(0, _done)` com checagem `winfo_exists`.
- `refresh_dashboard()` chamado no sucesso do ajuste (método da app pai).
- Foco retornado a `entry_scan` após cada bipe e na abertura (`after(150, ...)`).
- `transient` e `grab_set` com `try/except pass` para evitar falhas em ambientes sem suporte.

## Afirmações verificáveis
- `L27` | `super().__init__(app, title="Inventário Físico & Contagem Cega", geometry="980x640", topmost=True)` | Prova título, geometria e topmost do diálogo
- `L49` | `self.combo_sessao = ctk.CTkComboBox(header, values=["Nenhuma sessão"], width=290, state="readonly",` | Prova inicialização do combo somente-leitura com valor padrão  **(não verificado: trecho não encontrado nessa linha)**
- `L86` | `self.entry_scan = ctk.CTkEntry(scan_card, placeholder_text="Bipe o código de barras ou digite ex: 5*7891234567895",` | Prova placeholder exato do campo de leitura  **(não verificado: trecho não encontrado nessa linha)**
- `L120` | `cols = ("codigo", "produto", "contada", "sistema", "divergencia", "impacto", "hora")` | Prova colunas exatas da Treeview
- `L180` | `sessoes = self.db.listar_sessoes_inventario(limit=25)` | Prova chamada de listagem de sessões com limite 25
- `L250` | `ok, res = self.db.registrar_contagem_inventario(self.sessao_atual_id, termo, qtd_contada=qtd, modo_somar=bool(self.var_somar.get()))` | Prova assinatura do registro de contagem com modo_somar  **(não verificado: trecho não encontrado nessa linha)**
- `L278` | `itens = self.db.listar_itens_inventario(self.sessao_atual_id, ocultar_sistema=self.modo_cego)` | Prova que listagem de itens respeita modo cego
- `L378` | `ok, res = self.db.aplicar_ajuste_inventario(self.sessao_atual_id, motivo=motivo, supervisor_id=sup_id, usuario_id=getattr(self.db, "current_user_id", None))` | Prova aplicação de ajuste com supervisor e usuário logado  **(não verificado: trecho não encontrado nessa linha)**
