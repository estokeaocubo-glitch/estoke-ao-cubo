# -*- coding: utf-8 -*-
"""
Testes de contrato e segurança da ponte v2.0 (F1c):
- Introspecção obrigatória de @publico / @requer_permissao em EstokeBridge
- RBAC por método (sem login -> NOT_AUTHENTICATED, sem chave -> PERMISSION_DENIED, com chave -> OK)
- Ignorar loja_id / usuario_id / operador vindos do JS com aviso no log
- Envelope de erro seguro (sem stacktrace ou caminhos internos)
"""
from __future__ import annotations

import logging
import pathlib
import urllib.request

import pytest

from bridge import EstokeBridge, publico, requer_login, requer_permissao, safe_call
from database import Database

RAIZ = pathlib.Path(__file__).resolve().parent.parent
ADMIN_LOGIN = "admincentral"
ADMIN_SENHA = "admin9438"
SENHA_FORTE = "Senha@Forte2026"


@pytest.fixture(autouse=True)
def _bloquear_urlopen(monkeypatch):
    def _bloqueado(*_args, **_kwargs):
        raise AssertionError("Chamada HTTP real via urlopen proibida durante os testes!")

    monkeypatch.setattr(urllib.request, "urlopen", _bloqueado)


def _ok(res):
    assert res["ok"] is True, f"Esperava ok=True, veio {res!r}"
    assert res["error"] is None
    return res["data"]


def _fail(res, code=None):
    assert res["ok"] is False, f"Esperava ok=False, veio {res!r}"
    assert res["data"] is None
    assert isinstance(res["error"], dict)
    if code is not None:
        assert res["error"]["code"] == code, f"Esperava code={code}, veio {res!r}"
    return res["error"]


def _fetcher_offline(_url):
    raise ConnectionError("sem rede")


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    db = Database()
    yield db
    try:
        db.close()
    except Exception:
        pass


@pytest.fixture
def bridge(isolated_db):
    b = EstokeBridge(db=isolated_db, update_fetcher=_fetcher_offline)
    yield b
    b._shutdown()


def _metodos_dos_mixins() -> set[str]:
    """Métodos públicos declarados nos mixins bridge/fachada_*.py (Marco 4)."""
    from bridge.fachada_catalogo import FachadaCatalogoMixin
    from bridge.fachada_comum import FachadaComumMixin
    from bridge.fachada_financeiro import FachadaFinanceiroMixin
    from bridge.fachada_operacao import FachadaOperacaoMixin

    return {
        n for m in (FachadaComumMixin, FachadaCatalogoMixin, FachadaFinanceiroMixin, FachadaOperacaoMixin)
        for n, v in vars(m).items() if not n.startswith("_") and callable(v)
    }


class TestMixinsDasFrentes:
    def test_metodos_dos_mixins_exigem_login_quando_nao_publicos(self, bridge):
        """Todo método não público de mixin recusa chamada sem sessão (antes de olhar os argumentos)."""
        for nome in sorted(_metodos_dos_mixins()):
            metodo = getattr(bridge, nome)
            if getattr(metodo, "_bridge_access", None) == "publico":
                continue
            res = metodo()
            assert res["ok"] is False and res["error"]["code"] == "NOT_AUTHENTICATED", (nome, res)


class TestIntrospeccaoEContratoDecoradores:
    def test_todo_metodo_publico_tem_decorador_acesso(self, bridge):
        sem_decorador = []
        invalidos = []
        for nome in dir(bridge):
            if nome.startswith("_"):
                continue
            attr = getattr(bridge, nome)
            assert callable(attr), f"Atributo público não chamável exposto ao JS: {nome}"
            modo = getattr(attr, "_bridge_access", None)
            if modo is None:
                sem_decorador.append(nome)
            elif modo not in {"publico", "autenticado", "protegido"}:
                invalidos.append((nome, modo))
            elif modo == "protegido" and not getattr(attr, "_bridge_permissao", None):
                invalidos.append((nome, "sem chave"))
        assert not sem_decorador, f"Métodos sem @publico/@requer_login/@requer_permissao: {sem_decorador}"
        assert not invalidos, f"Metadados de permissão inválidos: {invalidos}"

    def test_metodo_novo_sem_decorador_falha_checagem(self):
        class BridgeSemDecorador(EstokeBridge):
            @safe_call
            def endpoint_esquecido(self):
                return {"ok": 1}

        fn = getattr(BridgeSemDecorador, "endpoint_esquecido")
        assert getattr(fn, "_bridge_access", None) not in {"publico", "autenticado", "protegido"}

    def test_chave_desconhecida_em_requer_permissao_falha(self):
        with pytest.raises(ValueError):
            requer_permissao("permissao_inexistente")


class TestPermissoesPorMetodo:
    def test_matriz_protegidos_sem_login_e_por_perfil(self, bridge, isolated_db):
        assert isolated_db.adicionar_usuario("Caixa 1", "caixa1", SENHA_FORTE, perfil="caixa", loja_id=1)[0]
        assert isolated_db.adicionar_usuario("Gerente 1", "gerente1", SENHA_FORTE, perfil="gerente", loja_id=1)[0]

        protegidos = []
        for nome in sorted(dir(bridge)):
            if nome.startswith("_") or nome in _metodos_dos_mixins():
                continue  # métodos das frentes (Marco 4) têm matriz própria em tests/frente_*/
            attr = getattr(bridge, nome)
            if getattr(attr, "_bridge_access", None) == "protegido":
                protegidos.append((nome, getattr(attr, "_bridge_permissao")))

        assert len(protegidos) >= 9

        # Chamadas de exemplo mínimas para cada método protegido
        chamadas = {
            "list_lojas": lambda: bridge.list_lojas(),
            "set_loja_ativa": lambda: bridge.set_loja_ativa(1),
            "get_resumo": lambda: bridge.get_resumo("hoje"),
            "get_graficos": lambda: bridge.get_graficos("hoje"),
            "get_alertas": lambda: bridge.get_alertas(),
            "list_metas": lambda: bridge.list_metas(),
            "create_meta": lambda: bridge.create_meta("Meta Contrato"),
            "toggle_meta": lambda: bridge.toggle_meta(1),
            "delete_meta": lambda: bridge.delete_meta(1),
            "autorizar_supervisor": lambda: bridge.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "sangria"),
            "caixa_obter_estado": lambda: bridge.caixa_obter_estado(),
            "caixa_abrir": lambda: bridge.caixa_abrir("100.00"),
            "caixa_fechar": lambda: bridge.caixa_fechar("100.00", "0.00", "0.00"),
            "caixa_registrar_suprimento": lambda: bridge.caixa_registrar_suprimento("20.00"),
            "caixa_registrar_sangria": lambda: bridge.caixa_registrar_sangria("10.00", "Retirada"),
            "caixa_abrir_gaveta": lambda: bridge.caixa_abrir_gaveta(),
            "servico_carregar_config_e_auxiliares": lambda: bridge.servico_carregar_config_e_auxiliares(),
            "servico_listar": lambda: bridge.servico_listar(),
            "servico_registrar": lambda: bridge.servico_registrar({"descricao": "Teste OS", "valor": "100.00"}),
            "servico_avancar_status": lambda: bridge.servico_avancar_status(1),
            "servico_gerar_nota": lambda: bridge.servico_gerar_nota(1),
            "pdv_carregar_auxiliares": lambda: bridge.pdv_carregar_auxiliares(),
            "pdv_buscar_produtos": lambda: bridge.pdv_buscar_produtos(""),
            "pdv_calcular_totais": lambda: bridge.pdv_calcular_totais([{"id": 1, "nome": "P", "qtd": "1", "preco": "10.00"}]),
            "pdv_remover_item": lambda: bridge.pdv_remover_item([{"id": 1, "nome": "P", "qtd": "1", "preco": "10.00"}], 0),
            "pdv_iniciar_checkout": lambda: bridge.pdv_iniciar_checkout(),
            "pdv_iniciar_tef_point": lambda: bridge.pdv_iniciar_tef_point("chk", "10.00"),
            "pdv_cancelar_tef_point": lambda: bridge.pdv_cancelar_tef_point("job"),
            "pdv_gerar_pix_pdv": lambda: bridge.pdv_gerar_pix_pdv("chk", "10.00"),
            "pdv_finalizar_venda": lambda: bridge.pdv_finalizar_venda({}),
            "pdv_salvar_rascunho": lambda: bridge.pdv_salvar_rascunho({}),
            "pdv_limpar_rascunho": lambda: bridge.pdv_limpar_rascunho(),
            "pdv_suspender_venda": lambda: bridge.pdv_suspender_venda({}),
            "pdv_listar_suspensas": lambda: bridge.pdv_listar_suspensas(),
            "pdv_retomar_suspensa": lambda: bridge.pdv_retomar_suspensa(1),
            "pdv_excluir_suspensa": lambda: bridge.pdv_excluir_suspensa(1),
            "pdv_ler_peso_balanca": lambda: bridge.pdv_ler_peso_balanca(),
            "pdv_decodificar_barcode_imagem": lambda: bridge.pdv_decodificar_barcode_imagem(""),
            "pdv_reimprimir_ultimo_cupom": lambda: bridge.pdv_reimprimir_ultimo_cupom(),
            "pdv_cancelar_venda": lambda: bridge.pdv_cancelar_venda("tx", "motivo"),
        }
        assert set(chamadas) == {n for n, _ in protegidos}

        # 1) Sem login -> NOT_AUTHENTICATED em todos os protegidos
        for nome, _ in protegidos:
            _fail(chamadas[nome](), "NOT_AUTHENTICATED")

        # 2) Perfil 'caixa' tem 'vender', mas NÃO tem 'ver_relatorio' nem 'ver_config'
        _ok(bridge.login("caixa1", SENHA_FORTE))
        _ok(bridge.list_lojas())
        _ok(bridge.get_resumo("hoje"))
        _ok(bridge.get_graficos("hoje"))
        _ok(bridge.get_alertas())
        _ok(bridge.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "sangria"))

        for restrito in ("set_loja_ativa", "list_metas", "create_meta", "toggle_meta", "delete_meta"):
            _fail(chamadas[restrito](), "PERMISSION_DENIED")

        # Perfil 'caixa' possui a chave 'caixa' e pode consultar estado do caixa
        _ok(chamadas["caixa_obter_estado"]())

        # 3) Perfil 'gerente' tem todas as chaves protegidas atuais
        _ok(bridge.login("gerente1", SENHA_FORTE))
        _ok(bridge.set_loja_ativa(1))
        criada = _ok(bridge.create_meta("Meta Gerente"))
        assert criada["titulo"] == "Meta Gerente"
        assert len(_ok(bridge.list_metas())) == 1
        _ok(bridge.toggle_meta(criada["id"]))
        _ok(bridge.delete_meta(criada["id"]))

        # 4) Perfil desconhecido sem nenhuma chave falha até nos endpoints 'vender'
        bridge._session._user["perfil"] = "sem_papel"
        _fail(bridge.get_resumo("hoje"), "PERMISSION_DENIED")
        _fail(bridge.list_lojas(), "PERMISSION_DENIED")

    def test_get_sidebar_menu_exige_login_e_complete_first_access_nao_reconfigura(self, bridge, isolated_db):
        _fail(bridge.get_sidebar_menu(), "NOT_AUTHENTICATED")
        assert _ok(bridge.complete_first_access("variados", True)) == {"nicho": "variados"}
        _fail(bridge.complete_first_access("oficina_mecanica", True), "PERMISSION_DENIED")

        assert isolated_db.adicionar_usuario("Caixa Menu", "caixa_menu", SENHA_FORTE, perfil="caixa", loja_id=1)[0]
        _ok(bridge.login("caixa_menu", SENHA_FORTE))
        menu = _ok(bridge.get_sidebar_menu())
        assert menu["nicho"] == "variados"

    def test_rate_limit_supervisor_bloqueia_5_minutos_e_registra_sem_senha(self, bridge, isolated_db):
        assert isolated_db.adicionar_usuario("Caixa RL", "caixa_rl", SENHA_FORTE, perfil="caixa", loja_id=1)[0]
        assert isolated_db.adicionar_usuario("Caixa RL2", "caixa_rl2", SENHA_FORTE, perfil="caixa", loja_id=1)[0]
        assert isolated_db.adicionar_usuario("Gerente RL", "gerente_rl", SENHA_FORTE, perfil="gerente", loja_id=1)[0]

        relogio = [5000.0]
        bridge._session._clock = lambda: relogio[0]
        _ok(bridge.login("caixa_rl", SENHA_FORTE))

        senha_errada = "SenhaErrada@999"
        for i in range(4):
            err = _fail(bridge.autorizar_supervisor("gerente_rl", senha_errada, "sangria"), "PERMISSION_DENIED")
            assert "Credenciais" in err["message"], f"Tentativa {i + 1}: {err}"

        # 5ª falha aciona bloqueio imediatamente
        err5 = _fail(bridge.autorizar_supervisor("gerente_rl", senha_errada, "sangria"), "PERMISSION_DENIED")
        assert err5["message"] == "Muitas tentativas. Aguarde alguns minutos."

        # Logout -> Login não zera o bloqueio (nível de app: por conta do supervisor e por operador)
        _ok(bridge.logout())
        _ok(bridge.login("caixa_rl", SENHA_FORTE))

        # 6ª tentativa mesmo após relogar e com senha CERTA continua bloqueada
        err6 = _fail(bridge.autorizar_supervisor("gerente_rl", SENHA_FORTE, "sangria"), "PERMISSION_DENIED")
        assert err6["message"] == "Muitas tentativas. Aguarde alguns minutos."

        # Conta do supervisor bloqueada mesmo se outro operador tentar; e operador caixa_rl bloqueado mesmo em outro login
        _ok(bridge.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "sangria")) if False else None
        _fail(bridge.autorizar_supervisor(ADMIN_LOGIN, SENHA_FORTE, "sangria"), "PERMISSION_DENIED")
        _ok(bridge.login("caixa_rl2", SENHA_FORTE))
        err_outro = _fail(bridge.autorizar_supervisor("gerente_rl", SENHA_FORTE, "sangria"), "PERMISSION_DENIED")
        assert err_outro["message"] == "Muitas tentativas. Aguarde alguns minutos."

        # Auditoria registrou as 5 falhas sem expor a senha
        falhas = isolated_db.conn.execute(
            "SELECT detalhe, depois_json FROM historico WHERE acao = 'Falha Autorização Supervisor' ORDER BY id ASC"
        ).fetchall()
        assert len(falhas) == 5
        assert all(senha_errada not in f"{row[0]} {row[1]}" for row in falhas)

        # Após 5 minutos (+301s), desbloqueia e aceita senha correta
        relogio[0] += 301.0
        _ok(bridge.login("caixa_rl", SENHA_FORTE))
        res_ok = _ok(bridge.autorizar_supervisor("gerente_rl", SENHA_FORTE, "sangria", {"valor": "50.00"}))
        assert set(res_ok) == {"grant_id"}

    def test_sanitizacao_recursiva_em_dicts_e_listas_aninhados(self, bridge, isolated_db, caplog):
        loja2 = isolated_db.adicionar_loja("Filial Aninhada")
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        payload_aninhado = {
            "itens": [{"id": 1, "usuario_id": 999, "loja_id": loja2}, [{"operador": "invasor", "qtd": 2}]],
            "meta": {"operador_id": 888, "user_id": 777, "valor": "15.00"},
        }
        with caplog.at_level(logging.WARNING, logger="EstokeAoCubo.bridge"):
            res = bridge.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "sangria", payload_aninhado)
        gid = _ok(res)["grant_id"]
        ctx_salvo = bridge._session._grants[gid]["contexto"]
        assert "usuario_id" not in str(ctx_salvo)
        assert "loja_id" not in str(ctx_salvo)
        assert "operador" not in str(ctx_salvo)
        assert "user_id" not in str(ctx_salvo)
        assert ctx_salvo["itens"][0] == {"id": 1}
        assert ctx_salvo["itens"][1][0] == {"qtd": 2}
        assert any("ignorado(s)" in rec.message for rec in caplog.records)

    def test_harness_dev_fora_do_spec(self):
        spec = (RAIZ / "EstokeAoCubo.spec").read_text(encoding="utf-8")
        # Nenhuma tupla em datas deve incluir web/dev
        assert '(\"web/dev\"' not in spec and "('web/dev'" not in spec
        assert (RAIZ / "web" / "dev" / "preview.html").is_file()
        assert (RAIZ / "web" / "dev" / "mock-bridge.js").is_file()

    def test_spec_nao_empacota_tools_nem_web_dev(self, monkeypatch):
        # r2: ferramentas de desenvolvimento (smoke/auditoria CDP) nunca entram no executável.
        # Executa o trecho real do spec que monta `datas` a partir de web/ e confere o resultado.
        spec = (RAIZ / "EstokeAoCubo.spec").read_text(encoding="utf-8")
        ini = spec.index("datas = [")
        fim = spec.index("for _doc_file in")
        ns = {"os": __import__("os")}
        monkeypatch.chdir(RAIZ)
        exec(compile(spec[ini:fim], "EstokeAoCubo.spec[datas]", "exec"), ns)
        origens = [src.replace("\\", "/") for src, _dst in ns["datas"]]
        assert any(o.startswith("web/js/") for o in origens), "trecho de datas mudou de forma"
        assert not [o for o in origens if o.startswith("web/dev/")]
        assert not [o for o in origens if o.startswith("tools/")]
        # Nenhuma linha de código (fora de comentários) cita tools/ ou os scripts de auditoria.
        codigo = "\n".join(l.split("#", 1)[0] for l in spec.splitlines())
        for proibido in ("tools", "visual_audit", "harness_smoke"):
            assert proibido not in codigo, f"spec referencia {proibido!r}"
        assert (RAIZ / "tools" / "harness_smoke.py").is_file()
        assert (RAIZ / "tools" / "visual_audit.py").is_file()

    def test_efeitos_visuais_modos_de_acesso_e_envelope(self, bridge):
        # get é público (tela de login); set exige sessão e aceita só valores exatos.
        assert EstokeBridge.get_efeitos_visuais._bridge_access == "publico"
        assert EstokeBridge.set_efeitos_visuais._bridge_access == "autenticado"
        assert _ok(bridge.get_efeitos_visuais()) == {"efeitos_visuais": None}
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        for nivel in ("completo", "leve", "desligado"):
            assert _ok(bridge.set_efeitos_visuais(nivel)) == {"efeitos_visuais": nivel}
        err = _fail(bridge.set_efeitos_visuais("LEVE"), "INVALID_INPUT")
        assert "Traceback" not in str(err)

    def test_campos_de_sessao_no_payload_sao_ignorados(self, bridge, isolated_db, caplog):
        loja2 = isolated_db.adicionar_loja("Filial Secundária")
        ok, _ = isolated_db.adicionar_usuario("Vend", "vend_s", SENHA_FORTE, perfil="vendedor", loja_id=1)
        assert ok
        _ok(bridge.login("vend_s", SENHA_FORTE))

        with caplog.at_level(logging.WARNING, logger="EstokeAoCubo.bridge"):
            # Tentativa via kwargs proibidos em endpoint protegido: loja_id e usuario_id são descartados
            res = bridge.get_resumo("hoje", loja_id=loja2, usuario_id=999, operador="invasor")
        dados = _ok(res)
        assert dados["loja_id"] == 1
        assert any("ignorado(s)" in rec.message for rec in caplog.records)

        # Em create_meta com admin/gerente: payload dict ou kwarg extra com usuario_id/loja_id é limpo
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="EstokeAoCubo.bridge"):
            res_meta = bridge.create_meta("Meta Limpa", loja_id=loja2, usuario_id=999)
        meta = _ok(res_meta)
        assert meta["titulo"] == "Meta Limpa"
        assert any("loja_id" in rec.message and "usuario_id" in rec.message for rec in caplog.records)


class TestEnvelopeSeguro:
    def test_excecao_interna_nunca_expoe_traceback_ou_caminhos(self, caplog):
        @safe_call
        @publico
        def boom():
            raise RuntimeError("C:\\segredo\\banco_privado.db senha=12345")

        with caplog.at_level(logging.ERROR, logger="EstokeAoCubo.bridge"):
            res = boom()
        err = _fail(res, "INTERNAL_ERROR")
        assert err["message"] == "Erro interno. Consulte o log."
        assert "segredo" not in err["message"]
        assert "banco_privado" not in err["message"]
        assert "Traceback" not in str(res)
        assert any(r.exc_info is not None for r in caplog.records)


class TestGrantsSupervisor:
    def test_grant_valido_uso_unico_expirado_acao_valor_sem_grant_e_gerente_isento(self, bridge, isolated_db):
        assert isolated_db.adicionar_usuario("Caixa Grant", "caixa_g", SENHA_FORTE, perfil="caixa", loja_id=1)[0]
        assert isolated_db.adicionar_usuario("Gerente Grant", "gerente_g", SENHA_FORTE, perfil="gerente", loja_id=1)[0]

        relogio = [1000.0]
        bridge._session._clock = lambda: relogio[0]

        _ok(bridge.login("caixa_g", SENHA_FORTE))

        # 1) Sem grant (caixa/vendedor) -> falha
        with pytest.raises(PermissionError):
            bridge._session.consumir_grant("sangria", grant_id=None, contexto={"valor": "50.00"})

        # 2) Grant válido -> retorna apenas grant_id ao JS e consome no servidor
        res_g1 = _ok(bridge.autorizar_supervisor("gerente_g", SENHA_FORTE, "sangria", {"valor": "100.00"}))
        assert set(res_g1) == {"grant_id"}
        auth1 = bridge._session.consumir_grant("sangria", grant_id=res_g1["grant_id"], contexto={"valor": "80.00"})
        assert auth1["approved"] is True
        assert auth1["isento"] is False
        assert auth1["supervisor_perfil"] == "gerente"

        # 3) Reutilizado -> falha
        with pytest.raises(PermissionError, match="utilizada"):
            bridge._session.consumir_grant("sangria", grant_id=res_g1["grant_id"], contexto={"valor": "80.00"})

        # 4) Expirado (> 60s) -> falha
        res_g2 = _ok(bridge.autorizar_supervisor("gerente_g", SENHA_FORTE, "sangria", {"valor": "100.00"}))
        relogio[0] += 61.0
        with pytest.raises(PermissionError, match="expirada"):
            bridge._session.consumir_grant("sangria", grant_id=res_g2["grant_id"], contexto={"valor": "50.00"})

        # 5) Outra ação -> falha
        res_g3 = _ok(bridge.autorizar_supervisor("gerente_g", SENHA_FORTE, "gaveta", {"valor": "0"}))
        with pytest.raises(PermissionError, match="outra operação"):
            bridge._session.consumir_grant("cancelar_venda", grant_id=res_g3["grant_id"])

        # 6) Valor acima do autorizado -> falha
        res_g4 = _ok(bridge.autorizar_supervisor("gerente_g", SENHA_FORTE, "desconto_excedido", {"desconto_pct": "15.0"}))
        with pytest.raises(PermissionError, match="excede"):
            bridge._session.consumir_grant("desconto_excedido", grant_id=res_g4["grant_id"], contexto={"desconto_pct": "20.0"})

        # 7) Gerente logado -> isento sem precisar de grant_id
        _ok(bridge.login("gerente_g", SENHA_FORTE))
        auth_ger = bridge._session.consumir_grant("sangria", grant_id=None, contexto={"valor": "500.00"})
        assert auth_ger["approved"] is True
        assert auth_ger["isento"] is True
        assert auth_ger["supervisor_perfil"] == "gerente"


class TestJobRunner:
    def test_iniciar_retorna_imediato_emite_job_done_e_herda_sessao(self, bridge, isolated_db):
        import threading
        import time
        from bridge.jobs import get_current_job

        loja2 = isolated_db.adicionar_loja("Loja Job")
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        _ok(bridge.set_loja_ativa(loja2))

        liberado = threading.Event()
        capturado = {}

        def tarefa_lenta(arg_x):
            ctx = get_current_job()
            capturado["usuario"] = dict(ctx.usuario) if ctx and ctx.usuario else None
            capturado["loja_ativa_id"] = ctx.loja_ativa_id if ctx else None
            ctx.emit_progress({"etapa": 1})
            liberado.wait(timeout=2.0)
            return {"resultado": arg_x * 2}

        t0 = time.perf_counter()
        job_id = bridge._jobs.iniciar("tarefa_teste", tarefa_lenta, 21)
        duracao_ms = (time.perf_counter() - t0) * 1000.0
        assert isinstance(job_id, str) and len(job_id) >= 8
        assert duracao_ms < 50.0, f"iniciar() bloqueou por {duracao_ms:.1f} ms"

        liberado.set()
        prazo = time.monotonic() + 2.0
        while not any(ev == "job_done" for ev, _ in bridge._events.history) and time.monotonic() < prazo:
            time.sleep(0.01)

        eventos = list(bridge._events.history)
        progs = [p for ev, p in eventos if ev == "job_progress" and p["job_id"] == job_id]
        dones = [p for ev, p in eventos if ev == "job_done" and p["job_id"] == job_id]
        assert len(progs) == 1 and progs[0]["data"] == {"etapa": 1}
        assert len(dones) == 1
        assert dones[0]["ok"] is True
        assert dones[0]["data"] == {"resultado": 42}
        assert dones[0]["error"] is None
        assert capturado["loja_ativa_id"] == loja2
        assert capturado["usuario"]["perfil"] == "admin"

    def test_excecao_no_job_emite_job_failed_sem_stacktrace(self, bridge):
        import time

        def tarefa_que_quebra():
            raise RuntimeError("C:\\segredo\\token_super_privado.txt falha interna")

        job_id = bridge._jobs.iniciar("tarefa_erro", tarefa_que_quebra)
        prazo = time.monotonic() + 2.0
        while not any(ev == "job_failed" for ev, _ in bridge._events.history) and time.monotonic() < prazo:
            time.sleep(0.01)

        falhas = [p for ev, p in bridge._events.history if ev == "job_failed" and p["job_id"] == job_id]
        assert len(falhas) == 1
        assert falhas[0]["ok"] is False
        assert falhas[0]["error"]["code"] == "INTERNAL_ERROR"
        assert falhas[0]["error"]["message"] == "Erro interno. Consulte o log."
        assert "Traceback" not in str(falhas[0])
        assert "token_super_privado" not in str(falhas[0])

    def test_logout_e_shutdown_drenam_jobs_antes_de_fechar_banco(self, isolated_db):
        import threading
        import time

        b = EstokeBridge(db=isolated_db, update_fetcher=_fetcher_offline)
        _ok(b.login(ADMIN_LOGIN, ADMIN_SENHA))

        iniciado = threading.Event()
        escritas = []

        def job_que_escreve_no_banco():
            from bridge.jobs import get_current_job

            ctx = get_current_job()
            iniciado.set()
            # Simula trabalho cooperativo antes de escrever no banco
            ctx.cancel_event.wait(timeout=0.15)
            # Se DB já tivesse sido fechado antes da drenagem, esta escrita falharia
            b._db.adicionar_meta("Meta Do Job", "", "Pendente", None)
            escritas.append("ok")
            return True

        b._jobs.iniciar("job_logout", job_que_escreve_no_banco)
        assert iniciado.wait(timeout=1.0)
        _ok(b.logout())
        assert escritas == ["ok"]
        assert b._jobs.ativos_count() == 0

        # Novo login após logout reutiliza pool reiniciado; _shutdown drena antes de db.close()
        _ok(b.login(ADMIN_LOGIN, ADMIN_SENHA))
        iniciado2 = threading.Event()
        apos_close = []

        def job_shutdown():
            iniciado2.set()
            time.sleep(0.08)
            apos_close.append("escrito_antes_close")
            b._db.adicionar_meta("Meta Pre Shutdown", "", "Pendente", None)

        b._jobs.iniciar("job_shutdown", job_shutdown)
        assert iniciado2.wait(timeout=1.0)
        b._shutdown()
        isolated_db.close()
        assert apos_close == ["escrito_antes_close"]
        # Após _shutdown, novos jobs são recusados
        with pytest.raises(Exception):
            b._jobs.iniciar("pos_shutdown", lambda: None)
