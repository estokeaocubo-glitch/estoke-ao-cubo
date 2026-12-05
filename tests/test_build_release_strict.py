# -*- coding: utf-8 -*-
"""
Testes do modo release estrito (Item A da F8c, corrigido no fechamento F8c-r).

Valida que:
- validate_release_inputs exige msvcr120.dll e msvcp120.dll (app-local),
  NÃO o instalador vcredist_2013_x64.exe obsoleto;
- sem insumos, retorna lista completa de faltantes;
- com todos os insumos, retorna lista vazia;
- usa parâmetro insumos_dir para isolar testes do caminho real.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJETO))

from build_local import validate_release_inputs


class TestValidateReleaseInputs:
    """Valida a função de verificação de insumos obrigatórios."""

    def test_sem_insumos_retorna_todos_faltantes(self, tmp_path: Path):
        """Pasta de insumos vazia deve listar todos os insumos como faltantes."""
        insumos_vazios = tmp_path / "insumos"
        insumos_vazios.mkdir()
        faltantes = validate_release_inputs(tmp_path, insumos_dir=insumos_vazios)
        assert len(faltantes) >= 5  # WebView2, vc_redist, msvcr120, msvcp120, dist_package
        textos = " ".join(faltantes).lower()
        assert "webview2" in textos or "microsoftedge" in textos
        assert "vc++ 2015" in textos or "vc_redist" in textos
        assert "msvcr120" in textos
        assert "msvcp120" in textos
        assert "dist_package" in textos
        # NÃO deve exigir o instalador obsoleto do VC++ 2013
        assert "vcredist_2013_x64.exe" not in textos

    def test_com_todos_insumos_retorna_vazio(self, tmp_path: Path):
        """Com todos os insumos presentes, lista deve ser vazia."""
        insumos = tmp_path / "insumos"
        insumos.mkdir()
        (insumos / "MicrosoftEdgeWebview2Setup.exe").write_bytes(b"\x00")
        (insumos / "vc_redist.x64.exe").write_bytes(b"\x00")
        (insumos / "msvcr120.dll").write_bytes(b"\x00")
        (insumos / "msvcp120.dll").write_bytes(b"\x00")

        dist_pkg = tmp_path / "dist_package"
        dist_pkg.mkdir()
        (dist_pkg / "TERMOS_DE_USO.txt").write_text("termos", encoding="utf-8")
        (dist_pkg / "GUIA_DO_USUARIO.txt").write_text("guia", encoding="utf-8")

        faltantes = validate_release_inputs(tmp_path, insumos_dir=insumos)
        assert faltantes == []

    def test_falta_msvcr120_dll(self, tmp_path: Path):
        """Sem msvcr120.dll, deve reportar falta específica."""
        insumos = tmp_path / "insumos"
        insumos.mkdir()
        (insumos / "MicrosoftEdgeWebview2Setup.exe").write_bytes(b"\x00")
        (insumos / "vc_redist.x64.exe").write_bytes(b"\x00")
        # msvcr120.dll ausente
        (insumos / "msvcp120.dll").write_bytes(b"\x00")

        dist_pkg = tmp_path / "dist_package"
        dist_pkg.mkdir()
        (dist_pkg / "TERMOS_DE_USO.txt").write_text("termos", encoding="utf-8")
        (dist_pkg / "GUIA_DO_USUARIO.txt").write_text("guia", encoding="utf-8")

        faltantes = validate_release_inputs(tmp_path, insumos_dir=insumos)
        assert len(faltantes) == 1
        assert "msvcr120" in faltantes[0]

    def test_falta_msvcp120_dll(self, tmp_path: Path):
        """Sem msvcp120.dll, deve reportar falta específica."""
        insumos = tmp_path / "insumos"
        insumos.mkdir()
        (insumos / "MicrosoftEdgeWebview2Setup.exe").write_bytes(b"\x00")
        (insumos / "vc_redist.x64.exe").write_bytes(b"\x00")
        (insumos / "msvcr120.dll").write_bytes(b"\x00")
        # msvcp120.dll ausente

        dist_pkg = tmp_path / "dist_package"
        dist_pkg.mkdir()
        (dist_pkg / "TERMOS_DE_USO.txt").write_text("termos", encoding="utf-8")
        (dist_pkg / "GUIA_DO_USUARIO.txt").write_text("guia", encoding="utf-8")

        faltantes = validate_release_inputs(tmp_path, insumos_dir=insumos)
        assert len(faltantes) == 1
        assert "msvcp120" in faltantes[0]

    def test_dist_package_sem_arquivos_criticos(self, tmp_path: Path):
        """dist_package existe mas sem arquivos críticos deve listar os ausentes."""
        insumos = tmp_path / "insumos"
        insumos.mkdir()
        (insumos / "MicrosoftEdgeWebview2Setup.exe").write_bytes(b"\x00")
        (insumos / "vc_redist.x64.exe").write_bytes(b"\x00")
        (insumos / "msvcr120.dll").write_bytes(b"\x00")
        (insumos / "msvcp120.dll").write_bytes(b"\x00")

        dist_pkg = tmp_path / "dist_package"
        dist_pkg.mkdir()
        # Não cria TERMOS_DE_USO.txt nem GUIA_DO_USUARIO.txt

        faltantes = validate_release_inputs(tmp_path, insumos_dir=insumos)
        textos = " ".join(faltantes)
        assert "TERMOS_DE_USO.txt" in textos
        assert "GUIA_DO_USUARIO.txt" in textos

    def test_nao_exige_vcredist_2013_instalador(self, tmp_path: Path):
        """Mesmo sem vcredist_2013_x64.exe, se as DLLs app-local existem, OK."""
        insumos = tmp_path / "insumos"
        insumos.mkdir()
        (insumos / "MicrosoftEdgeWebview2Setup.exe").write_bytes(b"\x00")
        (insumos / "vc_redist.x64.exe").write_bytes(b"\x00")
        (insumos / "msvcr120.dll").write_bytes(b"\x00")
        (insumos / "msvcp120.dll").write_bytes(b"\x00")
        # vcredist_2013_x64.exe NÃO existe — e não deve ser exigido

        dist_pkg = tmp_path / "dist_package"
        dist_pkg.mkdir()
        (dist_pkg / "TERMOS_DE_USO.txt").write_text("termos", encoding="utf-8")
        (dist_pkg / "GUIA_DO_USUARIO.txt").write_text("guia", encoding="utf-8")

        faltantes = validate_release_inputs(tmp_path, insumos_dir=insumos)
        assert faltantes == []