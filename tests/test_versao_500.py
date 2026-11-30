"""Versão 5.0.0 consistente em todos os pontos onde ela aparece."""
import re
from pathlib import Path

import services.updater as updater

RAIZ = Path(__file__).resolve().parent.parent
VERSAO = "5.0.0"


def _ler(nome: str) -> str:
    return (RAIZ / nome).read_text(encoding="utf-8", errors="replace")


def test_app_version_updater():
    assert updater.APP_VERSION == VERSAO


def test_build_local_e_crash_handler():
    for nome in ("build_local.py", "crash_handler.py"):
        assert re.search(r'^APP_VERSION = "5\.0\.0"', _ler(nome), re.M), nome


def test_version_info():
    txt = _ler("version_info.txt")
    assert "filevers=(5, 0, 0, 0)" in txt
    assert "'FileVersion', '5.0.0.0'" in txt
    assert "'ProductVersion', '5.0.0'" in txt
