<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:5067-5281

## Ações do usuário
1. Abre a tela de importação (modal/toplevel).
2. Visualiza instruções, campos obrigatórios/opcionais e modelo CSV comentado.
3. Clica em "📋 Copiar Modelo CSV" → copia o modelo para a área de transferência e exibe toast/info.
4. Clica em "Procurar Arquivo" → abre dialog nativo para selecionar `.csv` ou `.pdf`.
5. Sistema valida o arquivo selecionado (chama `db.preparar_e_validar_importacao`).
6. Visualiza resultado da validação: mapeamentos de colunas, inconsistências (linha, produto, erro), contadores (total, válidos) e prévia dos 5 primeiros registros se 100% válido.
7. Se houver itens válidos, botão "Confirmar Importação" fica habilitado (texto varia: "Importar apenas X válidos..." ou "Confirmar Importação de Y itens").
8. Clica no botão de confirmar importação.
9. Se em modo trial e contagem atual + itens a importar > 10 → exibe modal de limite trial e aborta.
10. Chama `db.importar_dataframe_produtos(df, linhas_com_erro, filepath)`.
11. Se sucesso: exibe messagebox "Sucesso", fecha o dialog e refresca dashboard.
12. Se erro: exibe messagebox "Erro" e mantém dialog aberto.

## Campos (nome, tipo, obrigatório, padrão)
| nome | tipo | obrigatório | padrão |
|---|---|---|---|
| arquivo (filepath) | string (caminho) | sim (para validação) | "Nenhum arquivo selecionado" |
| df | DataFrame (pandas) | sim (no confirmar) | None |
| validation_data | dict | sim (no confirmar) | None |
| linhas_com_erro | list[dict] | não (pode ser vazio) | val_data["linhas_com_erro"] |

## Validações e mensagens (texto exato das mensagens)
- "Modelo CSV copiado para a área de transferência!" (title: "Modelo Copiado")
- "Erro ao processar arquivo" (status title) + `val_data.get("mensagem", "Erro desconhecido.")` no log
- "Concluído com {len(erros)} inconsistência(s)" (status title)
- "Estes itens serão ignorados ou devem ser corrigidos:" (log)
- "Linha {err['linha']} | Produto: {err['produto']}\n   Erro: {err['erro']}\n\n" (log por erro)
- "Importar apenas {total_validos} válidos (desconsiderar erros)" (botão)
- "Nenhum item válido para importar" (botão desabilitado)
- "Arquivo 100% válido!" (status title)
- "Tudo certo! Todas as {total_linhas} linhas estão em formato correto." (log)
- "Primeiros 5 registros para importação:" (log)
- "• {r.get('nome')} | Preço: R$ {r.get('preco')} | Qtd: {r.get('quantidade')}" (log preview)
- "Confirmar Importação de {total_linhas} itens" (botão)
- Modal de limite trial via `self.show_trial_limit_modal(dialog)` (texto não está no trecho)
- "Sucesso" (title messagebox) + `msg` retornado do service
- "Erro" (title messagebox) + `msg` retornado do service

## Permissões
- Modo trial: limite de 10 produtos no total (contagem atual + itens a importar > 10 bloqueia).
- Sem outras verificações de role/permissão no trecho.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. `self.db.preparar_e_validar_importacao(filepath)` → retorna `(success: bool, val_data: dict, df: DataFrame)`.
   - `val_data` contém: `erros`, `total_linhas`, `total_validos`, `mapeamentos`, `linhas_com_erro`.
2. `self.db.is_trial_mode()` → bool.
3. `self.db.contar_produtos()` → int.
4. `self.db.importar_dataframe_produtos(df, linhas_com_erro, filepath)` → retorna `(ok: bool, msg: string)`.

## Casos-limite
- Usuário cancela seleção de arquivo → `filepath` vazio, função retorna sem alterar estado.
- Arquivo inválido/erro de leitura → `success=False`, exibe mensagem de erro do `val_data["mensagem"]`, botão continua desabilitado.
- Arquivo com erros mas `total_validos > 0` → botão habilitado para importar apenas válidos.
- Arquivo com erros e `total_validos == 0` → botão desabilitado com texto "Nenhum item válido para importar".
- Modo trial e limite excedido → modal trial, importação abortada, dialog permanece aberto.
- Falha na importação (`ok=False`) → messagebox erro, dialog permanece aberto (`dialog.lift()`).
- Sucesso na importação → messagebox sucesso, dialog destruído, `self.refresh_dashboard()` chamado.

## Afirmações verificáveis
- L5070 | `dialog = ctk.CTkToplevel(self)` | Cria janela modal filha da janela principal
- L5071 | `dialog.title("Importador de Produtos (CSV/PDF)")` | Define título exato da janela
- L5093 | `instrucoes = (` | Início do bloco de instruções exibido ao usuário
- L5123 | `def copiar_modelo():` | Função que copia modelo CSV para clipboard
- L5191 | `success, val_data, df = self.db.preparar_e_validar_importacao(filepath)` | Chama validação no banco e recebe tupla com DataFrame
- L5273 | `ok, msg = self.db.importar_dataframe_produtos(df, linhas_com_erro, filepath)` | Executa importação efetiva passando DataFrame e linhas com erro
- L5276 | `messagebox.showinfo("Sucesso", msg, parent=dialog)` | Exibe mensagem de sucesso com retorno do service
- L5278 | `self.refresh_dashboard()` | Atualiza dashboard após importação bem-sucedida
