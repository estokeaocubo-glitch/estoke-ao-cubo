# Pedidos da Frente A para o integrador

Métodos novos em `database.py`, migrações ou mudanças em arquivos congelados. Um item por pedido: o quê, por quê, assinatura proposta e o stub usado enquanto isso.

## 1. [ATENDIDO pelo integrador] `tests/test_bridge_contrato.py`: matriz de métodos protegidos não admite métodos de mixin

- **O quê:** o teste exige `set(chamadas) == {métodos com _bridge_access == "protegido"}` na fachada inteira. Qualquer método de mixin com `@requer_permissao(chave)` quebra a asserção (vale para as frentes B e C também).
- **Por quê:** a instrução da frente manda usar `@requer_permissao`, mas o portão exige `test_bridge_contrato.py` verde e o arquivo não pertence a nenhuma frente.
- **Stub usado:** `bridge/fachada_catalogo.py` define `_chave(chave)`, que compõe `@requer_login` + checagem `AuthService.tem_permissao` (mesmo `PERMISSION_DENIED`) + `@safe_call`. Os métodos ficam `_bridge_access == "autenticado"`, passam em `test_fachada_mixins.py`, e `tests/frente_a/*` cobrem sem login e perfil sem chave.
- **Proposta:** o integrador (a) troca a asserção por `chamadas <= protegidos` (ou exclui os métodos de mixin) e (b) migra `_chave` para `@requer_permissao` (troca mecânica).

## 2. [ATENDIDO pelo integrador] Menu do preview (`web/dev/mock-bridge.js`) sem os botões das telas da Frente A

- **O quê:** `menuParaPerfil()` só tem KITS, INVENTÁRIO, COMPRAS e ETIQUETAS na sidebar e usa `acao` = slug do texto (ex.: `kits`), não a `acao` real (`kit_manager`). Não há REPOSIÇÃO, TROCAS, INSUMOS, PRODUÇÃO, CATEGORIAS, FORNECEDORES.
- **Stub usado:** `web/js/pages/catalogo/index.js` registra também apelidos para o preview (`kits`, `inventario`, `compras`, `etiquetas`); o smoke monta as demais telas pelo registro (`montarTela`), o mesmo caminho do `main.js`.
- **Proposta:** `acao` do mock igual a `BOTAO_ACAO_MAP` e itens dos nichos no menu do mock.

## 3. [RESOLVIDO na frente com selecionar_pasta] Arquivos gerados (PDF de compras, CSV do inventário, PNG/PDF de etiquetas)

- **Como ficou:** o JS pede a pasta com `selecionar_pasta()` ({id, nome}) e chama o método da frente com o id; o Python resolve com `_arquivos().resolver(id, "pasta")`, grava lá (nome inédito, nunca sobrescreve) e devolve só o nome do arquivo. Caminho cru é recusado (PERMISSION_DENIED).
- **Ainda pendente (opcional, `bridge/fachada_comum.py`):** `abrir_pasta(id)` para o botão "Abrir pasta" depois de gerar (o legado fazia `os.startfile` nas etiquetas). Hoje a tela só mostra o nome do arquivo.

## 4. Envio do pedido de compras por WhatsApp (Outbox)
- **WhatsApp: adiado para depois do beta (decisão do Brian, 30/11).**

- **O quê:** no legado, "Enviar Pedido WhatsApp (Fornecedor)" agrupava itens por fornecedor e chamava `outbox_service.enfileirar("whatsapp", {"telefone", "mensagem", "metadata": {"origem": "sugestao_compras", "fornecedor"}})`.
- **Por quê não foi feito:** depende do canal WhatsApp/rede (fora do escopo e sem handler registrado no wiring da ponte); a regra do bloco era gerar só o texto.
- **Stub usado:** `compras_pedidos` devolve, por fornecedor, `texto`, `fornecedor_telefone` e `tem_telefone`; a tela mostra o texto e oferece "Copiar texto".
- **Proposta:** o integrador liga um handler `whatsapp` na Outbox e a Frente A passa a chamar `OutboxService.enfileirar` em `ComprasService.pedidos_da_loja` (grupos com telefone), mantendo o texto para os sem telefone.

## 5. Importação: `parse_nfe_xml` / `aplicar_nfe` / `importar_dataframe_produtos` não respeitam a loja

- **O quê:** os três métodos de `database.py` consultam e gravam produtos sem `loja_id` (vínculo por EAN/nome em qualquer loja; `INSERT` sem `loja_id`; fornecedor e conta a pagar sem a loja da sessão; `importar_dataframe_produtos` ainda copia arquivo por caminho escrito na coluna `imagem` do CSV).
- **Stub usado:** `services/importacao_service.py` reusa só os métodos puros de leitura (`preparar_e_validar_importacao`, `parse_nfe_xml`) e faz a gravação em transação própria com a loja da sessão.
- **Proposta:** quando o integrador congelar `database.py`, aposentar os três métodos legados (ou aceitar `loja_id`) e apontar o `main.py` legado para o service.

## 6. Inventário: `listar_sessoes_inventario` e `registrar_contagem_inventario` ignoram a loja

- **O quê:** `listar_sessoes_inventario` não filtra por `inventarios.loja_id` e `registrar_contagem_inventario` resolve o produto por código/nome em qualquer loja.
- **Stub usado:** `services/inventario_service.py` faz as duas consultas com a loja da sessão (SQL sob `db._lock`); `criar_sessao_inventario` e `aplicar_ajuste_inventario` continuam sendo os do banco.
- **Proposta:** adicionar `loja_id` opcional nesses dois métodos e trocar o SQL do service por chamadas a eles.

## 7. `Database.importar_imagem_avulsa` não serve para o lote de imagens (sem loja e com colisão de nome)

- **O quê:** o método do legado nomeia o destino com `timestamp` em segundos (duas imagens do mesmo produto na mesma pasta/segundo se sobrescrevem), aceita `.gif`/`.bmp` e não conhece a loja; o lote do legado também fazia `UPDATE produtos` sem filtrar loja e a associação parcial usava regex (`str.contains`) sobre o texto do nome do arquivo.
- **Stub usado:** `ProdutoService.imagens_lote_*` associa só produtos da loja da sessão (substring literal), valida cabeçalho PNG/JPEG/WEBP, limita 500 arquivos de até 10 MB, copia com `copiar_imagem` (nome com microssegundos) e faz o `UPDATE` em uma transação, desfazendo as cópias se falhar.
- **Proposta:** quando o integrador congelar `database.py`, aposentar `importar_imagem_avulsa` (ou aceitar `loja_id` e nome único) e apontar o `main.py` legado para o service.
