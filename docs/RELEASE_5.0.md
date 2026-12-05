# Estoke ao Cubo 5.0.0: notas de versão e roteiro de publicação

## Resumo da versão

A 5.0 troca a interface (CustomTkinter) por uma UI web (pywebview + WebView2) servida por uma ponte local
restrita, e fecha o isolamento por loja. Detalhes por campo em `docs/MUDANCAS_MARCO4.md`.

**Marco 4 (telas migradas e endurecidas)**
- Inventário: modo cego aplicado no servidor, revelar auditado, ajuste com autorização de supervisor, CSV com
  neutralização de fórmula.
- Compras (janela 30/60/90, PDF recalculado no servidor), Etiquetas (pasta pelo seletor, limites), Importar
  CSV/NF-e (loja da sessão, recusa de NF-e repetida, limites de tamanho), Imagens em lote e QR (cabeçalho
  validado, pasta pelo seletor).
- Contas a pagar, gastos (tipo Fixo/Variável), relatório, DRE e fechamentos filtrados pela loja; exportações
  seguras (`;` + BOM); listagens limitadas.
- Mesas, comandas, cozinha e estabelecimento: preço e próximo status calculados no servidor, isolamento por loja.
- Lojas/usuários, configurações e chat IA: política de senha forte, gerente não eleva admin, não desativa a
  única loja ativa, segredos da nota nunca vão ao JS, erro da IA genérico.

**F8a (cutover)**
- Banco passa para o esquema v13 (`loja_id` em `contas_receber` e `historico`); fiado e histórico por loja.
- `python main.py` abre a UI web por padrão (`--ui=legacy` abre a antiga); `--self-test` valida a UI web.
- Instância única (mutex/lock) e reinício automático depois de restaurar backup.
- WhatsApp (cobrança e pedido de compras) e TEF na comanda ficam para depois do beta.

**F8b (empacotamento)**
- Backup cifrado do banco antes de migrar o schema (`backups\pre_migracao_v<origem>_<data>.db.enc`) e
  `docs/ROLLBACK.md`.
- Instância única usa a pasta de dados resolvida (realpath + caixa).
- Pacote `--onedir` sem `web\dev` e sem `tools\`; CSP fechada (sem `unsafe-inline` nem `unsafe-eval`).
- Instalador verifica o WebView2 Runtime e o instala se faltar.
- Versão 5.0.0 em `services/updater.py`, `crash_handler.py`, `build_local.py`, `version_info.txt`, `EstokeSetup.iss`.

**F8c (release estrita, VC++ correto, canal beta)**
- Build distingue `--mode release` (exige todos os insumos) de `--mode dev` (padrão; marca instalador como
  "DEV - NAO DISTRIBUIR" e permite insumos ausentes).
- Auditoria de DLLs (`tools/auditar_dlls.py`) mapeia imports de runtime C/C++; pyzbar exige VC++ 2013
  (`msvcr120.dll`), agora empacotado como app-local (DLLs copiadas para `{app}` pelo ISS).
- Canal de update: `canal_update` no `config.json` (`"estavel"` padrão ou `"beta"`); clientes estáveis nunca
  veem manifestos beta e vice-versa. A 5.0.0 será publicada SÓ no canal beta inicialmente.

**F8c-r (fechamento: binários fora do git, insumos externos, VC++ app-local)**
- Binários de terceiros removidos do git; `.gitignore` bloqueia `*.exe`, `*.msi`, `*.dll` em `build_assets/` e `redist/`.
- Insumos movidos para `C:\dev\EstokeAoCubo-builds\insumos\` (fora do repo); caminho configurável via `ESTOKE_INSUMOS_DIR`.
- VC++ 2013 agora é app-local: `msvcr120.dll` e `msvcp120.dll` copiadas para `{app}`; função `NeedsVC2013()` removida do ISS.

### Tabela de insumos ativos (F8c-r)

| Arquivo | Origem | SHA-256 | Assinatura Authenticode |
|---|---|---|---|
| `MicrosoftEdgeWebview2Setup.exe` | `C:/dev/insumos_build/` | `10fd2720374297d03886c70bb3ef26dcdf985d55b30ef885da05233037fa0375` | Valid, CN=Microsoft Corporation |
| `vc_redist.x64.exe` | `C:/dev/insumos_build/` | `cc0ff0eb1dc3f5188ae6300faef32bf5beeba4bdd6e8e445a9184072096b713b` | Valid, CN=Microsoft Corporation |
| `msvcr120.dll` | `C:\Windows\System32` | `753ac30c30aae62415cc225e3d057b8b6254afe280696e0a43f1a7c3132632a6` | Valid, CN=Microsoft Corporation |
| `msvcp120.dll` | `C:\Windows\System32` | `3b92e964404e3f94531e7d7c4c7419561d9eca6accd98dc3979c9e3596db444c` | Valid, CN=Microsoft Corporation |

## Pendências antes de publicar

1. **Bootstrapper do WebView2 (pendência do Brian).** Os instaladores de teste foram gerados sem ele, porque
   nada pode ser baixado nesta etapa. Baixe o "Evergreen Bootstrapper" oficial
   (https://go.microsoft.com/fwlink/p/?LinkId=2124703), salve como `redist\MicrosoftEdgeWebview2Setup.exe` na
   raiz do repositório e recompile os instaladores (comando 1 abaixo). O `.iss` usa `skipifsourcedoesntexist`:
   sem o arquivo o instalador sai normalmente, mas em máquina sem WebView2 o app não abre (Windows 11 e
   Windows 10 atualizado já trazem o Runtime).
2. `build_assets\vc_redist.x64.exe` também não está no repositório (mesmo tratamento; o VC++ só é instalado se o
   arquivo existir).
3. Os instaladores de teste NÃO estão assinados (Authenticode). O SmartScreen vai alertar. Assine antes de
   distribuir, se houver certificado.
4. Rode `docs/TESTE_MAQUINA_LIMPA.md` numa máquina limpa antes de publicar.

## Comandos que o BRIAN roda (nada disto foi executado pelo assistente)

### 1. Recompilar os instaladores (depois de colocar o bootstrapper)

```powershell
cd C:\dev\EstokeAoCubo-v2
$iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
& $iscc /DMyAppVersion=5.0.0 /DMyAppEdition=full  /DMyDistSource=C:\dev\EstokeAoCubo-builds\5.0.0\full\EstokeAoCubo        EstokeSetup.iss
& $iscc /DMyAppVersion=5.0.0 /DMyAppEdition=trial /DMyDistSource=C:\dev\EstokeAoCubo-builds\5.0.0\trial\EstokeAoCubo_Trial EstokeSetup.iss
# saída em release\EstokeAoCubo_Setup_v5.0.0.exe e release\EstokeAoCubo_Trial_Setup_v5.0.0.exe
```

### 2. Assinar o pacote de update (manifesto Ed25519)

O app só aceita o `version.json` se a assinatura Ed25519 bater com a chave pública embutida em
`services/updater.py` (`verify_manifest_signature`). O manifesto é montado e assinado por
`build_signed_release_manifest` (o mesmo que `generate_release_manifest` do `build_local.py` chama): cada
edição (full/trial) leva o seu SHA-256, tamanho e assinatura, e o manifesto principal é assinado de novo.
A chave privada fica fora do repositório: use o seu caminho no lugar de `<CAMINHO_DA_CHAVE_PRIVADA>`
(arquivo com a chave privada em base64).

```powershell
cd C:\dev\EstokeAoCubo-v2
$env:ESTOKE_RELEASE_PRIVKEY_B64 = (Get-Content -Raw "<CAMINHO_DA_CHAVE_PRIVADA>").Trim()
$env:ESTOKE_RELEASE_BASE_URL = "https://estoke-updates.pages.dev/releases"   # base pública dos instaladores
C:\dev\EstokeAoCubo\.venv\Scripts\python.exe -c "import build_local as b, pathlib; b.generate_release_manifest(pathlib.Path('.'), '5.0.0')"
Remove-Item Env:ESTOKE_RELEASE_PRIVKEY_B64
# gera release\version.json (assinado) e release\ed25519_public_key.txt
```

Confira que `release\ed25519_public_key.txt` é igual à chave pública do `services/updater.py`; se for
diferente, os clientes vão recusar o update. A URL de cada instalador no manifesto é
`<BASE_URL>/v5.0.0/<arquivo>`: os instaladores precisam estar nesse endereço.

### 3. Conferir a conta antes de qualquer deploy

> **ATENÇÃO: rode `wrangler whoami` e confirme o `account_id` antes de qualquer upload ou deploy.
> NUNCA publique na conta Stiffweb (`d95a010e...`). Se o `account_id` não for o da conta do Estoke, pare.**

```powershell
wrangler whoami
```

### 4. Subir os instaladores ao R2

```powershell
# <BUCKET_R2> = bucket que serve a base de downloads (confirme no painel da conta correta)
wrangler r2 object put "<BUCKET_R2>/releases/v5.0.0/EstokeAoCubo_Setup_v5.0.0.exe"       --file release\EstokeAoCubo_Setup_v5.0.0.exe       --remote
wrangler r2 object put "<BUCKET_R2>/releases/v5.0.0/EstokeAoCubo_Trial_Setup_v5.0.0.exe" --file release\EstokeAoCubo_Trial_Setup_v5.0.0.exe --remote
```

### 5. Publicar o manifesto no Pages (por último)

Publique o `version.json` só depois de confirmar que os instaladores baixam pela URL do manifesto: é ele
que dispara o auto-update dos clientes.

```powershell
# <PASTA_PAGES> = pasta com o version.json assinado na raiz (e o que mais o site já serve)
wrangler pages deploy <PASTA_PAGES> --project-name estoke-updates
```

Depois baixe `https://estoke-updates.pages.dev/version.json` e um dos instaladores pela URL, e compare o
SHA-256 com o do manifesto.

## Rollback

Ver `docs/ROLLBACK.md` (volta do banco para a cópia `pre_migracao_v12_*.db.enc`).
