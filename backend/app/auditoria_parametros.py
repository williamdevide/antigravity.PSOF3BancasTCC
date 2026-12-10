"""
Configuração Dinâmica de Parâmetros e Perfis de Rigor da Auditoria Técnica TCC (PSOF3).
Inspirado no modelo configurável de critérios do SQLEditor (3 perfis: Leve, Normal, Rigoroso),
permitindo ao Professor Titular ajustar limiares, descontos e whitelists para eliminar falsos negativos.
"""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import threading
from typing import Literal

from pydantic import BaseModel, Field

from .config_manager import obter_raiz_projeto

NivelRigorAuditoria = Literal["leve", "normal", "rigoroso"]

_PARAMETROS_LOCK = threading.RLock()


class ParametrosCortesMsep(BaseModel):
    nota_minima_aprovacao: float = Field(default=50.0, ge=0.0, le=100.0)
    corte_insuficiente_pct: float = Field(default=50.0, ge=10.0, le=90.0)
    corte_avancado_pct: float = Field(default=90.0, ge=55.0, le=100.0)
    reter_por_item_insuficiente_p1_p3: bool = True


class ParametrosEntregasNomenclatura(BaseModel):
    tolerar_sufixos_duplicados_pontuacao: bool = True
    exigir_docx_alem_pdf: bool = True
    exigir_pptx_alem_pdf: bool = True
    exigir_links_txt: bool = True
    desconto_nomenclatura_pct_1_1: float = Field(default=3.0, ge=0.0, le=30.0)


class ParametrosMonografiaAbnt(BaseModel):
    min_secoes_abnt_nota_cheia: int = Field(default=14, ge=4, le=14)
    peso_secoes_abnt_pct: float = Field(default=55.0, ge=10.0, le=90.0)
    peso_formatacao_abnt_pct: float = Field(default=30.0, ge=0.0, le=60.0)
    min_palavras_avancado: int = Field(default=3500, ge=500, le=20000)
    min_palavras_pleno: int = Field(default=1500, ge=200, le=10000)
    min_rfs_avancado: int = Field(default=6, ge=1, le=30)
    min_rnfs_avancado: int = Field(default=4, ge=1, le=20)
    penalizar_docx_somente_imagens: bool = True
    desconto_docx_imagens_pct: float = Field(default=10.0, ge=0.0, le=40.0)


class ParametrosBancoPersistencia(BaseModel):
    min_inserts_por_tabela_referencia: int = Field(default=20, ge=0, le=200)
    tolerar_sql_sem_inserts_se_bd_online: bool = False
    desconto_sql_zero_inserts: float = Field(default=1.5, ge=0.0, le=5.0)
    desconto_tabela_sem_insert: float = Field(default=0.35, ge=0.0, le=2.0)
    teto_desconto_parcial_inserts: float = Field(default=1.0, ge=0.0, le=4.0)
    percentual_min_ciclo_crud: int = Field(default=70, ge=10, le=100)
    penalizar_localstorage_moderado: bool = True
    desconto_localstorage_base: float = Field(default=1.0, ge=0.0, le=5.0)
    desconto_localstorage_por_chave: float = Field(default=0.4, ge=0.0, le=2.0)
    desconto_localstorage_teto: float = Field(default=2.5, ge=0.0, le=6.0)
    penalizar_json_local_servidor: bool = True
    chaves_localstorage_whitelist: list[str] = Field(
        default_factory=lambda: [
            "theme",
            "dark_mode",
            "token",
            "auth_token",
            "lang",
            "locale",
            "sidebar",
            "onboarding",
            "cookie_consent",
            "accessibility",
            "font_size",
            "filtros_ui",
        ]
    )
    hosts_banco_confiaveis_whitelist: list[str] = Field(
        default_factory=lambda: [
            "147.15.2.73",
            "sslip.io",
            "supabase.co",
            "firebaseio.com",
            "site.je",
            "fwh.is",
            "infinityfree",
            "render.com",
            "railway.app",
            "neon.tech",
            "aivencloud.com",
            "clever-cloud.com",
        ]
    )


class ParametrosDeployGithubSlides(BaseModel):
    tratar_antibot_ou_403_como_aviso: bool = True
    min_commits_avancado: int = Field(default=15, ge=1, le=200)
    min_commits_pleno: int = Field(default=5, ge=0, le=100)
    min_slides_avancado: int = Field(default=8, ge=1, le=40)
    penalizar_alerta_seguranca_backend: bool = True
    desconto_alerta_seguranca_backend: float = Field(default=1.5, ge=0.0, le=5.0)


class PerfilAuditoriaConfig(BaseModel):
    id: NivelRigorAuditoria
    nome: str
    descricao: str
    cortes_msep: ParametrosCortesMsep = Field(default_factory=ParametrosCortesMsep)
    entregas_nomenclatura: ParametrosEntregasNomenclatura = Field(
        default_factory=ParametrosEntregasNomenclatura
    )
    monografia_abnt: ParametrosMonografiaAbnt = Field(default_factory=ParametrosMonografiaAbnt)
    banco_persistencia: ParametrosBancoPersistencia = Field(
        default_factory=ParametrosBancoPersistencia
    )
    deploy_github_slides: ParametrosDeployGithubSlides = Field(
        default_factory=ParametrosDeployGithubSlides
    )


class AuditoriaParametrosConfigDoc(BaseModel):
    versao: int = 1
    perfil_ativo: NivelRigorAuditoria = "normal"
    perfis: dict[NivelRigorAuditoria, PerfilAuditoriaConfig]
    atualizado_em: str | None = None
    atualizado_por: str = ""


def criar_config_padrao_parametros() -> AuditoriaParametrosConfigDoc:
    """Cria os 3 perfis calibrados de fábrica (Leve, Normal [padrão] e Rigoroso)."""
    perfil_leve = PerfilAuditoriaConfig(
        id="leve",
        nome="Leve (Anti-Falso-Negativo)",
        descricao="Reduz rigor em desvios formais e prioriza funcionamento real do sistema e banco online.",
        cortes_msep=ParametrosCortesMsep(
            nota_minima_aprovacao=50.0,
            corte_insuficiente_pct=45.0,
            corte_avancado_pct=85.0,
            reter_por_item_insuficiente_p1_p3=True,
        ),
        entregas_nomenclatura=ParametrosEntregasNomenclatura(
            tolerar_sufixos_duplicados_pontuacao=True,
            exigir_docx_alem_pdf=False,
            exigir_pptx_alem_pdf=False,
            exigir_links_txt=True,
            desconto_nomenclatura_pct_1_1=1.0,
        ),
        monografia_abnt=ParametrosMonografiaAbnt(
            min_secoes_abnt_nota_cheia=11,
            peso_secoes_abnt_pct=60.0,
            peso_formatacao_abnt_pct=20.0,
            min_palavras_avancado=2500,
            min_palavras_pleno=1000,
            min_rfs_avancado=4,
            min_rnfs_avancado=3,
            penalizar_docx_somente_imagens=True,
            desconto_docx_imagens_pct=5.0,
        ),
        banco_persistencia=ParametrosBancoPersistencia(
            min_inserts_por_tabela_referencia=5,
            tolerar_sql_sem_inserts_se_bd_online=True,
            desconto_sql_zero_inserts=0.0,
            desconto_tabela_sem_insert=0.15,
            teto_desconto_parcial_inserts=0.5,
            percentual_min_ciclo_crud=50,
            penalizar_localstorage_moderado=True,
            desconto_localstorage_base=0.5,
            desconto_localstorage_por_chave=0.25,
            desconto_localstorage_teto=1.5,
            penalizar_json_local_servidor=True,
        ),
        deploy_github_slides=ParametrosDeployGithubSlides(
            tratar_antibot_ou_403_como_aviso=True,
            min_commits_avancado=10,
            min_commits_pleno=3,
            min_slides_avancado=6,
            penalizar_alerta_seguranca_backend=True,
            desconto_alerta_seguranca_backend=0.8,
        ),
    )

    perfil_normal = PerfilAuditoriaConfig(
        id="normal",
        nome="Normal (Padrão SENAI)",
        descricao="Calibragem oficial PSOF3 — equilíbrio entre documentação ABNT, banco em nuvem e evidências de código.",
        cortes_msep=ParametrosCortesMsep(
            nota_minima_aprovacao=50.0,
            corte_insuficiente_pct=50.0,
            corte_avancado_pct=90.0,
            reter_por_item_insuficiente_p1_p3=True,
        ),
        entregas_nomenclatura=ParametrosEntregasNomenclatura(
            tolerar_sufixos_duplicados_pontuacao=True,
            exigir_docx_alem_pdf=True,
            exigir_pptx_alem_pdf=True,
            exigir_links_txt=True,
            desconto_nomenclatura_pct_1_1=3.0,
        ),
        monografia_abnt=ParametrosMonografiaAbnt(
            min_secoes_abnt_nota_cheia=14,
            peso_secoes_abnt_pct=55.0,
            peso_formatacao_abnt_pct=30.0,
            min_palavras_avancado=3500,
            min_palavras_pleno=1500,
            min_rfs_avancado=6,
            min_rnfs_avancado=4,
            penalizar_docx_somente_imagens=True,
            desconto_docx_imagens_pct=10.0,
        ),
        banco_persistencia=ParametrosBancoPersistencia(
            min_inserts_por_tabela_referencia=20,
            tolerar_sql_sem_inserts_se_bd_online=False,
            desconto_sql_zero_inserts=1.5,
            desconto_tabela_sem_insert=0.35,
            teto_desconto_parcial_inserts=1.0,
            percentual_min_ciclo_crud=70,
            penalizar_localstorage_moderado=True,
            desconto_localstorage_base=1.0,
            desconto_localstorage_por_chave=0.4,
            desconto_localstorage_teto=2.5,
            penalizar_json_local_servidor=True,
        ),
        deploy_github_slides=ParametrosDeployGithubSlides(
            tratar_antibot_ou_403_como_aviso=True,
            min_commits_avancado=15,
            min_commits_pleno=5,
            min_slides_avancado=8,
            penalizar_alerta_seguranca_backend=True,
            desconto_alerta_seguranca_backend=1.5,
        ),
    )

    perfil_rigoroso = PerfilAuditoriaConfig(
        id="rigoroso",
        nome="Rigoroso (Auditoria Estrita)",
        descricao="Cobrança máxima em ABNT, massa de dados no .sql, nomenclatura e rastreabilidade completa.",
        cortes_msep=ParametrosCortesMsep(
            nota_minima_aprovacao=60.0,
            corte_insuficiente_pct=55.0,
            corte_avancado_pct=92.0,
            reter_por_item_insuficiente_p1_p3=True,
        ),
        entregas_nomenclatura=ParametrosEntregasNomenclatura(
            tolerar_sufixos_duplicados_pontuacao=False,
            exigir_docx_alem_pdf=True,
            exigir_pptx_alem_pdf=True,
            exigir_links_txt=True,
            desconto_nomenclatura_pct_1_1=8.0,
        ),
        monografia_abnt=ParametrosMonografiaAbnt(
            min_secoes_abnt_nota_cheia=14,
            peso_secoes_abnt_pct=50.0,
            peso_formatacao_abnt_pct=35.0,
            min_palavras_avancado=4500,
            min_palavras_pleno=2000,
            min_rfs_avancado=8,
            min_rnfs_avancado=6,
            penalizar_docx_somente_imagens=True,
            desconto_docx_imagens_pct=15.0,
        ),
        banco_persistencia=ParametrosBancoPersistencia(
            min_inserts_por_tabela_referencia=20,
            tolerar_sql_sem_inserts_se_bd_online=False,
            desconto_sql_zero_inserts=2.5,
            desconto_tabela_sem_insert=0.5,
            teto_desconto_parcial_inserts=2.0,
            percentual_min_ciclo_crud=85,
            penalizar_localstorage_moderado=True,
            desconto_localstorage_base=1.5,
            desconto_localstorage_por_chave=0.5,
            desconto_localstorage_teto=3.5,
            penalizar_json_local_servidor=True,
        ),
        deploy_github_slides=ParametrosDeployGithubSlides(
            tratar_antibot_ou_403_como_aviso=False,
            min_commits_avancado=25,
            min_commits_pleno=10,
            min_slides_avancado=10,
            penalizar_alerta_seguranca_backend=True,
            desconto_alerta_seguranca_backend=2.5,
        ),
    )

    return AuditoriaParametrosConfigDoc(
        versao=1,
        perfil_ativo="normal",
        perfis={
            "leve": perfil_leve,
            "normal": perfil_normal,
            "rigoroso": perfil_rigoroso,
        },
        atualizado_em=None,
        atualizado_por="Padrão de Fábrica SENAI",
    )


def _caminho_arquivo_parametros() -> Path:
    pasta = obter_raiz_projeto() / "backend" / "data"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "auditoria_parametros.json"


def _normalizar_lista_whitelist(itens: list[str]) -> list[str]:
    vistos: set[str] = set()
    saida: list[str] = []
    for item in itens or []:
        limpo = str(item or "").strip().lower()
        if limpo and limpo not in vistos:
            vistos.add(limpo)
            saida.append(limpo)
    return saida


def _mesclar_com_padrao(dados: dict) -> AuditoriaParametrosConfigDoc:
    padrao = criar_config_padrao_parametros()
    try:
        doc = AuditoriaParametrosConfigDoc(**dados)
    except Exception:
        return padrao

    # Garantir que os 3 perfis sempre existam e normalizar whitelists
    for chave in ("leve", "normal", "rigoroso"):
        if chave not in doc.perfis:
            doc.perfis[chave] = padrao.perfis[chave]
        else:
            p = doc.perfis[chave]
            p.banco_persistencia.chaves_localstorage_whitelist = _normalizar_lista_whitelist(
                p.banco_persistencia.chaves_localstorage_whitelist
            )
            p.banco_persistencia.hosts_banco_confiaveis_whitelist = _normalizar_lista_whitelist(
                p.banco_persistencia.hosts_banco_confiaveis_whitelist
            )
    if doc.perfil_ativo not in doc.perfis:
        doc.perfil_ativo = "normal"
    return doc


def ler_parametros_auditoria() -> AuditoriaParametrosConfigDoc:
    """Lê os parâmetros de auditoria salvos em disco ou retorna os padrões de fábrica."""
    with _PARAMETROS_LOCK:
        caminho = _caminho_arquivo_parametros()
        if not caminho.exists():
            return criar_config_padrao_parametros()
        try:
            bruto = json.loads(caminho.read_text(encoding="utf-8"))
            if isinstance(bruto, dict):
                return _mesclar_com_padrao(bruto)
        except Exception:
            pass
        return criar_config_padrao_parametros()


def salvar_parametros_auditoria(
    doc: AuditoriaParametrosConfigDoc,
    autor: str = "Professor Titular",
) -> AuditoriaParametrosConfigDoc:
    """Salva de forma atômica os parâmetros configurados em backend/data/auditoria_parametros.json."""
    with _PARAMETROS_LOCK:
        normalizado = _mesclar_com_padrao(doc.model_dump())
        normalizado.atualizado_em = datetime.now().isoformat(timespec="seconds")
        normalizado.atualizado_por = (autor or "Professor Titular").strip()

        caminho = _caminho_arquivo_parametros()
        tmp = caminho.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(normalizado.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(caminho)
        return normalizado


def resetar_parametros_auditoria(autor: str = "Professor Titular") -> AuditoriaParametrosConfigDoc:
    """Restaura os 3 perfis para os valores padrão de fábrica e persiste em disco."""
    padrao = criar_config_padrao_parametros()
    return salvar_parametros_auditoria(padrao, autor=autor)


def obter_perfil_auditoria_ativo() -> PerfilAuditoriaConfig:
    """Retorna o perfil de rigor ativo para uso imediato pelo motor tcc_auditor."""
    doc = ler_parametros_auditoria()
    return doc.perfis.get(doc.perfil_ativo) or criar_config_padrao_parametros().perfis["normal"]
