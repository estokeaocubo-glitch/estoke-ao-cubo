# Padrão Visual e Interativo da SPA — Estoke ao Cubo v2.0

Todas as frentes do Marco 3 (parte 2) e do Marco 4 devem seguir estritamente este documento.

## 1. Paleta e temas
- Usar exclusivamente as variáveis de `web/styles/tokens.css`:
  - **Claro:** canvas `#F0F0F5`, sólido `#FFFFFF`, texto `#001D39` / `#4A607A`, acento CTA `#0A4174`.
  - **Escuro (`[data-theme="dark"]`):** canvas `#12151C`, sólido `#1B202C`, texto `#F1F5F9` / `#94A3B8`, acento CTA `#5DADE2` / `#7BBDE8`.
- Toda tela nova deve funcionar em ambos os temas, com contraste WCAG AA >= 4.5:1, foco visível (`outline: 2px solid var(--focus-ring)`), navegação por teclado e atributos `aria-*`.

## 2. Barra superior (`.topbar`)
- **Apenas 2 variantes visuais:**
  1. **Primária (`.tb-btn-primary`):** exclusiva para o botão **VENDER**, usando `--cta`, `--cta-hover` e `--text-on-accent`.
  2. **Secundária (`.tb-btn-secondary`):** demais ações rápidas (`ADICIONAR`, `SERVIÇO`, `LISTA`, `RELATÓRIO`, `DRE`), usando `--solid`, `--border`, `--text` e hover `--hover-bg`.
  - **Proibido** variar tons de azul por botão.
- **Estado ativo:** `aria-current="page"` mostra uma barra inferior de 3 px (`::after`), igual em todas as variantes: `--accent` na secundária (com fundo `--active-bg`, borda `--border-strong` e texto `--text`) e `--text-on-accent` na primária. O destaque sólido em `--cta` é só da ação primária, nunca do estado ativo, então VENDER não parece selecionado fora do PDV.
- **Estado bloqueado:** `aria-disabled="true"` com opacidade `0.5`, cursor `not-allowed` e ícone SVG de cadeado (`.tb-lock`), idêntico ao padrão dos itens bloqueados da sidebar.
- **Botão de tela cheia:** ícone SVG inline (`fullscreen` / `fullscreen-exit`) em `.tb-btn-icon`, **sem o texto `"F11"`**, com `aria-label="Tela cheia (F11)"` e `title="Tela cheia (F11)"`.

## 3. Cabeçalho de página (`.page-head`)
- **Esquerda:** ícone SVG inline da mesma família visual (`stroke="currentColor"`, `stroke-width="1.75"`, `22×22`) ao lado de `<h1>` em caixa normal e **sem emoji** (`.page-title-row`), seguido de subtítulo de 1 linha (`.page-sub`).
- Quando o título depender do nicho do negócio, usar o título amigável em caixa normal vindo do catálogo (`NichoService` / configuração), ex.: `Ajustes e Costuras`.
- **Direita:** abas acessíveis (`.tabs` com `role="tablist"` e navegação por setas) ou ações contextuais, quando houver.

## 4. Rodapé da sidebar
- Exibir o nome amigável do nicho do catálogo (`NichoService`), ex.: `Loja de Roupas` — **nunca** o código técnico (`loja_roupa`).

## 5. Campos monetários
- Sempre com `tabular-nums` e `inputmode="decimal"`, formatados em texto decimal (`"123.45"`) na comunicação com a bridge.
- Placeholder `"0,00"` em cinza (`--text-2`).
- **Nunca pré-preenchido** quando o campo exigir conferência ou digitação consciente pelo operador (ex.: fechamento cego de caixa em dinheiro, PIX e cartão).

## 6. Atalhos globais vs. escopo PDV
- `F11` é reservado globalmente para alternar tela cheia.
- No PDV (`#/t/vender`), a reimpressão do último cupom usa **`Shift+F11`** (além do botão explícito na barra de ferramentas), evitando conflito com `F11`.
- Sempre exibir na tela do PDV a legenda resumida dos atalhos ativos (`F2`..`F12`, `Shift+F6`, `Shift+F11`, `ESC`).

### 6.1 PDV — pagamento Misto com cartão (mesma regra do cartão puro: Point configurada ou manual)
- **Regra única:** a parcela de cartão do Misto segue o pagamento só em cartão. Point configurada (`config_pdv.tef_configurado`: `mp_point_device_id` + Mercado Pago configurado) → passa pela Point; sem Point → lançamento manual (maquininha avulsa), como antes do 82aeccd.
- **Com Point configurada:** no máximo 1 parcela de cartão (Débito ou Crédito) por venda; 2 ou mais devolvem "O pagamento misto aceita só uma parcela de cartão por venda." (front, mock e ponte real). O PDV abre o mesmo modal da Point do cartão puro (valor = parcela, 1x, `dados_venda` com todos os pagamentos) e só chama `pdv_finalizar_venda` depois da aprovação; valor da cobrança igual à parcela e tipo (débito/crédito) igual à forma.
- `pdv_finalizar_venda` de Misto com cartão e Point configurada exige um TEF aprovado do mesmo `checkout_id` com valor igual à parcela; sem isso nada é gravado nem estornado. Recusa/cancelamento volta ao Misto com as parcelas preservadas e o checkout continua válido. Falha após a aprovação estorna pelo caminho comum (diário: `estornado` e `invalidado`).
- **Sem Point configurada:** grava o Misto com a parcela de cartão manual, sem TEF e sem limite de parcelas de cartão (comportamento anterior). O aviso da aba Misto informa o lançamento manual.
- O `web/dev/mock-bridge.js` reproduz as mesmas regras (`previewCfg.tefConfigurado === false` simula loja sem Point).

## 7. Harness DEV (`web/dev/preview.html`)
- Os seletores de controle (`perfil`, `tema`, `nicho`, `modo_erro` e parâmetros de simulação) devem refletir exatamente o estado real aplicado na sessão de preview.
- **`web/dev/mock-bridge.js` deve aplicar as mesmas validações de entrada da ponte real** (valores decimais como string, obrigatórios, limites, restrições de caixa/cliente e grants de supervisor). Mock que aceita o que a ponte recusa invalida o smoke.
- Excluído do bundle de produção em `EstokeAoCubo.spec`.

## 8. Camada visual (fundo animado, vidro e níveis de efeito)
- **Fundo animado (`web/styles/background.css` + `web/assets/noise.png`):** camada fixa única `.bg-scene` com gradiente base e halos radiais estáticos por tema, 1 orbe compacto animado (`.bg-orb-1`, `200px`, fora da moldura fixa) exclusivamente por `translate3d` (`68 s`) e textura local (`noise.png`, opacidade `0,032`). Pausa automática com janela oculta (`visibilitychange`), `prefers-reduced-motion: reduce`, digitação na busca e modal/TEF ativos no PDV (`#bg-scene[data-pdv-busy="true"]`).
- **Hierarquia de vidro (`web/styles/tokens.css` + `web/styles/components.css`):**
  - `.glass-chrome` (`--glass-bg-chrome`, `--glass-blur-chrome: 8px`): sidebar, barra superior, botões secundários fora de containers e chips; também aplicado em `.login-card` / `.setup`.
  - `.glass-content` (`--glass-bg-content`): vidro fosco translúcido com borda `--glass-border`, brilho interno `--glass-highlight` e `--glass-shadow` nos cards, tabelas, formulários, `.pdv-hotkeys-bar` e painéis de busca/carrinho do PDV (evitando recompilar `backdrop-filter` sobre grades densas a cada quadro).
  - `.glass-modal` (`--glass-bg-modal`, `--glass-blur-modal: 14px`): todos os modais e menus flutuantes, incluindo o modal bloqueante de `estorno_pendente`, pagamento, câmera, supervisor e `.user-menu`.
  - Botões principais (`.btn-primary`, `.tb-btn-primary`) permanecem sólidos em `--cta` com brilho interno superior e glow `--accent-glow`.
  - Campos (`input`, `select`, `textarea`) permanecem com opacidade ≥ 94% (`--input-bg`).
- **Proibido vidro sobre vidro:** elementos internos dentro de `.glass-chrome`, `.glass-content` ou `.glass-modal` devem usar fundo sólido/quase sólido (`--surface-nested`) sem `backdrop-filter`.
- **Contraste e fallback:** mínimo WCAG AA `>= 4,5:1` nos dois temas e fallback sólido automático via `@supports not (backdrop-filter: blur(1px))`.
- **Níveis de efeito (`data-efeitos`):** `completo` | `leve` (gradiente estático sem orbes, blur apenas na topbar e nos modais) | `desligado` (fundo sólido sem blur), persistidos por máquina via ponte (`get_efeitos_visuais` / `set_efeitos_visuais`) com detecção automática na primeira abertura (`hardwareConcurrency <= 4` ou frame médio > 20 ms → `leve`).
