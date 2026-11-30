# -*- coding: utf-8 -*-
"""
Serviço da tela Configurações (Frente C, Marco 4): impressora, backup, exportação de relatório,
dados da nota, calculadora de margem, tipo de negócio e credencial administrativa.

Contrato:
- sem estado em ``self`` (a ponte cria uma instância por chamada);
- nunca devolve senha, hash, token, CSC ou chave: segredos saem só como "configurado: sim/não";
- caminhos de arquivo/pasta chegam já resolvidos pela ponte (identificador opaco do seletor);
- erros de regra viram ``ValueError`` com a mensagem exibida na tela.
"""
from __future__ import annotations

import base64
import json
import logging
import math
import os
import shutil
from typing import Any

logger = logging.getLogger("EstokeAoCubo.services.config")

TIPOS_IMPRESSORA = ("text", "windows", "escpos")
INTERFACES_ESCPOS = ("file", "usb", "network", "serial")
TIPOS_RELATORIO = ("vendas", "estoque", "financeiro")
PERIODOS_RELATORIO = ("hoje", "semana", "mes", "ano", "todos")
AMBIENTES_NFCE = ("homologacao", "producao")
EXTENSOES_LOGO = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
MAX_LOGO_BYTES = 5 * 1024 * 1024
MAX_PREVIEW_BYTES = 4 * 1024 * 1024
CONFIRMACAO_RESTAURAR = "RESTAURAR"

# Campos de texto da nota (chave -> tamanho máximo). Segredos ficam fora desta lista de propósito.
CAMPOS_NOTA = {
    "empresa_nome": 120, "empresa_email": 120, "empresa_telefone": 40, "empresa_endereco": 200,
    "empresa_cnpj": 30, "empresa_ie": 30, "mp_point_device_id": 80, "mensagem_rodape": 200, "id_csc": 20,
}
SEGREDOS_NOTA = {"token_api": "Token da API fiscal", "csc": "CSC"}


def _texto(valor: Any, rotulo: str, maximo: int) -> str:
    if valor is not None and not isinstance(valor, (str, int)) or isinstance(valor, bool):
        raise ValueError(f"'{rotulo}' inválido.")
    texto = str(valor if valor is not None else "").strip()
    if len(texto) > maximo:
        raise ValueError(f"'{rotulo}' deve ter no máximo {maximo} caracteres.")
    return texto


def _dados(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Dados inválidos.")
    return payload


def _numero(valor: Any) -> float:
    try:
        numero = float(str(valor).strip().replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError("Valores inválidos!") from None
    if not math.isfinite(numero):
        raise ValueError("Valores inválidos!")
    return numero


class ConfigService:
    """Regras da tela Configurações; ``config_module`` e ``db`` são injetados pela ponte."""

    def __init__(self, db: Any, config_module: Any = None):
        self.db = db
        self._config_module = config_module

    def _cfg(self) -> Any:
        if self._config_module is None:
            import config as modulo

            return modulo
        return self._config_module

    def _impressao(self) -> Any:
        from services.impressao_service import ImpressaoService

        return ImpressaoService(self.db, config_module=self._cfg())

    # ------------------------------------------------------------------ impressora
    def impressora_obter(self) -> dict[str, Any]:
        cfg = self._cfg().get_printer_config() or {}
        tipo = str(cfg.get("type") or "text")
        ajustes = cfg.get("settings") if isinstance(cfg.get("settings"), dict) else {}
        return {
            "enabled": bool(cfg.get("enabled", False)),
            "tipo": tipo,
            "printer_name": str(ajustes.get("printer_name") or "") if tipo == "windows" else "",
            "interface": str(cfg.get("interface") or "file"),
            "params_json": json.dumps(ajustes if tipo == "escpos" else {}, ensure_ascii=False),
            "impressoras": self._impressao().listar_impressoras(),
            "tipos": list(TIPOS_IMPRESSORA),
            "interfaces": list(INTERFACES_ESCPOS),
        }

    def impressora_salvar(self, payload: Any) -> str:
        d = _dados(payload)
        tipo = _texto(d.get("tipo"), "Tipo de impressora", 20) or "text"
        if tipo not in TIPOS_IMPRESSORA:
            raise ValueError(f"Tipo de impressora inválido. Use: {', '.join(TIPOS_IMPRESSORA)}.")
        interface = _texto(d.get("interface"), "Interface", 20) or "file"
        if interface not in INTERFACES_ESCPOS:
            raise ValueError(f"Interface inválida. Use: {', '.join(INTERFACES_ESCPOS)}.")
        params = _texto(d.get("params_json"), "Parâmetros", 4000) or "{}"
        if tipo == "escpos":
            try:
                if not isinstance(json.loads(params), dict):
                    raise ValueError
            except ValueError:
                raise ValueError("Parâmetros (JSON) inválidos: informe um objeto, ex.: {\"host\": \"192.168.0.10\"}.") from None
        self._impressao().salvar_config_impressora(
            enabled=bool(d.get("enabled")),
            tipo=tipo,
            printer_name=_texto(d.get("printer_name"), "Impressora", 200),
            interface=interface,
            params_json=params,
        )
        return "Configurações salvas!"

    def impressora_testar(self) -> str:
        try:
            return str(self._impressao().testar_impressora()["mensagem"])
        except Exception as exc:  # falha do hardware vira mensagem da tela
            logger.warning("Falha ao testar impressora: %s", type(exc).__name__)
            raise ValueError("Falha ao testar a impressora. Verifique a conexão e a configuração.") from None

    # ------------------------------------------------------------------ backup
    def backup_listar(self) -> list[dict[str, str]]:
        return [
            {"nome": b["nome"], "data": b["data"], "tamanho": b["tamanho"], "criptografado": b["criptografado"]}
            for b in self.db.listar_backups()
        ]

    def backup_criar(self) -> dict[str, str]:
        ok, resultado = self.db.criar_backup()
        if not ok:
            raise ValueError(f"Erro ao criar backup: {resultado}")
        return {"mensagem": "Backup criado com sucesso!", "arquivo": os.path.basename(str(resultado))}

    def backup_exportar(self, pasta: str) -> dict[str, str]:
        ok, resultado = self.db.exportar_backup_externo(pasta)
        if not ok:
            raise ValueError(f"Erro ao exportar: {resultado}")
        return {"mensagem": "Kit de recuperação exportado.", "arquivo": os.path.basename(str(resultado).rstrip("\\/"))}

    def backup_restaurar(self, nome: Any, confirmacao: Any) -> dict[str, Any]:
        """Restaura só um backup da lista interna (por nome, nunca por caminho) e avisa para reabrir o app."""
        if str(confirmacao or "").strip() != CONFIRMACAO_RESTAURAR:
            raise ValueError(f"Confirmação obrigatória: digite {CONFIRMACAO_RESTAURAR} para restaurar.")
        alvo = next((b for b in self.db.listar_backups() if b["nome"] == nome), None)
        if alvo is None:
            raise ValueError("Backup não encontrado.")
        ok, msg = self.db.restaurar_backup(alvo["path"])
        if not ok:
            raise ValueError(str(msg))
        return {
            "mensagem": "Backup restaurado. Feche e abra o Estoke novamente para concluir a restauração.",
            "reabrir": True,
        }

    # ------------------------------------------------------------------ exportar relatório
    def relatorio_exportar(self, tipo: Any, periodo: Any, pasta: str | None) -> dict[str, str]:
        tipo_ok = str(tipo or "vendas").strip()
        periodo_ok = str(periodo or "mes").strip()
        if tipo_ok not in TIPOS_RELATORIO:
            raise ValueError(f"Tipo de relatório inválido. Use: {', '.join(TIPOS_RELATORIO)}.")
        if periodo_ok not in PERIODOS_RELATORIO:
            raise ValueError(f"Período inválido. Use: {', '.join(PERIODOS_RELATORIO)}.")
        ok, resultado = self.db.exportar_relatorio_pdf(tipo_ok, periodo_ok)
        if not ok:
            raise ValueError(str(resultado))
        nome = os.path.basename(str(resultado))
        if pasta:
            os.makedirs(pasta, exist_ok=True)
            shutil.copy2(str(resultado), os.path.join(pasta, nome))
            return {"mensagem": "Relatório salvo na pasta escolhida.", "arquivo": nome}
        return {"mensagem": "Relatório salvo na pasta de relatórios do Estoke.", "arquivo": nome}

    # ------------------------------------------------------------------ nota / recibo
    def nota_obter(self) -> dict[str, Any]:
        cfg = self.db.get_config_nota() or {}
        saida: dict[str, Any] = {k: str(cfg.get(k) or "") for k in CAMPOS_NOTA}
        saida["ambiente"] = str(cfg.get("ambiente") or "homologacao")
        saida["emitir_nfce_automatico"] = bool(cfg.get("emitir_nfce_automatico"))
        saida["logo"] = os.path.basename(str(cfg.get("empresa_logo") or ""))
        saida["segredos"] = {k: bool(str(cfg.get(k) or "").strip()) for k in SEGREDOS_NOTA}
        saida["ambientes"] = list(AMBIENTES_NFCE)
        return saida

    def _nota_do_payload(self, d: dict) -> dict[str, Any]:
        novo = {k: _texto(d.get(k), k.replace("_", " "), m) for k, m in CAMPOS_NOTA.items()}
        ambiente = _texto(d.get("ambiente"), "Ambiente", 20) or "homologacao"
        if ambiente not in AMBIENTES_NFCE:
            raise ValueError(f"Ambiente inválido. Use: {', '.join(AMBIENTES_NFCE)}.")
        novo["ambiente"] = ambiente
        novo["emitir_nfce_automatico"] = 1 if d.get("emitir_nfce_automatico") else 0
        atual = os.path.basename(str((self.db.get_config_nota() or {}).get("empresa_logo") or ""))
        novo["empresa_logo"] = atual
        return novo

    def nota_salvar(self, payload: Any) -> str:
        d = _dados(payload)
        novo = self._nota_do_payload(d)
        for chave, rotulo in SEGREDOS_NOTA.items():  # vazio mantém; só limpa com a flag explícita limpar_<chave>
            if d.get(f"limpar_{chave}") is True:
                novo[chave] = ""
            elif chave in d and str(d.get(chave) or "").strip():
                novo[chave] = _texto(d.get(chave), rotulo, 400)
        self.db.salvar_config_nota(novo)
        return "Configuração da nota salva!"

    def nota_logo(self, origem: str) -> str:
        extensao = os.path.splitext(origem)[1].lower()
        if extensao not in EXTENSOES_LOGO:
            raise ValueError("Escolha uma imagem PNG, JPG, WEBP, BMP ou GIF.")
        if not os.path.isfile(origem) or os.path.getsize(origem) > MAX_LOGO_BYTES:
            raise ValueError("Imagem inválida ou maior que 5 MB.")
        import paths

        pasta = paths.get_app_data_path("product_images")
        os.makedirs(pasta, exist_ok=True)
        nome = f"logo_empresa{extensao}"
        shutil.copy2(origem, os.path.join(pasta, nome))
        cfg = dict(self.db.get_config_nota() or {})
        cfg["empresa_logo"] = nome
        self.db.salvar_config_nota(cfg)
        return nome

    def nota_preview(self, payload: Any) -> str:
        """Gera a prévia com a última venda e devolve a imagem como data URL (o caminho do PNG não sai)."""
        preview_cfg = self._nota_do_payload(_dados(payload))
        try:
            png = self._impressao().gerar_preview_cupom(preview_cfg)["png_path"]
        except ImportError:
            raise ValueError("Biblioteca Pillow não instalada. Instale com: pip install Pillow") from None
        except RuntimeError as exc:
            raise ValueError(str(exc)) from None
        except ValueError:
            raise
        except Exception as exc:
            logger.warning("Falha na pré-visualização do cupom: %s", type(exc).__name__)
            raise ValueError("Erro ao gerar pré-visualização.") from None
        if not os.path.isfile(png) or os.path.getsize(png) > MAX_PREVIEW_BYTES:
            raise ValueError("Erro ao gerar pré-visualização.")
        with open(png, "rb") as arq:
            return "data:image/png;base64," + base64.b64encode(arq.read()).decode("ascii")

    # ------------------------------------------------------------------ calculadora
    def calcular_margem(self, custo: Any, venda: Any) -> dict[str, str]:
        from services.precificacao_service import PrecificacaoService

        r = PrecificacaoService().calcular_margem(_numero(custo), _numero(venda))
        return {
            "lucro": f"{r['lucro']:.2f}",
            "markup_pct": f"{r['markup_pct']:.1f}",
            "margem_pct": f"{r['margem_pct']:.1f}",
            "retorno_por_real": f"{r['retorno_por_real']:.2f}",
        }

    # ------------------------------------------------------------------ tipo de negócio
    def nicho_obter(self) -> dict[str, Any]:
        from services.nicho_service import NichoService

        atual = self._cfg().get_business_type() or "variados"
        nichos = [{"key": n["key"], "title": n["title"], "icon": n.get("icon", "")} for n in NichoService().listar_nichos()]
        return {"atual": atual, "nichos": nichos}

    def nicho_salvar(self, tipo: Any) -> str:
        from services.nicho_service import NichoService

        escolhido = str(tipo or "").strip()
        titulo = next((n["title"] for n in NichoService().listar_nichos() if n["key"] == escolhido), None)
        if titulo is None:
            raise ValueError("Tipo de negócio inválido.")
        self._cfg().set_business_type(escolhido)
        return f"Tipo alterado para: {titulo}. As mudanças foram salvas e valem para os menus ao recarregar a tela."

    # ------------------------------------------------------------------ credencial administrativa
    def admin_obter(self) -> dict[str, Any]:
        usuario, hash_senha = self._cfg().get_admin_credentials()
        return {"usuario": str(usuario or ""), "senha_configurada": bool(hash_senha)}

    def admin_salvar(self, payload: Any) -> str:
        d = _dados(payload)
        usuario = str(d.get("usuario") or "").strip()
        senha = str(d.get("senha") or "")
        if not usuario:
            raise ValueError("Usuário não pode ser vazio.")
        if len(senha) < 4:
            raise ValueError("Senha deve ter pelo menos 4 caracteres.")
        if senha != str(d.get("confirmacao") or ""):
            raise ValueError("As senhas não coincidem!")
        self._cfg().set_admin_credentials(usuario, senha)
        return "Credenciais atualizadas com sucesso!"
