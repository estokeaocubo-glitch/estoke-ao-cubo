# Checklist de teste em máquina limpa (5.0.0)

Para o Brian, em um desktop ou PC de loja sem o app. O notebook de desenvolvimento é Windows Home (sem
Sandbox): use uma máquina real ou uma VM. Use o instalador **Full** (`EstokeAoCubo_Setup_v5.0.0.exe`) e depois
repita só os passos 1, 2 e 4 com o **Trial**. Anote data, máquina, versão do Windows e, em cada passo, o resultado.

Máquina: ______________  Windows: ______________  Data: ____/____/______  Testador: ______________

| # | Passo | Resultado esperado | OK? | Anotações |
|---|---|---|---|---|
| 1 | **Instalar sem WebView2.** Em máquina sem o Runtime (Windows 10 antigo ou Runtime removido), execute o instalador como administrador. | Aparece o aviso de que o WebView2 será instalado e precisa de internet; o instalador roda o bootstrapper e conclui sem erro. (Se o bootstrapper não foi embutido, anote: o app não abre.) Atalho no Menu Iniciar. | ☐ | |
| 2 | **Primeiro acesso.** Abra o app pelo atalho. | Janela "Estoke ao Cubo" abre em até ~15 s, sem tela branca nem erro. A tela de primeiro acesso pede a criação do administrador; depois disso o login entra no PDV/Dashboard. | ☐ | |
| 3 | **Migração de banco 4.6.1.** Feche o app. Na pasta `%LOCALAPPDATA%\EstokeAoCubo`, coloque uma cópia de um banco da 4.6.1 (`estoque.db.enc` + `.db_key`, de uma loja de teste, nunca o de produção). Abra o app. | Abre e entra normalmente com os dados antigos (produtos, clientes, vendas). Surge `backups\pre_migracao_v12_<data>.db.enc` na pasta de dados. Fiados e histórico aparecem na loja correta. | ☐ | Nome do backup: |
| 4 | **Venda.** No PDV: bipe/adicione um produto, finalize em dinheiro e depois em Pix/cartão. | Venda concluída, estoque baixa, recibo/cupom conforme a configuração, venda aparece no relatório e no Dashboard. | ☐ | |
| 5 | **NFC-e (mock/homologação).** Em Configurações, ative o ambiente de homologação (ou mock) e emita uma NFC-e de teste. | Nota autorizada (ou resposta mock) com chave de acesso; erro de SEFAZ aparece em mensagem clara, sem travar. Nenhum segredo (token/CSC) aparece em tela. | ☐ | |
| 6 | **Restaurar backup com reinício.** Faça uma venda de teste, gere um backup pelo menu Backup, faça outra venda, depois restaure o backup. | Pede confirmação dupla; a tela mostra "Reiniciando…", o app fecha e reabre sozinho. A venda feita depois do backup não existe mais. Sem janela duplicada. | ☐ | |
| 7 | **Segunda abertura (instância única).** Com o app aberto, abra o atalho de novo. | Nenhuma segunda janela; a janela existente vem para a frente. O Gerenciador de Tarefas mostra um só `EstokeAoCubo.exe` (mais os filhos msedgewebview2). | ☐ | |
| 8 | **Desinstalar.** Configurações > Aplicativos > Estoke Ao Cubo > Desinstalar (app fechado). | Desinstala sem erro; a pasta de instalação some; `%LOCALAPPDATA%\EstokeAoCubo` (dados e backups) permanece. Regra de firewall removida, se havia sido criada. | ☐ | |
| 9 | **Reinstalar por cima (opcional).** Instale o Trial sobre o Full (mesmo AppId). | Substitui sem duplicar a entrada no Painel de Controle; dados preservados. | ☐ | |

## Se algo falhar

- Anote o texto exato do erro e guarde os arquivos de log/crash de `%LOCALAPPDATA%\EstokeAoCubo`.
- Para voltar à 4.6.1 com o banco antigo, siga `docs/ROLLBACK.md`.
- Não teste com banco de produção sem antes copiar a pasta `%LOCALAPPDATA%\EstokeAoCubo` para outro lugar.

Conclusão: ☐ Aprovado  ☐ Reprovado   Iniciais: ________
