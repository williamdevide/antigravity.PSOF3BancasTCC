"""
Configuração Dinâmica de Parâmetros e Perfis de Rigor da Auditoria Técnica TCC (PSOF3).
Inspirado no modelo configurável de critérios do SQLEditor (3 perfis: Leve, Normal, Rigoroso)
e estruturado no espelho exato da Ficha de Avaliação & Defesa (Pilares 1, 2, 3 e 4; Itens 1.1 a 4.2),
permitindo ao Professor Titular ajustar cada critério, faixa de nota, bônus, desconto e whitelist.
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

SECOES_ABNT_PADRAO_14: list[str] = [
    "Capa & Folha de Rosto",
    "Resumo & Abstract",
    "Sumário",
    "Introdução & Justificativa",
    "Fundamentação Teórica",
    "Metodologia",
    "Requisitos (RF / RNF)",
    "Modelagem de BD (MER/DER & Dicionário)",
    "Prototipação & Wireframes (Figma)",
    "Arquitetura & Stack",
    "Plano de Negócios & Viabilidade",
    "Rotinas e Relatório de Testes",
    "Backlog & Cronograma Ágil",
    "Conclusão & Referências ABNT",
]

ETAPAS_ROTEIRO_SLIDES_7: list[str] = [
    "1. Capa & Identificação (1 min)",
    "2. Contexto & Dor (1.5 min)",
    "3. Solução & Proposta (1.5 min)",
    "4. Arquitetura, Stack & BD (1.5 min)",
    "5. Plano de Negócio (2.5 min)",
    "6. Demonstração / Protótipo (5-8 min)",
    "7. Conclusão & Encerramento (1 min)",
]

CRITERIOS_GUIA_PITCH_PADRAO: list[str] = [
    "Coesão e domínio equilibrado entre os integrantes da equipe",
    "Clareza na apresentação do problema, solução e viabilidade de negócio",
    "Demonstração fluida do sistema em funcionamento (sem erros críticos)",
    "Respeito ao tempo oficial da apresentação (entre mínimo e máximo)",
]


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


# ==============================================================================
# PARÂMETROS GRANULARES POR PILAR E ITEM (ESPELHO DA FICHA MSEP 1.1 A 4.2)
# ==============================================================================

class ParametrosItem12Requisitos(BaseModel):
    min_rfs_excelencia: int = Field(default=12, ge=1, le=40)
    nota_excelencia: float = Field(default=3.0, ge=0.0, le=3.0)
    nota_avancado: float = Field(default=2.85, ge=0.0, le=3.0)
    nota_pleno_secao: float = Field(default=2.4, ge=0.0, le=3.0)
    nota_ausente: float = Field(default=1.2, ge=0.0, le=3.0)


class ParametrosItem13ModelagemBd(BaseModel):
    min_tabelas_pleno: int = Field(default=3, ge=1, le=20)
    min_tabelas_avancado: int = Field(default=6, ge=1, le=30)
    min_der_aderencia_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    exigir_dicionario_dados: bool = True
    nota_completo_avancado: float = Field(default=2.9, ge=0.0, le=3.0)
    nota_completo_base: float = Field(default=2.65, ge=0.0, le=3.0)
    nota_parcial: float = Field(default=2.2, ge=0.0, le=3.0)
    nota_ausente: float = Field(default=1.2, ge=0.0, le=3.0)


class ParametrosItem14Prototipo(BaseModel):
    aceitar_telas_sem_link_externo: bool = False
    nota_link_direto: float = Field(default=2.95, ge=0.0, le=3.0)
    nota_mencao_telas: float = Field(default=2.55, ge=0.0, le=3.0)
    nota_ausente: float = Field(default=1.5, ge=0.0, le=3.0)


class ParametrosItem15Arquitetura(BaseModel):
    exigir_capitulo_arquitetura: bool = True
    nota_completo: float = Field(default=2.9, ge=0.0, le=3.0)
    nota_so_codigo: float = Field(default=2.4, ge=0.0, le=3.0)
    nota_so_doc: float = Field(default=2.0, ge=0.0, le=3.0)
    nota_ausente: float = Field(default=1.4, ge=0.0, le=3.0)


class ParametrosItem16PlanoNegocios(BaseModel):
    exigir_subtopicos_viabilidade: bool = True
    min_subtopicos_avancado: int = Field(default=3, ge=1, le=4)
    nota_completo: float = Field(default=2.85, ge=0.0, le=3.0)
    nota_parcial: float = Field(default=2.35, ge=0.0, le=3.0)
    nota_ausente: float = Field(default=1.4, ge=0.0, le=3.0)


class ParametrosItem17Testes(BaseModel):
    exigir_scripts_teste_zip_para_avancado: bool = True
    nota_doc_e_codigo: float = Field(default=3.0, ge=0.0, le=3.0)
    nota_somente_doc: float = Field(default=2.55, ge=0.0, le=3.0)
    nota_somente_codigo: float = Field(default=2.1, ge=0.0, le=3.0)
    nota_ausente: float = Field(default=1.4, ge=0.0, le=3.0)


class ParametrosItem18Backlog(BaseModel):
    exigir_backlog_e_cronograma: bool = True
    nota_completo: float = Field(default=3.75, ge=0.0, le=4.0)
    nota_parcial: float = Field(default=2.95, ge=0.0, le=4.0)
    nota_ausente: float = Field(default=2.0, ge=0.0, le=4.0)


class ParametrosPilar1Tcc(BaseModel):
    secoes_abnt_obrigatorias: list[str] = Field(default_factory=lambda: list(SECOES_ABNT_PADRAO_14))
    min_abnt_score_sem_alerta_pct: float = Field(default=75.0, ge=30.0, le=100.0)
    reter_por_formatacao_abnt_critica: bool = False
    item_1_2: ParametrosItem12Requisitos = Field(default_factory=ParametrosItem12Requisitos)
    item_1_3: ParametrosItem13ModelagemBd = Field(default_factory=ParametrosItem13ModelagemBd)
    item_1_4: ParametrosItem14Prototipo = Field(default_factory=ParametrosItem14Prototipo)
    item_1_5: ParametrosItem15Arquitetura = Field(default_factory=ParametrosItem15Arquitetura)
    item_1_6: ParametrosItem16PlanoNegocios = Field(default_factory=ParametrosItem16PlanoNegocios)
    item_1_7: ParametrosItem17Testes = Field(default_factory=ParametrosItem17Testes)
    item_1_8: ParametrosItem18Backlog = Field(default_factory=ParametrosItem18Backlog)


class ParametrosItem21Backend(BaseModel):
    nota_base: float = Field(default=5.2, ge=0.0, le=10.0)
    min_modulos_ou_rotas: int = Field(default=3, ge=1, le=20)
    bonus_modulos_rotas: float = Field(default=1.6, ge=0.0, le=5.0)
    bonus_auth: float = Field(default=1.2, ge=0.0, le=4.0)
    bonus_validacao: float = Field(default=0.8, ge=0.0, le=4.0)
    bonus_tratamento_erro: float = Field(default=0.7, ge=0.0, le=4.0)
    reconhecer_baas_serverless: bool = True
    bonus_baas_serverless: float = Field(default=1.6, ge=0.0, le=5.0)
    piso_com_alerta_seguranca: float = Field(default=4.5, ge=0.0, le=9.0)


class ParametrosItem22Frontend(BaseModel):
    nota_base: float = Field(default=5.5, ge=0.0, le=10.0)
    min_arquivos_avancado: int = Field(default=6, ge=1, le=50)
    min_paginas_avancado: int = Field(default=4, ge=1, le=30)
    bonus_estrutura_avancado: float = Field(default=2.0, ge=0.0, le=5.0)
    min_arquivos_pleno: int = Field(default=2, ge=1, le=30)
    min_paginas_pleno: int = Field(default=2, ge=1, le=20)
    bonus_estrutura_pleno: float = Field(default=1.2, ge=0.0, le=5.0)
    bonus_responsividade: float = Field(default=1.0, ge=0.0, le=4.0)
    bonus_integracao_api: float = Field(default=1.0, ge=0.0, le=4.0)


class ParametrosItem23BancoRegras(BaseModel):
    nota_bd_online_com_rls_indices: float = Field(default=9.8, ge=0.0, le=10.0)
    nota_bd_online_base: float = Field(default=9.4, ge=0.0, le=10.0)
    nota_sql_local_com_inserts: float = Field(default=7.0, ge=0.0, le=10.0)
    nota_sql_sem_inserts_offline: float = Field(default=5.0, ge=0.0, le=10.0)
    nota_sem_tabelas_sql: float = Field(default=2.0, ge=0.0, le=10.0)
    desconto_sem_uso_crud_codigo: float = Field(default=3.0, ge=0.0, le=6.0)
    desconto_persistencia_severa: float = Field(default=5.5, ge=0.0, le=8.0)
    teto_persistencia_severa: float = Field(default=3.8, ge=1.0, le=6.0)


class ParametrosItem24DeployRegras(BaseModel):
    tempo_max_rapido_ms: int = Field(default=2500, ge=300, le=15000)
    nota_deploy_e_bd_rapido: float = Field(default=4.8, ge=0.0, le=5.0)
    nota_deploy_e_bd_lento: float = Field(default=4.4, ge=0.0, le=5.0)
    nota_deploy_sem_bd_online: float = Field(default=2.2, ge=0.0, le=5.0)
    nota_deploy_offline: float = Field(default=2.0, ge=0.0, le=5.0)
    nota_sem_url_deploy: float = Field(default=1.0, ge=0.0, le=5.0)


class ParametrosItem25GithubRegras(BaseModel):
    min_readme_bytes_completo: int = Field(default=1000, ge=100, le=10000)
    penalizar_github_ausente_no_links: bool = True
    nota_completo_avancado: float = Field(default=4.85, ge=0.0, le=5.0)
    nota_completo_base: float = Field(default=4.4, ge=0.0, le=5.0)
    nota_github_e_readme_simples: float = Field(default=4.3, ge=0.0, le=5.0)
    nota_sem_readme: float = Field(default=3.7, ge=0.0, le=5.0)
    nota_sem_link_github: float = Field(default=2.2, ge=0.0, le=5.0)
    nota_ausente: float = Field(default=1.8, ge=0.0, le=5.0)
    bonus_commits_avancado: float = Field(default=0.15, ge=0.0, le=1.0)
    desconto_poucos_commits: float = Field(default=0.35, ge=0.0, le=2.0)


class ParametrosPilar2Sistema(BaseModel):
    item_2_1: ParametrosItem21Backend = Field(default_factory=ParametrosItem21Backend)
    item_2_2: ParametrosItem22Frontend = Field(default_factory=ParametrosItem22Frontend)
    item_2_3: ParametrosItem23BancoRegras = Field(default_factory=ParametrosItem23BancoRegras)
    item_2_4: ParametrosItem24DeployRegras = Field(default_factory=ParametrosItem24DeployRegras)
    item_2_5: ParametrosItem25GithubRegras = Field(default_factory=ParametrosItem25GithubRegras)


class ParametrosItem31Sabatina(BaseModel):
    qtd_perguntas_geradas: int = Field(default=4, ge=2, le=6)
    pct_sugerido_insuficiente: float = Field(default=35.0, ge=0.0, le=60.0)
    pct_sugerido_pleno: float = Field(default=75.0, ge=40.0, le=90.0)
    pct_sugerido_avancado: float = Field(default=95.0, ge=70.0, le=100.0)
    foco_conceitual_arquitetura: bool = True


class ParametrosItem32Pitch(BaseModel):
    tempo_minimo_min: int = Field(default=15, ge=5, le=40)
    tempo_maximo_min: int = Field(default=20, ge=10, le=60)
    criterios_guia_avaliador: list[str] = Field(
        default_factory=lambda: list(CRITERIOS_GUIA_PITCH_PADRAO)
    )


class ParametrosItem33SlidesRegras(BaseModel):
    min_slides_pleno: int = Field(default=5, ge=1, le=20)
    min_etapas_avancado: int = Field(default=6, ge=1, le=7)
    min_etapas_pleno: int = Field(default=5, ge=1, le=7)
    max_palavras_media_slide: int = Field(default=110, ge=40, le=300)
    etapas_obrigatorias_roteiro: list[str] = Field(
        default_factory=lambda: list(ETAPAS_ROTEIRO_SLIDES_7)
    )
    nota_excelente: float = Field(default=3.9, ge=0.0, le=4.0)
    nota_boa: float = Field(default=3.65, ge=0.0, le=4.0)
    nota_regular: float = Field(default=3.35, ge=0.0, le=4.0)
    nota_minima_pleno: float = Field(default=2.95, ge=0.0, le=4.0)
    nota_insuficiente: float = Field(default=1.8, ge=0.0, le=4.0)


class ParametrosPilar3Apresentacao(BaseModel):
    item_3_1: ParametrosItem31Sabatina = Field(default_factory=ParametrosItem31Sabatina)
    item_3_2: ParametrosItem32Pitch = Field(default_factory=ParametrosItem32Pitch)
    item_3_3: ParametrosItem33SlidesRegras = Field(default_factory=ParametrosItem33SlidesRegras)


class ParametrosPilar4Participacao(BaseModel):
    reter_nota_por_insuficiente_p4: bool = False
    item_4_1_fallback_sem_pdf: float = Field(default=6.4, ge=0.0, le=8.0)
    item_4_2_fallback_sem_pdf: float = Field(default=6.1, ge=0.0, le=7.0)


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
    pilar1_tcc: ParametrosPilar1Tcc = Field(default_factory=ParametrosPilar1Tcc)
    pilar2_sistema: ParametrosPilar2Sistema = Field(default_factory=ParametrosPilar2Sistema)
    pilar3_apresentacao: ParametrosPilar3Apresentacao = Field(
        default_factory=ParametrosPilar3Apresentacao
    )
    pilar4_participacao: ParametrosPilar4Participacao = Field(
        default_factory=ParametrosPilar4Participacao
    )


class AuditoriaParametrosConfigDoc(BaseModel):
    versao: int = 2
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
        pilar1_tcc=ParametrosPilar1Tcc(
            secoes_abnt_obrigatorias=list(SECOES_ABNT_PADRAO_14),
            min_abnt_score_sem_alerta_pct=65.0,
            reter_por_formatacao_abnt_critica=False,
            item_1_2=ParametrosItem12Requisitos(
                min_rfs_excelencia=10,
                nota_excelencia=3.0,
                nota_avancado=2.9,
                nota_pleno_secao=2.5,
                nota_ausente=1.4,
            ),
            item_1_3=ParametrosItem13ModelagemBd(
                min_tabelas_pleno=2,
                min_tabelas_avancado=4,
                min_der_aderencia_pct=40.0,
                exigir_dicionario_dados=False,
                nota_completo_avancado=2.95,
                nota_completo_base=2.7,
                nota_parcial=2.3,
                nota_ausente=1.4,
            ),
            item_1_4=ParametrosItem14Prototipo(
                aceitar_telas_sem_link_externo=True,
                nota_link_direto=2.95,
                nota_mencao_telas=2.8,
                nota_ausente=1.5,
            ),
            item_1_5=ParametrosItem15Arquitetura(
                exigir_capitulo_arquitetura=False,
                nota_completo=2.9,
                nota_so_codigo=2.65,
                nota_so_doc=2.2,
                nota_ausente=1.4,
            ),
            item_1_6=ParametrosItem16PlanoNegocios(
                exigir_subtopicos_viabilidade=False,
                min_subtopicos_avancado=2,
                nota_completo=2.85,
                nota_parcial=2.5,
                nota_ausente=1.4,
            ),
            item_1_7=ParametrosItem17Testes(
                exigir_scripts_teste_zip_para_avancado=False,
                nota_doc_e_codigo=3.0,
                nota_somente_doc=2.75,
                nota_somente_codigo=2.3,
                nota_ausente=1.4,
            ),
            item_1_8=ParametrosItem18Backlog(
                exigir_backlog_e_cronograma=False,
                nota_completo=3.75,
                nota_parcial=3.2,
                nota_ausente=2.0,
            ),
        ),
        pilar2_sistema=ParametrosPilar2Sistema(
            item_2_1=ParametrosItem21Backend(
                nota_base=5.5,
                min_modulos_ou_rotas=2,
                bonus_modulos_rotas=1.6,
                bonus_auth=1.2,
                bonus_validacao=0.8,
                bonus_tratamento_erro=0.7,
                reconhecer_baas_serverless=True,
                bonus_baas_serverless=1.6,
                piso_com_alerta_seguranca=5.0,
            ),
            item_2_2=ParametrosItem22Frontend(
                nota_base=5.8,
                min_arquivos_avancado=4,
                min_paginas_avancado=3,
                bonus_estrutura_avancado=2.0,
                min_arquivos_pleno=2,
                min_paginas_pleno=2,
                bonus_estrutura_pleno=1.2,
                bonus_responsividade=1.0,
                bonus_integracao_api=1.0,
            ),
            item_2_3=ParametrosItem23BancoRegras(
                nota_bd_online_com_rls_indices=9.8,
                nota_bd_online_base=9.4,
                nota_sql_local_com_inserts=7.2,
                nota_sql_sem_inserts_offline=5.5,
                nota_sem_tabelas_sql=2.0,
                desconto_sem_uso_crud_codigo=2.0,
                desconto_persistencia_severa=4.5,
                teto_persistencia_severa=4.2,
            ),
            item_2_4=ParametrosItem24DeployRegras(
                tempo_max_rapido_ms=3500,
                nota_deploy_e_bd_rapido=4.8,
                nota_deploy_e_bd_lento=4.5,
                nota_deploy_sem_bd_online=2.8,
                nota_deploy_offline=2.2,
                nota_sem_url_deploy=1.0,
            ),
            item_2_5=ParametrosItem25GithubRegras(
                min_readme_bytes_completo=600,
                penalizar_github_ausente_no_links=True,
                nota_completo_avancado=4.85,
                nota_completo_base=4.4,
                nota_github_e_readme_simples=4.3,
                nota_sem_readme=3.8,
                nota_sem_link_github=2.5,
                nota_ausente=1.8,
                bonus_commits_avancado=0.15,
                desconto_poucos_commits=0.2,
            ),
        ),
        pilar3_apresentacao=ParametrosPilar3Apresentacao(
            item_3_1=ParametrosItem31Sabatina(
                qtd_perguntas_geradas=4,
                pct_sugerido_insuficiente=35.0,
                pct_sugerido_pleno=75.0,
                pct_sugerido_avancado=95.0,
                foco_conceitual_arquitetura=True,
            ),
            item_3_2=ParametrosItem32Pitch(
                tempo_minimo_min=15,
                tempo_maximo_min=22,
                criterios_guia_avaliador=list(CRITERIOS_GUIA_PITCH_PADRAO),
            ),
            item_3_3=ParametrosItem33SlidesRegras(
                min_slides_pleno=5,
                min_etapas_avancado=5,
                min_etapas_pleno=4,
                max_palavras_media_slide=125,
                etapas_obrigatorias_roteiro=list(ETAPAS_ROTEIRO_SLIDES_7),
                nota_excelente=3.9,
                nota_boa=3.65,
                nota_regular=3.35,
                nota_minima_pleno=2.95,
                nota_insuficiente=1.8,
            ),
        ),
        pilar4_participacao=ParametrosPilar4Participacao(
            reter_nota_por_insuficiente_p4=False,
            item_4_1_fallback_sem_pdf=6.4,
            item_4_2_fallback_sem_pdf=6.1,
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
        pilar1_tcc=ParametrosPilar1Tcc(),
        pilar2_sistema=ParametrosPilar2Sistema(),
        pilar3_apresentacao=ParametrosPilar3Apresentacao(),
        pilar4_participacao=ParametrosPilar4Participacao(),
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
        pilar1_tcc=ParametrosPilar1Tcc(
            secoes_abnt_obrigatorias=list(SECOES_ABNT_PADRAO_14),
            min_abnt_score_sem_alerta_pct=85.0,
            reter_por_formatacao_abnt_critica=True,
            item_1_2=ParametrosItem12Requisitos(
                min_rfs_excelencia=14,
                nota_excelencia=3.0,
                nota_avancado=2.75,
                nota_pleno_secao=2.2,
                nota_ausente=1.0,
            ),
            item_1_3=ParametrosItem13ModelagemBd(
                min_tabelas_pleno=4,
                min_tabelas_avancado=7,
                min_der_aderencia_pct=70.0,
                exigir_dicionario_dados=True,
                nota_completo_avancado=2.9,
                nota_completo_base=2.55,
                nota_parcial=2.0,
                nota_ausente=1.0,
            ),
            item_1_4=ParametrosItem14Prototipo(
                aceitar_telas_sem_link_externo=False,
                nota_link_direto=2.95,
                nota_mencao_telas=2.3,
                nota_ausente=1.2,
            ),
            item_1_5=ParametrosItem15Arquitetura(
                exigir_capitulo_arquitetura=True,
                nota_completo=2.9,
                nota_so_codigo=2.1,
                nota_so_doc=1.8,
                nota_ausente=1.2,
            ),
            item_1_6=ParametrosItem16PlanoNegocios(
                exigir_subtopicos_viabilidade=True,
                min_subtopicos_avancado=3,
                nota_completo=2.85,
                nota_parcial=2.1,
                nota_ausente=1.2,
            ),
            item_1_7=ParametrosItem17Testes(
                exigir_scripts_teste_zip_para_avancado=True,
                nota_doc_e_codigo=3.0,
                nota_somente_doc=2.3,
                nota_somente_codigo=1.9,
                nota_ausente=1.2,
            ),
            item_1_8=ParametrosItem18Backlog(
                exigir_backlog_e_cronograma=True,
                nota_completo=3.75,
                nota_parcial=2.6,
                nota_ausente=1.6,
            ),
        ),
        pilar2_sistema=ParametrosPilar2Sistema(
            item_2_1=ParametrosItem21Backend(
                nota_base=4.8,
                min_modulos_ou_rotas=4,
                bonus_modulos_rotas=1.6,
                bonus_auth=1.2,
                bonus_validacao=0.8,
                bonus_tratamento_erro=0.7,
                reconhecer_baas_serverless=True,
                bonus_baas_serverless=1.6,
                piso_com_alerta_seguranca=3.5,
            ),
            item_2_2=ParametrosItem22Frontend(
                nota_base=5.0,
                min_arquivos_avancado=8,
                min_paginas_avancado=5,
                bonus_estrutura_avancado=2.0,
                min_arquivos_pleno=3,
                min_paginas_pleno=2,
                bonus_estrutura_pleno=1.2,
                bonus_responsividade=1.0,
                bonus_integracao_api=1.0,
            ),
            item_2_3=ParametrosItem23BancoRegras(
                nota_bd_online_com_rls_indices=9.8,
                nota_bd_online_base=9.4,
                nota_sql_local_com_inserts=6.5,
                nota_sql_sem_inserts_offline=4.5,
                nota_sem_tabelas_sql=2.0,
                desconto_sem_uso_crud_codigo=3.5,
                desconto_persistencia_severa=6.0,
                teto_persistencia_severa=3.5,
            ),
            item_2_4=ParametrosItem24DeployRegras(
                tempo_max_rapido_ms=1800,
                nota_deploy_e_bd_rapido=4.8,
                nota_deploy_e_bd_lento=4.1,
                nota_deploy_sem_bd_online=1.8,
                nota_deploy_offline=1.5,
                nota_sem_url_deploy=1.0,
            ),
            item_2_5=ParametrosItem25GithubRegras(
                min_readme_bytes_completo=1500,
                penalizar_github_ausente_no_links=True,
                nota_completo_avancado=4.85,
                nota_completo_base=4.4,
                nota_github_e_readme_simples=4.3,
                nota_sem_readme=3.4,
                nota_sem_link_github=1.8,
                nota_ausente=1.8,
                bonus_commits_avancado=0.15,
                desconto_poucos_commits=0.6,
            ),
        ),
        pilar3_apresentacao=ParametrosPilar3Apresentacao(
            item_3_1=ParametrosItem31Sabatina(
                qtd_perguntas_geradas=5,
                pct_sugerido_insuficiente=35.0,
                pct_sugerido_pleno=75.0,
                pct_sugerido_avancado=95.0,
                foco_conceitual_arquitetura=True,
            ),
            item_3_2=ParametrosItem32Pitch(
                tempo_minimo_min=15,
                tempo_maximo_min=20,
                criterios_guia_avaliador=list(CRITERIOS_GUIA_PITCH_PADRAO),
            ),
            item_3_3=ParametrosItem33SlidesRegras(
                min_slides_pleno=6,
                min_etapas_avancado=6,
                min_etapas_pleno=5,
                max_palavras_media_slide=95,
                etapas_obrigatorias_roteiro=list(ETAPAS_ROTEIRO_SLIDES_7),
                nota_excelente=3.9,
                nota_boa=3.65,
                nota_regular=3.35,
                nota_minima_pleno=2.95,
                nota_insuficiente=1.8,
            ),
        ),
        pilar4_participacao=ParametrosPilar4Participacao(
            reter_nota_por_insuficiente_p4=False,
            item_4_1_fallback_sem_pdf=6.4,
            item_4_2_fallback_sem_pdf=6.1,
        ),
    )

    return AuditoriaParametrosConfigDoc(
        versao=2,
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


def _normalizar_lista_preservando_ordem(itens: list[str], validos: list[str] | None = None) -> list[str]:
    vistos: set[str] = set()
    conjunto_validos = set(validos) if validos else None
    saida: list[str] = []
    for item in itens or []:
        limpo = str(item or "").strip()
        if not limpo or limpo in vistos:
            continue
        if conjunto_validos is not None and limpo not in conjunto_validos:
            continue
        vistos.add(limpo)
        saida.append(limpo)
    return saida


def _mesclar_com_padrao(dados: dict) -> AuditoriaParametrosConfigDoc:
    padrao = criar_config_padrao_parametros()
    dados_brutos = dict(dados or {})
    perfis_raw = dados_brutos.get("perfis") if isinstance(dados_brutos.get("perfis"), dict) else {}

    # Retrocompatibilidade com JSON v1: preenche sub-blocos novos ausentes por perfil
    perfis_hidratados: dict[str, dict] = {}
    for chave in ("leve", "normal", "rigoroso"):
        pad_dict = padrao.perfis[chave].model_dump()
        bruto_perfil = perfis_raw.get(chave)
        if isinstance(bruto_perfil, dict):
            combinado = {**pad_dict, **bruto_perfil}
            for bloco in (
                "cortes_msep",
                "entregas_nomenclatura",
                "monografia_abnt",
                "banco_persistencia",
                "deploy_github_slides",
                "pilar1_tcc",
                "pilar2_sistema",
                "pilar3_apresentacao",
                "pilar4_participacao",
            ):
                if isinstance(bruto_perfil.get(bloco), dict) and isinstance(pad_dict.get(bloco), dict):
                    combinado[bloco] = {**pad_dict[bloco], **bruto_perfil[bloco]}
                    for subchave, subval in pad_dict[bloco].items():
                        if isinstance(subval, dict) and isinstance(bruto_perfil[bloco].get(subchave), dict):
                            combinado[bloco][subchave] = {**subval, **bruto_perfil[bloco][subchave]}
            perfis_hidratados[chave] = combinado
        else:
            perfis_hidratados[chave] = pad_dict

    dados_brutos["perfis"] = perfis_hidratados
    try:
        doc = AuditoriaParametrosConfigDoc(**dados_brutos)
    except Exception:
        return padrao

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
            p.pilar1_tcc.secoes_abnt_obrigatorias = _normalizar_lista_preservando_ordem(
                p.pilar1_tcc.secoes_abnt_obrigatorias, SECOES_ABNT_PADRAO_14
            )
            p.pilar3_apresentacao.item_3_3.etapas_obrigatorias_roteiro = _normalizar_lista_preservando_ordem(
                p.pilar3_apresentacao.item_3_3.etapas_obrigatorias_roteiro, ETAPAS_ROTEIRO_SLIDES_7
            )
            p.pilar3_apresentacao.item_3_2.criterios_guia_avaliador = _normalizar_lista_preservando_ordem(
                p.pilar3_apresentacao.item_3_2.criterios_guia_avaliador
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
        normalizado.versao = 2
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
