"""Garante que services instanciados a cada chamada da ponte não guardam estado em self.

A ponte PyWebView (bridge/*.py) cria um service novo a cada chamada. Estado que precise
sobreviver entre chamadas (TEF ativo, checkouts, grants, rate limit, caches...) deve morar
no PdvBridge/EstokeBridge/BridgeSession ou em um singleton explícito (ex.:
get_mercadopago_service()), nunca em atributo de instância desses services.
"""

from __future__ import annotations

import ast
import pathlib

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
BRIDGE_DIR = RAIZ / "bridge"

# Allowlist EXPLÍCITA: classe -> {atributo: motivo}. Só casos (a): o estado vive dentro de
# uma única chamada da ponte. Mantenha o mínimo possível.
ALLOWLIST: dict[str, dict[str, str]] = {
    "OutboxService": {
        "_handlers": "register_handler() só é chamado no wiring de uma instância longa (main.py) "
        "ou durante a mesma chamada (FiscalService.registrar_outbox); a ponte nunca o chama depois.",
        "_backoff_policies": "idem _handlers: register_backoff_policy() só no wiring.",
        "_worker_thread": "start_worker()/stop_worker() só no main.py (instância longa); "
        "test_ponte_nao_controla_worker_da_outbox garante que a ponte não os chama.",
        "_stop_event": "controle do worker (ver _worker_thread).",
        "_wake_event": "controle do worker (ver _worker_thread).",
    },
    "FiscalService": {
        "outbox_service": "registrar_outbox() é chamado no __init__ (mesma chamada da ponte) "
        "ou pelo wiring do main.py (instância longa).",
    },
}

METODOS_MUTADORES = {
    "append", "extend", "add", "update", "pop", "clear", "setdefault",
    "remove", "discard", "insert", "popitem", "appendleft", "popleft",
}
CHAMADAS_MUTAVEIS = {"dict", "list", "set", "defaultdict", "deque", "OrderedDict", "Counter"}


def _arquivos_bridge() -> list[pathlib.Path]:
    return sorted(BRIDGE_DIR.glob("*.py"))


def _descobrir_classes() -> dict[str, pathlib.Path]:
    """Varre bridge/*.py: chamadas Xxx(...) cujo nome termina em 'Service' e vem de services.*."""
    achadas: dict[str, pathlib.Path] = {}
    for arq in _arquivos_bridge():
        arvore = ast.parse(arq.read_text(encoding="utf-8"))
        importadas: dict[str, str] = {}
        for no in ast.walk(arvore):
            if isinstance(no, ast.ImportFrom) and no.module and no.module.startswith("services."):
                for alias in no.names:
                    importadas[alias.asname or alias.name] = no.module
        for no in ast.walk(arvore):
            if isinstance(no, ast.Call) and isinstance(no.func, ast.Name):
                nome = no.func.id
                if nome.endswith("Service") and nome in importadas:
                    achadas[nome] = RAIZ / (importadas[nome].replace(".", "/") + ".py")
    return achadas


CLASSES = _descobrir_classes()


def _atributo_de_self(no: ast.AST) -> str | None:
    """Nome do primeiro atributo de self numa cadeia (self.x, self.x[k], self.x.y)."""
    while isinstance(no, (ast.Subscript, ast.Attribute)):
        base = no.value
        if isinstance(no, ast.Attribute) and isinstance(base, ast.Name) and base.id == "self":
            return no.attr
        no = base
    return None


def _alvos(no: ast.AST) -> list[ast.AST]:
    if isinstance(no, ast.Assign):
        return list(no.targets)
    if isinstance(no, (ast.AugAssign, ast.AnnAssign)):
        return [no.target]
    if isinstance(no, ast.Delete):
        return list(no.targets)
    return []


def _achatar(alvos: list[ast.AST]) -> list[ast.AST]:
    saida: list[ast.AST] = []
    for a in alvos:
        if isinstance(a, (ast.Tuple, ast.List)):
            saida.extend(_achatar(list(a.elts)))
        else:
            saida.append(a)
    return saida


def _violacoes(classe: str, caminho: pathlib.Path) -> list[str]:
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    cls = next(
        (n for n in ast.walk(arvore) if isinstance(n, ast.ClassDef) and n.name == classe), None
    )
    assert cls is not None, f"{classe} não encontrada em {caminho}"
    permitidos = ALLOWLIST.get(classe, {})
    achados: list[str] = []

    # Atributos de classe mutáveis (usáveis como cache compartilhado).
    for item in cls.body:
        valor = None
        nomes: list[str] = []
        if isinstance(item, ast.Assign):
            valor = item.value
            nomes = [t.id for t in item.targets if isinstance(t, ast.Name)]
        elif isinstance(item, ast.AnnAssign) and item.value is not None:
            valor = item.value
            nomes = [item.target.id] if isinstance(item.target, ast.Name) else []
        if valor is None:
            continue
        mutavel = isinstance(valor, (ast.Dict, ast.List, ast.Set)) or (
            isinstance(valor, ast.Call)
            and isinstance(valor.func, ast.Name)
            and valor.func.id in CHAMADAS_MUTAVEIS
        )
        if mutavel:
            for nome in nomes:
                if nome not in permitidos:
                    achados.append(f"{caminho.name}:{item.lineno} atributo de classe mutável '{nome}'")

    # Métodos (exceto __init__) que atribuem ou mutam self.
    for metodo in cls.body:
        if not isinstance(metodo, (ast.FunctionDef, ast.AsyncFunctionDef)) or metodo.name == "__init__":
            continue
        for no in ast.walk(metodo):
            for alvo in _achatar(_alvos(no)):
                attr = _atributo_de_self(alvo)
                if attr and attr not in permitidos:
                    achados.append(f"{caminho.name}:{no.lineno} {metodo.name}() altera self.{attr}")
            if (
                isinstance(no, ast.Call)
                and isinstance(no.func, ast.Attribute)
                and no.func.attr in METODOS_MUTADORES
            ):
                attr = _atributo_de_self(no.func.value)
                if attr and attr not in permitidos:
                    achados.append(
                        f"{caminho.name}:{no.lineno} {metodo.name}() muta self.{attr}.{no.func.attr}()"
                    )
    return achados


def test_descoberta_encontra_classes_do_pdv() -> None:
    esperadas = {
        "PdvTefService", "PdvVendaService", "PdvCatalogoService",
        "PdvRascunhoService", "PdvPixService",
    }
    assert esperadas <= set(CLASSES), f"faltando: {esperadas - set(CLASSES)}"
    for caminho in CLASSES.values():
        assert caminho.exists(), caminho


@pytest.mark.parametrize("classe", sorted(CLASSES))
def test_service_instanciado_por_chamada_nao_guarda_estado(classe: str) -> None:
    achados = _violacoes(classe, CLASSES[classe])
    assert not achados, (
        f"{classe} é instanciado a cada chamada da ponte e não pode guardar estado em self; "
        "mova para PdvBridge/EstokeBridge/BridgeSession ou um singleton explícito:\n  "
        + "\n  ".join(achados)
    )


def test_allowlist_so_tem_classes_descobertas() -> None:
    assert set(ALLOWLIST) <= set(CLASSES)
    assert all(motivo.strip() for attrs in ALLOWLIST.values() for motivo in attrs.values())


def test_ponte_nao_controla_worker_da_outbox() -> None:
    """A allowlist da Outbox só vale se a ponte nunca liga/desliga o worker nem registra handlers."""
    proibidos = {"start_worker", "stop_worker", "register_handler", "register_backoff_policy", "registrar_outbox"}
    for arq in _arquivos_bridge():
        for no in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))):
            if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute) and no.func.attr in proibidos:
                pytest.fail(f"{arq.name}:{no.lineno} chama {no.func.attr}() em service por chamada")
