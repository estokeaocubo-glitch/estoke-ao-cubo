<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 14 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:5538-6106

## Ações do usuário
- Abrir diálogo de relatórios (janela modal 1000x750, always-on-top)
- Navegar entre 5 abas: "Dashboard & IA", "Vendas", "Lucro & Ranking", "Fiados", "Histórico Completo"
- **Aba Dashboard & IA**:
  - Visualizar KPIs: Faturamento Hoje, Previsão Gastos (Próx. Mês), Lucro do Mês, Fiados Pendentes, Mês Atual vs Anterior
  - Visualizar Alertas de Estoque Baixo e Produtos com Validade Próxima (próximos 7 dias)
  - Gerar "Pacote Mensal do Contador (ZIP)": informar competência (AAAA-MM), escolher destino via `filedialog`, executar em thread com feedback visual (botão desabilitado, label de status, messagebox final)
- **Aba Vendas**:
  - Filtrar histórico por período: "Hoje", "Semana", "Mês", "Ano", "Todos" (ComboBox, default "Mês")
  - Visualizar Treeview com colunas: ID, Data, Produto, Qtd, Valor, Lucro, Pagamento, Cliente, Status
  - Cancelar venda selecionada: exige supervisor (senha + motivo obrigatório), estorno atômico via `db.cancelar_venda`, refresh dashboard
  - Visualizar resumo "Vendas por Forma de Pagamento (Mês)" carregado automaticamente
- **Ababa Lucro & Ranking**:
  - Visualizar cards de Lucro por período (Hoje, Semana, Mês, Ano) com faturamento
  - Visualizar Treeview "Top 10 Produtos Mais Vendidos (Mês)": Posição, Produto, Qtd, Faturamento, Lucro
  - Visualizar Treeview "Top 10 Lucro por Produto / Tamanho (Mês)": Posição, Produto, Tamanho, Qtd, Faturamento, Lucro
  - Visualizar Treeview "Curva ABC (Pareto) — Mês" com tags de cor por classe (A/B/C) e resumo lateral
  - Visualizar gráfico Matplotlib "Faturamento Diário (Últimos 30 dias)" com séries de Faturamento (área+linha) e Lucro (linha tracejada), suporte a tema dark
- **Aba Fiados / Contas a Receber**:
  - Visualizar total pendente
  - Filtrar por status: "Pendente", "Pago", "Todos" (default "Pendente")
  - Visualizar Treeview: ID, Cliente, Valor, Data Venda, Vencimento, Status
  - Quitar selecionado: confirmação, chamada `rel_svc.quitar_fiado(conta_id)`, reload
  - Cobrar via WhatsApp: seleciona conta, obtém telefone (cadastro ou `simpledialog`), gera cobrança PIX via `rel_svc.gerar_cobranca_fiado_pix` (sem Mercado Pago, sem enfileirar WhatsApp), envia via `_enviar_whatsapp_resiliente` com metadata, feedback via messagebox
- **Aba Histórico Completo**:
  - Filtrar por Tipo: "Tudo", "Venda", "Estoque", "Financeiro", "Sistema" (default "Tudo")
  - Filtrar por Período: "Histórico Completo", "Hoje", "Últimos 7 dias", "Últimos 30 dias" (default "Histórico Completo")
  - Visualizar Treeview: ID, Data/Hora, Ação, Detalhes
  - Aplicar Filtros (botão)
  - Exportar CSV: `filedialog.asksaveasfilename`, chama `rel_svc.exportar_historico_csv` com filtros atuais, messagebox sucesso

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão / Observação |
|------|------|-------------|---------------------|
| comp (competência ZIP) | string (AAAA-MM) | Não | `datetime.date.today().strftime("%Y-%m")` |
| destino_zip_path | string (caminho arquivo) | Sim (se gerar ZIP) | Escolhido via `filedialog.asksaveasfilename` |
| periodo_vendas | enum ["hoje","semana","mes","ano","todos"] | Não | "mes" (ComboBox default "Mês") |
| venda_id (cancelar) | int | Sim | Selecionado na Treeview |
| motivo_cancelamento | string | Sim (exigido por `_exigir_supervisor`) | Coletado no dialog de supervisor |
| supervisor_id | int | Sim (exigido por `_exigir_supervisor`) | Retornado por `_exigir_supervisor` |
| status_fiado | enum ["Pendente","Pago","Todos"] | Não | "Pendente" |
| conta_id (quitar/cobrar) | int | Sim | Selecionado na Treeview |
| telefone_whatsapp | string (DDD+numero) | Sim (para cobrar) | Do cadastro ou `simpledialog` |
| tipo_historico | enum ["Tudo","Venda","Estoque","Financeiro","Sistema"] | Não | "Tudo" |
| periodo_historico | enum ["Histórico Completo","Hoje","Últimos 7 dias","Últimos 30 dias"] | Não | "Histórico Completo" |
| filename_csv_export | string (caminho) | Sim (se exportar) | Escolhido via `filedialog.asksaveasfilename` |

## Validações e mensagens (texto exato das mensagens)
- "Selecione uma venda para cancelar." (warning)
- "Esta venda já está cancelada." (info)
- "Cancelar e estornar venda #{venda_id}" (título do dialog supervisor)
- "Aviso" / "Erro ao Cancelar" (titles messagebox cancelar)
- "Selecione uma conta para quitar." (warning)
- "Marcar conta #{conta_id} como paga?" (askyesno)
- "Conta quitada!" (info)
- "Selecione uma conta na lista para cobrar via WhatsApp." (warning)
- "Já Quitada" / "Esta conta já consta como paga." (info)
- "Telefone do Cliente" / "Cliente '{cli_nome}' não possui telefone cadastrado.\nDigite o WhatsApp com DDD (ex: 11999999999):" (simpledialog)
- "Erro WhatsApp" / str(exc) (warning, ValueError de `gerar_cobranca_fiado_pix`)
- "WhatsApp (Outbox)" / "Cobrança para {cli_nome} ({telefone}) adicionada à fila Outbox." (info)
- "Erro WhatsApp" / "Não foi possível enfileirar: {info_q}" (warning)
- "Pacote do Contador Gerado" / "Arquivo ZIP gerado com sucesso:\n{zip_path}\n\n• Competência: {mes_ano}\n• Vendas incluídas: {qtd_vendas}\n• Entradas: {qtd_entradas} | Gastos: {qtd_gastos}\n• XMLs NF-e anexados: {qtd_xmls}" (info)
- "Erro" / str(res_z) (showerror, falha ZIP)
- "Sucesso" / "Relatório exportado!" (info, exportar CSV)
- "Erro ao listar vendas: %s" (logger.warning)
- "Erro ranking: %s" (logger.warning)
- "Erro ranking lucro tamanho: %s" (logger.warning)
- "Erro curva ABC: %s" (logger.warning)
- "Erro gráfico temporal: %s" (logger.warning)
- "Erro ao listar fiados: %s" (logger.warning)
- "Erro filtro: %s" (logger.warning)

## Permissões
- **Cancelar Venda**: Exige supervisor autenticado (`_exigir_supervisor` com `exigir_senha_sempre=True`, `exigir_motivo=True`).
- **Quitar Fiado / Cobrar WhatsApp**: Sem verificação explícita de permissão no trecho (assume usuário logado com acesso à aba).
- **Gerar ZIP Contador / Exportar CSV / Visualizar Demais**: Acesso livre ao abrir o diálogo.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
- `RelatorioService(db, outbox_service).dados_dashboard()` → `dash` dict
- `RelatorioService.previsao_vendas(treinar=False)` → `prev_rep` dict
- `RelatorioService.gerar_pacote_contador(mes_ano=comp, destino_zip_path=dest)` → `(ok, res_dict)`
- `RelatorioService.listar_vendas_relatorio(per)` → lista de dicts (vendas)
- `db.cancelar_venda(venda_id, motivo=..., usuario_id=...)` → `(ok, msg)`
- `RelatorioService.vendas_por_forma_pagamento("mes")` → lista de dicts
- `RelatorioService.dados_lucro_e_ranking(dias_grafico=30, limite_top=10)` → `dados_lr` dict
- `RelatorioService.listar_fiados(status=...)` → `{"itens": [...]}`
- `RelatorioService.quitar_fiado(conta_id)` → None (exceção em erro)
- `RelatorioService.obter_telefone_cliente(cli_nome)` → string ou None
- `RelatorioService.gerar_cobranca_fiado_pix(conta_id=int, telefone=str, usar_mercadopago=False, enfileirar_whatsapp=False)` → dict `{telefone, mensagem, ...}`
- `self._enviar_whatsapp_resiliente(telefone, mensagem, metadata={"origem": "cobranca_fiado"})` → `(ok, info)`
- `RelatorioService.listar_historico(periodo=..., tipo=...)` → lista de dicts
- `RelatorioService.exportar_historico_csv(filename, periodo=..., tipo=...)` → None

## Casos-limite
- Janela fechada durante geração de ZIP em thread: `_done` checa `window.winfo_exists()` antes de atualizar UI.
- Competência ZIP vazia: usa mês atual (`or datetime.date.today().strftime("%Y-%m")`).
- Cancelar venda já cancelada: bloqueio com messagebox info.
- Supervisor cancela/fecha dialog: `_exigir_supervisor` retorna `ok_sup=False`, fluxo abortado.
- `db.cancelar_venda` retorna `ok=False`: messagebox erro, não refresh dashboard (mas recarrega vendas).
- Listagens de vendas/fiados/histórico: `try/except` loga warning e mantém UI vazia/parcial.
- Ranking/Curva ABC/Gráfico sem dados: labels "Sem dados..." em vez de Treeviews.
- Gráfico Matplotlib: ajusta cores para tema dark (`ctk.get_appearance_mode() == "Dark"`).
- Telefone não cadastrado no WhatsApp: `simpledialog` permite digitar; se vazio/cancelado, aborta.
- `gerar_cobranca_fiado_pix` levanta `ValueError`: capturado, messagebox warning, aborta.
- `_enviar_whatsapp_resiliente` falha: messagebox warning com detalhe.
- ComboBox período vendas mapeia "Mês" → "mes", "Ano" → "ano", etc.
- Treeview colunas com anchor condicional (center para ID/Qtd, w para demais).
- `pack_propagate(False)` em frames de altura fixa para Treeviews/gráficos.

## Afirmações verificáveis
- L5539 | `window = ctk.CTkToplevel(self)` | Cria janela modal filha da instância principal
- L5542 | `window.attributes("-topmost", True)` | Mantém janela de relatórios sempre no topo
- L5557 | `from services.relatorio_service import RelatorioService` | Importa service de relatórios usado em todas as abas
- L5563 | `dash = rel_svc.dados_dashboard()` | Carrega KPIs e alertas para Dashboard
- L5595 | `dest = filedialog.asksaveasfilename(` | Abre dialog nativo para escolher destino do ZIP
- L5608 | `ok_z, res_z = rel_svc.gerar_pacote_contador(mes_ano=comp, destino_zip_path=dest)` | Chama service para gerar ZIP do contador em thread
- L5736 | `periodo_map = {"Hoje": "hoje", "Semana": "semana", "Mês": "mes", "Ano": "ano", "Todos": "todos"}` | Mapeia labels do ComboBox para chaves do service
- L5761 | `ok_sup, sup_info = self._exigir_supervisor(` | Exige autenticação de supervisor com senha e motivo
- L5769 | `ok, msg = self.db.cancelar_venda(` | Estorna venda no banco com motivo e ID do supervisor
- L5971 | `res_f = rel_svc.listar_fiados(status=combo_fiado_status.get())` | Lista contas a receber filtrando por status do ComboBox
- L5989 | `rel_svc.quitar_fiado(conta_id)` | Marca conta como paga no service
- L6016 | `cobr = rel_svc.gerar_cobranca_fiado_pix(` | Gera payload de cobrança PIX para WhatsApp sem Mercado Pago
- L6087 | `for row in rel_svc.listar_historico(periodo=combo_periodo.get(), tipo=combo_tipo.get()):` | Aplica filtros de tipo e período no histórico
- L6097 | `rel_svc.exportar_historico_csv(` | Exporta dados filtrados para CSV via service
