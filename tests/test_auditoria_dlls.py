# -*- coding: utf-8 -*-
"""
Testes da auditoria de DLLs (tools/auditar_dlls.py).

Valida que o mapeamento de imports de runtime C/C++ funciona corretamente
e que o build --release falha quando um redistribuível exigido está ausente.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Garante que tools/ está importável
PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJETO / "tools"))

from auditar_dlls import RUNTIME_MAP, REDIST_FILES, verificar_redists


class TestRuntimeMap:
    """Valida o mapeamento estático de DLLs → runtime."""

    def test_msvcr120_mapeado_para_vc2013(self):
        """pyzbar/libzbar exige msvcr120.dll (VC++ 2013)."""
        assert RUNTIME_MAP["msvcr120.dll"] == "vc2013"

    def test_vcruntime140_mapeado_para_vc2015_22(self):
        """Python 3.14 e maioria das extensões usam vcruntime140 (VC++ 2015-22)."""
        assert RUNTIME_MAP["vcruntime140.dll"] == "vc2015_22"

    def test_todos_runtimes_tem_arquivo_redist(self):
        """Todo runtime no mapa deve ter um arquivo redistribuível definido."""
        for rt in set(RUNTIME_MAP.values()):
            assert rt in REDIST_FILES, f"Runtime {rt} sem arquivo redistribuível em REDIST_FILES"


class TestVerificarRedists:
    """Valida a lógica de verificação de redistribuíveis."""

    def test_falta_vc2013_quando_exigido(self, tmp_path: Path):
        """Se vc2013 é exigido mas o arquivo não existe, retorna na lista de faltantes."""
        deps = {"vc2013": ["libzbar-0.dll -> msvcr120.dll"]}
        faltantes = verificar_redists(deps, tmp_path)
        assert len(faltantes) == 1
        assert "vc2013" in faltantes[0]

    def test_ok_quando_todos_presentes(self, tmp_path: Path):
        """Se todos os redistribuíveis existem, lista vazia."""
        # Cria arquivos dummy
        (tmp_path / "vcredist_2013_x64.exe").write_bytes(b"\x00")
        (tmp_path / "vc_redist.x64.exe").write_bytes(b"\x00")
        deps = {
            "vc2013": ["libzbar-0.dll -> msvcr120.dll"],
            "vc2015_22": ["python314.dll -> vcruntime140.dll"],
        }
        faltantes = verificar_redists(deps, tmp_path)
        assert faltantes == []

    def test_sem_deps_retorna_vazio(self, tmp_path: Path):
        """Sem dependências detectadas, nada falta."""
        faltantes = verificar_redists({}, tmp_path)
        assert faltantes == []