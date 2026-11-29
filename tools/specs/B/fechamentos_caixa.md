<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
`services/relatorio_caixa.py:1-224`

## Ações do usuário
- **Gerar relatório PDF de fechamento de caixa**: O usuário aciona a geração do PDF (provavelmente via botão "Imprimir" ou "Exportar PDF" na tela de fechamento). A ação recebe o dicionário `resultado` com os dados do caixa e um caminho de arquivo `filepath` para salvar o PDF.

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| id | string | Não | `''` |
| data_abertura | string (ISO com 'T') | Não | `''` |
| usuario_id | string/int | Não | `'1'` |
| loja_id | string/int | Não | `'1'` |
| total_vendas | float | Não | `0.0` |
| valor_abertura | float | Não | `0.0` |
| total_dinheiro | float | Não | `0.0` |
| total_pix | float | Não | `0.0` |
| total_cartao | float | Não | `0.0` |
| total_fiado | float | Não | `0.0` |
| total_sangrias | float | Não | `0.0` |
| esperado | float | Não | `0.0` |
| informado | float | Não | `0.0` |
| diferenca | float | Não | `0.0` |
| conciliacao_pix | dict | Não | `None` |
| conciliacao_pix.total_pix_pdv | float | Não | `0.0` |
| conciliacao_pix.total_pix_mp | float | Não | `0.0` |
| conciliacao_pix.diferenca_total | float | Não | `0.0` |
| conciliacao_pix.conciliados_exatos | list | Não | `[]` |
| conciliacao_pix.conciliados_aproximados | list | Não | `[]` |
| conciliacao_pix.vendas_sem_webhook | list | Não | `[]` |
| conciliacao_pix.webhooks_sem_venda | list | Não | `[]` |
| conciliacao_pix.divergencia_valor | list | Não | `[]` |
| conciliacao_pix.qtd_vendas_pix | int | Não | `0` |
| conciliacao_pix.qtd_pagamentos_mp | int | Não | `0` |
| observacao | string | Não | `''` |

## Validações e mensagens (texto exato das mensagens)
- **Mensagem de sucesso/ausência de divergências PIX** (linha 199):  
  `Nenhuma divergência detectada na conciliação PIX deste turno.`
- **Formatação de data/hora de geração** (linha 66):  
  `Gerado em: DD/MM/YYYY HH:MM:SS`
- **Formatação de data de abertura** (linha 73): primeiros 16 caracteres com `T` substituído por espaço.
- **Formatação de data de fechamento** (linha 74): `YYYY-MM-DD HH:MM` (hora atual no momento da geração).
- **Valores monetários**: sempre exibidos com duas casas decimais (`:.2f`).
- **Diferença PIX**: exibida com sinal (`+-.2f`).

## Permissões
Não identificado no código fornecido. O serviço não verifica permissões; assume que o chamador já tem autorização para gerar o relatório.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
**Nenhum**. O código apenas gera um arquivo PDF no sistema de arquivos (`filepath`). Não há chamadas a banco de dados, ORM ou serviços de persistência.

## Casos-limite
1. `resultado` sem chaves esperadas → usa padrões (strings vazias, zeros, listas vazias).
2. `conciliacao_pix` ausente ou não-dicionário → seção de conciliação PIX omitida totalmente.
3. `conciliacao_pix` presente mas chaves internas ausentes → usa `0.0`, `0`, `[]` via `.get()` com `or`.
4. `observacao` vazia ou ausente → apenas adiciona espaçador (15 ou 25 pts).
5. `data_abertura` em formato inesperado → fatia primeiros 16 chars e substitui `T` por espaço; pode gerar string truncada.
6. Listas de divergência PIX (`vendas_sem_webhook`, `webhooks_sem_venda`, `divergencia_valor`) vazias → exibe mensagem "Nenhuma divergência detectada...".
7. `diferenca` negativa → exibida com sinal de menos no resumo financeiro; na conciliação PIX usa `+-.2f` (sinal explícito).
8. `filepath` inválido/inexistente → `SimpleDocTemplate` lançará exceção de I/O (não tratada).

## Afirmações verificáveis
- `L8` | `def gerar_pdf_fechamento(resultado, filepath):` | Assinatura da função que gera o PDF recebendo dicionário de dados e caminho do arquivo.
- `L65` | `elements.append(Paragraph("Relatório de Fechamento de Caixa", title_style))` | Título fixo do relatório impresso no PDF.
- `L66` | `elements.append(Paragraph(f"Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", normal_style))` | Timestamp de geração no formato DD/MM/YYYY HH:MM:SS.
- `L71` | `[Paragraph("<b>ID do Caixa:</b>", normal_style), Paragraph(str(resultado.get('id', '')), normal_style),` | Campo ID do Caixa obtido do dicionário com fallback vazio.
- `L92` | `total_vendas = resultado.get('total_vendas', 0.0)` | Valor total de vendas default 0.0 se ausente.
- `L131` | `conc_pix = resultado.get("conciliacao_pix")` | Leitura opcional do bloco de conciliação PIX.
- `L199` | `elements.append(Paragraph("<i>Nenhuma divergência detectada na conciliação PIX deste turno.</i>", normal_style))` | Mensagem exata exibida quando não há divergências PIX.
- `L224` | `doc.build(elements)` | Geração efetiva do arquivo PDF a partir dos elementos construídos.
