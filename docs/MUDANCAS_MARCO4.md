# Mudanças de comportamento reportadas pelas frentes (para o relatório)

## Frente A
| campo | antes | depois | motivo |
|---|---|---|---|
| Fichas técnicas (insumos/produção) | gravadas com loja NULL (compartilhada) | gravam a loja da sessão | isolamento |
| Inventário, sessões e bipe | sem filtro de loja | filtrados pela loja da sessão | isolamento |
| Inventário, modo cego | só UI | servidor mascara saldo até revelar; revelar auditado; exportar/aplicar exigem revelar | JS não burla a cegueira |
| Inventário, aplicar ajuste | autorização de supervisor na UI | grant "inventario_ajuste" no servidor (gerente/admin isentos, motivo obrigatório) | padrão PDV/Caixa |
| Inventário, CSV | ; e utf-8-sig | igual + vírgula decimal + neutraliza = + - @ + nome gerado no servidor | injeção de fórmula, sobrescrita |
| Compras, janela | livre | só 30/60/90 | validação |
| Compras, sugestão | todas as lojas | só a loja (NULL = compartilhado) | isolamento |
| Compras, PDF | itens vindos da UI | recalculados no servidor | não confiar no cliente |
| Compras, envio | Outbox/WhatsApp | só texto + "Copiar texto" (pedido A4) | sem rede no bloco |
| Etiquetas, pasta | fixa em Documentos | escolhida pelo seletor (D4) | regra de arquivos |
| Etiquetas, cópias | sobrescrevia no mesmo segundo | N arquivos únicos; limites 50 cópias/200 produtos/500 etiquetas; PDF | perda e abuso |
| Etiquetas, produtos | todos | só da loja | isolamento |
| Importar CSV, coluna imagem | copiava arquivo do caminho no CSV | ignorada | não ler caminho de arquivo importado |
| Importar CSV, gravação | sem loja_id | loja da sessão; rejeita infinito/>1e9; máx. 10 MB | isolamento e saneamento |
| Importar NF-e, vínculo/gravação | qualquer loja | só a loja; uma transação | isolamento |
| Importar NF-e repetida | duplicava estoque | recusa pela chave de acesso | integridade |
| Importar NF-e, trial | sem limite | limite de 10 produtos | consistência |

## Frente B
| campo | antes | depois | motivo |
|---|---|---|---|
| Conta a pagar, pagar/cancelar | qualquer status | só Pendente e da loja da sessão | evitar gasto duplicado |
| Gasto | sem tipo | campo opcional Fixo/Variável (usado no DRE) | DRE |
| Limite de trial em saldo/gastos | check_trial_limits | não portado | (revisar) |

### Frente A, bloco D7
| campo | antes | depois | motivo |
|---|---|---|---|
| Imagens em lote, extensões | png/jpg/jpeg/gif/bmp/webp | png/jpg/jpeg/webp + checagem de cabeçalho | arquivo falso |
| Imagens em lote, produtos | todos | só da loja | isolamento |
| Imagens em lote, limites | nenhum | 500 arquivos, 10 MB cada | abuso |
| Imagens em lote, nome parcial | regex | substring literal | regex quebrava |
| Salvar QR | caminho livre | pasta por seletor, nome inédito | D4 |
| QR de produto de outra loja | sem checagem | "Produto não encontrado." | isolamento |

### Frente B, relatório e fechamentos
| campo | antes | depois | motivo |
|---|---|---|---|
| Previsão de gastos (KPI) | IA global treinada com gastos de todas as lojas | média mensal dos 3 últimos meses da loja | isolamento, sem treino/rede |
| Lucro, rankings, ABC, série 30 d, comparativo, formas de pagamento | sem loja_id | SQL no service com a loja (NULL = compartilhado) | isolamento |
| Fiados e histórico | globais | continuam globais, rotulados "Todas as lojas" (pedido B3) | tabelas sem loja_id |
| Exportar CSV | pandas, vírgula, caminho livre | ; + BOM, fórmula neutralizada, pasta pelo seletor | segurança |
| PDF do fechamento | observação crua no ReportLab | observação escapada | robustez |
| Listagens | sem limite | 500 linhas (200 fechamentos) com aviso | desempenho |
| Pacote do contador (ZIP) | todas as lojas | ainda todas as lojas (pedido B4) | depende de database.py |

## Frente C (mesas, comandas, cozinha, estabelecimento)
| campo | antes | depois | motivo |
|---|---|---|---|
| Mesas por criação | sem limite | máx. 100 | abuso |
| Mesa/comanda/tarefa de outra loja | sem checagem | "não encontrada" | isolamento |
| Preço do item da comanda | vinha da tela | lido do cadastro no servidor | cliente não define preço |
| Próximo status (comanda, cozinha, tarefa) | o JS enviava | calculado no servidor | status inválido |
| Fechar comanda | diálogo de pagamento | NOT_IMPLEMENTED com aviso (D5, Etapa 4) | depende do PDV |
| Área da mesa / prioridade da tarefa | texto livre | lista fixa validada no servidor | validação |
| Estabelecimento | só login | chave ver_config | grupo Sistema |

### Frente C (lojas/usuários, config, chat IA)
| campo | antes | depois | motivo |
|---|---|---|---|
| Gerente mexendo em usuário admin | permitido | PERMISSION_DENIED | escalada de privilégio |
| Trocar senha | 4+ caracteres | política de senha forte | política contornável |
| Desativar loja | sem trava | recusa a única ativa e a ativa da sessão | sistema sem loja |
| Credencial administrativa global | quem passasse no gate | só admin | gerente não troca o gate |
| Restaurar backup | fechava o app | confirmação dupla + aviso para reabrir (pedido C2) | janela não fecha daqui |
| Segredos da nota (token, CSC) | campo mascarado | só "configurado sim/não" + substituir | segredo nunca vai ao JS |
| Erro da IA | mensagem com a exceção | mensagem genérica; pergunta/chave fora do log | vazamento |
| Aba API Mobile da Config | existia | adiada (pedido C4: QR contém token) | segurança |

### F8a (cutover, instância única, loja no fiado/histórico, reinício)
| campo | antes | depois | motivo |
|---|---|---|---|
| Esquema do banco | v12 | v13: `loja_id` em `contas_receber` e `historico` (índices, backfill idempotente) | fiado e histórico por loja (pedido B3) |
| Fiado e histórico no RELATÓRIO | globais ("Todas as lojas") | filtrados pela loja da sessão; quitar/cobrar conta de outra loja = "Conta não encontrada." | isolamento entre lojas |
| `clientes` | global | continua global | decisão L6 |
| Backfill de `contas_receber` | sem loja | loja da venda quando a descrição traz "Venda PDV #id"; senão loja padrão | herdar a loja quando há vínculo |
| `python main.py` sem flag | abria o CustomTkinter | abre a UI web; `--ui=web` é sinônimo; `--ui=legacy` abre o CustomTkinter | cutover |
| `--self-test` | só o caminho legado | também valida launcher, app_desktop, bridge e web/index.html (sem janela), rc 0 | o padrão agora é a web |
| Segunda abertura do app | abria outra janela | mutex nomeado (Windows) ou arquivo de lock; foca a janela "Estoke ao Cubo" e sai com 0 | evitar dois processos no mesmo banco |
| Restaurar backup | só aviso "feche e abra" (pedido C2) | encerra em ordem (jobs, workers, db.close), libera o lock, relança e fecha a janela; SPA mostra "Reiniciando…" | reabrir sozinho |
| WhatsApp (cobrança de fiado e pedido de compras) | pedidos A4/B5 abertos | adiados para depois do beta (decisão do Brian, 30/11) | escopo do beta |
| TEF na comanda | pedido em aberto | adiado para depois do beta (item novo em C.md) | escopo do beta |
