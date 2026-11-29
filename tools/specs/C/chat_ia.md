<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 10 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:2742-2867

## Ações do usuário
- Abrir a janela de chat (modal/top-level) via `open_chat_ai`.
- Digitar texto no campo de entrada (placeholder "Digitar pergunta ou comando...").
- Pressionar Enter no campo de entrada para enviar.
- Clicar no botão "Enviar" para submeter a pergunta/comando.
- Clicar no botão "📷" para abrir diálogo de arquivo e anexar imagem (png, jpg, jpeg, bmp, gif, webp).
- Visualizar histórico de conversa com rolagem automática para o final.
- Ver indicador de status da imagem anexada (nome truncado a 20 chars).
- Receber resposta da IA assíncrona com indicador temporário "⏳ IA analisando...".
- Trigger automático de `refresh_dashboard` na janela principal se a resposta contiver "✅".

## Campos (nome, tipo, obrigatório, padrão)
| nome | tipo | obrigatório | padrão |
|------|------|-------------|--------|
| question | string (texto do entry) | sim | — |
| imagem_path | string (caminho absoluto) ou None | não | None |

## Validações e mensagens (texto exato das mensagens)
- Entrada vazia: nenhuma mensagem exibida; função `send_message` retorna silenciosamente (linha 2720-2721).
- Erro na chamada `self.ai.process_query`: mensagem `"❌ Erro ao consultar IA: {exc}"` inserida no histórico (linha 2836).
- Imagem anexada: linha `"📷 Imagem anexada: {nome_arq}\n"` inserida no histórico (linha 2804).
- Mensagem do usuário: linha `"Você: {question}\n⏳ IA analisando...\n"` inserida no histórico (linha 2823).
- Resposta da IA: linha `"IA: {answer}\n\n"` inserida no histórico (linha 2846).
- Texto inicial do histórico (boas-vindas e ajuda) conforme linhas 2764-2782.

## Permissões
- O código não verifica permissões/roles; assume que o usuário logado tem acesso ao chat e às operações disparadas pela IA (vendas, gastos, produtos, relatórios).

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
- `self.ai.process_query(question, imagem_path=imagem)` chamado em thread separada (linha 2834).
- Se a resposta contiver "✅", `self.refresh_dashboard()` é chamado na thread principal (linha 2850).
- Nenhum outro método de banco/service é invocado diretamente neste trecho.

## Casos-limite
- Janela fechada antes da resposta chegar: `_deliver` verifica `chat_window.winfo_exists()` e aborta (linha 2840-2841).
- Exceção ao agendar `_deliver` via `after`: capturada e ignorada (linha 2854-2857).
- Exceção dentro de `_deliver` (ex.: widget destruído): capturada e ignorada (linha 2851-2852).
- Múltiplos cliques rápidos em "Enviar": botão desabilitado durante processamento (linha 2826) e reabilitado ao final (linha 2848).
- Imagem anexada e nova mensagem enviada sem nova imagem: `_chat_img_path[0]` é limpo após captura (linha 2829).
- Nome do arquivo de imagem truncado a 20 caracteres no label de status (linha 2803).
- Remoção da linha temporária "⏳ IA analisando..." baseada em sufixo exato do conteúdo (linha 2844-2845).

## Afirmações verificáveis
- `L2743` | `chat_window = ctk.CTkToplevel(self)` | Prova que a janela é um Toplevel modal sobre a janela principal
- `L2746` | `chat_window.attributes("-topmost", True)` | Prova que a janela fica sempre acima das demais
- `L2762` | `chat_history = ctk.CTkTextbox(card_frame, width=560, height=500` | Prova que o histórico usa CTkTextbox com tamanho fixo inicial
- `L2789` | `_chat_img_path = [None]  # lista para mutabilidade em closure` | Prova que o caminho da imagem é guardado em lista mutável para closure
- `L2795` | `path = fd.askopenfilename(` | Prova que o anexo usa filedialog nativo do tkinter
- `L2819` | `question = entry.get().strip()` | Prova que a leitura da entrada remove espaços nas pontas
- `L2826` | `btn_send.configure(state="disabled", text="...")` | Prova que o botão é desabilitado e muda texto durante processamento
- `L2834` | `answer = self.ai.process_query(question, imagem_path=imagem)` | Prova que a IA recebe pergunta e caminho de imagem opcional
- `L2850` | `self.refresh_dashboard()` | Prova que o dashboard é atualizado quando a resposta contém "✅"
- `L2867` | `entry.bind("<Return>", lambda e: send_message())` | Prova que a tecla Enter dispara o envio da mensagem
