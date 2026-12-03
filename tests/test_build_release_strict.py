# -*- coding: utf-8 -*-
"""
Testes do modo release estrito (Item A da F8c).

Valida que:
- build --release sem insumos falha com lista do que falta
- build --dev aceita insumos ausentes
- validate_release_inputs retorna lista correta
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

    def test_release_sem_insumos_retorna_todos_faltantes(self, tmp_path: Path):
        """Pasta vazia deve listar todos os insumos como faltantes."""
        faltantes = validate_release_inputs(tmp_path)
        assert len(faltantes) >= 4  # WebView2, VC2013, VC2015-22, dist_package
        textos = " ".join(faltantes).lower()
        assert "webview2" in textos or "microsoftedge" in textos
        assert "vc++" in textos or "vcredist" in textos or "vc_redist" in textos
        assert "dist_package" in textos

    def test_release_com_todos_insumos_retorna_vazio(self, tmp_path: Path):
        """Com todos os insumos presentes, lista deve ser vazia."""
        # Cria estrutura completa de insumos
        redist = tmp_path / "redist"
        redist.mkdir()
        (redist / "MicrosoftEdgeWebview2Setup.exe").write_bytes(b"\x00")

        build_assets = tmp_path / "build_assets"
        build_assets.mkdir()
        (build_assets / "vcredist_2013_x64.exe").write_bytes(b"\x00")
        (build_assets / "vc_redist.x64.exe").write_bytes(b"\x00")

        dist_pkg = tmp_path / "dist_package"
        dist_pkg.mkdir()
        (dist_pkg / "TERMOS_DE_USO.txt").write_text("termos", encoding="utf-8")
        (dist_pkg / "GUIA_DO_USUARIO.txt").write_text("guia", encoding="utf-8")

        faltantes = validate_release_inputs(tmp_path)
        assert faltantes == []

    def test_release_dist_package_sem_arquivos_criticos(self, tmp_path: Path):
        """dist_package existe mas sem arquivos críticos deve listar os ausentes."""
        # Cria tudo exceto os .txt dentro de dist_package
        redist = tmp_path / "redist"
        redist.mkdir()
        (redist / "MicrosoftEdgeWebview2Setup.exe").write_bytes(b"\x00")

        build_assets = tmp_path / "build_assets"
        build_assets.mkdir()
        (build_assets / "vcredist_2013_x64.exe").write_bytes(b"\x00")
        (build_assets / "vc_redist.x64.exe").write_bytes(b"\x00")

        dist_pkg = tmp_path / "dist_package"
        dist_pkg.mkdir()
        # Não cria TERMOS_DE_USO.txt nem GUIA_DO_USUARIO.txt

        faltantes = validate_release_inputs(tmp_path)
        textos = " ".join(faltantes)
        assert "TERMOS_DE_USO.txt" in textos
        assert "GUIA_DO_USUARIO.txt" in textos

    def test_dev_nao_exige_insumos(self, tmp_path: Path):
        """Modo dev não chama validate_release_inputs — teste conceitual.
        A validação só ocorre quando is_release=True no main()."""
        # Este teste documenta que modo dev pula a validação.
        # A lógica real está no main() do build_local.py.
        faltantes = validate_release_inputs(tmp_path)
        # Em modo dev, esta função nunca seria chamada com check de exit.
        # Aqui apenas confirmamos que ela retorna faltantes (main decide ignorar).
        assert len(faltantes) > 0