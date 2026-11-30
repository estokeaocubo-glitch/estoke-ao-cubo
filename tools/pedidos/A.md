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

## 3. Arquivos gerados (PDF de compras, CSV do inventário, PNG de etiquetas/QR)

- **O quê:** a SPA não tem como abrir/salvar um arquivo que o Python gerou (só há `selecionar_arquivo`/`selecionar_pasta`, de entrada).
- **Proposta:** `salvar_arquivo_gerado(nome_gerado) -> {salvo_em}` em `bridge/fachada_comum.py` (diálogo "salvar como" + cópia da pasta temporária do `ESTOKE_DATA_DIR`) e `abrir_pasta(id)`.
- **Stub:** os services geram em `ESTOKE_DATA_DIR/catalogo_tmp/` e a ponte devolve só o nome.
