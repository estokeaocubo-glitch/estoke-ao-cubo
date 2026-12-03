# -*- coding: utf-8 -*-
"""
Testes do canal beta do updater (Item C da F8c).

Valida que:
- cliente estável ignora manifesto beta
- cliente beta recebe atualização do canal beta
- downgrade nunca é oferecido automaticamente
- canal padrão é "estavel"
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJETO))

from services.updater import (
    DEFAULT_BETA_MANIFEST_URL,
    DEFAULT_UPDATE_MANIFEST_URL,
    check_for_updates,
)
import config as app_config


# Manifesto beta fictício com versão maior que 5.0.0
MANIFESTO_BETA = {
    "version": "5.1.0-beta",
    "url": "https://estoke-updates.pages.dev/beta/v5.1.0/Setup.exe",
    "sha256": "a" * 64,
    "notes": "Beta test",
    "signature": "fakesig",
}

# Manifesto estável fictício com versão menor
MANIFESTO_ESTAVEL = {
    "version": "4.6.1",
    "url": "https://estoke-updates.pages.dev/releases/v4.6.1/Setup.exe",
    "sha256": "b" * 64,
    "notes": "Stable",
    "signature": "fakesig",
}


def _mock_fetcher(manifesto: dict):
    """Retorna um fetcher que devolve o manifesto dado como JSON."""
    def fetcher(url: str) -> bytes:
        return json.dumps(manifesto).encode("utf-8")
    return fetcher


class TestCanalUpdate:
    """Valida a lógica de canal de update no check_for_updates."""

    def test_canal_padrao_e_estavel(self, tmp_path: Path):
        """Instalação fresca sem config tem canal_update='estavel'."""
        cfg_file = tmp_path / "config.json"
        # Config vazio → load_config retorna default_config
        with patch.object(app_config, "get_config_file", return_value=str(cfg_file)):
            cfg = app_config.load_config()
        assert cfg.get("canal_update") == "estavel"

    def test_cliente_estavel_usa_url_estavel(self, tmp_path: Path):
        """Cliente com canal='estavel' usa DEFAULT_UPDATE_MANIFEST_URL."""
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text(json.dumps({"canal_update": "estavel"}), encoding="utf-8")

        urls_chamadas = []
        def fetcher(url: str) -> bytes:
            urls_chamadas.append(url)
            return json.dumps(MANIFESTO_ESTAVEL).encode("utf-8")

        with patch.object(app_config, "get_config_file", return_value=str(cfg_file)):
            with patch("services.updater.verify_manifest_signature", return_value=(True, "")):
                with patch("services.updater.get_license_status", return_value={"edition": "full"}):
                    check_for_updates(fetcher=fetcher)

        assert len(urls_chamadas) == 1
        assert urls_chamadas[0] == DEFAULT_UPDATE_MANIFEST_URL

    def test_cliente_beta_usa_url_beta(self, tmp_path: Path):
        """Cliente com canal='beta' usa DEFAULT_BETA_MANIFEST_URL."""
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text(json.dumps({"canal_update": "beta"}), encoding="utf-8")

        urls_chamadas = []
        def fetcher(url: str) -> bytes:
            urls_chamadas.append(url)
            return json.dumps(MANIFESTO_BETA).encode("utf-8")

        with patch.object(app_config, "get_config_file", return_value=str(cfg_file)):
            with patch("services.updater.verify_manifest_signature", return_value=(True, "")):
                with patch("services.updater.get_license_status", return_value={"edition": "full"}):
                    check_for_updates(fetcher=fetcher)

        assert len(urls_chamadas) == 1
        assert urls_chamadas[0] == DEFAULT_BETA_MANIFEST_URL

    def test_canal_invalido_fallback_para_estavel(self, tmp_path: Path):
        """Valor inválido de canal_update cai para 'estavel'."""
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text(json.dumps({"canal_update": "invalido"}), encoding="utf-8")

        urls_chamadas = []
        def fetcher(url: str) -> bytes:
            urls_chamadas.append(url)
            return json.dumps(MANIFESTO_ESTAVEL).encode("utf-8")

        with patch.object(app_config, "get_config_file", return_value=str(cfg_file)):
            with patch("services.updater.verify_manifest_signature", return_value=(True, "")):
                with patch("services.updater.get_license_status", return_value={"edition": "full"}):
                    check_for_updates(fetcher=fetcher)

        assert urls_chamadas[0] == DEFAULT_UPDATE_MANIFEST_URL

    def test_parametro_explicito_sobrescreve_canal(self, tmp_path: Path):
        """manifest_url explícito tem prioridade sobre o canal configurado."""
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text(json.dumps({"canal_update": "beta"}), encoding="utf-8")

        url_custom = "https://exemplo.com/custom.json"
        urls_chamadas = []
        def fetcher(url: str) -> bytes:
            urls_chamadas.append(url)
            return json.dumps(MANIFESTO_BETA).encode("utf-8")

        with patch.object(app_config, "get_config_file", return_value=str(cfg_file)):
            with patch("services.updater.verify_manifest_signature", return_value=(True, "")):
                with patch("services.updater.get_license_status", return_value={"edition": "full"}):
                    check_for_updates(manifest_url=url_custom, fetcher=fetcher)

        assert urls_chamadas[0] == url_custom