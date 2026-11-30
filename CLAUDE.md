# CLAUDE.md — Estoke ao Cubo

Sistema de gestão/PDV para varejo, food service e serviços (desktop Windows).
**Responda sempre em português do Brasil. Comentários no código também em português.**

## Início de toda sessão (obrigatório)
- Fonte da verdade: o **notebook** (hostname VALENTE) + `origin`. O desktop não trabalha em `C:\dev` sem antes sincronizar.
- Primeiro comando: `git fetch origin` e conferir o HEAD da `feat/pywebview-v2` contra o hash do último relatório. Divergiu → pare e pergunte.
- Todo relatório começa com `Máquina: <notebook|desktop> · HEAD: <hash>`.
- O hook `reference-transaction` (instalar com `python tools/instalar_hooks.py`) bloqueia retrocesso ou exclusão da `feat/pywebview-v2`; liberar só com `ESTOKE_PERMITIR_RETROCESSO=1` e autorização do Brian.

## Stack
- **Desktop:** UI web PyWebView (`app_desktop.py` + `web/` + `bridge/`) é o padrão desde a F8a; o legado CustomTkinter (`main.py` + `views/`) só abre com `--ui=legacy`.
- **API local:** Flask (`api_server.py`), sessões thread-safe.
- **Banco:** SQLite criptografado (Fernet + DPAPI) em `database.py`; schema versionado em
  `migrations.py` (`LATEST_SCHEMA_VERSION`). Acesso protegido por `RLock`.
- **Regras de negócio:** `services/` (Python puro, **sem import de UI** — contratos AST nos testes).
- **Integrações:** Mercado Pago (PIX + Point TEF), Focus NFe (NFC-e mod. 65 via Outbox),
  impressora térmica/gaveta/balança, Gemini (`ai_module.py`), auto-update Ed25519 (`services/updater.py`).
- **Auto-update:** manifesto em `https://estoke-updates.pages.dev/version.json` e instaladores em
  `https://estoke-updates.pages.dev/releases/vX.Y.Z/` (Pages `estoke-updates`, proxy do bucket R2
  `estoke-trial-downloads`). O domínio `estokeaocubo.com.br` **não** está registrado: não usar.
- **Duas chaves Ed25519 separadas** em `services/updater.py`:
  - `DEFAULT_ED25519_PUBLIC_KEY_B64` (`D1csAK…`, desde a v4.6.1) valida **só o manifesto do auto-update**.
    A privada fica fora do repo (`C:\dev\_segredos\updater_private.pem`); nunca exibir nem commitar.
  - `DEFAULT_LICENSE_PUBLIC_KEY_B64` (`fO2QB…`) valida **tokens de licença**. Não trocar: as licenças
    já emitidas deixariam de valer.
- **Build:** PyInstaller (`EstokeAoCubo.spec`, `--onedir`) + Inno Setup (`EstokeSetup.iss`), edições Full/Trial.

## Estrutura
```
main.py            App CustomTkinter (ainda com regras de negócio a extrair) + --self-test (8.485 linhas)
database.py        Monolito de acesso a dados (SQLite + RLock) (6.833 linhas)
migrations.py      Migrações de schema
api_server.py      API REST Flask local (1.044 linhas, 41 rotas)
services/          Camada de domínio (alvo da extração F1b; Lote 7: estoque_service com kits/reposição,
                   producao_service, troca_service; Lote 8A: restaurante_service, cadastro_service)
views/             Telas já modularizadas (pdv_view, financeiro_view, admin_view...)
paths.py           Caminhos de dados/recursos (respeita ESTOKE_DATA_DIR) e get_web_path()
crash_handler.py   Hooks de exceção + diálogo de erro
printer.py, barcode_scanner.py, invoice_generator.py, label_generator.py, notifications.py
tests/             Suíte pytest (pytest.ini: testpaths = tests, pythonpath = .); tests/frente_{a,b,c}/ do Marco 4
bridge/            Ponte PyWebView v2: __init__.py (fachada EstokeBridge, teto 874 linhas) herda os mixins
                   fachada_{comum,catalogo,financeiro,operacao}.py; sub-pontes <=400 linhas e sem SQL
web/               SPA (CSP estrita: script-src/style-src 'self'); telas por ação em web/js/telas/registro.js,
                   páginas em web/js/pages/{catalogo,financeiro,operacao}/; preview em web/dev/ (fora do build)
tools/             harness_smoke.py (CDP; modos caixa, servico, pdv, telas, frentes), prova_exposicao_api.py,
                   prova_csp_boot.py, analisar_spec.py, manifesto_frentes.json, specs/ (paridade das 33 telas),
                   pedidos/ (pendências de database.py por frente), git-hooks/ + instalar_hooks.py
build_local.py     Pipeline único de build/release (APP_VERSION)
version_info.txt   Metadados PE da versão
```
Linhas e rotas conferidas em 25/11/2026 na `feat/pywebview-f1b`.
Repo de trabalho: `C:\dev\EstokeAoCubo`. Fora do repo (pasta antiga `G:\Meu Drive\100`, somente leitura): site Next.js (`app/`, `components/`, `dist_site/`),
geradores de nicho (`gerar_bancos_nichos.py`, `bancos_nichos/`), `projeto_trial/`, `auditoria/`.

## Comandos
Use o venv do projeto `C:\dev\EstokeAoCubo\.venv` (Python 3.14, `requirements.txt` + pytest).
**Nunca** rode nada contra os dados reais (`%LOCALAPPDATA%\EstokeAoCubo`): sempre `ESTOKE_DATA_DIR` isolado.

```powershell
$py = "C:\dev\EstokeAoCubo\.venv\Scripts\python.exe"
$env:PYTHONUTF8 = "0"

# Testes (baseline da F8a em 30/11/2026: 815 passam (1 skipped) / 1 falha preexistente em
# test_mercadopago_integration::test_01_carregamento_credenciais, que exige token real no .env)
$env:ESTOKE_DATA_DIR = (New-Item -ItemType Directory -Force "$env:TEMP\estoke_pytest").FullName
& $py -m pytest -q

# Self-test de boot (esperado: exit 0, selftest_report.json com "status": "ok")
$env:ESTOKE_DATA_DIR = (New-Item -ItemType Directory -Force "$env:TEMP\estoke_selftest").FullName
& $py main.py --self-test

# Portão da SPA v2 (Marco 4): replay da ponte real, smoke CDP e provas em runtime
& $py -m pytest -q tests/test_replay_payloads_pdv.py      # 10/10
& $py tools/harness_smoke.py --mode pdv                    # sem diff em tests/fixtures/
& $py tools/harness_smoke.py --mode frentes                # telas das 3 frentes, light/dark 1366x768
& $py tools/prova_exposicao_api.py                         # métodos dos mixins visíveis no WebView2
& $py tools/prova_csp_boot.py                              # boot real sem violação de CSP
& $py tools/analisar_spec.py                               # spec empacota bridge/ e telas, não tools/ nem web/dev

# Build/release (só quando pedido)
& $py build_local.py
```

## Regras de trabalho
1. **Um lote por vez.** Mapear (sem editar) → plano curto (arquivos/métodos com `arquivo:linha`,
   decisões do Brian, riscos) → **aguardar OK** → implementar → validar → commitar → relatório → **parar**.
2. **Arquivos autorizados:** só os aprovados no plano. Precisou de outro: pare e pergunte.
3. **Git:** um commit por lote, Conventional Commits em português (ex.: `fix(f1b-lote7): ...`).
   **Nunca** `push`, merge, rebase ou force sem pedido explícito. Sem `--no-verify`.
4. **Dinheiro:** `Decimal` ou inteiros em centavos; arredondar só na saída (`ROUND_HALF_UP`, 2 casas).
5. **Lojas:** toda consulta/gravação financeira ou de estoque respeita o `loja_id` da loja ativa.
6. **Refatoração não muda comportamento.** Mudança intencional: tabela `campo | antes | depois | motivo`.
   Proibido regenerar snapshot inteiro às cegas.
7. **Nenhuma chamada real** a TEF, SEFAZ/Focus NFe, Mercado Pago, impressora ou balança em testes
   e smoke tests. Use mock ou homologação.
8. **`services/` não importa UI.**
9. **Validação de todo lote:** `pytest` completo (baseline × pós), `main.py --self-test`, smoke test
   da UI em `ESTOKE_DATA_DIR` isolado, hash do commit.
10. **Trava anti-loop:** 2 falhas seguidas pelo mesmo erro → pare e explique a causa raiz.
11. Diffs enxutos. Melhorias fora do escopo: anotar no `implementation_plan.md`, não implementar.
12. Timeout de I/O em teste: rode o teste de novo isolado e informe; não mascare. O repo saiu do
    Google Drive (agora em `C:\dev`), mas o bundle de backup continua em `G:\Meu Drive\backup\`.

## Convenções de commit
- Formato: `tipo(escopo): descrição em português, minúscula, sem ponto final`.
- Tipos: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `ci`.
- Escopo por fase/lote: `f1a`, `f1b-loteN`, `f1b-loteNb-r1`, `hotfix-vX.Y.Z`.

## Branches
- `main` (= `origin/main`), `chore/checkpoint-v4.6.0`, `feat/pywebview-f1a`, `feat/pywebview-f1b` (**congelada** — todo novo desenvolvimento ocorre exclusivamente na `feat/pywebview-v2`), `feat/pywebview-v2` (worktree `C:\dev\EstokeAoCubo-v2`).
- `hotfix/v4.6.1` está no origin, com a tag `v4.6.1` → `1caccee`. Os 4 commits dela foram portados
  para a f1b via `cherry-pick -x`.
- `feat/pywebview-f1a` **não está no origin**.
- Release em produção: v4.6.1 (build da `hotfix/v4.6.1`, publicada em `estoke-updates.pages.dev`).

## Roadmap
O roadmap vivo e as anotações fora de escopo ficam em `implementation_plan.md` (na raiz do repo;
enquanto não existir aqui, a última versão está na pasta do agente anterior, em
`%USERPROFILE%\.gemini\antigravity\brain\7f1adfc0-...\implementation_plan.md`).
Ordem atual: hotfix v4.6.1 → higiene (venv, requirements, teste MP `live`, `__version__`;
lotes H1 e H2+H3 = migração v10) → F1b Lote 7 (estoque/kits/produção/trocas, concluído)
→ F1b Lote 8A (restaurante, cadastros, `fechar_comanda` atômico, spec `collect_submodules`, concluído)
→ F1b Lote 8B (migração v11 com `token_recibo` e `loja_id`, `/recibo`, auth MP, API)
→ isolamento por loja restante → F2 (ponte PyWebView) → F3 (UI em `web/`) → pré-release (Marco 5: Authenticode).

## Armadilhas conhecidas e decisões registradas
- Versão: a fonte única é `services/updater.py` (`APP_VERSION`); `database.__version__` importa de lá.
  Ao subir versão, ainda sincronizar `build_local.py`, `crash_handler.py`, `version_info.txt` e `EstokeSetup.iss`.
- Schema atual: `LATEST_SCHEMA_VERSION = 13`. Teste novo não fixa número de versão; use a constante.
- **Cutover (F8a):** `python main.py` sem flag abre a UI web (`launcher.py` decide; `--ui=web` é sinônimo);
  `python main.py --ui=legacy` abre o CustomTkinter; `--self-test` valida também o caminho web sem janela.
- **Instância única (F8a):** `instancia_unica.py` (mutex nomeado no Windows derivado de `ESTOKE_DATA_DIR`;
  arquivo `estoke.lock` fora do Windows). A 2ª abertura foca a janela "Estoke ao Cubo" e sai com 0.
- **Reabrir após restaurar backup (F8a, `reinicio.py`):** `config_backup_restaurar` agenda o reinício (só no app real,
  `reinicio.habilitar` em `app_desktop`): jobs, workers, `db.close`, libera o lock, `Popen` e fecha a janela.
  Testes nunca relançam processo (reinício desabilitado sem `habilitar`).
- **Loja no fiado e no histórico (F8a, v13):** `contas_receber.loja_id` e `historico.loja_id`; `db.current_loja_id`
  (sessão/troca de loja) alimenta `registrar_alteracao` e `registrar_fiado`. `clientes` segue global (L6).
- `servicos.data_conclusao` é gravada na 1ª entrada em status terminal e nunca é limpa (não há reabertura).
  DRE e comissões só contam OS terminal, pela data de conclusão.
- A UI (`views/`) ainda não passa `loja_id` para contas a pagar: conta nova vai para a loja padrão
  e a lista mostra todas as lojas.
- Lote 7: `registrar_baixa_insumo`, `adicionar_ficha_tecnica`, `remover_ficha_tecnica`,
  `registrar_producao` e `registrar_troca` rodam sob `_lock` com rollback e checam tudo antes de escrever.
  Estoque negativo continua bloqueado em baixa, produção e troca. `adicionar_kit` retorna o id.
- Lote 8A: `RestauranteService` e `CadastroService` criados; `fechar_comanda` valida tudo antes de escrever,
  roda com `rollback` em erro, calcula taxa 10%/totais em `Decimal` (`ROUND_HALF_UP`) e grava `loja_id`
  em `vendas` e `entradas` (explícito → caixa aberto → `_loja_padrao_id()`). `db.vender_kit` e `resumo_caixa`
  morto (`main.py`) removidos. `EstokeAoCubo.spec` usa `collect_submodules("services")`.
- **Lacuna fiscal pendente (Lote 8A / Lote 8C):** `fechar_comanda` grava linha em `vendas`, mas **não** emite NFC-e nem
  enfileira na Outbox fiscal — implementar no **Lote 8C** via outbox (sem HTTP sob lock).
- **Regra de estoque (`fechar_comanda` — Lote 8C):** não bloqueia fechamento; mantém `MAX(0, quantidade - ?)`,
  registra divergência em `historico` (`produto`, `estoque antes`, `vendida`, `faltante`) e cria tarefa única
  em `estabelecimento` (`Conferir estoque: <produto> — faltaram N un.`) na loja da comanda sem duplicar.
- **Flake de teste pendente:** `TclError .../msgs/pt.msg` em `tests/test_pdv_finalizar_venda.py` — investigar o isolamento
  do Tk nos testes (não marcar como skip).
- **Multi-loja pendente (`mesas.numero`):** `mesas.numero` com `UNIQUE` global conflita com multi-loja;
  corrigir exige rebuild da tabela para `UNIQUE(loja_id, numero)` numa migração futura.
- **Configuração fiscal global com multi-loja:** `config_nota` (CNPJ, CSC, token Focus) ainda é global (1 linha,
  sem `loja_id`) — afeta PDV e fechamento de comanda em operações multi-loja.
- **Taxa de serviço 10% na NFC-e (`"vOutro"`):** `config_nota.taxa_servico_nfce` aceita `"fora"` (padrão) ou
  `"vOutro"`. O modo `"vOutro"` aguarda confirmação do contador e é rejeitado com `ValueError` até ser implementado.
- **Paleta oficial única da SPA v2 (`web/styles/tokens.css`):**
  - Light: fundo `#F0F0F5` / sólido `#FFFFFF` / texto `#001D39` / acento `#0A4174`;
  - Dark: fundo `#12151C` / sólido `#1B202C` / texto `#F1F5F9` / acento `#5DADE2`–`#7BBDE8`.
  - A paleta `#060b16`/`#00d4ff` de rascunhos antigos está **descontinuada** (não usar em novas telas nem planos).
- **Reconciliação de TEF órfão (pendente):** se o TEF for aprovado e o app cair antes de gravar a venda, a cobrança fica sem venda; avaliar um diário de checkout persistido antes da gravação.
- **Ajustes aprovados do PDV para a parte 2 do Marco 3 (pendente):**
  - `pdv_iniciar_checkout()` → `checkout_id` de uso único, exigido por TEF e `finalizar`;
  - grant de desconto amarrado ao hash do carrinho e ao subtotal;
  - logout/fechamento bloqueado com TEF ativo até cancelar a intenção;
  - QR PIX em SVG gerado no Python (`qrcode`), inserido como markup;
  - scanner por câmera enviando frames reduzidos (≤ 4 fps) para `HardwareService.decodificar_frame`.
- **Decisões do Brian para próximos passos:**
  - **L9 (Lote 8B):** `transacao_id` tem apenas 48 bits; migração v11 adiciona `vendas.token_recibo`
    (`secrets.token_urlsafe(16)`), `/recibo/<token_recibo>` responde só por esse token (id numérico → 404),
    remove fallback falso de R$ 100,00; links antigos deixam de funcionar.
  - **L10 (Lote 8B):** `/loja` não é usada em produção; `/api/pagamento/pix` e `/cartao` exigirão `_require_auth()`,
    `Decimal`, parcelas 1–12 e rate limit; remover `/loja` e `index.html` de `api_server.py` e `EstokeAoCubo.spec`.
    `/scanner` só sai se comprovado sem uso.
  - **C (Authenticode):** adiado para o Marco 5.
  - **D (`estoke-updates-pages`):** pendente de versionamento em `deploy/pages/` (varredura de segredos, `.gitignore`,
    commit separado, sem deploy/push, nunca na conta Stiffweb `d95a010e...`).
- Dívidas anotadas para o Lote 8B (v11): `loja_id` em `mesas`, `comandas`, `vendedores`, `estabelecimento`,
  `kits`, `fichas_tecnicas`, `producao_diaria`, `baixa_insumos` e `trocas_devolucoes`; `POST /api/vendas` e
  `/api/caixa/abrir` passando `loja_id`.
- Dívidas fora de escopo: `kit_itens` liga o componente por `produto_nome` (renomear o produto quebra o kit).
- Arquivos sensíveis fora do Git: `.env` (credenciais MP/Focus), chaves privadas em `C:\dev\_segredos\`.
  Nunca commitar, nunca imprimir o conteúdo.
