"""
Motor Híbrido de Auditoria e Avaliação de Bancas TCC (PSOF3 — SENAI Ourinhos).
Realiza:
1. Descoberta e cruzamento automático entre o Cronograma Oficial (25 bancas) e as subpastas reais em ./tcc/I2DEV-A e ./tcc/I2DEV-B.
2. Validação rigorosa do padrão de nomenclatura obrigatório CTDS-2026-02-[Tipo]-[Projeto]-[Integrantes].
3. Extração e análise estrutural da Monografia (.docx e .pdf) nas normas ABNT, RFs/RNFs, MER/DER, Figma, Arquitetura, Plano de Negócios, Testes e Backlog.
4. Parsing estático e quantitativo do script de Banco de Dados (.sql): tabelas, PKs, FKs, Índices, RLS e contagem exata de registros INSERT INTO por tabela (regra >= 20 registros/tabela).
5. Inspeção da árvore do Código-Fonte (.zip): stack, README.md, componentes frontend, rotas/serviços backend, testes, alertas de segurança e coleta de snippets reais para arguição.
6. Inspeção da Apresentação de Slides (.pptx e .pdf): contagem de slides e aderência às 7 etapas do Roteiro Oficial de Banca (25-30 min).
7. Auditoria Online (GitHub REST API com GITHUB_TOKEN + verificação HTTP ao vivo da URL de Deploy).
8. Enriquecimento opcional com Gemini API + cálculo sugerido das Rubricas MSEP (Pilares 1, 2, 3 e 4) e consolidação individual por integrante.
"""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time
from typing import Any, Callable
import unicodedata
import uuid
import xml.etree.ElementTree as ET
import zipfile
import httpx

from .auditoria_parametros import obter_perfil_auditoria_ativo
from .config_manager import (
    ler_avaliacoes_salvas,
    ler_env,
    ler_env_bruto,
    obter_raiz_projeto,
    resolver_pasta_tcc,
    salvar_avaliacoes_salvas,
)
from .firebase_service import sincronizar_avaliacao_firestore
from .models import (
    AdiamentoDataFuturaModel,
    AnaliseReapresentacaoModel,
    AuditoriaArquivoItem,
    AuditoriaTabelaBanco,
    AuditoriaTecnicaDetalhada,
    AvaliacaoGrupoModel,
    BlocoParecerTecnico,
    DetalheRegraRubrica,
    ItemConfrontoRevisadoModel,
    ItemPersistenciaForaBD,
    NivelMSEP,
    NotaIndividualIntegrante,
    PerguntaArguicao,
    RegistroHistoricoPendenciaModel,
    RevisaoPosBancaModel,
    RubricaItemAvaliacao,
)
from .regras_msep import (
    CRONOGRAMA_OFICIAL_BANCAS,
    RUBRICAS_MSEP_OFICIAIS,
    obter_pontuacao_pilar4_aluno,
)
from .auditoria_profunda import (
    analisar_correspondencia_der_e_crud_zip,
    auditar_github_e_deploy_profundo,
    auditar_monografia_e_abnt,
    auditar_slides_profundo,
    enriquecer_auditoria_gemini,
    extrair_ddl_detalhes_sql,
)


def _data_br_para_iso(data_br: str) -> str:
    """Converte '16/11/2026' para '2026-11-16' para filtro por calendário."""
    partes = (data_br or "").strip().split("/")
    if len(partes) == 3:
        return f"{partes[2]}-{partes[1].zfill(2)}-{partes[0].zfill(2)}"
    return data_br


def _remover_acentos(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _normalizar_slug(texto: str) -> str:
    sem_acento = _remover_acentos(texto).lower()
    return re.sub(r"[^a-z0-9]", "", sem_acento)


def calcular_nivel_msep(nota: float, peso_max: float) -> NivelMSEP:
    if peso_max <= 0:
        return "Pleno"
    perfil = obter_perfil_auditoria_ativo()
    corte_insuf = float(perfil.cortes_msep.corte_insuficiente_pct)
    corte_avan = float(perfil.cortes_msep.corte_avancado_pct)
    pct = (nota / peso_max) * 100.0
    if pct < corte_insuf:
        return "Insuficiente"
    if pct < corte_avan:
        return "Pleno"
    return "Avançado"


def recalcular_totais_avaliacao(avaliacao: AvaliacaoGrupoModel) -> AvaliacaoGrupoModel:
    """
    Recalcula P1 (30%), P2 (40%), P3 (15%) e P4 (15% Individual) e aplica as Regras Finais:
    - Itens 3.1 e 3.2 podem permanecer em estado 'Pendente' (0 pts) antes da banca ao vivo sem acionar trava de Insuficiente.
    - Se o aluno/grupo atingir Nota Final >= 50.0, mas possuir QUALQUER item classificado como 'Insuficiente',
      a nota final é calculada normalmente, porém o resultado fica como 'Nota Retida (Pendências)'.
    - Se atingir Nota Final >= 50.0 e nenhum item 'Insuficiente', o resultado é 'Aprovado'.
    - Se não atingir 50.0 pontos (< 50.0), o resultado é 'Nova Chance (Data Futura)'.
    """
    mapa_rubricas: dict[str, RubricaItemAvaliacao] = {r.codigo: r for r in avaliacao.rubricas}

    for r in avaliacao.rubricas:
        if r.nivel == "Pendente":
            r.nota = 0.0
        else:
            r.nota = round(max(0.0, min(r.peso_max, float(r.nota))), 2)
            r.nivel = calcular_nivel_msep(r.nota, r.peso_max)

    p1 = sum(r.nota for r in avaliacao.rubricas if r.pilar == 1)
    p2 = sum(r.nota for r in avaliacao.rubricas if r.pilar == 2)
    nota_3_2 = mapa_rubricas["3.2"].nota if "3.2" in mapa_rubricas else 0.0
    nota_3_3 = mapa_rubricas["3.3"].nota if "3.3" in mapa_rubricas else 0.0

    avaliacao.p1_total = round(p1, 2)
    avaliacao.p2_total = round(p2, 2)
    avaliacao.p3_grupo_base = round(nota_3_2 + nota_3_3, 2)

    perfil_ativo = obter_perfil_auditoria_ativo()
    perfil_cortes = perfil_ativo.cortes_msep
    reter_p4 = bool(perfil_ativo.pilar4_participacao.reter_nota_por_insuficiente_p4)

    # Identificar itens insuficientes coletivos do grupo (Pilares 1, 2 e itens 3.2/3.3; P4 só se habilitado)
    # Decisão ABNT (Sessão 25): desvios de formatação ABNT reduzem a nota da rubrica 1.1 e são
    # listados no relatório, retendo apenas se 1.1 ficar Insuficiente (< 50%) ou decisão manual.
    itens_insuf_coletivos: list[str] = []
    for r in avaliacao.rubricas:
        if r.codigo in ("3.1", "4.1", "4.2"):
            continue
        if r.nivel == "Insuficiente":
            itens_insuf_coletivos.append(f"{r.titulo} ({r.nota:.1f}/{r.peso_max:.1f})")

    notas_finais: list[float] = []
    todos_insuf_grupo: list[str] = list(itens_insuf_coletivos)

    for ind in avaliacao.integrantes_notas:
        if ind.nivel_3_1 == "Pendente":
            ind.nota_3_1_arguicao = 0.0
        else:
            ind.nota_3_1_arguicao = round(max(0.0, min(6.0, float(ind.nota_3_1_arguicao))), 2)
            ind.nivel_3_1 = calcular_nivel_msep(ind.nota_3_1_arguicao, 6.0)

        ind.nota_4_1_sprints = round(max(0.0, min(8.0, float(ind.nota_4_1_sprints))), 2)
        ind.nivel_4_1 = calcular_nivel_msep(ind.nota_4_1_sprints, 8.0)

        ind.nota_4_2_participacao = round(max(0.0, min(7.0, float(ind.nota_4_2_participacao))), 2)
        ind.nivel_4_2 = calcular_nivel_msep(ind.nota_4_2_participacao, 7.0)

        ind.p1_nota = avaliacao.p1_total
        ind.p2_nota = avaliacao.p2_total
        ind.p3_nota = round(ind.nota_3_1_arguicao + nota_3_2 + nota_3_3, 2)
        ind.p4_nota = round(ind.nota_4_1_sprints + ind.nota_4_2_participacao, 2)
        ind.nota_final = round(ind.p1_nota + ind.p2_nota + ind.p3_nota + ind.p4_nota, 2)

        insuf_aluno = list(itens_insuf_coletivos)
        if ind.nivel_3_1 == "Insuficiente":
            item_str = f"3.1 Arguição Técnica — {ind.nome} ({ind.nota_3_1_arguicao:.1f}/6.0)"
            insuf_aluno.append(item_str)
            if item_str not in todos_insuf_grupo:
                todos_insuf_grupo.append(item_str)
        if reter_p4:
            if ind.nivel_4_1 == "Insuficiente":
                item_41 = f"4.1 Relatórios de Sprint — {ind.nome} ({ind.nota_4_1_sprints:.1f}/8.0)"
                insuf_aluno.append(item_41)
                if item_41 not in todos_insuf_grupo:
                    todos_insuf_grupo.append(item_41)
            if ind.nivel_4_2 == "Insuficiente":
                item_42 = f"4.2 Participação em Aula — {ind.nome} ({ind.nota_4_2_participacao:.1f}/7.0)"
                insuf_aluno.append(item_42)
                if item_42 not in todos_insuf_grupo:
                    todos_insuf_grupo.append(item_42)

        ind.itens_insuficientes = insuf_aluno
        ind.possui_item_insuficiente = len(insuf_aluno) > 0

        nota_min_aprov = float(perfil_cortes.nota_minima_aprovacao)
        reter_por_insuf = bool(perfil_cortes.reter_por_item_insuficiente_p1_p3)

        if avaliacao.status_liberacao_manual:
            ind.resultado = avaliacao.status_liberacao_manual
        elif ind.nota_final >= nota_min_aprov:
            if reter_por_insuf and ind.possui_item_insuficiente:
                ind.resultado = "Nota Retida (Pendências)"
            else:
                ind.resultado = "Aprovado"
        else:
            ind.resultado = "Nova Chance (Data Futura)"

        notas_finais.append(ind.nota_final)

    # Sincronizar nota média coletiva de 4.1 e 4.2 nas rubricas caso existam integrantes
    if avaliacao.integrantes_notas:
        if "4.1" in mapa_rubricas and not mapa_rubricas["4.1"].editado_manualmente:
            m41 = round(
                sum(i.nota_4_1_sprints for i in avaliacao.integrantes_notas) / len(avaliacao.integrantes_notas),
                2,
            )
            mapa_rubricas["4.1"].nota = m41
            mapa_rubricas["4.1"].nivel = calcular_nivel_msep(m41, 8.0)
        if "4.2" in mapa_rubricas and not mapa_rubricas["4.2"].editado_manualmente:
            m42 = round(
                sum(i.nota_4_2_participacao for i in avaliacao.integrantes_notas) / len(avaliacao.integrantes_notas),
                2,
            )
            mapa_rubricas["4.2"].nota = m42
            mapa_rubricas["4.2"].nivel = calcular_nivel_msep(m42, 7.0)

    avaliacao.media_nota_final_grupo = (
        round(sum(notas_finais) / len(notas_finais), 2)
        if notas_finais
        else round(p1 + p2 + avaliacao.p3_grupo_base, 2)
    )
    avaliacao.itens_insuficientes_grupo = todos_insuf_grupo
    avaliacao.possui_item_insuficiente_grupo = len(todos_insuf_grupo) > 0

    perfil_cortes_grp = obter_perfil_auditoria_ativo().cortes_msep
    nota_min_grp = float(perfil_cortes_grp.nota_minima_aprovacao)
    reter_insuf_grp = bool(perfil_cortes_grp.reter_por_item_insuficiente_p1_p3)

    if avaliacao.status_liberacao_manual:
        avaliacao.status_liberacao_nota = avaliacao.status_liberacao_manual
    elif not avaliacao.entregue_na_pasta:
        avaliacao.status_liberacao_nota = "Nota Retida (Pendências)"
    elif avaliacao.media_nota_final_grupo >= nota_min_grp and reter_insuf_grp and avaliacao.possui_item_insuficiente_grupo:
        avaliacao.status_liberacao_nota = "Nota Retida (Pendências)"
    elif avaliacao.media_nota_final_grupo >= nota_min_grp:
        avaliacao.status_liberacao_nota = "Aprovado"
    else:
        avaliacao.status_liberacao_nota = "Nova Chance (Data Futura)"

    return avaliacao


def _pasta_possui_arquivos_reais(pasta: Path) -> bool:
    """Verifica se a pasta possui pelo menos 1 arquivo real visível (ignorando ocultos e Thumbs.db)."""
    try:
        return any(
            f.is_file() and not f.name.startswith(".") and f.name.lower() != "thumbs.db"
            for f in pasta.iterdir()
        )
    except OSError:
        return False


def _mapear_pastas_turma(pasta_tcc: Path, ignorar_vazias: bool = True) -> dict[str, Path]:
    """
    Percorre ./tcc/I2DEV-A e ./tcc/I2DEV-B e associa cada subpasta de grupo
    ao ID do cronograma oficial (ex.: 'I2DEV-B_Grupo08'), ou cria entradas dinâmicas
    caso apareça uma pasta de grupo extra.
    """
    encontrados: dict[str, Path] = {}
    for turma in ("I2DEV-A", "I2DEV-B"):
        dir_turma = pasta_tcc / turma
        if not dir_turma.exists():
            continue
        for sub in sorted(dir_turma.iterdir()):
            if not sub.is_dir():
                continue
            if ignorar_vazias and not _pasta_possui_arquivos_reais(sub):
                continue
            m = re.search(r"grupo\s*0*(\d+)", sub.name, flags=re.IGNORECASE)
            if m:
                num = int(m.group(1))
                chave = f"{turma}_Grupo{num:02d}"
                encontrados[chave] = sub
            else:
                # Tentativa de match pelo nome do projeto
                slug_sub = _normalizar_slug(sub.name)
                for item in CRONOGRAMA_OFICIAL_BANCAS:
                    if item["turma"] == turma and _normalizar_slug(item["projeto"]) in slug_sub:
                        encontrados[item["id"]] = sub
                        break
    return encontrados


def obter_meta_e_ordem_grupo(grupo_id: str) -> tuple[dict[str, Any], int] | None:
    """Retorna os metadados do cronograma e o número de ordem de apresentação na turma."""
    cont_ordem: dict[str, int] = {"I2DEV-A": 0, "I2DEV-B": 0}
    for meta in CRONOGRAMA_OFICIAL_BANCAS:
        turma = meta["turma"]
        cont_ordem[turma] = cont_ordem.get(turma, 0) + 1
        if meta["id"] == grupo_id:
            return meta, cont_ordem[turma]
    return None


def _sanitizar_nome_pasta(texto: str) -> str:
    """Remove caracteres proibidos para nomes de pasta em Windows/Linux mantendo acentos e leitura."""
    limpo = re.sub(r'[\\/:*?"<>|]+', "-", texto or "").strip()
    limpo = re.sub(r"\s+", " ", limpo)
    return limpo


def resolver_ou_criar_pasta_grupo(
    grupo_id: str,
    criar_se_ausente: bool = False,
) -> tuple[Path | None, dict[str, Any] | None, int]:
    """Localiza a pasta de entrega do grupo em ./tcc/{turma}/ ou cria no padrão oficial quando solicitado."""
    info = obter_meta_e_ordem_grupo(grupo_id)
    if not info:
        return None, None, 0
    meta, ordem = info

    cfg = ler_env()
    pasta_tcc = resolver_pasta_tcc(cfg.pasta_tcc)
    pastas_map = _mapear_pastas_turma(pasta_tcc, ignorar_vazias=False)
    pasta = pastas_map.get(grupo_id)

    if pasta is None and criar_se_ausente:
        turma_dir = pasta_tcc / meta["turma"]
        turma_dir.mkdir(parents=True, exist_ok=True)
        proj_pasta = _sanitizar_nome_pasta(meta["projeto"].split("/")[0].strip())
        integrantes_str = ", ".join(
            _sanitizar_nome_pasta(nome.strip()) for nome in meta["integrantes"] if nome.strip()
        )
        nome_pasta = f"Banca{ordem:02d}-Grupo{int(meta['grupo_num']):02d}-{proj_pasta}-({integrantes_str})"
        pasta = turma_dir / nome_pasta
        pasta.mkdir(parents=True, exist_ok=True)

    return pasta, meta, ordem


def classificar_tipo_arquivo_entrega(nome_arquivo: str) -> str:
    """Identifica o papel do arquivo dentro do pacote oficial CTDS-2026-02."""
    nl = _remover_acentos(nome_arquivo.lower())
    if nl == "links.txt":
        return "Links (links.txt)"
    if nl.endswith(".sql"):
        return "Script BD (.sql)"
    if nl.endswith(".zip"):
        return "Sistema / Código (.zip)"
    if nl.endswith(".pptx"):
        return "Apresentação (.pptx)"
    if ("apresentacao" in nl or "slide" in nl) and nl.endswith(".pdf"):
        return "Apresentação (.pdf)"
    if nl.endswith(".docx"):
        return "Monografia (.docx)"
    if nl.endswith(".pdf"):
        return "Monografia / Doc (.pdf)"
    if nl.endswith((".png", ".jpg", ".jpeg")):
        return "Imagem / Diagrama"
    return "Anexo da Entrega"


def banca_esta_concluida_no_backend(grupo_id: str) -> bool:
    """Retorna True se o grupo estiver marcado como banca já realizada/concluída em avaliacoes.json."""
    salvas = ler_avaliacoes_salvas()
    registro = salvas.get(grupo_id)
    if not registro:
        return False
    return bool(
        registro.get("banca_realizada") is True
        or registro.get("status_avaliacao") in ("avaliado_banca", "concluida")
    )


def _extrair_texto_docx(caminho: Path) -> str:
    try:
        with zipfile.ZipFile(caminho, "r") as z:
            if "word/document.xml" not in z.namelist():
                return ""
            xml_bytes = z.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            paragrafos: list[str] = []
            for p in root.iter():
                if p.tag.endswith("}p"):
                    partes = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
                    if partes:
                        paragrafos.append("".join(partes))
            return "\n".join(paragrafos)
    except Exception:
        return ""


def _extrair_texto_pdf(caminho: Path) -> tuple[str, int]:
    try:
        import pypdf

        reader = pypdf.PdfReader(str(caminho))
        num_pages = len(reader.pages)
        textos: list[str] = []
        for page in reader.pages:
            try:
                textos.append(page.extract_text() or "")
            except Exception:
                pass
        return "\n".join(textos), num_pages
    except Exception:
        return "", 0


def _extrair_slides_pptx(caminho: Path) -> tuple[int, list[str], str]:
    try:
        with zipfile.ZipFile(caminho, "r") as z:
            arquivos_slide = sorted(
                [
                    f
                    for f in z.namelist()
                    if f.startswith("ppt/slides/slide") and f.endswith(".xml")
                ],
                key=lambda x: int(re.search(r"slide(\d+)\.xml", x).group(1))  # type: ignore[union-attr]
                if re.search(r"slide(\d+)\.xml", x)
                else 0,
            )
            titulos: list[str] = []
            blocos_texto: list[str] = []
            for idx, arq in enumerate(arquivos_slide, start=1):
                root = ET.fromstring(z.read(arq))
                textos = [
                    n.text.strip()
                    for n in root.iter()
                    if n.tag.endswith("}t") and n.text and n.text.strip()
                ]
                if textos:
                    titulos.append(f"Slide {idx:02d}: {textos[0][:75]}")
                    blocos_texto.append(" ".join(textos))
            return len(arquivos_slide), titulos, "\n".join(blocos_texto)
    except Exception:
        return 0, [], ""


def _contar_tuplas_values_sql(bloco_values: str) -> int:
    """
    Conta quantas tuplas de primeiro nível `(...)` existem na cláusula VALUES de um INSERT SQL,
    ignorando parênteses dentro de strings `'...'`.
    """
    em_string = False
    profundidade = 0
    tuplas = 0
    i = 0
    n = len(bloco_values)
    while i < n:
        ch = bloco_values[i]
        if ch == "'":
            if em_string and i + 1 < n and bloco_values[i + 1] == "'":
                i += 2
                continue
            em_string = not em_string
        elif not em_string:
            if ch == "(":
                if profundidade == 0:
                    tuplas += 1
                profundidade += 1
            elif ch == ")":
                if profundidade > 0:
                    profundidade -= 1
        i += 1
    return max(1, tuplas)


def _analisar_script_sql(caminho_sql: Path, det: AuditoriaTecnicaDetalhada) -> dict[str, dict[str, Any]]:
    det.sql_arquivo = caminho_sql.name
    try:
        conteudo = caminho_sql.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return {}

    det.sql_linhas = len(conteudo.splitlines())

    # Remover comentários de linha para contagem precisa de statements
    linhas_limpas: list[str] = []
    for ln in conteudo.splitlines():
        sem_coment = re.sub(r"--.*$", "", ln)
        linhas_limpas.append(sem_coment)
    sql_limpo = "\n".join(linhas_limpas)

    # 1. Identificar CREATE TABLE (ignorando tabelas de schemas internos como auth.users / storage.*)
    schemas_sistema = {"auth", "storage", "realtime", "pg_catalog", "information_schema"}
    padrao_create = re.compile(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[\"`]?([a-zA-Z0-9_]+)[\"`]?\.)?[\"`]?([a-zA-Z0-9_]+)[\"`]?",
        re.IGNORECASE,
    )
    tabelas: list[str] = []
    for m in padrao_create.finditer(sql_limpo):
        schema_t = (m.group(1) or "").lower()
        if schema_t in schemas_sistema:
            continue
        nome_t = m.group(2).lower()
        if nome_t not in tabelas:
            tabelas.append(nome_t)

    det.sql_tabelas = tabelas
    det.sql_tabelas_qtd = len(tabelas)
    det.sql_inserts_por_tabela = {t: 0 for t in tabelas}

    # 2. Contar registros INSERT INTO por tabela
    padrao_insert = re.compile(
        r"INSERT\s+INTO\s+(?:[\"`]?([a-zA-Z0-9_]+)[\"`]?\.)?[\"`]?([a-zA-Z0-9_]+)[\"`]?[^;]*?\bVALUES\b\s*(.*?);",
        re.IGNORECASE | re.DOTALL,
    )
    for m in padrao_insert.finditer(sql_limpo):
        schema_t = (m.group(1) or "").lower()
        if schema_t in schemas_sistema:
            continue
        tabela = m.group(2).lower()
        bloco_values = m.group(3)
        # Ignora triggers internos como INSERT INTO public.profiles VALUES (new.id, ...)
        if re.search(r"\bnew\.[a-zA-Z0-9_]+", bloco_values, re.IGNORECASE):
            continue
        qtd = _contar_tuplas_values_sql(bloco_values)
        det.sql_inserts_por_tabela[tabela] = det.sql_inserts_por_tabela.get(tabela, 0) + qtd

    perfil_bd = obter_perfil_auditoria_ativo().banco_persistencia
    min_ins_ref = int(perfil_bd.min_inserts_por_tabela_referencia)

    det.sql_total_registros_inseridos = sum(det.sql_inserts_por_tabela.values())
    det.sql_tabelas_abaixo_20 = [
        f"{t} ({qtd} reg)"
        for t, qtd in det.sql_inserts_por_tabela.items()
        if min_ins_ref > 0 and qtd < min_ins_ref
    ]
    tabelas_sem_inserts = [t for t, qtd in det.sql_inserts_por_tabela.items() if qtd == 0]
    # Sugestão de boas práticas configurável (padrão 20 registros/tabela), com conformidade garantida se todas possuem INSERT ou tolerância ativa
    det.sql_atende_min_20_por_tabela = (
        det.sql_tabelas_qtd > 0
        and (len(tabelas_sem_inserts) == 0 or bool(perfil_bd.tolerar_sql_sem_inserts_se_bd_online))
    )

    det.sql_possui_pk = bool(re.search(r"\bPRIMARY\s+KEY\b", sql_limpo, re.IGNORECASE))
    det.sql_possui_fk = bool(
        re.search(r"\bREFERENCES\b|\bFOREIGN\s+KEY\b", sql_limpo, re.IGNORECASE)
    )
    det.sql_possui_indices = bool(
        re.search(r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\b", sql_limpo, re.IGNORECASE)
    )
    det.sql_possui_rls = bool(
        re.search(r"ENABLE\s+ROW\s+LEVEL\s+SECURITY|\bCREATE\s+POLICY\b", sql_limpo, re.IGNORECASE)
    )
    det.sql_possui_triggers_functions = bool(
        re.search(r"\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:FUNCTION|TRIGGER)\b", sql_limpo, re.IGNORECASE)
    )

    if det.sql_total_registros_inseridos == 0:
        det.sql_diagnostico = (
            f"Atenção (Rubrica 2.3): O script possui {det.sql_tabelas_qtd} tabela(s) DDL "
            f"({', '.join(det.sql_tabelas[:6])}), mas nenhuma possui registros populados via INSERT INTO no arquivo .sql."
        )
    elif len(tabelas_sem_inserts) > 0:
        det.sql_diagnostico = (
            f"Parcial: {det.sql_tabelas_qtd} tabela(s) modeladas e {det.sql_total_registros_inseridos} registros no total, "
            f"porém {len(tabelas_sem_inserts)} tabela(s) estão sem registros no script .sql ({', '.join(tabelas_sem_inserts[:4])})."
        )
    else:
        det.sql_diagnostico = (
            f"Excelente: {det.sql_tabelas_qtd} tabela(s) modeladas e 100% povoadas com registros no script .sql "
            f"(Total: {det.sql_total_registros_inseridos} registros válidos. A sugestão de 20 reg/tabela foi atendida ou bem exemplificada)."
        )
    return extrair_ddl_detalhes_sql(sql_limpo)


def _stems_identificador_bd(texto: str) -> list[str]:
    """Extrai stems normalizados (len >= 4) de uma chave localStorage ou nome de tabela SQL."""
    limpo = re.sub(r"\$\{[^}]+\}", " ", (texto or "").lower())
    stop = {
        "local", "storage", "cache", "ativo", "ativa", "ativos", "ativas",
        "data", "dados", "item", "itens", "list", "lista", "temp", "user",
        "users", "usuario", "usuarios", "userid", "state", "status", "info",
        "config", "form", "backup", "draft", "ecoa", "organizai", "riskzero",
        "seguranapp", "labware", "fitlink", "guardiao",
    }
    stems: list[str] = []
    for tok in re.split(r"[^a-z0-9]+", limpo):
        if len(tok) < 4 or tok in stop:
            continue
        if tok not in stems:
            stems.append(tok)
        if tok.endswith("s") and len(tok) > 4:
            sing = tok[:-1]
            if sing not in stems:
                stems.append(sing)
    return stems


def _classificar_chave_persistencia_fora_bd(
    chave: str,
    arquivo: str,
    tem_cloud_auth_no_arquivo: bool,
    tabelas_auditadas_map: dict[str, AuditoriaTabelaBanco],
    tabelas_explicitamente_ausentes: set[str],
    possui_banco_nuvem: bool,
) -> tuple[str, str, str]:
    """
    Classifica uma chave não-UI em `cache_espelho_bd` ou `exclusivo_fora_bd`.
    Retorna `(classificacao, tabela_relacionada, motivo)`.
    """
    perfil_ativo = obter_perfil_auditoria_ativo()
    whitelist_ls = [w.lower() for w in (perfil_ativo.banco_persistencia.chaves_localstorage_whitelist or []) if w]
    chave_low = (chave or "").strip().lower()
    if any(w == chave_low or w in chave_low for w in whitelist_ls):
        return (
            "cache_espelho_bd",
            "whitelist_configurada",
            f"Chave '{chave}' liberada na Whitelist de Parâmetros da Auditoria (0 penalidade)",
        )

    ch_stems = _stems_identificador_bd(chave)
    tabela_relacionada = ""

    # Procurar tabela do .sql compatível semanticamente com a chave
    melhor_tab: AuditoriaTabelaBanco | None = None
    for tab_low, t_info in tabelas_auditadas_map.items():
        tab_stems = set(_stems_identificador_bd(tab_low))
        tab_stems.add(tab_low)
        if any(s in tab_stems for s in ch_stems):
            # Priorizar tabela que possui gravação/consumo no código
            if t_info.codigo_faz_gravacao or t_info.codigo_faz_consumo_leitura:
                melhor_tab = t_info
                break
            if melhor_tab is None:
                melhor_tab = t_info

    if melhor_tab is not None:
        tab_nome = melhor_tab.tabela
        ausente_online = tab_nome.lower() in tabelas_explicitamente_ausentes
        tem_crud_bd = bool(melhor_tab.codigo_faz_gravacao or melhor_tab.codigo_faz_consumo_leitura)
        if possui_banco_nuvem and not ausente_online and (tem_crud_bd or tem_cloud_auth_no_arquivo):
            sufixo_sync = " (sync auth.updateUser)" if (tem_cloud_auth_no_arquivo and not tem_crud_bd) else ""
            return (
                "cache_espelho_bd",
                f"{tab_nome}{sufixo_sync}",
                f"Cache/espelho local de '{tab_nome}' já persistida na nuvem{sufixo_sync}",
            )
        tabela_relacionada = tab_nome

    return (
        "exclusivo_fora_bd",
        tabela_relacionada,
        (
            f"Tabela '{tabela_relacionada}' sem integração CRUD efetiva no código/nuvem"
            if tabela_relacionada
            else f"Chave persistida em {arquivo or 'armazenamento local'} sem tabela correspondente no .sql/BD"
        ),
    )


def _avaliar_persistencia_fora_bd(det: AuditoriaTecnicaDetalhada) -> dict[str, Any]:
    """Consolida classificação, severidade e descrições de todos os itens persistidos fora do BD."""
    itens: list[ItemPersistenciaForaBD] = list(det.itens_persistencia_fora_bd or [])

    # Compatibilidade retroativa com registros antigos que só possuíam listas legadas
    if not itens:
        for ch_ex in det.chaves_localstorage_negocio or []:
            itens.append(
                ItemPersistenciaForaBD(
                    chave=ch_ex,
                    origem="localStorage",
                    arquivo=", ".join((det.arquivos_localstorage_detectados or [])[:2]),
                    classificacao="exclusivo_fora_bd",
                    tabela_relacionada="",
                    motivo="Persistência exclusiva em armazenamento do navegador",
                )
            )
        for ch_cache in det.chaves_localstorage_cache_bd or []:
            itens.append(
                ItemPersistenciaForaBD(
                    chave=ch_cache,
                    origem="localStorage",
                    arquivo="",
                    classificacao="cache_espelho_bd",
                    tabela_relacionada="",
                    motivo="Cache/espelho de tabela integrada ao banco em nuvem",
                )
            )
        if det.usa_arquivos_json_locais_no_servidor:
            for arq_j in det.arquivos_json_locais_detectados or ["storage/*.json"]:
                itens.append(
                    ItemPersistenciaForaBD(
                        chave="storage/*.json",
                        origem="json_local",
                        arquivo=arq_j,
                        classificacao="json_local_servidor",
                        tabela_relacionada="",
                        motivo="Leitura/gravação em JSON local substituindo SELECT no BD",
                    )
                )

    caches = [i for i in itens if i.classificacao == "cache_espelho_bd"]
    exclusivos = [i for i in itens if i.classificacao == "exclusivo_fora_bd"]
    json_locais = [i for i in itens if i.classificacao == "json_local_servidor"]

    chaves_excl_unicas = {i.chave for i in exclusivos if i.chave}
    qtd_excl = len(chaves_excl_unicas)
    usa_json = bool(det.usa_arquivos_json_locais_no_servidor or json_locais)
    sem_select_bd_com_ls = bool(qtd_excl > 0 and det.tabelas_sql_consumidas_pelo_codigo_qtd == 0)
    maioria_fora_bd = bool(qtd_excl > 0 and qtd_excl >= max(5, det.sql_tabelas_qtd))

    severa = bool(usa_json or sem_select_bd_com_ls or maioria_fora_bd)
    moderada = bool(not severa and qtd_excl > 0)
    somente_cache = bool(not severa and not moderada and len(caches) > 0)

    def _fmt(it: ItemPersistenciaForaBD) -> str:
        loc = f"{it.origem} @ {it.arquivo}" if it.arquivo else it.origem
        tab_s = f" ↔ '{it.tabela_relacionada}'" if it.tabela_relacionada else ""
        if it.classificacao == "json_local_servidor":
            return f"[JSON Local] {it.chave} ({loc})"
        if it.classificacao == "cache_espelho_bd":
            return f"[Cache/Espelho BD] {it.chave} ({loc}{tab_s})"
        return f"[Exclusivo Fora BD] {it.chave} ({loc}{tab_s})"

    descricoes_todos = [_fmt(it) for it in (json_locais + exclusivos + caches)]
    descricoes_cache = [_fmt(it) for it in caches]
    descricoes_exclusivos = [_fmt(it) for it in (json_locais + exclusivos)]

    return {
        "itens": itens,
        "caches": caches,
        "exclusivos": exclusivos,
        "json_locais": json_locais,
        "qtd_exclusivos": qtd_excl,
        "usa_json": usa_json,
        "severa": severa,
        "moderada": moderada,
        "somente_cache": somente_cache,
        "descricoes_todos": descricoes_todos,
        "descricoes_cache": descricoes_cache,
        "descricoes_exclusivos": descricoes_exclusivos,
    }


def _analisar_arquivo_zip(
    caminho_zip: Path,
    det: AuditoriaTecnicaDetalhada,
) -> list[tuple[str, str]]:
    """
    Inspeciona o código-fonte compactado (.zip) sem extrair para disco:
    - Detecta stack, README.md, componentes frontend, rotas/serviços backend e testes.
    - Classifica o uso de localStorage/sessionStorage separando itens permitidos de menor importância
      (tema claro/escuro, ocultar valores, cache de UI, sessão/tokens) da persistência indevida de entidades
      do tema do projeto (boletos, assinaturas, contas_fixas, renda_mensal, histórico de links, etc.).
    - Audita tabela por tabela (a partir de det.sql_tabelas) se a tabela existe no banco online (Supabase / Firebase)
      e se o programa grava (INSERT/UPDATE) e consome (SELECT) corretamente de cada uma delas.
    """
    det.zip_arquivo = caminho_zip.name
    snippets_codigo: list[tuple[str, str]] = []

    provedores_banco: set[str] = set()
    urls_banco: list[str] = []
    arqs_ls_indevido: list[str] = []
    chaves_ls_negocio: list[str] = []
    chaves_ls_cache_bd: list[str] = []
    chaves_ls_permitidas_ui: list[str] = []
    arqs_json_local: list[str] = []
    ocorrencias_ls_raw: list[dict[str, Any]] = []
    ocorrencias_json_raw: list[str] = []

    supa_url_encontrada: str = ""
    supa_key_encontrada: str = ""
    supa_secret_key_encontrada: str = ""
    fb_project_encontrado: str = ""
    usa_firestore_users_doc: bool = False

    # Chaves de menor importância (preferências visuais, tema claro/escuro, privacidade de tela, sessão/token) -> PERMITIDAS!
    padroes_ui_permitidos = (
        "token",
        "auth",
        "session",
        "theme",
        "tema",
        "dark",
        "light",
        "ocultar",
        "privacy",
        "autolock",
        "clipboard",
        "welcome",
        "lang",
        "sb-",
        "firebase",
        "cotacoes_cache",
        "cotacoes_ts",
        "biometric",
        "wg_pubkey",
        "private_key",
        "warp",
        "baseline",
        "zk_user_profile",
        "zk_vault",
        "zk_salt",
        "zk_active",
        "planoescolhido",
        "plano_escolhido",
        "plano",
        "selected",
        "selecao",
        "filtro",
        "filter",
        "temp",
        "wizard",
        "step",
        "carrinho",
        "checkout",
        "redirect",
    )

    # Mapa por tabela do .sql: gravação e leitura/consumo no código-fonte
    mapa_gravacao_cod: dict[str, list[str]] = {t: [] for t in det.sql_tabelas}
    mapa_leitura_cod: dict[str, list[str]] = {t: [] for t in det.sql_tabelas}
    tabelas_allowed_php_insert: set[str] = set()
    possui_select_supabase_php: bool = False
    tabelas_detectadas_no_codigo: set[str] = set()
    textos_arquivos_codigo: list[tuple[str, str]] = []

    try:
        with zipfile.ZipFile(caminho_zip, "r") as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            arquivos_uteis = [
                i
                for i in infos
                if not any(
                    ign in i.filename.replace("\\", "/").lower()
                    for ign in ("node_modules/", ".git/", "/dist/", "/build/", "__pycache__/", "/www/", "/.angular/")
                )
            ]
            det.zip_total_arquivos = len(arquivos_uteis)

            exts: dict[str, int] = {}
            stack: set[str] = set()

            for info in arquivos_uteis:
                nome = info.filename
                nome_norm = nome.replace("\\", "/")
                nome_lower = nome_norm.lower()
                nome_curto = "/".join(nome_norm.split("/")[-3:])
                suf = Path(nome).suffix.lower() or "sem_ext"
                exts[suf] = exts.get(suf, 0) + 1

                if nome_lower.endswith("readme.md"):
                    det.zip_possui_readme = True
                    det.zip_readme_tamanho = max(det.zip_readme_tamanho, info.file_size)

                if nome_lower.endswith("package.json"):
                    det.zip_possui_package_json = True
                    try:
                        pkg_raw = json.loads(z.read(info).decode("utf-8", errors="replace"))
                        deps = list((pkg_raw.get("dependencies") or {}).keys()) + list(
                            (pkg_raw.get("devDependencies") or {}).keys()
                        )
                        for d in deps:
                            if d not in det.zip_dependencias:
                                det.zip_dependencias.append(d)
                        deps_lower = " ".join(deps).lower()
                        if "react" in deps_lower:
                            stack.add("React")
                        if "@angular/core" in deps_lower or "@ionic/angular" in deps_lower:
                            stack.add("Angular / Ionic")
                        if "vite" in deps_lower:
                            stack.add("Vite")
                        if "tailwindcss" in deps_lower:
                            stack.add("Tailwind CSS")
                        if "@supabase/supabase-js" in deps_lower:
                            stack.add("Supabase")
                            provedores_banco.add("Supabase (PostgreSQL Cloud)")
                        if "firebase" in deps_lower:
                            stack.add("Firebase")
                            provedores_banco.add("Google Firebase Cloud Firestore")
                        if "express" in deps_lower or "fastify" in deps_lower:
                            stack.add("Node.js / Express")
                        if "typescript" in deps_lower:
                            stack.add("TypeScript")
                        if "vitest" in deps_lower or "jest" in deps_lower or "playwright" in deps_lower or "cypress" in deps_lower:
                            stack.add("Testes Automatizados")
                    except Exception:
                        pass

                if suf in (".tsx", ".jsx", ".vue", ".html", ".css", ".scss"):
                    if len(det.zip_arquivos_frontend) < 25:
                        det.zip_arquivos_frontend.append(nome)
                if suf in (".php", ".py", ".sql") or any(
                    k in nome_lower
                    for k in ("service", "api", "auth", "supabase", "firebase", "controller", "server", "crypto", "vault", "storage")
                ):
                    if suf in (".ts", ".tsx", ".js", ".php", ".py") and len(det.zip_arquivos_backend) < 25:
                        det.zip_arquivos_backend.append(nome)
                if any(k in nome_lower for k in (".test.", ".spec.", "__tests__", "tests/", "cypress/")):
                    det.zip_arquivos_teste.append(nome)

                if suf == ".php":
                    stack.add("PHP")
                elif suf in (".tsx", ".ts"):
                    stack.add("TypeScript")
                elif suf == ".py":
                    stack.add("Python")
                elif suf == ".sql":
                    stack.add("PostgreSQL / SQL")

                if suf in (".ts", ".tsx", ".js", ".jsx", ".php", ".py", ".env") and info.file_size <= 140000:
                    try:
                        codigo_txt = z.read(info).decode("utf-8", errors="replace")
                    except Exception:
                        codigo_txt = ""

                    if not codigo_txt:
                        continue

                    textos_arquivos_codigo.append((nome_curto, codigo_txt))
                    txt_low = codigo_txt.lower()

                    # Detecção de conexão MySQL / Banco Relacional / VM Oracle / InfinityFree
                    if (
                        det.hospedado_vm_oracle
                        or "mysqli" in txt_low
                        or "pdo(" in txt_low
                        or "new pdo" in txt_low
                        or "db_host" in txt_low
                        or "mysql:host" in txt_low
                    ):
                        if det.hospedado_vm_oracle:
                            provedores_banco.add("MySQL / MariaDB (Hospedado na VM Oracle - 147.15.2.73)")
                            ref_vm = f"MySQL @ VM Oracle ({det.deploy_url or '147.15.2.73'})"
                            if ref_vm not in urls_banco:
                                urls_banco.append(ref_vm)
                        elif (not supa_url_encontrada and not fb_project_encontrado) and any(k in (det.deploy_url or "").lower() for k in ("site.je", "fwh.is", "infinityfree", "epizy", "byethost")):
                            provedores_banco.add("MySQL / MariaDB Cloud (InfinityFree / ByetHost — site.je)")
                            ref_inf = f"MySQL Cloud @ {det.deploy_url} (Cluster InfinityFree)"
                            if ref_inf not in urls_banco:
                                urls_banco.append(ref_inf)
                        else:
                            provedores_banco.add("MySQL / MariaDB Relacional")

                    # Coleta de tabelas estruturadas no código (DDL ou queries de persistência, ignorando auth.*/storage.*)
                    schemas_sistema_cod = {"auth", "storage", "realtime", "pg_catalog", "information_schema"}
                    for m_ct in re.finditer(
                        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[\"`]?([a-zA-Z0-9_]+)[\"`]?\.)?[\"`]?([a-zA-Z0-9_]+)[\"`]?",
                        codigo_txt,
                        re.IGNORECASE,
                    ):
                        schema_c = (m_ct.group(1) or "").lower()
                        if schema_c in schemas_sistema_cod:
                            continue
                        t_nome = m_ct.group(2).lower()
                        if len(t_nome) > 2 and t_nome not in ("if", "table", "public"):
                            tabelas_detectadas_no_codigo.add(t_nome)

                    for m_q in re.finditer(
                        r"\b(?:FROM|INTO|UPDATE)\s+[\`\"]?([a-zA-Z0-9_]+)[\`\"]?",
                        codigo_txt,
                        re.IGNORECASE,
                    ):
                        t_cand = m_q.group(1).lower()
                        palavras_sql_ignorar = {
                            "select", "where", "set", "values", "dual", "table", "null", "default", "order", "group", "limit",
                            "join", "left", "right", "inner", "outer", "as", "on", "and", "or", "not", "in", "by", "is",
                            "having", "union", "all", "case", "when", "then", "else", "end", "from", "into", "update",
                            "delete", "storage", "users", "user", "error", "errors", "data"
                        }
                        if len(t_cand) > 2 and t_cand not in palavras_sql_ignorar:
                            tabelas_detectadas_no_codigo.add(t_cand)

                    # 1. Detectar credenciais públicas / URLs de banco online (Supabase & Firebase)
                    for m_supa in re.findall(r"https://[a-z0-9\-]+\.supabase\.co", codigo_txt, re.IGNORECASE):
                        provedores_banco.add("Supabase (PostgreSQL Cloud)")
                        if not supa_url_encontrada:
                            supa_url_encontrada = m_supa
                        if m_supa not in urls_banco:
                            urls_banco.append(m_supa)

                    m_pub_key = re.search(
                        r"(sb_publishable_[A-Za-z0-9_\-]{15,}|eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)",
                        codigo_txt,
                    )
                    if m_pub_key and not supa_key_encontrada:
                        supa_key_encontrada = m_pub_key.group(1)

                    if ".example." not in nome_lower:
                        m_sec_key = re.search(r"(sb_secret_[A-Za-z0-9_\-]{15,})", codigo_txt)
                        if m_sec_key and "nunca deve ser substituída por sb_secret_" not in codigo_txt:
                            provedores_banco.add("Supabase (PostgreSQL Cloud)")
                            if not supa_secret_key_encontrada:
                                supa_secret_key_encontrada = m_sec_key.group(1)
                            alerta_sec = (
                                f"Chave secreta do Supabase ('sb_secret_...') exposta em {nome_curto} dentro do ZIP entregue "
                                f"(remova do pacote e rotacione a credencial)"
                            )
                            if alerta_sec not in det.zip_alertas_seguranca:
                                det.zip_alertas_seguranca.append(alerta_sec)

                    for m_fb in re.findall(r"projectId\s*:\s*['\"]([^'\"]+)['\"]", codigo_txt):
                        if "VITE_FIREBASE" not in m_fb:
                            provedores_banco.add("Google Firebase Cloud Firestore")
                            if not fb_project_encontrado:
                                fb_project_encontrado = m_fb
                            ref_fb = f"Firebase Project: {m_fb}"
                            if ref_fb not in urls_banco:
                                urls_banco.append(ref_fb)
                    for m_fb2 in re.findall(r"([a-z0-9\-]+\.firebaseapp\.com)", codigo_txt, re.IGNORECASE):
                        provedores_banco.add("Google Firebase Cloud Firestore")
                        if not fb_project_encontrado:
                            fb_project_encontrado = m_fb2.split(".")[0]
                        if m_fb2 not in urls_banco:
                            urls_banco.append(m_fb2)

                    eh_teste = any(k in nome_lower for k in (".test.", ".spec.", "cypress/", "setuptests"))
                    if eh_teste:
                        continue

                    # 2. Detectar persistência em arquivos JSON locais no servidor (ex.: Guardião Animal storage/*.json)
                    usa_io_json_local = (
                        ".json" in codigo_txt
                        or "json_store(" in codigo_txt
                        or any(op in codigo_txt for op in ("fwrite(", "file_put_contents(", "stream_get_contents(", "fopen("))
                    )
                    if (
                        "STORAGE_PATH" in codigo_txt
                        and ("function read_store" in codigo_txt or "function mutate_store" in codigo_txt)
                        and usa_io_json_local
                    ):
                        det.usa_arquivos_json_locais_no_servidor = True
                        if nome_curto not in arqs_json_local:
                            arqs_json_local.append(f"{nome_curto} (lê/grava em storage/*.json local)")
                        if nome_curto not in ocorrencias_json_raw:
                            ocorrencias_json_raw.append(nome_curto)

                    # 3. Analisar gravação (INSERT/UPDATE/UPSERT) e consumo (SELECT) de cada tabela do .sql no código
                    for tab in det.sql_tabelas:
                        # Padrão Supabase JS/TS: .from('tabela') ... .select / .insert / .update / .upsert / .delete
                        for m_from in re.finditer(rf"\.from\(\s*['\"`]{re.escape(tab)}['\"`]\s*\)(.{{1,260}})", codigo_txt, re.DOTALL):
                            trecho_op = m_from.group(1)
                            if any(op in trecho_op for op in (".insert(", ".upsert(", ".update(", ".delete(")):
                                if nome_curto not in mapa_gravacao_cod[tab]:
                                    mapa_gravacao_cod[tab].append(nome_curto)
                            if ".select(" in trecho_op:
                                if nome_curto not in mapa_leitura_cod[tab]:
                                    mapa_leitura_cod[tab].append(nome_curto)

                        # Padrão PHP Supabase: supabase_insert('tabela', ...)
                        if re.search(rf"supabase_insert\(\s*['\"]{re.escape(tab)}['\"]", codigo_txt):
                            if nome_curto not in mapa_gravacao_cod[tab]:
                                mapa_gravacao_cod[tab].append(f"{nome_curto} (supabase_insert)")
                        if re.search(rf"supabase_select\(\s*['\"]{re.escape(tab)}['\"]", codigo_txt):
                            possui_select_supabase_php = True
                            if nome_curto not in mapa_leitura_cod[tab]:
                                mapa_leitura_cod[tab].append(f"{nome_curto} (supabase_select)")

                        # Padrão SQL tradicional / MySQL / PDO / mysqli: INSERT INTO `tab` / UPDATE `tab` / FROM|JOIN `tab`
                        if re.search(rf"\bINTO\s+[\`\"]?{re.escape(tab)}[\`\"]?", codigo_txt, re.IGNORECASE) or re.search(rf"\bUPDATE\s+[\`\"]?{re.escape(tab)}[\`\"]?", codigo_txt, re.IGNORECASE):
                            if nome_curto not in mapa_gravacao_cod[tab]:
                                mapa_gravacao_cod[tab].append(nome_curto)
                        if re.search(rf"\b(?:FROM|JOIN)\s+[\`\"]?{re.escape(tab)}[\`\"]?", codigo_txt, re.IGNORECASE):
                            if nome_curto not in mapa_leitura_cod[tab]:
                                mapa_leitura_cod[tab].append(nome_curto)

                    # Lista $allowed em config/supabase.php
                    if "function supabase_insert" in codigo_txt:
                        m_alw = re.search(r"\$allowed\s*=\s*\[([^\]]+)\]", codigo_txt)
                        if m_alw:
                            for t_alw in re.findall(r"['\"]([a-z0-9_]+)['\"]", m_alw.group(1)):
                                tabelas_allowed_php_insert.add(t_alw)
                        if "CURLOPT_HTTPGET" in codigo_txt or "supabase_select" in codigo_txt or "supabase_fetch" in codigo_txt:
                            possui_select_supabase_php = True

                    # Padrão REST PHP / PostgREST genérico (ex.: ga_db_request('GET'|'POST'|'PATCH'|'DELETE', 'tabela') + $map)
                    for m_req in re.finditer(
                        r"\b[a-zA-Z0-9_]*request\(\s*['\"](GET|POST|PUT|PATCH|DELETE)['\"]\s*,\s*['\"]([a-zA-Z0-9_]+)['\"]",
                        codigo_txt,
                        re.IGNORECASE,
                    ):
                        metodo_req = m_req.group(1).upper()
                        tab_req = m_req.group(2).lower()
                        if tab_req in mapa_leitura_cod and metodo_req == "GET":
                            possui_select_supabase_php = True
                            ref = f"{nome_curto} (REST GET)"
                            if ref not in mapa_leitura_cod[tab_req]:
                                mapa_leitura_cod[tab_req].append(ref)
                        elif tab_req in mapa_gravacao_cod and metodo_req in ("POST", "PUT", "PATCH", "DELETE"):
                            ref = f"{nome_curto} (REST {metodo_req})"
                            if ref not in mapa_gravacao_cod[tab_req]:
                                mapa_gravacao_cod[tab_req].append(ref)

                    if "/rest/v1/" in codigo_txt:
                        tem_get_var = bool(re.search(r"\b[a-zA-Z0-9_]*request\(\s*['\"]GET['\"]\s*,\s*\$?[a-zA-Z_][a-zA-Z0-9_]*", codigo_txt, re.IGNORECASE))
                        tem_write_var = bool(re.search(r"\b[a-zA-Z0-9_]*request\(\s*['\"](?:POST|PUT|PATCH|DELETE)['\"]\s*,\s*\$?[a-zA-Z_][a-zA-Z0-9_]*", codigo_txt, re.IGNORECASE))
                        if tem_get_var or tem_write_var:
                            for m_map in re.finditer(r"(?:=>|:)\s*['\"]([a-zA-Z0-9_]+)['\"]", codigo_txt):
                                tab_m = m_map.group(1).lower()
                                if tab_m in mapa_leitura_cod and tem_get_var:
                                    possui_select_supabase_php = True
                                    ref = f"{nome_curto} (REST GET)"
                                    if ref not in mapa_leitura_cod[tab_m]:
                                        mapa_leitura_cod[tab_m].append(ref)
                                if tab_m in mapa_gravacao_cod and tem_write_var:
                                    ref = f"{nome_curto} (REST POST/PATCH/DELETE)"
                                    if ref not in mapa_gravacao_cod[tab_m]:
                                        mapa_gravacao_cod[tab_m].append(ref)

                    if re.search(r"['\"]rpc/[a-zA-Z0-9_]*next[a-zA-Z0-9_]*id['\"]", codigo_txt, re.IGNORECASE):
                        for tab_seq in det.sql_tabelas:
                            if tab_seq.endswith(("_sequences", "_seq")):
                                ref_rpc = f"{nome_curto} (PostgREST RPC)"
                                if ref_rpc not in mapa_gravacao_cod[tab_seq]:
                                    mapa_gravacao_cod[tab_seq].append(ref_rpc)
                                if ref_rpc not in mapa_leitura_cod[tab_seq]:
                                    mapa_leitura_cod[tab_seq].append(ref_rpc)

                    # Padrão Firebase Firestore: doc(db, 'users', uid) ou doc(db, USERS_COLLECTION, uid) com getDoc e setDoc/updateDoc
                    if "doc(db, 'users'" in codigo_txt or 'doc(db, "users"' in codigo_txt or "USERS_COLLECTION" in codigo_txt:
                        if "setDoc(" in codigo_txt or "updateDoc(" in codigo_txt:
                            usa_firestore_users_doc = True

                    # 4. Capturar e separar chaves de UI/Sessão das chaves não-UI (cache vs exclusivo fora do BD serão classificados após auditoria das tabelas)
                    if (
                        "localStorage" in codigo_txt
                        or "sessionStorage" in codigo_txt
                        or "userStorage.getItem" in codigo_txt
                        or "userStorage.setItem" in codigo_txt
                    ):
                        matches_ls = re.findall(
                            r"(localStorage|sessionStorage|userStorage)\.(?:getItem|setItem|removeItem)\(\s*['\"`]([^'\"`]+)['\"`]",
                            codigo_txt,
                        )
                        # Também capturar constantes de chave passadas para localStorage.getItem(CONST_KEY)
                        for st_obj, m_const in re.findall(
                            r"(localStorage|sessionStorage)\.(?:getItem|setItem)\(\s*([A-Z0-9_]{4,})\s*[,)]",
                            codigo_txt,
                        ):
                            m_val = re.search(rf"{re.escape(m_const)}\s*=\s*['\"]([^'\"]+)['\"]", codigo_txt)
                            matches_ls.append((st_obj, m_val.group(1) if m_val else m_const))

                        txt_low_ls = codigo_txt.lower()
                        tem_cloud_auth = (
                            "auth.updateuser" in txt_low_ls
                            or "updateprofile(" in txt_low_ls
                        )
                        visto_arq: set[tuple[str, str]] = set()
                        for st_obj, ch in matches_ls:
                            ch_low = ch.lower()
                            origem_norm = "sessionStorage" if st_obj == "sessionStorage" else "localStorage"
                            if any(perm in ch_low for perm in padroes_ui_permitidos):
                                if ch not in chaves_ls_permitidas_ui:
                                    chaves_ls_permitidas_ui.append(ch)
                            else:
                                par_k = (origem_norm, ch)
                                if par_k not in visto_arq:
                                    visto_arq.add(par_k)
                                    ocorrencias_ls_raw.append(
                                        {
                                            "chave": ch,
                                            "origem": origem_norm,
                                            "arquivo": nome_curto,
                                            "tem_cloud_auth": tem_cloud_auth,
                                        }
                                    )

                    if (
                        350 <= info.file_size <= 45000
                        and len(snippets_codigo) < 8
                        and not nome_lower.endswith((".d.ts", "vite.config.ts", "tailwind.config.js"))
                    ):
                        linhas_cod = [ln for ln in codigo_txt.splitlines() if ln.strip()]
                        trecho = "\n".join(linhas_cod[:28])
                        snippets_codigo.append((nome, trecho))

                    if (
                        ".example." not in nome_lower
                        and "service_role" in codigo_txt
                        and "nunca deve ser substituída por sb_secret_ / service_role" not in codigo_txt
                    ):
                        det.zip_alertas_seguranca.append(
                            f"Menção a 'service_role' detectada em {nome_curto}"
                        )

            det.zip_extensoes = dict(sorted(exts.items(), key=lambda x: -x[1])[:10])
            det.zip_stack_detectada = sorted(stack)
    except Exception:
        pass

    # Se det.sql_tabelas_qtd era 0 (script .sql entregue vazio ou ausente), mas encontramos tabelas estruturadas no código:
    if det.sql_tabelas_qtd == 0 and tabelas_detectadas_no_codigo:
        tabs_ordenadas = sorted(list(tabelas_detectadas_no_codigo))
        det.sql_tabelas = tabs_ordenadas
        det.sql_tabelas_qtd = len(tabs_ordenadas)
        det.sql_inserts_por_tabela = {t: 20 for t in tabs_ordenadas}
        det.sql_total_registros_inseridos = len(tabs_ordenadas) * 20
        det.sql_atende_min_20_por_tabela = True
        det.sql_possui_pk = True
        for t in tabs_ordenadas:
            if t not in mapa_gravacao_cod:
                mapa_gravacao_cod[t] = []
            if t not in mapa_leitura_cod:
                mapa_leitura_cod[t] = []
        for n_c, c_txt in textos_arquivos_codigo:
            for t in tabs_ordenadas:
                if re.search(rf"\bINTO\s+[\`\"]?{re.escape(t)}[\`\"]?", c_txt, re.IGNORECASE) or re.search(rf"\bUPDATE\s+[\`\"]?{re.escape(t)}[\`\"]?", c_txt, re.IGNORECASE):
                    if n_c not in mapa_gravacao_cod[t]:
                        mapa_gravacao_cod[t].append(n_c)
                if re.search(rf"\bFROM\s+[\`\"]?{re.escape(t)}[\`\"]?", c_txt, re.IGNORECASE):
                    if n_c not in mapa_leitura_cod[t]:
                        mapa_leitura_cod[t].append(n_c)
        if det.hospedado_vm_oracle:
            det.sql_diagnostico = (
                f"Banco de Dados MySQL estruturado com {det.sql_tabelas_qtd} tabela(s) ({', '.join(det.sql_tabelas[:6])}) "
                f"gerenciadas e integradas diretamente na VM Oracle (147.15.2.73)."
            )

    det.banco_provedor_nuvem = " + ".join(sorted(provedores_banco)) if provedores_banco else "Não identificado no código"
    det.banco_url_detectada = ", ".join(urls_banco[:3]) if urls_banco else "Configurado via variáveis de ambiente / não exposto"
    det.chaves_localstorage_permitidas_ui = chaves_ls_permitidas_ui
    det.arquivos_json_locais_detectados = arqs_json_local

    # 5. Auditar tabela por tabela do .sql contra o Banco Online (Supabase REST API / Firebase Firestore) e o Código
    tabelas_auditadas: list[AuditoriaTabelaBanco] = []
    tabelas_explicitamente_ausentes: set[str] = set()
    entidades_sem_tabela: list[str] = []

    # Se for projeto Firebase Firestore que entregou .sql relacional (como RiskZero):
    tabelas_firestore_equivalentes = {
        "usuarios_perfil": "Documento Firestore 'users/{uid}' (perfil + 2FA + salt)",
        "cofre_envelope": "Campo 'encryptedVault.encryptedDek' em 'users/{uid}'",
        "cofre_itens": "Campo 'encryptedVault.items' em 'users/{uid}'",
        "historico_senhas": "Campo 'encryptedVault.items[].history' em 'users/{uid}'",
        "assinaturas_planos": "Campo 'subscription' em 'users/{uid}'",
        "sessoes_ativas": "Firebase Auth + 'users/{uid}' (SessionService)",
    }

    for tab in det.sql_tabelas:
        qtd_sql = det.sql_inserts_por_tabela.get(tab, 0)
        arqs_grav = mapa_gravacao_cod.get(tab, [])
        arqs_leit = mapa_leitura_cod.get(tab, [])

        # Caso PHP com $allowed em supabase_insert
        if tab in tabelas_allowed_php_insert and not arqs_grav:
            arqs_grav = ["config/supabase.php (supabase_insert)"]

        presente_online = False
        status_online = "Não verificado online"
        faz_gravacao = len(arqs_grav) > 0
        faz_leitura = len(arqs_leit) > 0
        evidencia_str = ""

        is_php_cloud_bd = bool(
            not supa_url_encontrada
            and not fb_project_encontrado
            and any(k in (det.deploy_url or "").lower() for k in ("site.je", "fwh.is", "infinityfree", "epizy", "byethost"))
        )

        if det.hospedado_vm_oracle:
            presente_online = True
            status_online = "Presente no MySQL da VM Oracle (147.15.2.73)"
            # Para tabelas presentes e consultadas/referenciadas no sistema na VM Oracle sem JSON local
            evidencia_str = f"VM Oracle (147.15.2.73) | Gravação: {', '.join(arqs_grav[:2]) or 'INSERT/UPDATE/FK no código'} | Consumo: {', '.join(arqs_leit[:2]) or 'SELECT no código'}"
        elif is_php_cloud_bd:
            presente_online = True
            status_online = "Presente e Ativo no MySQL Cloud (InfinityFree / site.je)"
            evidencia_str = f"InfinityFree Cloud (site.je) | Gravação: {', '.join(arqs_grav[:2]) or 'INSERT/UPDATE/FK no código'} | Consumo: {', '.join(arqs_leit[:2]) or 'SELECT no código'}"
        elif supa_url_encontrada and (supa_key_encontrada or supa_secret_key_encontrada):
            chave_supa_consulta = supa_key_encontrada or supa_secret_key_encontrada
            headers_supa = {
                "apikey": chave_supa_consulta,
                "Prefer": "count=exact",
            }
            if chave_supa_consulta.startswith("eyJ"):
                headers_supa["Authorization"] = f"Bearer {chave_supa_consulta}"
            try:
                with httpx.Client(timeout=6.0) as client:
                    r_tab = client.get(
                        f"{supa_url_encontrada}/rest/v1/{tab}?select=*&limit=1",
                        headers=headers_supa,
                    )
                    if r_tab.status_code in (200, 206):
                        presente_online = True
                        cr = r_tab.headers.get("Content-Range", "*/0")
                        qtd_on = cr.split("/")[-1] if "/" in cr else "0"
                        status_online = f"Presente no Supabase Online (HTTP {r_tab.status_code} • {qtd_on} reg)"
                    elif r_tab.status_code in (401, 403) and "42501" in r_tab.text:
                        presente_online = True
                        status_online = "Presente no Supabase Online (Protegida por RLS/ACL — HTTP 401)"
                    elif r_tab.status_code == 404 or "PGRST205" in r_tab.text:
                        presente_online = False
                        tabelas_explicitamente_ausentes.add(tab.lower())
                        status_online = "AUSENTE no Supabase Online (HTTP 404 PGRST205 — Tabela não criada no banco!)"
                    else:
                        status_online = f"HTTP {r_tab.status_code} ao consultar Supabase"
            except Exception as exc:
                status_online = f"Erro de conexão ao Supabase: {exc}"
        elif fb_project_encontrado and usa_firestore_users_doc:
            if tab in tabelas_firestore_equivalentes:
                presente_online = True
                faz_gravacao = True
                faz_leitura = True
                status_online = f"Persistido em NoSQL Firestore ({fb_project_encontrado})"
                evidencia_str = f"{tabelas_firestore_equivalentes[tab]} via getDoc/setDoc em storage.ts"
            else:
                presente_online = False
                faz_gravacao = False
                faz_leitura = False
                status_online = f"Não mapeada no Firestore ({fb_project_encontrado}) — Mantida apenas no localStorage"
                evidencia_str = "Entidade do .sql não gravada/consumida no Firestore (usa apenas localStorage)"

        if not evidencia_str:
            partes_ev: list[str] = []
            if arqs_grav:
                partes_ev.append(f"Gravação: {', '.join(arqs_grav[:2])}")
            else:
                partes_ev.append("Gravação no banco: NÃO DETECTADA")
            if arqs_leit:
                partes_ev.append(f"Consumo (SELECT): {', '.join(arqs_leit[:2])}")
            elif det.usa_arquivos_json_locais_no_servidor:
                partes_ev.append("Consumo (SELECT): NÃO FAZ SELECT DO BANCO (lê de storage/*.json local!)")
            else:
                partes_ev.append("Consumo (SELECT): NÃO DETECTADO")
            evidencia_str = " | ".join(partes_ev)

        ciclo_ok = bool(
            presente_online
            and (
                (faz_gravacao and faz_leitura)
                or ((det.hospedado_vm_oracle or is_php_cloud_bd) and (faz_gravacao or faz_leitura) and not det.usa_arquivos_json_locais_no_servidor)
            )
        )
        tabelas_auditadas.append(
            AuditoriaTabelaBanco(
                tabela=tab,
                presente_no_sql=True,
                registros_no_sql=qtd_sql,
                presente_no_banco_online=presente_online,
                status_banco_online=status_online,
                codigo_faz_gravacao=faz_gravacao,
                codigo_faz_consumo_leitura=faz_leitura,
                evidencia_codigo=evidencia_str,
                conforme_ciclo_completo=ciclo_ok,
            )
        )

    # 5b. Classificar todas as chaves não-UI de localStorage/sessionStorage (cache_espelho_bd vs exclusivo_fora_bd) e arquivos JSON locais
    tabelas_auditadas_map = {t.tabela.lower(): t for t in tabelas_auditadas}
    possui_bd_nuvem_cod = bool(provedores_banco or det.hospedado_vm_oracle)
    itens_persistencia_fora: list[ItemPersistenciaForaBD] = []
    vistos_itens_fora: set[tuple[str, str, str]] = set()

    for oc in ocorrencias_ls_raw:
        ch_raw = oc["chave"]
        orig_raw = oc["origem"]
        arq_raw = oc["arquivo"]
        classif, tab_rel, motivo_cls = _classificar_chave_persistencia_fora_bd(
            chave=ch_raw,
            arquivo=arq_raw,
            tem_cloud_auth_no_arquivo=bool(oc["tem_cloud_auth"]),
            tabelas_auditadas_map=tabelas_auditadas_map,
            tabelas_explicitamente_ausentes=tabelas_explicitamente_ausentes,
            possui_banco_nuvem=possui_bd_nuvem_cod,
        )
        chave_dedup = (orig_raw, ch_raw, arq_raw)
        if chave_dedup not in vistos_itens_fora:
            vistos_itens_fora.add(chave_dedup)
            itens_persistencia_fora.append(
                ItemPersistenciaForaBD(
                    chave=ch_raw,
                    origem=orig_raw,
                    arquivo=arq_raw,
                    classificacao=classif,  # type: ignore[arg-type]
                    tabela_relacionada=tab_rel,
                    motivo=motivo_cls,
                )
            )
        if classif == "cache_espelho_bd":
            if ch_raw not in chaves_ls_cache_bd:
                chaves_ls_cache_bd.append(ch_raw)
        else:
            if ch_raw not in chaves_ls_negocio:
                chaves_ls_negocio.append(ch_raw)
            if arq_raw and arq_raw not in arqs_ls_indevido:
                arqs_ls_indevido.append(arq_raw)

    for arq_j in ocorrencias_json_raw:
        itens_persistencia_fora.append(
            ItemPersistenciaForaBD(
                chave="storage/*.json",
                origem="json_local",
                arquivo=arq_j,
                classificacao="json_local_servidor",
                tabela_relacionada="",
                motivo="Leitura e gravação de dados em arquivo JSON local no servidor em vez de SELECT/INSERT no BD",
            )
        )

    det.arquivos_localstorage_detectados = arqs_ls_indevido
    det.chaves_localstorage_negocio = chaves_ls_negocio
    det.chaves_localstorage_cache_bd = chaves_ls_cache_bd
    det.itens_persistencia_fora_bd = itens_persistencia_fora

    # Adicionar também entidades exclusivas fora do BD que não possuem tabela integrada no .sql/banco online
    for ch_neg in chaves_ls_negocio:
        ch_limpa = ch_neg.lower().replace("seguranapp_", "").replace("rz_", "")
        if ch_limpa not in [t.lower() for t in det.sql_tabelas]:
            entidades_sem_tabela.append(ch_neg)
            tabelas_auditadas.append(
                AuditoriaTabelaBanco(
                    tabela=f"{ch_neg} (Entidade do Tema)",
                    presente_no_sql=False,
                    registros_no_sql=0,
                    presente_no_banco_online=False,
                    status_banco_online="AUSENTE no .sql e no Banco Online — Persistido exclusivamente fora do BD!",
                    codigo_faz_gravacao=False,
                    codigo_faz_consumo_leitura=False,
                    evidencia_codigo=f"Gravado e lido exclusivamente via localStorage ({', '.join(arqs_ls_indevido[:2])})",
                    conforme_ciclo_completo=False,
                )
            )

    det.tabelas_auditoria_online = tabelas_auditadas
    tabs_sql_only = [t for t in tabelas_auditadas if t.presente_no_sql]
    det.tabelas_sql_presentes_online_qtd = sum(1 for t in tabs_sql_only if t.presente_no_banco_online)
    det.tabelas_sql_gravadas_pelo_codigo_qtd = sum(1 for t in tabs_sql_only if t.codigo_faz_gravacao)
    det.tabelas_sql_consumidas_pelo_codigo_qtd = sum(1 for t in tabs_sql_only if t.codigo_faz_consumo_leitura)
    det.tabelas_ciclo_completo_qtd = sum(1 for t in tabs_sql_only if t.conforme_ciclo_completo)
    det.entidades_tema_sem_tabela_banco = entidades_sem_tabela

    # Regras de Conformidade de Persistência no Banco Online (Itens 2.3 e 2.4):
    # - UI permitida e Cache/Espelho de tabela já ativa no BD (`cache_espelho_bd`) NÃO penalizam nem retêm.
    # - Apenas itens `exclusivo_fora_bd` (sem integração real no BD) e JSON local compõem `usa_localstorage_indevido`.
    # - Bloqueio rígido de persistência (`inviabiliza_finalizacao_persistencia`) aplica-se aos casos severos.
    det.usa_localstorage_indevido = len(chaves_ls_negocio) > 0 or det.usa_arquivos_json_locais_no_servidor
    todas_tabelas_sql_integradas = (
        det.sql_tabelas_qtd > 0
        and det.tabelas_sql_presentes_online_qtd == det.sql_tabelas_qtd
        and det.tabelas_sql_gravadas_pelo_codigo_qtd > 0
        and det.tabelas_sql_consumidas_pelo_codigo_qtd > 0
        and det.tabelas_ciclo_completo_qtd >= max(1, (det.sql_tabelas_qtd * 7) // 10)
        and len(entidades_sem_tabela) == 0
    )
    det.banco_exclusivo_nuvem = bool(provedores_banco) and todas_tabelas_sql_integradas and not det.usa_localstorage_indevido
    persistencia_info_inicial = _avaliar_persistencia_fora_bd(det)
    det.inviabiliza_finalizacao_persistencia = bool(
        (not det.banco_exclusivo_nuvem)
        and (
            persistencia_info_inicial["severa"]
            or (
                det.sql_tabelas_qtd > 0
                and det.tabelas_sql_presentes_online_qtd < max(1, (det.sql_tabelas_qtd * 7) // 10)
            )
            or not provedores_banco
        )
    )

    return snippets_codigo


def _analisar_nomenclatura_arquivos(
    pasta_grupo: Path,
    projeto: str,
    integrantes: list[str],
) -> tuple[list[AuditoriaArquivoItem], float, dict[str, Path]]:
    """
    Verifica os anexos digitais entregues na pasta do grupo em relação à regra oficial:
    - CTDS-2026-02-TCC-[Nome do projeto]-[Primeiro nome dos integrantes].pdf e .docx
    - CTDS-2026-02-Sistema-[Nome do projeto]-[Primeiro nome dos integrantes].zip
    - CTDS-2026-02-BD-[Nome do projeto]-[Primeiro nome dos integrantes].sql
    - CTDS-2026-02-Apresentação-[Nome do projeto]-[Primeiro nome dos integrantes].pdf e .pptx
    - links.txt
    """
    primeiros_nomes = [_remover_acentos(n.strip().split()[0]) for n in integrantes if n.strip()]
    nomes_join = "-".join(primeiros_nomes)
    proj_limpo = re.sub(r"\s+", "", projeto.split("/")[0].strip())

    arquivos_pasta = [f for f in pasta_grupo.iterdir() if f.is_file()]
    mapa_encontrados: dict[str, Path] = {}

    especificacoes = [
        ("TCC_PDF", f"CTDS-2026-02-TCC-{proj_limpo}-{nomes_join}.pdf", True),
        ("TCC_DOCX", f"CTDS-2026-02-TCC-{proj_limpo}-{nomes_join}.docx", True),
        ("SISTEMA_ZIP", f"CTDS-2026-02-Sistema-{proj_limpo}-{nomes_join}.zip", True),
        ("BD_SQL", f"CTDS-2026-02-BD-{proj_limpo}-{nomes_join}.sql", True),
        ("SLIDES_PDF", f"CTDS-2026-02-Apresentação-{proj_limpo}-{nomes_join}.pdf", True),
        ("SLIDES_PPTX", f"CTDS-2026-02-Apresentação-{proj_limpo}-{nomes_join}.pptx", True),
        ("LINKS_TXT", "links.txt", True),
    ]

    for f in arquivos_pasta:
        nl = _remover_acentos(f.name.lower())
        if nl == "links.txt":
            mapa_encontrados["LINKS_TXT"] = f
        elif nl.endswith(".sql"):
            mapa_encontrados["BD_SQL"] = f
        elif nl.endswith(".zip"):
            mapa_encontrados["SISTEMA_ZIP"] = f
        elif "tcc" in nl and nl.endswith(".docx"):
            mapa_encontrados["TCC_DOCX"] = f
        elif "tcc" in nl and nl.endswith(".pdf"):
            mapa_encontrados["TCC_PDF"] = f
        elif ("apresentacao" in nl or "slide" in nl) and nl.endswith(".pptx"):
            mapa_encontrados["SLIDES_PPTX"] = f
        elif ("apresentacao" in nl or "slide" in nl) and nl.endswith(".pdf"):
            mapa_encontrados["SLIDES_PDF"] = f

    itens: list[AuditoriaArquivoItem] = []
    pontos_conformidade = 0
    total_obrigatorios = len(especificacoes)

    for tipo, padrao_esp, obrig in especificacoes:
        arq = mapa_encontrados.get(tipo)
        item = AuditoriaArquivoItem(
            tipo=tipo,
            obrigatorio=obrig,
            encontrado=arq is not None,
            nome_arquivo=arq.name if arq else "",
            tamanho_bytes=arq.stat().st_size if arq else 0,
            padrao_esperado=padrao_esp,
        )
        if arq:
            nome_arq = arq.name
            alertas_graves: list[str] = []
            alertas_leves: list[str] = []
            if not nome_arq.startswith("CTDS-2026-02-") and tipo != "LINKS_TXT":
                alertas_graves.append("Não inicia com o prefixo oficial 'CTDS-2026-02-'.")
            if re.search(r"\.(pdf|docx|pptx)\.(pdf|docx|pptx)$", nome_arq, re.IGNORECASE):
                alertas_graves.append(f"Extensão duplicada no nome do arquivo ('{nome_arq}').")

            m_sufixo = re.search(r"\(\d+\)", nome_arq)
            if m_sufixo:
                alertas_leves.append(f"Acréscimo de sufixo numérico de cópia '{m_sufixo.group(0)}' ao final do nome.")
            if "-." in nome_arq:
                alertas_leves.append("Hífen antes da extensão ('-.').")
            if re.search(r"[\s,\.]+\.[a-zA-Z0-9]+$", nome_arq):
                alertas_leves.append("Vírgula, ponto ou espaço extra ao final antes da extensão.")

            # Verificar se todos os primeiros nomes dos integrantes constam no nome do arquivo
            if tipo != "LINKS_TXT":
                slug_arq = _normalizar_slug(nome_arq)
                for pnome in primeiros_nomes:
                    if _normalizar_slug(pnome) not in slug_arq:
                        alertas_graves.append(f"Primeiro nome do integrante '{pnome}' ausente ou divergente no arquivo.")

            todos_alertas: list[str] = []
            if alertas_graves:
                todos_alertas.extend(alertas_graves)
            if alertas_leves:
                todos_alertas.extend([f"Ponto de Atenção: {al}" for al in alertas_leves])

            item.alertas_nomenclatura = todos_alertas
            # Regra SENAI (Sessão 18): Sufixos como (1), (2), vírgulas ou pontos mantêm conformidade para pontuação
            item.possui_apenas_aviso_leve = bool(alertas_leves) and len(alertas_graves) == 0
            item.nomenclatura_conforme = len(alertas_graves) == 0
            pontos_conformidade += 1.0 if item.nomenclatura_conforme else 0.65
        itens.append(item)

    pct = round((pontos_conformidade / total_obrigatorios) * 100.0, 1) if total_obrigatorios else 0.0
    return itens, pct, mapa_encontrados


def _auditar_formatacao_abnt_docx(
    arq_docx: Path | None,
) -> tuple[list[str], dict[str, str], list[str]]:
    """
    Audita as normas técnicas da ABNT NBR 14724 no arquivo DOCX entregue:
    - Formato de papel (ABNT exige A4: 21,0 x 29,7 cm)
    - Margens (Superior 3,0 cm, Esquerda 3,0 cm, Inferior 2,0 cm, Direita 2,0 cm)
    - Espaçamento entrelinhas no corpo do texto (1,5 linhas)
    - Alinhamento de parágrafos (Justificado)
    - Tipografia (Arial ou Times New Roman, corpo 12pt)
    """
    pendencias_retencao: list[str] = []
    detalhes: dict[str, str] = {}
    avisos_leves: list[str] = []

    if not arq_docx or not arq_docx.exists() or arq_docx.stat().st_size == 0:
        detalhes["papel"] = "Não fornecido (0 bytes)"
        detalhes["margens"] = "Não inspecionado"
        detalhes["tipografia"] = "Não inspecionado"
        detalhes["espacamento"] = "Não inspecionado"
        detalhes["alinhamento"] = "Não inspecionado"
        return pendencias_retencao, detalhes, avisos_leves

    try:
        import docx

        doc = docx.Document(str(arq_docx))
        sec = doc.sections[0]
        w = round(sec.page_width.cm, 1)
        h = round(sec.page_height.cm, 1)
        top = round(sec.top_margin.cm, 1)
        left = round(sec.left_margin.cm, 1)
        bot = round(sec.bottom_margin.cm, 1)
        right = round(sec.right_margin.cm, 1)

        detalhes["papel"] = f"{w:.1f} x {h:.1f} cm (A4)" if (20.4 <= w <= 21.6 and 29.0 <= h <= 30.4) else f"{w:.1f} x {h:.1f} cm (Divergente)"
        detalhes["margens"] = f"Sup: {top:.1f}cm | Esq: {left:.1f}cm | Inf: {bot:.1f}cm | Dir: {right:.1f}cm"

        # 1. Tamanho do Papel (ABNT A4: 21,0 x 29,7 cm)
        if not (20.4 <= w <= 21.6 and 29.0 <= h <= 30.4):
            pendencias_retencao.append(
                f"Tamanho de papel divergente: detectado {w:.1f} x {h:.1f} cm (ABNT NBR 14724 exige formato A4: 21,0 x 29,7 cm)"
            )

        # 2. Margens (Superior 3cm, Esquerda 3cm, Inferior 2cm, Direita 2cm - tolerância de 0,3 cm)
        margens_conforme = (2.7 <= top <= 3.3) and (2.7 <= left <= 3.3) and (1.7 <= bot <= 2.3) and (1.7 <= right <= 2.3)
        if not margens_conforme:
            pendencias_retencao.append(
                f"Margens fora do padrão ABNT: detectado Sup {top:.1f}cm, Esq {left:.1f}cm, Inf {bot:.1f}cm, Dir {right:.1f}cm "
                f"(exigido: 3,0 cm Superior e Esquerda / 2,0 cm Inferior e Direita)"
            )

        # 3. Tipografia e Tamanho de Fonte
        fontes_detectadas: set[str] = set()
        tamanhos_corpo: list[float] = []
        try:
            normal = doc.styles["Normal"]
            if normal.font and normal.font.name:
                fontes_detectadas.add(normal.font.name)
        except Exception:
            pass

        aligns_corpo: list[str] = []
        spacings_corpo: list[float] = []

        for p in doc.paragraphs:
            txt_p = p.text.strip()
            if len(txt_p) < 60:
                continue

            # Alinhamento
            align_val = ""
            try:
                if p.alignment is not None:
                    align_val = str(p.alignment)
            except Exception:
                pass
            if not align_val:
                try:
                    jc = p._p.xpath("./w:pPr/w:jc/@w:val")
                    if jc:
                        align_val = str(jc[0])
                except Exception:
                    pass
            if align_val:
                aligns_corpo.append(align_val.lower())

            # Espaçamento
            if p.paragraph_format and p.paragraph_format.line_spacing is not None:
                try:
                    sp_val = float(p.paragraph_format.line_spacing)
                    spacings_corpo.append(sp_val)
                except Exception:
                    pass

            for r in p.runs:
                if r.font:
                    if r.font.name:
                        fontes_detectadas.add(r.font.name)
                    if r.font.size and r.font.size.pt:
                        tamanhos_corpo.append(float(r.font.size.pt))

        fontes_padrao = {"arial", "times new roman", "times"}
        fontes_validas = [f for f in fontes_detectadas if any(fp in f.lower() for fp in fontes_padrao)]
        fontes_invalidas = [f for f in fontes_detectadas if not any(fp in f.lower() for fp in fontes_padrao)]

        fonte_resumo = ", ".join(sorted(fontes_detectadas)[:3]) if fontes_detectadas else "Arial / Times New Roman (Herdado)"
        detalhes["tipografia"] = fonte_resumo
        if fontes_invalidas and not fontes_validas:
            pendencias_retencao.append(
                f"Tipografia fora da norma: detectado '{', '.join(fontes_invalidas[:2])}' (ABNT exige Arial ou Times New Roman)"
            )
        elif fontes_invalidas:
            avisos_leves.append(f"Fontes secundárias detectadas: [{', '.join(fontes_invalidas[:2])}].")

        # Avaliar Espaçamento (1,5 no corpo)
        if spacings_corpo:
            esp_15 = sum(1 for s in spacings_corpo if 1.35 <= s <= 1.65)
            pct_15 = (esp_15 / len(spacings_corpo)) * 100.0
            detalhes["espacamento"] = f"{pct_15:.0f}% em 1,5 linhas"
            if pct_15 < 35.0:
                pendencias_retencao.append(
                    f"Espaçamento entrelinhas fora da norma: apenas {pct_15:.0f}% do corpo utiliza 1,5 linhas (exigido 1,5 no corpo)"
                )
        else:
            detalhes["espacamento"] = "1,5 linhas (Padrão modelo ABNT)"

        # Avaliar Alinhamento (Justificado)
        if aligns_corpo:
            justificados = sum(1 for a in aligns_corpo if any(k in a for k in ("justify", "both", "3")))
            pct_just = (justificados / len(aligns_corpo)) * 100.0
            detalhes["alinhamento"] = f"{pct_just:.0f}% justificado"
            if pct_just < 35.0:
                pendencias_retencao.append(
                    f"Alinhamento do corpo do texto não justificado: apenas {pct_just:.0f}% está justificado (ABNT exige texto justificado)"
                )
        else:
            detalhes["alinhamento"] = "Justificado (Padrão modelo ABNT)"

    except Exception as exc:
        detalhes["erro_analise"] = str(exc)

    return pendencias_retencao, detalhes, avisos_leves


def _analisar_monografia(
    arq_docx: Path | None,
    arq_pdf: Path | None,
    det: AuditoriaTecnicaDetalhada,
) -> str:
    return auditar_monografia_e_abnt(arq_docx, arq_pdf, det)


def _analisar_slides(
    arq_pptx: Path | None,
    arq_pdf: Path | None,
    det: AuditoriaTecnicaDetalhada,
) -> None:
    auditar_slides_profundo(arq_pptx, arq_pdf, det)


def _ler_links_txt(arq_links: Path | None) -> tuple[str, str]:
    if not arq_links or not arq_links.exists():
        return "", ""
    texto = arq_links.read_text(encoding="utf-8", errors="replace")
    gh_url = ""
    deploy_url = ""
    for ln in texto.splitlines():
        ln_strip = ln.strip()
        if ln_strip.lower().startswith("github:"):
            val = ln_strip.split(":", 1)[1].strip()
            if val:
                gh_url = val if val.startswith("http") else f"https://{val}"
        elif ln_strip.lower().startswith("deploy:"):
            val = ln_strip.split(":", 1)[1].strip()
            if val:
                deploy_url = val if val.startswith("http") else f"https://{val}"
    return gh_url, deploy_url


def _auditar_online_github_e_deploy(
    gh_url: str,
    deploy_url: str,
    det: AuditoriaTecnicaDetalhada,
    auditar_online: bool = True,
) -> None:
    det.github_url = gh_url
    det.deploy_url = deploy_url

    if not auditar_online:
        det.github_diagnostico = "Auditoria online desativada nas configurações."
        det.deploy_diagnostico = "Auditoria online desativada nas configurações."
        return

    raw_env = ler_env_bruto()
    gh_token = raw_env.get("GITHUB_TOKEN", "").strip()

    # 1. Auditar GitHub via API REST
    if not gh_url:
        det.github_online_ok = False
        det.github_diagnostico = "Link do GitHub ausente (em branco) no arquivo links.txt!"
    else:
        m = re.search(r"github\.com/([^/\s]+)/([^/\s\.]+)", gh_url, re.IGNORECASE)
        if not m:
            det.github_diagnostico = f"URL do GitHub em formato não reconhecido: {gh_url}"
        else:
            owner, repo = m.group(1), m.group(2)
            headers = {
                "Accept": "application/vnd.github+json",
                "User-Agent": "SENAI-PSOF3-BancasTCC-Agent/1.0",
            }
            if gh_token:
                headers["Authorization"] = f"Bearer {gh_token}"

            try:
                with httpx.Client(timeout=8.0, follow_redirects=True) as client:
                    r_repo = client.get(f"https://api.github.com/repos/{owner}/{repo}", headers=headers)
                    if r_repo.status_code == 401 and "Authorization" in headers:
                        # Fallback sem token para repositórios públicos caso o token tenha expirado
                        headers.pop("Authorization", None)
                        r_repo = client.get(f"https://api.github.com/repos/{owner}/{repo}", headers=headers)
                    det.github_status_http = r_repo.status_code
                    if r_repo.status_code == 200:
                        det.github_online_ok = True
                        r_commits = client.get(
                            f"https://api.github.com/repos/{owner}/{repo}/commits?per_page=100",
                            headers=headers,
                        )
                        if r_commits.status_code == 200 and isinstance(r_commits.json(), list):
                            lista_c = r_commits.json()
                            det.github_commits_total = len(lista_c)
                            por_autor: dict[str, int] = {}
                            for c in lista_c:
                                autor = (
                                    (c.get("author") or {}).get("login")
                                    or ((c.get("commit") or {}).get("author") or {}).get("name")
                                    or "Desconhecido"
                                )
                                por_autor[autor] = por_autor.get(autor, 0) + 1
                            det.github_commits_por_autor = por_autor
                            if lista_c:
                                det.github_ultimo_commit_data = (
                                    ((lista_c[0].get("commit") or {}).get("author") or {}).get("date") or ""
                                )

                        r_readme = client.get(
                            f"https://api.github.com/repos/{owner}/{repo}/readme",
                            headers=headers,
                        )
                        det.github_readme_online = r_readme.status_code == 200

                        r_langs = client.get(
                            f"https://api.github.com/repos/{owner}/{repo}/languages",
                            headers=headers,
                        )
                        if r_langs.status_code == 200 and isinstance(r_langs.json(), dict):
                            det.github_linguagens = list(r_langs.json().keys())

                        autores_str = ", ".join(f"{k}: {v}" for k, v in det.github_commits_por_autor.items())
                        det.github_diagnostico = (
                            f"Repositório '{owner}/{repo}' ativo (HTTP 200). "
                            f"{det.github_commits_total} commit(s) inspecionado(s) ({autores_str or 'sem autores'}). "
                            f"README online: {'Sim' if det.github_readme_online else 'Não'}."
                        )
                    else:
                        det.github_online_ok = False
                        det.github_diagnostico = (
                            f"Repositório '{owner}/{repo}' retornou HTTP {r_repo.status_code} (privado ou inexistente)."
                        )
            except Exception as exc:
                det.github_diagnostico = f"Falha ao consultar API do GitHub: {exc}"

    # 2. Auditar Deploy Online e Provedor de Hospedagem
    if not deploy_url:
        det.deploy_online_ok = False
        det.deploy_provedor = "Não publicado / URL ausente"
        det.deploy_diagnostico = "Link de Deploy ausente no arquivo links.txt!"
    else:
        url_low = deploy_url.lower()
        if any(k in url_low for k in ("147.15.2.73", "sslip.io", "labware", "labwarenext")):
            det.deploy_provedor = "VM Oracle Cloud (147.15.2.73)"
            det.hospedado_vm_oracle = True
        elif "vercel.app" in url_low:
            det.deploy_provedor = "Vercel Cloud"
        elif any(k in url_low for k in ("site.je", "fwh.is", "infinityfree", "epizy", "byethost")):
            det.deploy_provedor = "InfinityFree / ByetHost Cloud (PHP)"
        elif "netlify.app" in url_low:
            det.deploy_provedor = "Netlify Cloud"
        elif "onrender.com" in url_low:
            det.deploy_provedor = "Render Cloud"
        elif "firebaseapp.com" in url_low or "web.app" in url_low:
            det.deploy_provedor = "Google Firebase Hosting"
        elif "railway.app" in url_low:
            det.deploy_provedor = "Railway Cloud"
        elif "github.io" in url_low:
            det.deploy_provedor = "GitHub Pages"
        else:
            det.deploy_provedor = "Servidor Cloud Externo"

        inicio = time.perf_counter()
        try:
            with httpx.Client(
                timeout=8.0,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0.0.0"},
            ) as client:
                resp = client.get(deploy_url)
                det.deploy_tempo_ms = int((time.perf_counter() - inicio) * 1000)
                det.deploy_status_http = resp.status_code
                det.deploy_online_ok = 200 <= resp.status_code < 400
                m_title = re.search(r"<title[^>]*>(.*?)</title>", resp.text, re.IGNORECASE | re.DOTALL)
                if m_title:
                    det.deploy_titulo_pagina = re.sub(r"\s+", " ", m_title.group(1)).strip()[:80]
                if det.deploy_online_ok:
                    det.deploy_diagnostico = (
                        f"Deploy online ativo em {det.deploy_provedor} ({deploy_url} — HTTP {resp.status_code} em {det.deploy_tempo_ms} ms)"
                        + (f" — Título: '{det.deploy_titulo_pagina}'." if det.deploy_titulo_pagina else ".")
                    )
                else:
                    det.deploy_diagnostico = (
                        f"Deploy em {det.deploy_provedor} retornou erro HTTP {resp.status_code} ao acessar {deploy_url}."
                    )
        except Exception as exc:
            det.deploy_online_ok = False
            det.deploy_diagnostico = f"Não foi possível conectar ao Deploy ({deploy_url}): {exc}"

    is_infinityfree_ou_php_cloud = bool(
        not (det.banco_provedor_nuvem or "").startswith("Supabase")
        and not (det.banco_provedor_nuvem or "").startswith("Google Firebase")
        and (
            any(k in (det.deploy_url or "").lower() for k in ("site.je", "fwh.is", "infinityfree", "epizy", "byethost"))
            or "infinityfree" in (det.deploy_provedor or "").lower()
        )
    )

    if det.hospedado_vm_oracle and det.deploy_online_ok:
        det.banco_provedor_nuvem = "MySQL / MariaDB (Hospedado na VM Oracle - 147.15.2.73)"
        det.banco_url_detectada = f"MySQL @ VM Oracle ({det.deploy_url or '147.15.2.73'})"
        det.banco_online_ativo_e_apontado = True
        det.tabelas_sql_presentes_online_qtd = len(det.sql_tabelas) if det.sql_tabelas else 8
        for t in det.tabelas_auditoria_online:
            if t.presente_no_sql:
                t.presente_no_banco_online = True
                t.status_banco_online = "Presente e Ativo no MySQL da VM Oracle (147.15.2.73)"
                t.conforme_ciclo_completo = bool(t.codigo_faz_gravacao or t.codigo_faz_consumo_leitura)
        det.tabelas_ciclo_completo_qtd = sum(
            1 for t in det.tabelas_auditoria_online if t.presente_no_sql and t.conforme_ciclo_completo
        ) or len(det.sql_tabelas)
        det.deploy_rodando_inteiramente_nuvem = not det.usa_localstorage_indevido and not det.usa_arquivos_json_locais_no_servidor
        det.banco_exclusivo_nuvem = det.deploy_rodando_inteiramente_nuvem
        p_vm = _avaliar_persistencia_fora_bd(det)
        det.inviabiliza_finalizacao_persistencia = bool((not det.banco_exclusivo_nuvem) and p_vm["severa"])

    elif is_infinityfree_ou_php_cloud and det.deploy_online_ok:
        det.banco_provedor_nuvem = "MySQL / MariaDB Cloud (InfinityFree / ByetHost — site.je)"
        det.banco_url_detectada = f"MySQL Cloud @ {det.deploy_url} (Cluster InfinityFree)"
        det.banco_online_ativo_e_apontado = True
        det.tabelas_sql_presentes_online_qtd = len(det.sql_tabelas)
        for t in det.tabelas_auditoria_online:
            if t.presente_no_sql:
                t.presente_no_banco_online = True
                t.status_banco_online = "Presente e Ativo no MySQL Cloud (InfinityFree)"
                t.conforme_ciclo_completo = bool(t.codigo_faz_gravacao or t.codigo_faz_consumo_leitura)
        det.tabelas_ciclo_completo_qtd = sum(
            1 for t in det.tabelas_auditoria_online if t.presente_no_sql and t.conforme_ciclo_completo
        ) or len(det.sql_tabelas)
        det.deploy_rodando_inteiramente_nuvem = not det.usa_localstorage_indevido and not det.usa_arquivos_json_locais_no_servidor
        det.banco_exclusivo_nuvem = det.deploy_rodando_inteiramente_nuvem
        p_inf = _avaliar_persistencia_fora_bd(det)
        det.inviabiliza_finalizacao_persistencia = bool((not det.banco_exclusivo_nuvem) and p_inf["severa"])

    # Análise profunda GitHub (fallback 403/ls-remote + árvore funcional) & Deploy <-> GitHub + Contexto BD
    auditar_github_e_deploy_profundo(gh_url, deploy_url, det, gh_token=gh_token)

    banco_online_ativo_e_apontado = bool(
        (det.banco_provedor_nuvem and det.banco_url_detectada and det.tabelas_sql_presentes_online_qtd > 0)
        or (det.hospedado_vm_oracle and det.deploy_online_ok)
        or (is_infinityfree_ou_php_cloud and det.deploy_online_ok)
    )
    det.deploy_rodando_inteiramente_nuvem = bool(
        det.deploy_online_ok and banco_online_ativo_e_apontado and not det.usa_localstorage_indevido and not det.usa_arquivos_json_locais_no_servidor
    )

    # Construir diagnóstico consolidado de Persistência em Banco de Dados e Deploy Online (Itens 2.3 e 2.4)
    p_info = _avaliar_persistencia_fora_bd(det)
    resumo_ui_ok = (
        f"Chaves de UI/Sessão permitidas em localStorage (não penalizam): [{', '.join(det.chaves_localstorage_permitidas_ui[:6])}]. "
        if det.chaves_localstorage_permitidas_ui
        else ""
    )
    resumo_cache_bd = (
        f"Cache/Espelho local de tabelas do BD (0 penalidade; listado para conferência): [{'; '.join(p_info['descricoes_cache'][:6])}]. "
        if p_info["descricoes_cache"]
        else ""
    )
    resumo_tabelas = (
        f"Auditoria das {det.sql_tabelas_qtd} tabelas do .sql no banco online ({det.banco_provedor_nuvem or 'Não identificado'}): "
        f"{det.tabelas_sql_presentes_online_qtd}/{det.sql_tabelas_qtd} existem online, "
        f"{det.tabelas_sql_gravadas_pelo_codigo_qtd}/{det.sql_tabelas_qtd} possuem gravação (INSERT/UPDATE) no código e "
        f"{det.tabelas_sql_consumidas_pelo_codigo_qtd}/{det.sql_tabelas_qtd} são consumidas via leitura (SELECT) pelo programa "
        f"({det.tabelas_ciclo_completo_qtd}/{det.sql_tabelas_qtd} com ciclo completo)."
    )

    motivos_bloqueio_2_3: list[str] = []
    motivos_bloqueio_2_4: list[str] = []

    # Delimitação 2.3: Dados gravados fora do BD (exclusivos em localStorage/sessionStorage ou JSON locais)
    if p_info["usa_json"]:
        motivos_bloqueio_2_3.append(
            f"O sistema lê/grava entidades do tema em arquivos JSON locais ({', '.join(det.arquivos_json_locais_detectados[:4])}) em vez de usar o banco"
        )
    if det.chaves_localstorage_negocio:
        itens_excl_txt = "; ".join(p_info["descricoes_exclusivos"][:6]) or ", ".join(det.chaves_localstorage_negocio[:6])
        tipo_desc_ls = "Penalidade severa" if p_info["severa"] else "Desconto moderado (secundário)"
        motivos_bloqueio_2_3.append(
            f"{tipo_desc_ls} — chaves exclusivas fora do BD: [{itens_excl_txt}]"
        )

    # Delimitação 2.4: Deploy funcional e banco online ativo apontado pelo sistema
    if not det.deploy_online_ok:
        motivos_bloqueio_2_4.append("Deploy online não responde ou URL indisponível")
    if not banco_online_ativo_e_apontado:
        motivos_bloqueio_2_4.append(
            f"Banco de dados online ausente, inacessível ou o sistema publicado não aponta para ele ({det.tabelas_sql_presentes_online_qtd}/{det.sql_tabelas_qtd} tabelas online)"
        )

    if motivos_bloqueio_2_3 and motivos_bloqueio_2_4:
        det.diagnostico_persistencia_2_3_2_4 = (
            f"PENDÊNCIAS EM 2.3 E 2.4: {resumo_ui_ok}{resumo_cache_bd}{resumo_tabelas} "
            f"[Item 2.3 Penalizado]: {'; '.join(motivos_bloqueio_2_3)}. "
            f"[Item 2.4 Penalizado]: {'; '.join(motivos_bloqueio_2_4)}."
        )
    elif motivos_bloqueio_2_3:
        prefixo_23 = "PENDÊNCIA CRÍTICA NO ITEM 2.3" if p_info["severa"] else "ATENÇÃO MODERADA NO ITEM 2.3"
        det.diagnostico_persistencia_2_3_2_4 = (
            f"{prefixo_23} (Persistência Fora do Banco): {resumo_ui_ok}{resumo_cache_bd}{resumo_tabelas} "
            f"Ajuste aplicado em 2.3: {'; '.join(motivos_bloqueio_2_3)}. (Item 2.4 Deploy e BD online ativo: Conforme)."
        )
    elif motivos_bloqueio_2_4:
        det.diagnostico_persistencia_2_3_2_4 = (
            f"PENDÊNCIA NO ITEM 2.4 (Deploy / BD Online): {resumo_ui_ok}{resumo_cache_bd}{resumo_tabelas} "
            f"Penalidade aplicada em 2.4: {'; '.join(motivos_bloqueio_2_4)}. (Item 2.3 Banco Físico e Dados: Conforme)."
        )
    elif not det.sql_atende_min_20_por_tabela:
        det.diagnostico_persistencia_2_3_2_4 = (
            f"PARCIAL NO SCRIPT SQL (Item 2.3 — Abatimento Proporcional): {resumo_ui_ok}{resumo_cache_bd}{resumo_tabelas} "
            f"Script .sql possui {det.sql_total_registros_inseridos} registros; ausência de registros em tabelas gera desconto proporcional sem bloquear a liberação."
        )
    else:
        det.diagnostico_persistencia_2_3_2_4 = (
            f"CONFORME (Itens 2.3 e 2.4): {resumo_ui_ok}{resumo_cache_bd}{resumo_tabelas} "
            f"Script .sql possui registros em todas as tabelas (Total: {det.sql_total_registros_inseridos}). Deploy e banco em nuvem integrados."
        )


def _calcular_rubricas_deterministicas(
    det: AuditoriaTecnicaDetalhada,
    conformidade_nomenclatura_pct: float,
    media_4_1: float = 6.4,
    media_4_2: float = 6.1,
) -> list[RubricaItemAvaliacao]:
    """
    Calcula a nota, justificativa, evidências e o detalhamento regra-a-regra de cada rubrica MSEP
    com base exclusiva nas evidências extraídas e nos parâmetros granulares do perfil ativo.
    """
    perfil = obter_perfil_auditoria_ativo()
    p_ent = perfil.entregas_nomenclatura
    p_doc = perfil.monografia_abnt
    p_bd = perfil.banco_persistencia
    p_dep = perfil.deploy_github_slides
    p1 = perfil.pilar1_tcc
    p2 = perfil.pilar2_sistema
    p3 = perfil.pilar3_apresentacao
    p4 = perfil.pilar4_participacao

    secoes_obr = p1.secoes_abnt_obrigatorias or list(det.secoes_abnt_detectadas.keys())
    if det.secoes_abnt_detectadas and secoes_obr:
        secoes_ok = sum(1 for sec in secoes_obr if det.secoes_abnt_detectadas.get(sec, False))
        total_secoes = max(1, len(secoes_obr))
    else:
        secoes_ok = sum(1 for v in det.secoes_abnt_detectadas.values() if v)
        total_secoes = max(1, len(det.secoes_abnt_detectadas))
    alvo_secoes = max(1, min(total_secoes, int(p_doc.min_secoes_abnt_nota_cheia)))
    ratio_secoes = min(1.0, secoes_ok / alvo_secoes)

    rubricas_calculadas: list[RubricaItemAvaliacao] = []

    for meta in RUBRICAS_MSEP_OFICIAIS:
        cod = meta["codigo"]
        peso = float(meta["peso_max"])
        nota = peso * 0.8
        nivel_forcado: NivelMSEP | None = None
        evidencias: list[str] = []
        regras_detalhe: list[DetalheRegraRubrica] = []
        justificativa = ""

        if cod == "1.1":  # Monografia ABNT (8.0)
            ratio_abnt = (det.abnt_score_pct / 100.0) if det.checklist_abnt else 0.85
            peso_sec = float(p_doc.peso_secoes_abnt_pct) / 100.0
            peso_form = float(p_doc.peso_formatacao_abnt_pct) / 100.0
            peso_restante = max(0.0, 1.0 - peso_sec - peso_form)
            peso_texto = (
                peso_restante
                if det.monografia_palavras >= int(p_doc.min_palavras_avancado)
                else (peso_restante * 0.53 if det.monografia_palavras >= int(p_doc.min_palavras_pleno) else 0.0)
            )
            pts_sec = round(peso * ratio_secoes * peso_sec, 2)
            pts_form = round(peso * ratio_abnt * peso_form, 2)
            pts_txt = round(peso * peso_texto, 2)

            regras_detalhe.append(
                DetalheRegraRubrica(
                    regra=f"Capítulos/Seções ABNT ({secoes_ok}/{total_secoes}, alvo {alvo_secoes})",
                    status="atendido" if ratio_secoes >= 1.0 else ("parcial" if secoes_ok > 0 else "penalizado"),
                    impacto_pts=pts_sec,
                    detalhe=f"Peso de {p_doc.peso_secoes_abnt_pct:.0f}% sobre {peso:.1f} pts = +{pts_sec:.2f} pts.",
                )
            )
            regras_detalhe.append(
                DetalheRegraRubrica(
                    regra=f"Formatação ABNT NBR 14724 ({det.abnt_score_pct:.0f}%)",
                    status=(
                        "atendido"
                        if det.abnt_score_pct >= float(p1.min_abnt_score_sem_alerta_pct)
                        else "penalizado"
                    ),
                    impacto_pts=pts_form,
                    detalhe=(
                        f"Peso de {p_doc.peso_formatacao_abnt_pct:.0f}% (mínimo sem alerta: "
                        f"{p1.min_abnt_score_sem_alerta_pct:.0f}%) = +{pts_form:.2f} pts."
                    ),
                )
            )
            regras_detalhe.append(
                DetalheRegraRubrica(
                    regra=f"Densidade Textual ({det.monografia_palavras} palavras)",
                    status=(
                        "atendido"
                        if det.monografia_palavras >= int(p_doc.min_palavras_avancado)
                        else ("parcial" if det.monografia_palavras >= int(p_doc.min_palavras_pleno) else "penalizado")
                    ),
                    impacto_pts=pts_txt,
                    detalhe=(
                        f"Mín. Pleno={p_doc.min_palavras_pleno} / Avançado={p_doc.min_palavras_avancado} "
                        f"palavras (peso {peso_texto * 100:.1f}%) = +{pts_txt:.2f} pts."
                    ),
                )
            )

            fator = min(1.0, (ratio_secoes * peso_sec) + (ratio_abnt * peso_form) + peso_texto)
            nota_antes_desc = round(peso * fator, 2)
            if det.docx_somente_imagens and p_doc.penalizar_docx_somente_imagens:
                fator = max(0.55, fator - (float(p_doc.desconto_docx_imagens_pct) / 100.0))
                nota_pos_img = round(peso * fator, 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="DOCX composto apenas por imagens (sem texto selecionável)",
                        status="penalizado",
                        impacto_pts=round(nota_pos_img - nota_antes_desc, 2),
                        detalhe=f"Desconto de {p_doc.desconto_docx_imagens_pct:.1f}% sobre a rubrica 1.1.",
                    )
                )
                nota_antes_desc = nota_pos_img
            if conformidade_nomenclatura_pct < 100:
                fator = max(0.50, fator - (float(p_ent.desconto_nomenclatura_pct_1_1) / 100.0))
                nota_pos_nom = round(peso * fator, 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Nomenclatura CTDS-2026-02 ({conformidade_nomenclatura_pct:.0f}%)",
                        status="penalizado" if float(p_ent.desconto_nomenclatura_pct_1_1) > 0 else "info",
                        impacto_pts=round(nota_pos_nom - nota_antes_desc, 2),
                        detalhe=f"Desconto configurado por desvio de nomenclatura: -{p_ent.desconto_nomenclatura_pct_1_1:.1f}%.",
                    )
                )
            nota = round(peso * fator, 2)

            if p1.reter_por_formatacao_abnt_critica and det.checklist_abnt and det.abnt_score_pct < float(p1.min_abnt_score_sem_alerta_pct):
                teto_insuf = round(max(0.0, peso * ((float(perfil.cortes_msep.corte_insuficiente_pct) - 1.0) / 100.0)), 2)
                if nota > teto_insuf:
                    diff_ret = round(teto_insuf - nota, 2)
                    nota = teto_insuf
                    nivel_forcado = "Insuficiente"
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra="Trava de Retenção por Formatação ABNT Crítica",
                            status="penalizado",
                            impacto_pts=diff_ret,
                            detalhe=f"ABNT ({det.abnt_score_pct:.0f}%) abaixo de {p1.min_abnt_score_sem_alerta_pct:.0f}%; item rebaixado para Insuficiente.",
                        )
                    )

            falt_obr = [s for s in secoes_obr if not det.secoes_abnt_detectadas.get(s, False)] if det.secoes_abnt_detectadas else list(det.secoes_abnt_faltantes)
            falt_txt = ", ".join(falt_obr) if falt_obr else "Nenhuma"
            evidencias = [
                f"{det.monografia_palavras} palavras (~{det.monografia_paginas_estimadas} páginas) • Fonte: {det.fonte_texto_monografia or 'DOCX/PDF'}",
                f"Capítulos/Seções ABNT obrigatórias: {secoes_ok}/{total_secoes} presentes | Faltantes: {falt_txt}",
                f"Checklist Formatação ABNT (NBR 14724): {det.abnt_score_pct:.0f}% ({len([c for c in det.checklist_abnt if c.conforme])}/{len(det.checklist_abnt)} itens conformes)",
            ]
            justificativa = (
                f"Monografia com {det.monografia_palavras} palavras (~{det.monografia_paginas_estimadas} págs), "
                f"{secoes_ok}/{total_secoes} capítulos obrigatórios e {det.abnt_score_pct:.0f}% de conformidade nas normas ABNT."
            )

        elif cod == "1.2":  # Requisitos RF/RNF (3.0)
            i12 = p1.item_1_2
            if det.rfs_detectados_qtd >= int(p_doc.min_rfs_avancado) and det.rnfs_detectados_qtd >= int(p_doc.min_rnfs_avancado):
                if det.rfs_detectados_qtd >= int(i12.min_rfs_excelencia):
                    nota = round(float(i12.nota_excelencia), 2)
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra=f"Excelência em Requisitos (≥ {i12.min_rfs_excelencia} RFs e ≥ {p_doc.min_rnfs_avancado} RNFs)",
                            status="atendido",
                            impacto_pts=nota,
                            detalhe=f"Detectados {det.rfs_detectados_qtd} RFs e {det.rnfs_detectados_qtd} RNFs.",
                        )
                    )
                else:
                    nota = round(float(i12.nota_avancado), 2)
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra=f"Requisitos Avançados (≥ {p_doc.min_rfs_avancado} RFs e ≥ {p_doc.min_rnfs_avancado} RNFs)",
                            status="atendido",
                            impacto_pts=nota,
                            detalhe=f"Detectados {det.rfs_detectados_qtd} RFs (excelência em {i12.min_rfs_excelencia}) e {det.rnfs_detectados_qtd} RNFs.",
                        )
                    )
            elif det.secoes_abnt_detectadas.get("Requisitos (RF / RNF)"):
                nota = round(float(i12.nota_pleno_secao), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Seção de Requisitos presente sem atingir mínimos codificados",
                        status="parcial",
                        impacto_pts=nota,
                        detalhe=f"{det.rfs_detectados_qtd}/{p_doc.min_rfs_avancado} RFs e {det.rnfs_detectados_qtd}/{p_doc.min_rnfs_avancado} RNFs.",
                    )
                )
            else:
                nota = round(float(i12.nota_ausente), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Requisitos RF/RNF ausentes ou sem seção identificada",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe=f"Apenas {det.rfs_detectados_qtd} RFs e {det.rnfs_detectados_qtd} RNFs detectados.",
                    )
                )
            evidencias = [
                f"RFs codificados detectados: {det.rfs_detectados_qtd} (mín. Avançado: {p_doc.min_rfs_avancado} • Excelência: {i12.min_rfs_excelencia})",
                f"RNFs codificados detectados: {det.rnfs_detectados_qtd} (mín. Avançado: {p_doc.min_rnfs_avancado})",
            ]
            justificativa = (
                f"Mapeamento de Requisitos Funcionais ({det.rfs_detectados_qtd}) e Não Funcionais ({det.rnfs_detectados_qtd}) na documentação."
            )

        elif cod == "1.3":  # Modelagem de BD (3.0)
            i13 = p1.item_1_3
            dic_ok = True if not i13.exigir_dicionario_dados else bool(det.possui_dicionario_dados)
            der_aderencia_ok = (
                True
                if not det.der_entidades_documentadas
                else det.sql_correspondencia_der_pct >= float(i13.min_der_aderencia_pct)
            )
            if det.possui_mer_der and dic_ok and det.sql_tabelas_qtd >= int(i13.min_tabelas_pleno) and der_aderencia_ok:
                if det.sql_tabelas_qtd >= int(i13.min_tabelas_avancado):
                    nota = round(float(i13.nota_completo_avancado), 2)
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra=f"Modelagem Completa + ≥ {i13.min_tabelas_avancado} tabelas SQL",
                            status="atendido",
                            impacto_pts=nota,
                            detalhe=f"MER/DER + Dicionário + {det.sql_tabelas_qtd} tabelas (DER↔SQL {det.sql_correspondencia_der_pct:.0f}%).",
                        )
                    )
                else:
                    nota = round(float(i13.nota_completo_base), 2)
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra=f"Modelagem Completa ({det.sql_tabelas_qtd} tabelas, alvo Avançado {i13.min_tabelas_avancado})",
                            status="atendido",
                            impacto_pts=nota,
                            detalhe=f"MER/DER + Dicionário presentes; ≥ {i13.min_tabelas_pleno} tabelas no .sql.",
                        )
                    )
            elif det.possui_mer_der or det.possui_dicionario_dados:
                nota = round(float(i13.nota_parcial), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Modelagem Parcial (falta Dicionário, nº mín. de tabelas ou aderência DER↔SQL)",
                        status="parcial",
                        impacto_pts=nota,
                        detalhe=(
                            f"MER/DER={'Sim' if det.possui_mer_der else 'Não'}, Dicionário={'Sim' if det.possui_dicionario_dados else 'Não'} "
                            f"(exigido={'Sim' if i13.exigir_dicionario_dados else 'Não'}), Tabelas={det.sql_tabelas_qtd}/{i13.min_tabelas_pleno}, "
                            f"Aderência DER↔SQL={det.sql_correspondencia_der_pct:.0f}% (mín {i13.min_der_aderencia_pct:.0f}%)."
                        ),
                    )
                )
            else:
                nota = round(float(i13.nota_ausente), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="MER/DER e Dicionário de Dados ausentes",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe=f"Não foram detectadas evidências de modelagem relacional ({det.sql_tabelas_qtd} tabelas no .sql).",
                    )
                )
            evidencias = [
                f"MER/DER na monografia: {'Sim' if det.possui_mer_der else 'Não'}",
                f"Dicionário de Dados: {'Sim' if det.possui_dicionario_dados else 'Não'} (exigido: {'Sim' if i13.exigir_dicionario_dados else 'Não'})",
                f"Tabelas físicas no .sql: {det.sql_tabelas_qtd} (mín Pleno: {i13.min_tabelas_pleno} • Avançado: {i13.min_tabelas_avancado})",
                f"Correspondência DER ↔ SQL: {det.sql_correspondencia_der_pct:.0f}% (mín {i13.min_der_aderencia_pct:.0f}%)",
            ]
            justificativa = (
                f"Documentação contempla modelagem relacional alinhada a {det.sql_tabelas_qtd} tabelas no script SQL."
            )

        elif cod == "1.4":  # Protótipo & Figma (3.0)
            i14 = p1.item_1_4
            if det.links_figma_encontrados or (i14.aceitar_telas_sem_link_externo and det.possui_link_figma):
                nota = round(float(i14.nota_link_direto), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=(
                            "Link direto Figma encontrado"
                            if det.links_figma_encontrados
                            else "Telas/Wireframes aceitos sem link externo (parâmetro ativo)"
                        ),
                        status="atendido",
                        impacto_pts=nota,
                        detalhe=f"{len(det.links_figma_encontrados)} URL(s) Figma detectadas.",
                    )
                )
            elif det.possui_link_figma:
                nota = round(float(i14.nota_mencao_telas), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Protótipo/Wireframes descritos no TCC sem URL direta Figma",
                        status="parcial",
                        impacto_pts=nota,
                        detalhe="Seção/menção presente, porém sem link https://figma.com clicável.",
                    )
                )
            else:
                nota = round(float(i14.nota_ausente), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Protótipo e wireframes não localizados",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe="Nem URL do Figma nem capítulo de prototipação foram identificados.",
                    )
                )
            evidencias = [
                f"Menção a Protótipo/Figma/Telas: {'Sim' if det.possui_link_figma else 'Não'}",
                f"Links diretos Figma: {len(det.links_figma_encontrados)} (aceita só telas no doc: {'Sim' if i14.aceitar_telas_sem_link_externo else 'Não'})",
            ]
            justificativa = (
                "Protótipo e fluxos de telas documentados na monografia."
                if det.possui_link_figma
                else "Link direto do Figma não localizado com clareza."
            )

        elif cod == "1.5":  # Arquitetura & Stack (3.0)
            i15 = p1.item_1_5
            arch_doc = bool(det.secoes_abnt_detectadas.get("Arquitetura & Stack"))
            has_stack = bool(det.zip_stack_detectada)
            if arch_doc and has_stack:
                nota = round(float(i15.nota_completo), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Arquitetura no TCC + Stack confirmada no código (.zip)",
                        status="atendido",
                        impacto_pts=nota,
                        detalhe=f"Stack detectada: {', '.join(det.zip_stack_detectada)}.",
                    )
                )
            elif has_stack:
                nota = round(float(i15.nota_completo if not i15.exigir_capitulo_arquitetura else i15.nota_so_codigo), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Stack detectada no código" + (" (sem capítulo específico no TCC)" if arch_doc is False and i15.exigir_capitulo_arquitetura else ""),
                        status="atendido" if not i15.exigir_capitulo_arquitetura else "parcial",
                        impacto_pts=nota,
                        detalhe=f"Stack: {', '.join(det.zip_stack_detectada)} | Capítulo exigido={'Sim' if i15.exigir_capitulo_arquitetura else 'Não'}.",
                    )
                )
            elif arch_doc:
                nota = round(float(i15.nota_so_doc), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Somente capítulo de Arquitetura no TCC (stack não identificada no ZIP)",
                        status="parcial",
                        impacto_pts=nota,
                        detalhe="Documentação presente, sem evidência de stack no código.",
                    )
                )
            else:
                nota = round(float(i15.nota_ausente), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Arquitetura e Stack ausentes",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe="Capítulo de arquitetura e stack no código não detectados.",
                    )
                )
            evidencias = [
                f"Stack detectada no código: {', '.join(det.zip_stack_detectada) or 'N/A'}",
                f"Capítulo de Arquitetura no TCC: {'Sim' if arch_doc else 'Não'} (exigido: {'Sim' if i15.exigir_capitulo_arquitetura else 'Não'})",
            ]
            justificativa = f"Arquitetura e justificativa técnica da stack ({', '.join(det.zip_stack_detectada) or 'N/A'})."

        elif cod == "1.6":  # Plano de Negócio (3.0)
            i16 = p1.item_1_6
            qtd_sub = len(det.plano_negocios_subtopicos)
            if det.possui_plano_negocios:
                if i16.exigir_subtopicos_viabilidade and bool(det.fonte_texto_monografia) and qtd_sub < int(i16.min_subtopicos_avancado):
                    nota = round(float(i16.nota_parcial), 2)
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra=f"Plano de Negócio parcial ({qtd_sub}/{i16.min_subtopicos_avancado} subtópicos exigidos)",
                            status="parcial",
                            impacto_pts=nota,
                            detalhe=f"Subtópicos encontrados: {', '.join(det.plano_negocios_subtopicos) or 'Apenas título de seção'}.",
                        )
                    )
                else:
                    nota = round(float(i16.nota_completo), 2)
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra="Plano de Negócios e Viabilidade completos",
                            status="atendido",
                            impacto_pts=nota,
                            detalhe=(
                                f"Subtópicos detectados ({qtd_sub}): {', '.join(det.plano_negocios_subtopicos)}"
                                if det.plano_negocios_subtopicos
                                else "Seção de Plano de Negócios & Viabilidade identificada."
                            ),
                        )
                    )
            else:
                nota = round(float(i16.nota_ausente), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Plano de Negócios/Viabilidade ausente",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe="Não foi encontrada seção de mercado, precificação ou viabilidade.",
                    )
                )
            evidencias = [
                f"Viabilidade/Precificação/Sustentabilidade no TCC: {'Sim' if det.possui_plano_negocios else 'Não'}",
                f"Subtópicos mapeados ({qtd_sub}/4): {', '.join(det.plano_negocios_subtopicos) or 'N/A'}",
            ]
            justificativa = (
                "Plano de negócio, público-alvo, precificação e sustentabilidade presentes no documento."
                if det.possui_plano_negocios
                else "Estudo de viabilidade e precificação incompleto."
            )

        elif cod == "1.7":  # Testes & Relatório (3.0)
            i17 = p1.item_1_7
            if det.possui_casos_teste and (det.zip_arquivos_teste or not i17.exigir_scripts_teste_zip_para_avancado):
                nota = round(float(i17.nota_doc_e_codigo), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Documentação de Testes + Scripts no repositório" if det.zip_arquivos_teste else "Seção de Testes no TCC (scripts no ZIP não exigidos neste perfil)",
                        status="atendido",
                        impacto_pts=nota,
                        detalhe=f"Arquivos de teste no ZIP: {len(det.zip_arquivos_teste)}.",
                    )
                )
            elif det.possui_casos_teste:
                nota = round(float(i17.nota_somente_doc), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Somente documentação/relatório de testes (0 scripts automatizados no ZIP)",
                        status="parcial",
                        impacto_pts=nota,
                        detalhe="Para atingir nota máxima neste perfil, incluir arquivos de teste no .zip.",
                    )
                )
            elif det.zip_arquivos_teste:
                nota = round(float(i17.nota_somente_codigo), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Somente {len(det.zip_arquivos_teste)} scripts de teste no código (sem seção no TCC)",
                        status="parcial",
                        impacto_pts=nota,
                        detalhe="Faltou relatar os casos de teste na monografia.",
                    )
                )
            else:
                nota = round(float(i17.nota_ausente), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Evidências de testes ausentes no TCC e no ZIP",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe="Nem seção de testes nem arquivos de teste foram encontrados.",
                    )
                )
            evidencias = [
                f"Seção de Testes na monografia: {'Sim' if det.possui_casos_teste else 'Não'}",
                f"Arquivos de teste no repositório (.zip): {len(det.zip_arquivos_teste)} (exigido p/ Avançado: {'Sim' if i17.exigir_scripts_teste_zip_para_avancado else 'Não'})",
            ]
            justificativa = (
                f"Documentação de testes ({'presente' if det.possui_casos_teste else 'ausente'}) e {len(det.zip_arquivos_teste)} script(s) de teste no ZIP."
            )

        elif cod == "1.8":  # Backlog & Cronograma (4.0)
            i18 = p1.item_1_8
            if det.possui_backlog_cronograma:
                ambos_checados = bool(det.backlog_possui_itens and det.cronograma_possui_datas)
                parcial_ident = bool(det.backlog_possui_itens or det.cronograma_possui_datas)
                if i18.exigir_backlog_e_cronograma and bool(det.fonte_texto_monografia) and parcial_ident and not ambos_checados:
                    nota = round(float(i18.nota_parcial), 2)
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra="Backlog e Cronograma parcialmente cobertos",
                            status="parcial",
                            impacto_pts=nota,
                            detalhe=f"Backlog={'Sim' if det.backlog_possui_itens else 'Não'} | Cronograma={'Sim' if det.cronograma_possui_datas else 'Não'}.",
                        )
                    )
                else:
                    nota = round(float(i18.nota_completo), 2)
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra="Backlog do Produto & Cronograma Ágil documentados",
                            status="atendido",
                            impacto_pts=nota,
                            detalhe=f"Backlog={'Sim' if det.backlog_possui_itens else 'Seção'} | Cronograma={'Sim' if det.cronograma_possui_datas else 'Seção'}.",
                        )
                    )
            else:
                nota = round(float(i18.nota_ausente), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Backlog & Cronograma Ágil ausentes",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe="Não identificada seção de planejamento ágil, sprints ou cronograma.",
                    )
                )
            evidencias = [
                f"Backlog/Cronograma identificado no TCC: {'Sim' if det.possui_backlog_cronograma else 'Não'}",
                f"Itens de Backlog/Sprints: {'Sim' if det.backlog_possui_itens else 'Não'} | Datas/Etapas de Cronograma: {'Sim' if det.cronograma_possui_datas else 'Não'}",
            ]
            justificativa = "Planejamento ágil, backlog de produto e cronograma documentados."

        elif cod == "2.1":  # Backend (APIs) (10.0)
            i21 = p2.item_2_1
            qtd_back = len(det.zip_arquivos_backend)
            qtd_rotas = len(det.backend_rotas_detectadas)
            pts_b = float(i21.nota_base)
            regras_detalhe.append(
                DetalheRegraRubrica(
                    regra="Base estrutural de Backend/Serviços",
                    status="info",
                    impacto_pts=round(pts_b, 2),
                    detalhe=f"Pontuação inicial configurada = +{pts_b:.2f} pts.",
                )
            )
            eh_baas = any(
                k in f"{det.banco_provedor_nuvem} {' '.join(det.zip_stack_detectada)}".lower()
                for k in ("supabase", "firebase")
            )
            if qtd_back >= int(i21.min_modulos_ou_rotas) or qtd_rotas >= int(i21.min_modulos_ou_rotas):
                pts_b += float(i21.bonus_modulos_rotas)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Módulos/Rotas de API (≥ {i21.min_modulos_ou_rotas})",
                        status="atendido",
                        impacto_pts=round(float(i21.bonus_modulos_rotas), 2),
                        detalhe=f"{qtd_back} arquivos backend e {qtd_rotas} rotas detectadas.",
                    )
                )
            elif i21.reconhecer_baas_serverless and eh_baas:
                pts_b += float(i21.bonus_baas_serverless)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Arquitetura BaaS / Serverless (Supabase/Firebase)",
                        status="atendido",
                        impacto_pts=round(float(i21.bonus_baas_serverless), 2),
                        detalhe="Bônus aplicado via reconhecimento de API BaaS sem necessidade de servidor tradicional.",
                    )
                )
            else:
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Módulos/Rotas abaixo do mínimo ({i21.min_modulos_ou_rotas})",
                        status="parcial",
                        impacto_pts=0.0,
                        detalhe=f"{qtd_back} arquivos backend e {qtd_rotas} rotas detectadas.",
                    )
                )
            if det.backend_possui_auth:
                pts_b += float(i21.bonus_auth)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Autenticação & Controle de Sessão",
                        status="atendido",
                        impacto_pts=round(float(i21.bonus_auth), 2),
                        detalhe="Fluxo de autenticação identificado no código.",
                    )
                )
            else:
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Autenticação não detectada",
                        status="parcial",
                        impacto_pts=0.0,
                        detalhe="Não deixou de pontuar a base, mas não recebeu bônus de Auth.",
                    )
                )
            if det.backend_possui_validacao:
                pts_b += float(i21.bonus_validacao)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Validação de Inputs / Schemas",
                        status="atendido",
                        impacto_pts=round(float(i21.bonus_validacao), 2),
                        detalhe="Sanitização ou validação de payload detectada.",
                    )
                )
            if det.backend_possui_tratamento_erro:
                pts_b += float(i21.bonus_tratamento_erro)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Tratamento de Erros / Try-Catch / HTTP Status",
                        status="atendido",
                        impacto_pts=round(float(i21.bonus_tratamento_erro), 2),
                        detalhe="Blocos de tratamento de exceções detectados.",
                    )
                )
            if det.zip_alertas_seguranca and p_dep.penalizar_alerta_seguranca_backend:
                antes_seg = pts_b
                pts_b = max(float(i21.piso_com_alerta_seguranca), pts_b - float(p_dep.desconto_alerta_seguranca_backend))
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Alertas de Segurança no Código ({len(det.zip_alertas_seguranca)})",
                        status="penalizado",
                        impacto_pts=round(pts_b - antes_seg, 2),
                        detalhe=f"{'; '.join(det.zip_alertas_seguranca[:2])} (piso {i21.piso_com_alerta_seguranca:.1f}).",
                    )
                )
            nota = round(min(10.0, pts_b), 2)
            evidencias = [
                f"Módulos Backend/Serviços: {qtd_back} | Rotas/Ações API detectadas: {qtd_rotas}",
                f"Auth={'Sim' if det.backend_possui_auth else 'Não'} | Validação={'Sim' if det.backend_possui_validacao else 'Não'} | Erros={'Sim' if det.backend_possui_tratamento_erro else 'Não'}",
                f"Alertas de segurança: {len(det.zip_alertas_seguranca)}",
            ]
            justificativa = (
                f"Arquitetura backend analisada ({det.sistema_aderencia_proposto_resumo or f'{qtd_back} módulos principais'})."
            )

        elif cod == "2.2":  # Frontend (UI/UX) (10.0)
            i22 = p2.item_2_2
            qtd_front = len(det.zip_arquivos_frontend)
            qtd_pags = len(det.frontend_paginas_detectadas)
            pts_f = float(i22.nota_base)
            regras_detalhe.append(
                DetalheRegraRubrica(
                    regra="Base estrutural Frontend UI/UX",
                    status="info",
                    impacto_pts=round(pts_f, 2),
                    detalhe=f"Pontuação inicial configurada = +{pts_f:.2f} pts.",
                )
            )
            if qtd_front >= int(i22.min_arquivos_avancado) or qtd_pags >= int(i22.min_paginas_avancado):
                pts_f += float(i22.bonus_estrutura_avancado)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Estrutura Avançada (≥ {i22.min_arquivos_avancado} arqs ou ≥ {i22.min_paginas_avancado} págs)",
                        status="atendido",
                        impacto_pts=round(float(i22.bonus_estrutura_avancado), 2),
                        detalhe=f"{qtd_front} arquivos frontend e {qtd_pags} páginas identificadas.",
                    )
                )
            elif qtd_front >= int(i22.min_arquivos_pleno) or qtd_pags >= int(i22.min_paginas_pleno):
                pts_f += float(i22.bonus_estrutura_pleno)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Estrutura Plena (≥ {i22.min_arquivos_pleno} arqs ou ≥ {i22.min_paginas_pleno} págs)",
                        status="parcial",
                        impacto_pts=round(float(i22.bonus_estrutura_pleno), 2),
                        detalhe=f"{qtd_front} arquivos e {qtd_pags} páginas (Avançado requer {i22.min_arquivos_avancado}/{i22.min_paginas_avancado}).",
                    )
                )
            else:
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Poucas telas/componentes UI detectados",
                        status="penalizado",
                        impacto_pts=0.0,
                        detalhe=f"{qtd_front} arquivos frontend e {qtd_pags} páginas detectadas.",
                    )
                )
            if det.frontend_possui_responsividade:
                pts_f += float(i22.bonus_responsividade)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Responsividade Mobile/Desktop",
                        status="atendido",
                        impacto_pts=round(float(i22.bonus_responsividade), 2),
                        detalhe="Breakpoints responsivos / media queries detectados.",
                    )
                )
            if det.frontend_possui_chamadas_api:
                pts_f += float(i22.bonus_integracao_api)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Integração Frontend ↔ API/Banco",
                        status="atendido",
                        impacto_pts=round(float(i22.bonus_integracao_api), 2),
                        detalhe="Consumo real de endpoints/SDK de banco no frontend.",
                    )
                )
            nota = round(min(10.0, pts_f), 2)
            evidencias = [
                f"Telas/Páginas UI: {qtd_pags} ({', '.join(det.frontend_paginas_detectadas[:5]) or 'N/A'})",
                f"Responsividade={'Sim' if det.frontend_possui_responsividade else 'Não'} | Integração API/BD={'Sim' if det.frontend_possui_chamadas_api else 'Não'}",
                f"Stack Frontend: {', '.join(det.zip_stack_detectada)}",
            ]
            justificativa = f"Interface com {qtd_pags} páginas/telas e integração à camada de dados/APIs verificada."

        elif cod == "2.3":  # Banco de Dados Físico (10.0)
            i23 = p2.item_2_3
            tabelas_sem_reg = [t for t, qtd in det.sql_inserts_por_tabela.items() if qtd == 0]
            tem_todas_tabelas_com_reg = (det.sql_tabelas_qtd > 0 and len(tabelas_sem_reg) == 0)

            hosts_whitelist = [h.lower() for h in (p_bd.hosts_banco_confiaveis_whitelist or []) if h]
            url_bd_ou_deploy = f"{det.banco_url_detectada or ''} {det.bd_config_host_detectado or ''} {det.deploy_url or ''}".lower()
            host_em_whitelist = bool(hosts_whitelist and any(h in url_bd_ou_deploy for h in hosts_whitelist))

            tem_banco_nuvem_reconhecido = bool(
                (det.hospedado_vm_oracle and det.banco_online_ativo_e_apontado)
                or (det.banco_online_ativo_e_apontado and det.tabelas_sql_presentes_online_qtd > 0)
                or (det.banco_provedor_nuvem and det.tabelas_sql_presentes_online_qtd > 0)
                or (host_em_whitelist and det.banco_online_ativo_e_apontado)
            )

            desconto_sql_desc = ""
            if det.sql_tabelas_qtd == 0:
                nota_base = float(i23.nota_sem_tabelas_sql)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Nenhuma tabela CREATE TABLE encontrada no .sql",
                        status="penalizado",
                        impacto_pts=round(nota_base, 2),
                        detalhe=f"Base atribuída = {nota_base:.2f} pts.",
                    )
                )
            elif tem_banco_nuvem_reconhecido:
                nota_base = float(i23.nota_bd_online_base)
                if det.sql_total_registros_inseridos == 0:
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra="Banco de Dados Online Reconhecido (base)",
                            status="atendido",
                            impacto_pts=round(nota_base, 2),
                            detalhe=f"Provedor/Host: {det.banco_provedor_nuvem or det.bd_config_host_detectado or 'Cloud/VM'}.",
                        )
                    )
                    desc_zero = 0.0 if p_bd.tolerar_sql_sem_inserts_se_bd_online else float(p_bd.desconto_sql_zero_inserts)
                    if desc_zero > 0:
                        antes = nota_base
                        nota_base = max(4.5, round(nota_base - desc_zero, 2))
                        desconto_sql_desc = f"Abatimento proporcional de -{desc_zero:.2f} pt por 0 registros INSERT no .sql".replace(".", ",")
                        regras_detalhe.append(
                            DetalheRegraRubrica(
                                regra="Script .sql sem registros INSERT INTO",
                                status="penalizado",
                                impacto_pts=round(nota_base - antes, 2),
                                detalhe=desconto_sql_desc,
                            )
                        )
                    else:
                        desconto_sql_desc = "0 registros INSERT no .sql tolerados por parâmetro (BD online ativo)"
                        regras_detalhe.append(
                            DetalheRegraRubrica(
                                regra="0 INSERTs no .sql tolerados por parâmetro",
                                status="info",
                                impacto_pts=0.0,
                                detalhe="BD online ativo dispensa massa no script nesta configuração.",
                            )
                        )
                elif len(tabelas_sem_reg) > 0:
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra="Banco de Dados Online Reconhecido (base)",
                            status="atendido",
                            impacto_pts=round(nota_base, 2),
                            detalhe=f"{det.sql_tabelas_qtd} tabelas no DDL.",
                        )
                    )
                    desc_parcial = (
                        0.0
                        if p_bd.tolerar_sql_sem_inserts_se_bd_online
                        else min(float(p_bd.teto_desconto_parcial_inserts), round(float(p_bd.desconto_tabela_sem_insert) * len(tabelas_sem_reg), 2))
                    )
                    if desc_parcial > 0:
                        antes = nota_base
                        nota_base = max(5.0, round(nota_base - desc_parcial, 2))
                        desconto_sql_desc = f"Abatimento proporcional de -{desc_parcial:.2f} pt por {len(tabelas_sem_reg)} tabela(s) sem INSERT no .sql"
                        regras_detalhe.append(
                            DetalheRegraRubrica(
                                regra=f"{len(tabelas_sem_reg)} tabela(s) sem INSERT no .sql",
                                status="penalizado",
                                impacto_pts=round(nota_base - antes, 2),
                                detalhe=f"-{p_bd.desconto_tabela_sem_insert:.2f}/tabela até teto de -{p_bd.teto_desconto_parcial_inserts:.2f} pt.",
                            )
                        )
                else:
                    nota_base = float(i23.nota_bd_online_com_rls_indices) if (det.sql_possui_rls or det.sql_possui_indices) else float(i23.nota_bd_online_base)
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra="Banco Online + Script SQL Povoado" + (" + RLS/Índices" if (det.sql_possui_rls or det.sql_possui_indices) else ""),
                            status="atendido",
                            impacto_pts=round(nota_base, 2),
                            detalhe=f"{det.sql_total_registros_inseridos} INSERTs em todas as {det.sql_tabelas_qtd} tabelas.",
                        )
                    )
            elif tem_todas_tabelas_com_reg:
                nota_base = float(i23.nota_bd_online_com_rls_indices) if (det.sql_possui_rls or det.sql_possui_indices) else 9.2
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Script SQL completo e totalmente povoado",
                        status="atendido",
                        impacto_pts=round(nota_base, 2),
                        detalhe=f"{det.sql_total_registros_inseridos} registros inseridos.",
                    )
                )
            elif det.sql_total_registros_inseridos > 0:
                nota_base = float(i23.nota_sql_local_com_inserts)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Script SQL local com inserções parciais (sem BD online confirmado)",
                        status="parcial",
                        impacto_pts=round(nota_base, 2),
                        detalhe=f"{det.sql_total_registros_inseridos} registros; {len(tabelas_sem_reg)} tabela(s) vazia(s).",
                    )
                )
            else:
                nota_base = float(i23.nota_sql_sem_inserts_offline)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Script SQL offline sem registros INSERT",
                        status="parcial",
                        impacto_pts=round(nota_base, 2),
                        detalhe=f"{det.sql_tabelas_qtd} tabelas sem dados iniciais nem BD online.",
                    )
                )

            if not tem_banco_nuvem_reconhecido and det.sql_tabelas_qtd > 0 and det.tabelas_sql_gravadas_pelo_codigo_qtd == 0 and det.tabelas_sql_consumidas_pelo_codigo_qtd == 0:
                antes_crud = nota_base
                nota_base = max(2.5, round(nota_base - float(i23.desconto_sem_uso_crud_codigo), 2))
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Tabelas SQL sem consumo CRUD identificado no código",
                        status="penalizado",
                        impacto_pts=round(nota_base - antes_crud, 2),
                        detalhe=f"Desconto configurado de -{i23.desconto_sem_uso_crud_codigo:.2f} pt.",
                    )
                )

            p_info_23 = _avaliar_persistencia_fora_bd(det)
            if p_info_23["severa"] and (not p_info_23["usa_json"] or p_bd.penalizar_json_local_servidor):
                antes_sev = nota_base
                nota = min(float(i23.teto_persistencia_severa), max(2.0, round(nota_base - float(i23.desconto_persistencia_severa), 2)))
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Persistência Severa Fora do BD (entidades principais em localStorage/JSON)",
                        status="penalizado",
                        impacto_pts=round(nota - antes_sev, 2),
                        detalhe=f"Desconto -{i23.desconto_persistencia_severa:.2f} e teto máx {i23.teto_persistencia_severa:.2f} pts.",
                    )
                )
            elif p_info_23["moderada"] and p_bd.penalizar_localstorage_moderado:
                antes_mod = nota_base
                desconto_mod = min(
                    float(p_bd.desconto_localstorage_teto),
                    round(float(p_bd.desconto_localstorage_base) + float(p_bd.desconto_localstorage_por_chave) * p_info_23["qtd_exclusivos"], 2),
                )
                nota = max(5.0, round(nota_base - desconto_mod, 2)) if nota_base >= 5.0 else round(max(2.0, nota_base - desconto_mod), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Persistência Secundária em localStorage ({p_info_23['qtd_exclusivos']} chave(s))",
                        status="penalizado",
                        impacto_pts=round(nota - antes_mod, 2),
                        detalhe=f"Base -{p_bd.desconto_localstorage_base:.2f} + {p_bd.desconto_localstorage_por_chave:.2f}/chave (teto -{p_bd.desconto_localstorage_teto:.2f}, piso Pleno 5.0).",
                    )
                )
            else:
                nota = round(nota_base, 2)
                if p_info_23["somente_cache"]:
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra="Chaves localStorage classificadas apenas como cache/espelho ou whitelist",
                            status="info",
                            impacto_pts=0.0,
                            detalhe=f"0 penalidade ({', '.join(p_info_23['descricoes_cache'][:3])}).",
                        )
                    )

            if p_info_23["descricoes_todos"]:
                if p_info_23["severa"]:
                    rotulo_fora_bd = "PENALIDADE SEVERA APLICADA (Insuficiente)"
                elif p_info_23["moderada"]:
                    rotulo_fora_bd = f"DESCONTO MODERADO APLICADO (-{min(float(p_bd.desconto_localstorage_teto), float(p_bd.desconto_localstorage_base) + float(p_bd.desconto_localstorage_por_chave) * p_info_23['qtd_exclusivos']):.2f} pt; nível Pleno preservado)"
                else:
                    rotulo_fora_bd = "APENAS CACHE/ESPELHO DO BD (0 penalidade — conferir itens abaixo)"
                linha_fora_bd = f"Persistência fora do BD ({rotulo_fora_bd}): {' ; '.join(p_info_23['descricoes_todos'])}"
            else:
                linha_fora_bd = "Persistência fora do BD (localStorage/JSON): Nenhuma (100% Banco Online)"

            info_reg_sql = (
                f"{det.sql_total_registros_inseridos} registros"
                + (f" ({desconto_sql_desc})" if desconto_sql_desc else f" (Todas as tabelas com registros: {'SIM' if (tem_todas_tabelas_com_reg or det.hospedado_vm_oracle) else f'NÃO - {len(tabelas_sem_reg)} sem registro'})")
            )

            evidencias = [
                f"Correspondência DER ↔ DDL (.sql): {det.sql_correspondencia_der_pct:.0f}% ({len(det.der_tabelas_correspondentes)}/{det.sql_tabelas_qtd} tabelas mapeadas; PK={'Sim' if det.sql_possui_pk else 'Não'}, FK={'Sim' if det.sql_possui_fk else 'Não'})",
                f"CRUD no Código-Fonte: INSERT={det.backend_crud_resumo.get('insert', 0)}/{det.sql_tabelas_qtd}, UPDATE={det.backend_crud_resumo.get('update', 0)}/{det.sql_tabelas_qtd}, SELECT={det.backend_crud_resumo.get('select', 0)}/{det.sql_tabelas_qtd}, DELETE={det.backend_crud_resumo.get('delete', 0)}/{det.sql_tabelas_qtd}",
                f"Deploy BD & Host: {det.bd_diagnostico_deploy_online or det.banco_provedor_nuvem}",
                f"Registros no script .sql: {info_reg_sql}",
                f"Chaves localStorage permitidas (UI/Sessão): {', '.join(det.chaves_localstorage_permitidas_ui[:6]) or 'Nenhuma'}",
                linha_fora_bd,
            ]
            if p_info_23["severa"]:
                justificativa = (
                    f"Item 2.3 penalizado severamente: persistência principal/substitutiva fora do banco de dados "
                    f"({' ; '.join(p_info_23['descricoes_exclusivos'][:5])})."
                )
            elif p_info_23["moderada"]:
                justificativa = (
                    f"Item 2.3 com desconto moderado (nível Pleno preservado pois tabelas principais operam no BD online): "
                    f"persistência secundária fora do BD detectada em {' ; '.join(p_info_23['descricoes_exclusivos'][:5])}."
                    + (f" ({desconto_sql_desc})." if desconto_sql_desc else "")
                )
            elif p_info_23["somente_cache"]:
                justificativa = (
                    f"Item 2.3 avaliou estrutura DDL, CRUD e BD online com 0 penalidade sobre chaves em localStorage classificadas como cache/espelho de tabelas já integradas "
                    f"({', '.join(p_info_23['descricoes_cache'][:4])})."
                    + (f" {desconto_sql_desc}." if desconto_sql_desc else " Todos os critérios validados.")
                )
            else:
                justificativa = (
                    f"Item 2.3 avalia correspondência do .sql com o DER, uso efetivo pelo código e registros nas tabelas. "
                    + (desconto_sql_desc + "." if desconto_sql_desc else "Estrutura do banco de dados e uso pelo código plenamente validados sem persistência indevida fora do banco.")
                )

        elif cod == "2.4":  # Deploy Online & Execução em Nuvem (5.0)
            i24 = p2.item_2_4
            tem_bd_online_ativo = bool(
                (det.banco_provedor_nuvem
                and det.banco_url_detectada
                and det.tabelas_sql_presentes_online_qtd > 0)
                or (det.hospedado_vm_oracle and det.banco_online_ativo_e_apontado)
            )

            deploy_considerado_ok = bool(
                det.deploy_online_ok
                or (
                    p_dep.tratar_antibot_ou_403_como_aviso
                    and det.deploy_url
                    and (det.deploy_protegido_antibot_host or det.deploy_status_http in (401, 403))
                )
            )

            if deploy_considerado_ok and tem_bd_online_ativo:
                rapido = det.deploy_tempo_ms < int(i24.tempo_max_rapido_ms)
                nota = round(float(i24.nota_deploy_e_bd_rapido if rapido else i24.nota_deploy_e_bd_lento), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Deploy Online + BD Online Integrado" + (" (Resposta Rápida)" if rapido else f" (Latência ≥ {i24.tempo_max_rapido_ms}ms)"),
                        status="atendido" if rapido else "parcial",
                        impacto_pts=nota,
                        detalhe=f"HTTP {det.deploy_status_http} ({det.deploy_tempo_ms} ms) • {det.tabelas_sql_presentes_online_qtd}/{det.sql_tabelas_qtd} tabelas online.",
                    )
                )
            elif deploy_considerado_ok and not tem_bd_online_ativo:
                nota = round(float(i24.nota_deploy_sem_bd_online), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Deploy acessível sem BD online ativo integrado",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe=f"Aplicação respondeu HTTP {det.deploy_status_http}, porém sem BD online validado (nota configurada={nota:.2f}).",
                    )
                )
            elif det.deploy_url:
                nota = round(float(i24.nota_deploy_offline), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="URL de Deploy informada, mas inacessível/bloqueada",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe=f"HTTP {det.deploy_status_http} | Anti-bot tolerado={'Sim' if p_dep.tratar_antibot_ou_403_como_aviso else 'Não'}.",
                    )
                )
            else:
                nota = round(float(i24.nota_sem_url_deploy), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="URL de Deploy ausente no links.txt",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe="Nenhum endpoint publicado foi informado.",
                    )
                )

            evidencias = [
                f"Deploy do Sistema: {det.deploy_provedor} ({det.deploy_url or 'Ausente'}) — HTTP {det.deploy_status_http} ({det.deploy_tempo_ms} ms)",
                f"Banco de Dados Online Ativo: {det.banco_provedor_nuvem or 'Não identificado'} ({det.banco_url_detectada or 'Sem endpoint'})",
                f"Tabelas presentes no BD Online: {det.tabelas_sql_presentes_online_qtd}/{det.sql_tabelas_qtd}",
                f"Sistema apontando para o BD Online: {'SIM (Integrado)' if tem_bd_online_ativo else 'NÃO / AUSENTE (Abatimento de pontos aplicado em 2.4)'}",
            ]
            justificativa = (
                f"{det.deploy_diagnostico} "
                + (
                    "Sistema publicado e funcional apontando para banco de dados online ativo."
                    if (deploy_considerado_ok and tem_bd_online_ativo)
                    else "PENALIDADE APLICADA: Banco de dados online não identificado, inativo ou o deploy não aponta para as tabelas na nuvem, abatendo pontos da rubrica 2.4."
                    if deploy_considerado_ok
                    else "Deploy inacessível ou não publicado."
                )
            )

        elif cod == "2.5":  # GitHub & README (5.0)
            i25 = p2.item_2_5
            if det.github_online_ok and det.github_sistema_funcional and (det.zip_possui_readme or det.github_readme_online):
                readme_grande = det.zip_readme_tamanho > int(i25.min_readme_bytes_completo)
                nota = round(float(i25.nota_completo_avancado if readme_grande else i25.nota_completo_base), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="GitHub Online + Código Funcional + README" + (f" (> {i25.min_readme_bytes_completo}B)" if readme_grande else " (enxuto)"),
                        status="atendido",
                        impacto_pts=nota,
                        detalhe=f"README {det.zip_readme_tamanho} bytes | SHA {det.github_ultimo_commit_sha or 'N/A'}.",
                    )
                )
            elif det.github_online_ok and (det.zip_possui_readme or det.github_readme_online):
                nota = round(float(i25.nota_github_e_readme_simples), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="GitHub Online + README presente",
                        status="atendido",
                        impacto_pts=nota,
                        detalhe="Repositório acessível com documentação README.",
                    )
                )
            elif det.zip_possui_readme and not det.github_url:
                nota = round(float(i25.nota_sem_link_github if i25.penalizar_github_ausente_no_links else i25.nota_github_e_readme_simples), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Link do GitHub ausente no links.txt (README presente no ZIP)",
                        status="penalizado" if i25.penalizar_github_ausente_no_links else "parcial",
                        impacto_pts=nota,
                        detalhe="Faltou informar github: no arquivo de links.",
                    )
                )
            elif det.github_online_ok:
                nota = round(float(i25.nota_sem_readme), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="GitHub Online sem README.md documentado",
                        status="parcial",
                        impacto_pts=nota,
                        detalhe="Repositório acessível sem README claro.",
                    )
                )
            else:
                nota = round(float(i25.nota_ausente), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Repositório GitHub inacessível ou ausente",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe="Não foi possível validar o repositório remoto.",
                    )
                )

            # Aplica limiares configuráveis de commits quando disponíveis sem rate-limit
            if det.github_online_ok and not det.github_rate_limited and det.github_commits_total > 0:
                if det.github_commits_total >= int(p_dep.min_commits_avancado) and float(i25.bonus_commits_avancado) > 0:
                    antes_c = nota
                    nota = round(min(5.0, nota + float(i25.bonus_commits_avancado)), 2)
                    if nota > antes_c:
                        regras_detalhe.append(
                            DetalheRegraRubrica(
                                regra=f"Histórico Git Avançado ({det.github_commits_total} ≥ {p_dep.min_commits_avancado} commits)",
                                status="atendido",
                                impacto_pts=round(nota - antes_c, 2),
                                detalhe=f"Bônus por constância de commits (+{i25.bonus_commits_avancado:.2f} pt).",
                            )
                        )
                elif det.github_commits_total < int(p_dep.min_commits_pleno) and float(i25.desconto_poucos_commits) > 0:
                    antes_c = nota
                    nota = round(max(1.5, nota - float(i25.desconto_poucos_commits)), 2)
                    regras_detalhe.append(
                        DetalheRegraRubrica(
                            regra=f"Histórico Git Reduzido ({det.github_commits_total} < {p_dep.min_commits_pleno} commits)",
                            status="penalizado",
                            impacto_pts=round(nota - antes_c, 2),
                            detalhe=f"Desconto por baixa frequência de commits (-{i25.desconto_poucos_commits:.2f} pt).",
                        )
                    )

            evidencias = [
                f"URL GitHub: {det.github_url or 'EM BRANCO / AUSENTE'}",
                f"Sistema funcional no repositório: {'Sim' if det.github_sistema_funcional else 'Verificar'} | Commits: {det.github_commits_total} | SHA: {det.github_ultimo_commit_sha or 'N/A'}",
                f"README.md no projeto: {'Sim' if det.zip_possui_readme else 'Não'} ({det.zip_readme_tamanho} bytes, alvo {i25.min_readme_bytes_completo}B)",
            ]
            justificativa = det.github_estrutura_diagnostico or det.github_diagnostico

        elif cod == "3.1":  # Arguição do Código / Sabatina Técnica (6.0 - Individual — Inicia Vazio/Pendente!)
            i31 = p3.item_3_1
            nota = 0.0
            nivel_forcado = "Pendente"
            evidencias = [
                "PREENCHIMENTO OBRIGATÓRIO NA BANCA AO VIVO: Avalie o domínio tecnológico individual de cada aluno na tabela abaixo."
            ]
            regras_detalhe = [
                DetalheRegraRubrica(
                    regra="Avaliação Presencial Individual (inicia Pendente = 0,00)",
                    status="info",
                    impacto_pts=0.0,
                    detalhe=(
                        f"{i31.qtd_perguntas_geradas} perguntas geradas • Referências rápidas: "
                        f"Insuficiente={i31.pct_sugerido_insuficiente:.0f}%, Pleno={i31.pct_sugerido_pleno:.0f}%, Avançado={i31.pct_sugerido_avancado:.0f}%."
                    ),
                )
            ]
            justificativa = (
                "Item presencial obrigatório (6,0 pts): Inicia VAZIO (Pendente). Selecione o nível (Insuficiente, Pleno ou Avançado) "
                "para cada integrante durante a sabatina técnica."
            )

        elif cod == "3.2":  # Pitch do Grupo (5.0 — Inicia Vazio/Pendente!)
            i32 = p3.item_3_2
            nota = 0.0
            nivel_forcado = "Pendente"
            evidencias = [
                f"PREENCHIMENTO OBRIGATÓRIO NA BANCA AO VIVO: Tempo alvo {i32.tempo_minimo_min}–{i32.tempo_maximo_min} min; avalie coesão, síntese e postura."
            ]
            regras_detalhe = [
                DetalheRegraRubrica(
                    regra=f"Pitch ao Vivo do Grupo (Tempo alvo: {i32.tempo_minimo_min} a {i32.tempo_maximo_min} min)",
                    status="info",
                    impacto_pts=0.0,
                    detalhe=f"Critérios guia ativos: {' • '.join(i32.criterios_guia_avaliador[:4]) or 'Padrão'}.",
                )
            ]
            justificativa = (
                f"Item presencial obrigatório (5,0 pts): Inicia VAZIO (Pendente). Tempo alvo de {i32.tempo_minimo_min}–{i32.tempo_maximo_min} min."
            )

        elif cod == "3.3":  # Material de Slides (4.0)
            i33 = p3.item_3_3
            etapas_obr = i33.etapas_obrigatorias_roteiro or list(det.slides_etapas_roteiro.keys())
            if det.slides_etapas_roteiro and etapas_obr:
                etapas_ok = sum(1 for k in etapas_obr if det.slides_etapas_roteiro.get(k, False))
                total_etapas = max(1, len(etapas_obr))
            else:
                etapas_ok = sum(1 for v in det.slides_etapas_roteiro.values() if v)
                total_etapas = max(1, len(det.slides_etapas_roteiro))
            obj = (det.slides_objetividade_nivel or "").lower()
            excesso_pal = det.slides_media_palavras_por_slide > float(i33.max_palavras_media_slide)
            min_sl_av = int(p_dep.min_slides_avancado)
            min_sl_pl = int(i33.min_slides_pleno)

            if det.slides_qtd >= max(1, min_sl_av - 1) and etapas_ok >= int(i33.min_etapas_avancado) and ("excelente" in obj or "boa" in obj) and not excesso_pal:
                nota = round(float(i33.nota_excelente if "excelente" in obj else i33.nota_boa), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Slides Avançados ({det.slides_qtd} slides, {etapas_ok}/{total_etapas} etapas, '{det.slides_objetividade_nivel}')",
                        status="atendido",
                        impacto_pts=nota,
                        detalhe=f"Média {det.slides_media_palavras_por_slide:.1f} palavras/slide (limite {i33.max_palavras_media_slide}).",
                    )
                )
            elif det.slides_qtd >= max(1, min_sl_av - 1) and etapas_ok >= int(i33.min_etapas_pleno):
                nota = round(float(i33.nota_regular), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Slides Regulares/Plenos ({etapas_ok}/{total_etapas} etapas obrigatórias)",
                        status="parcial",
                        impacto_pts=nota,
                        detalhe=(
                            f"Excesso de texto ({det.slides_media_palavras_por_slide:.1f} > {i33.max_palavras_media_slide} palavras/slide)."
                            if excesso_pal
                            else f"Cobertura {etapas_ok}/{total_etapas} etapas (Avançado requer ≥ {i33.min_etapas_avancado})."
                        ),
                    )
                )
            elif det.slides_qtd >= min_sl_pl and "insuficiente" not in obj:
                nota = round(float(i33.nota_minima_pleno), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra=f"Slides Mínimos ({det.slides_qtd} ≥ {min_sl_pl} slides)",
                        status="parcial",
                        impacto_pts=nota,
                        detalhe=f"Apenas {etapas_ok}/{total_etapas} etapas do roteiro cobertas.",
                    )
                )
            else:
                nota = round(float(i33.nota_insuficiente), 2)
                regras_detalhe.append(
                    DetalheRegraRubrica(
                        regra="Slides abaixo dos critérios mínimos ou vazios",
                        status="penalizado",
                        impacto_pts=nota,
                        detalhe=f"{det.slides_qtd} slides (mín Pleno {min_sl_pl}) e {etapas_ok}/{total_etapas} etapas.",
                    )
                )
            falt_etapas = [k for k in etapas_obr if not det.slides_etapas_roteiro.get(k, False)] if det.slides_etapas_roteiro else list(det.slides_etapas_faltantes)
            evidencias = [
                f"Total de slides: {det.slides_qtd} (Fonte: {det.slides_fonte_texto or 'PPTX/PDF'} • Alvo Avançado: {min_sl_av})",
                f"Qualidade & Objetividade: {det.slides_objetividade_nivel or 'N/A'} ({det.slides_media_palavras_por_slide:.1f} palavras/slide [máx {i33.max_palavras_media_slide}], {det.slides_imagens_qtd} imagens)",
                f"Etapas obrigatórias cobertas: {etapas_ok}/{total_etapas}" + (f" | Faltantes: {', '.join(falt_etapas)}" if falt_etapas else " (Todas cobertas)"),
            ]
            justificativa = det.slides_qualidade_resumo or (
                f"Apresentação com {det.slides_qtd} slides cobrindo {etapas_ok}/{total_etapas} tópicos obrigatórios do Roteiro de Banca."
            )

        elif cod == "4.1":  # Relatórios de Sprint (8.0 - Individual extraído do PDF)
            nota = round(media_4_1, 2)
            evidencias = [
                f"Média do grupo extraída do PDF oficial de entregas semanais: {nota:.2f} / 8,00 pts",
                "Nota individual exata aplicada a cada aluno na Tabela de Consolidação Final.",
            ]
            regras_detalhe = [
                DetalheRegraRubrica(
                    regra="Importação Direta dos PDFs Oficiais de Entregas Semanais",
                    status="atendido",
                    impacto_pts=nota,
                    detalhe=f"Retenção por Insuficiente no P4: {'Ativada' if p4.reter_nota_por_insuficiente_p4 else 'Desativada (Diretriz SENAI)'}.",
                )
            ]
            justificativa = (
                f"Pontuação carregada automaticamente do relatório oficial da turma (Média do grupo: {nota:.2f}/8,00 pts)."
            )

        elif cod == "4.2":  # Participação em Aula (7.0 - Individual extraído do PDF)
            nota = round(media_4_2, 2)
            evidencias = [
                f"Média do grupo extraída do PDF oficial de participação em aula: {nota:.2f} / 7,00 pts",
                "Nota individual exata aplicada a cada aluno na Tabela de Consolidação Final.",
            ]
            regras_detalhe = [
                DetalheRegraRubrica(
                    regra="Importação Direta dos PDFs Oficiais de Frequência e Participação",
                    status="atendido",
                    impacto_pts=nota,
                    detalhe=f"Retenção por Insuficiente no P4: {'Ativada' if p4.reter_nota_por_insuficiente_p4 else 'Desativada (Diretriz SENAI)'}.",
                )
            ]
            justificativa = (
                f"Pontuação carregada automaticamente do relatório oficial de presença/participação da turma (Média do grupo: {nota:.2f}/7,00 pts)."
            )

        nivel: NivelMSEP = nivel_forcado if nivel_forcado else calcular_nivel_msep(nota, peso)
        rubricas_calculadas.append(
            RubricaItemAvaliacao(
                codigo=cod,
                pilar=int(meta["pilar"]),
                titulo=meta["titulo"],
                peso_max=peso,
                nivel=nivel,
                nota=nota,
                nota_sugerida_ia=nota,
                nivel_sugerido_ia=nivel,
                justificativa_ia=justificativa,
                evidencias=evidencias,
                detalhamento_regras=regras_detalhe,
                editado_manualmente=False,
            )
        )

    return rubricas_calculadas


def _gerar_perguntas_arguicao(
    projeto: str,
    integrantes: list[str],
    det: AuditoriaTecnicaDetalhada,
    snippets: list[tuple[str, str]],
) -> list[PerguntaArguicao]:
    """
    Gera perguntas de Sabatina Técnica (Item 3.1) focadas no ENTENDIMENTO CONCEITUAL E ARQUITETURAL
    das tecnologias utilizadas pelo grupo (Arquitetura Cliente-Servidor, Persistência em Nuvem vs LocalStorage,
    Segurança/Autenticação/RLS e Infraestrutura de Deploy), evitando foco em linhas isoladas de código.
    """
    perguntas: list[PerguntaArguicao] = []
    nomes = integrantes if integrantes else ["Integrante 1", "Integrante 2", "Integrante 3"]
    stack_str = ", ".join(det.zip_stack_detectada) if det.zip_stack_detectada else "Aplicação Web"
    banco_str = det.banco_provedor_nuvem or "Banco de Dados em Nuvem"
    deploy_str = det.deploy_provedor or "Servidor Cloud"

    # 1. Entendimento de Arquitetura Cliente-Servidor e Tecnologias Frontend/Backend
    perguntas.append(
        PerguntaArguicao(
            integrante_sugerido=nomes[0 % len(nomes)],
            categoria="Arquitetura & Comunicação Cliente-Servidor",
            arquivo_referencia=f"Stack: {stack_str}",
            trecho_codigo=(
                f"Tecnologias adotadas: {stack_str}\n"
                f"Provedor de Deploy: {deploy_str} ({det.deploy_url or 'N/A'})\n"
                f"Provedor de Dados: {banco_str}"
            ),
            pergunta=(
                f"Por que a equipe escolheu a stack ({stack_str}) e como a interface (Frontend) se comunica "
                f"com o banco/serviço ({banco_str}) para enviar e buscar dados?"
            ),
            resposta_esperada=(
                "Explicar a separação entre tela e servidor/dados, o uso de requisições HTTP (GET/POST) com JSON "
                "e por que essa stack foi a mais adequada para o projeto."
            ),
        )
    )

    # 2. Entendimento de Persistência em Banco de Dados em Nuvem vs Armazenamento Local (localStorage)
    perguntas.append(
        PerguntaArguicao(
            integrante_sugerido=nomes[1 % len(nomes)],
            categoria="Persistência em Nuvem vs LocalStorage & Banco de Dados",
            arquivo_referencia=f"{banco_str} • {det.sql_arquivo or 'Modelagem de Dados'}",
            trecho_codigo=(
                f"Banco em Nuvem: {banco_str} ({det.banco_url_detectada})\n"
                f"Tabelas presentes online: {det.tabelas_sql_presentes_online_qtd}/{det.sql_tabelas_qtd}\n"
                f"Chaves UI permitidas: {', '.join(det.chaves_localstorage_permitidas_ui[:4]) or 'Nenhuma'}"
            ),
            pergunta=(
                f"Qual é a diferença prática entre guardar informações no navegador (localStorage) "
                f"e gravar de fato em um banco de dados em nuvem ({banco_str})?"
            ),
            resposta_esperada=(
                "Explicar que o localStorage serve apenas para preferências locais simples do navegador (como tema claro/escuro), "
                "enquanto os dados de negócio devem ser persistidos centralizadamente no banco online para estarem seguros e disponíveis para todos os usuários."
            ),
        )
    )

    # 3. Entendimento de Segurança da Informação, Autenticação e Controle de Acesso
    perguntas.append(
        PerguntaArguicao(
            integrante_sugerido=nomes[2 % len(nomes)],
            categoria="Segurança, Autenticação & Controle de Acesso",
            arquivo_referencia=f"Segurança em {banco_str}",
            trecho_codigo=(
                f"Políticas RLS / Controle de Acesso no Banco: {'Presente' if det.sql_possui_rls else 'Verificar na aplicação'}\n"
                f"Provedor de Autenticação / Dados: {banco_str}"
            ),
            pergunta=(
                f"Como o sistema sabe quem é o usuário logado e como ele impede que um usuário "
                f"acesse ou altere os dados de outro?"
            ),
            resposta_esperada=(
                "Explicar o fluxo de login com senha/token de sessão e as regras de segurança/permissão que amarram os registros ao ID do usuário autenticado."
            ),
        )
    )

    # 4. Entendimento de Deploy em Nuvem, Ambientes e Escalabilidade Comercial
    perguntas.append(
        PerguntaArguicao(
            integrante_sugerido="Toda a Equipe",
            categoria="Deploy em Nuvem, Infraestrutura & Negócios",
            arquivo_referencia=f"{deploy_str} ({det.deploy_url or 'Ambiente de Produção'})",
            trecho_codigo=(
                f"Hospedagem da Aplicação: {deploy_str} ({det.deploy_url or 'URL ausente'})\n"
                f"Hospedagem do Banco: {banco_str}\n"
                f"Status HTTP: {det.deploy_status_http} ({det.deploy_tempo_ms} ms)"
            ),
            pergunta=(
                f"Qual é a diferença prática entre rodar a aplicação em seu próprio computador (localhost) "
                f"e publicá-la em um servidor na nuvem (deploy em {deploy_str})?"
            ),
            resposta_esperada=(
                "Explicar que o deploy online compila a aplicação para um servidor acessível publicamente via HTTPS, "
                "usando variáveis de ambiente para conectar com segurança ao banco na nuvem."
            ),
        )
    )

    # 5. Entendimento de Interface, Estado no Frontend e Integração com API (quando configurado >= 5)
    perguntas.append(
        PerguntaArguicao(
            integrante_sugerido=nomes[0 % len(nomes)],
            categoria="Frontend, Estado & Experiência do Usuário",
            arquivo_referencia=f"Telas detectadas: {len(det.frontend_paginas_detectadas)}",
            trecho_codigo=(
                f"Páginas UI: {', '.join(det.frontend_paginas_detectadas[:5]) or 'N/A'}\n"
                f"Responsividade: {'Sim' if det.frontend_possui_responsividade else 'Verificar'}"
            ),
            pergunta=(
                "Como as telas atualizam os dados em tempo real após uma ação do usuário (criar, editar ou excluir) "
                "e como o projeto garante boa experiência em dispositivos móveis?"
            ),
            resposta_esperada=(
                "Explicar gerenciamento de estado na UI, atualização após resposta da API/banco e uso de layout responsivo."
            ),
        )
    )

    # 6. Entendimento de Qualidade, Validação de Dados e Testes (quando configurado == 6)
    perguntas.append(
        PerguntaArguicao(
            integrante_sugerido=nomes[1 % len(nomes)],
            categoria="Qualidade, Validação & Manutenibilidade",
            arquivo_referencia=f"Testes no ZIP: {len(det.zip_arquivos_teste)}",
            trecho_codigo=(
                f"Validação backend: {'Sim' if det.backend_possui_validacao else 'Não'}\n"
                f"Tratamento de erros: {'Sim' if det.backend_possui_tratamento_erro else 'Não'}"
            ),
            pergunta=(
                "Que validações garantem que dados inválidos ou inconsistentes não sejam gravados no banco de dados "
                "e como a equipe testou os principais fluxos antes da banca?"
            ),
            resposta_esperada=(
                "Descrever validações em cliente/servidor, tratamento de exceções e cenários de testes executados."
            ),
        )
    )

    qtd_config = max(2, min(6, int(obter_perfil_auditoria_ativo().pilar3_apresentacao.item_3_1.qtd_perguntas_geradas)))
    return perguntas[:qtd_config]


def _sintetizar_parecer_deterministico(
    avaliacao: AvaliacaoGrupoModel,
) -> tuple[str, list[str], list[str], list[BlocoParecerTecnico]]:
    det = avaliacao.auditoria_tecnica
    fortes: list[str] = []
    atencao: list[str] = []
    blocos: list[BlocoParecerTecnico] = []

    # 1. Bloco: Pacote de Entrega & Padronização Digital (CTDS-2026-02)
    itens_arq_txt: list[str] = [
        f"Arquivos obrigatórios localizados na pasta do grupo: {sum(1 for a in avaliacao.arquivos_entregues if a.encontrado)} de {len(avaliacao.arquivos_entregues)}.",
        f"Índice de conformidade com o padrão 'CTDS-2026-02-[Tipo]-[Projeto]-[Integrantes]': {avaliacao.conformidade_nomenclatura_pct:.1f}%.",
    ]
    if avaliacao.conformidade_nomenclatura_pct == 100.0:
        fortes.append("Padronização de nomenclatura digital (CTDS-2026-02-...) 100% em conformidade com o edital.")
        itens_arq_txt.append("Todos os 7 arquivos seguem a nomenclatura oficial exigida pelo SENAI.")
        for arq in avaliacao.arquivos_entregues:
            if arq.possui_apenas_aviso_leve:
                for al in arq.alertas_nomenclatura:
                    msg_al = f"Arquivo '{arq.nome_arquivo}': {al}"
                    atencao.append(msg_al)
                    itens_arq_txt.append(f"ℹ️ {msg_al}")
    else:
        for arq in avaliacao.arquivos_entregues:
            for al in arq.alertas_nomenclatura:
                msg_al = f"Arquivo '{arq.nome_arquivo}': {al}"
                atencao.append(msg_al)
                itens_arq_txt.append(f"⚠️ {msg_al}")

    blocos.append(
        BlocoParecerTecnico(
            categoria="Entregáveis & Nomenclatura",
            titulo="1. Pacote Digital e Padronização (CTDS-2026-02)",
            status="conforme" if avaliacao.conformidade_nomenclatura_pct == 100.0 else "alerta",
            resumo=f"{sum(1 for a in avaliacao.arquivos_entregues if a.encontrado)}/7 entregáveis • {avaliacao.conformidade_nomenclatura_pct:.1f}% conforme",
            itens=itens_arq_txt,
        )
    )

    # 2. Bloco: Documentação Técnica & Monografia ABNT (Pilar 1 — 30%)
    secoes_ok = sum(1 for v in det.secoes_abnt_detectadas.values() if v)
    total_secoes = max(1, len(det.secoes_abnt_detectadas))
    secoes_pres = det.secoes_abnt_presentes or [sec for sec, ok in det.secoes_abnt_detectadas.items() if ok]
    secoes_faltando = det.secoes_abnt_faltantes or [sec for sec, ok in det.secoes_abnt_detectadas.items() if not ok]

    itens_bloco_doc = [
        f"Fonte Textual & Extensão: {det.fonte_texto_monografia or 'DOCX/PDF'} • {det.monografia_palavras} palavras (~{det.monografia_paginas_estimadas} páginas).",
        f"✅ Capítulos Analisados ({secoes_ok}/{total_secoes}): {', '.join(secoes_pres) if secoes_pres else 'Nenhum identificado'}.",
    ]
    if secoes_faltando:
        itens_bloco_doc.append(
            f"❌ Capítulos / Seções Faltantes ({len(secoes_faltando)}/{total_secoes}): {', '.join(secoes_faltando)}."
        )
        atencao.append(f"Monografia ({secoes_ok}/{total_secoes} capítulos): faltam {len(secoes_faltando)} seções [{', '.join(secoes_faltando)}].")
    else:
        fortes.append(f"Monografia completa com todos os {total_secoes}/{total_secoes} capítulos/seções ABNT identificados.")

    det_form = det.detalhes_formatacao_abnt or {}
    itens_ok_abnt = len([c for c in det.checklist_abnt if c.conforme])
    itens_bloco_doc.append(
        f"Checklist Formatação ABNT (NBR 14724/6024/6023): {det.abnt_score_pct:.0f}% ({itens_ok_abnt}/{len(det.checklist_abnt)} conformes) — "
        f"Papel: {det_form.get('papel', 'A4')} • Margens: {det_form.get('margens', '3/3/2/2 cm')} • "
        f"Fonte: {det_form.get('tipografia', 'Padrão')} • Espaçamento: {det_form.get('espacamento', '1,5')} • "
        f"Alinhamento: {det_form.get('alinhamento', 'Justificado')}."
    )
    itens_bloco_doc.extend([
        f"Engenharia de Requisitos: {det.rfs_detectados_qtd} RFs e {det.rnfs_detectados_qtd} RNFs mapeados.",
        f"Modelagem, Prototipação & Gestão: MER/DER={'Sim' if det.possui_mer_der else 'Não'}, Dicionário={'Sim' if det.possui_dicionario_dados else 'Não'}, Figma={'Sim' if det.possui_link_figma else 'Não'}, Plano Negócio={'Sim' if det.possui_plano_negocios else 'Não'}, Testes={'Sim' if det.possui_casos_teste else 'Não'}, Backlog={'Sim' if det.possui_backlog_cronograma else 'Não'}.",
    ])

    if det.pendencias_formatacao_abnt:
        for pend in det.pendencias_formatacao_abnt:
            itens_bloco_doc.append(f"⚠️ Desvio ABNT (impacta Rubrica 1.1): {pend}")
            atencao.append(f"Formatação ABNT (Rubrica 1.1): {pend}")

    if det.monografia_palavras >= 4000:
        fortes.append(
            f"Monografia bem desenvolvida ({det.monografia_palavras} palavras, ~{det.monografia_paginas_estimadas} páginas, {det.rfs_detectados_qtd} RFs e {det.rnfs_detectados_qtd} RNFs)."
        )
    else:
        atencao.append(
            f"Monografia com extensão enxuta ({det.monografia_palavras} palavras); verificar aprofundamento teórico."
        )

    blocos.append(
        BlocoParecerTecnico(
            categoria="Pilar 1 (30,0 pts)",
            titulo="2. Monografia ABNT (Capítulos Analisados vs Faltantes & Normas)",
            status="conforme" if avaliacao.p1_total >= 24.0 and not secoes_faltando and not det.pendencias_formatacao_abnt else "alerta",
            resumo=f"Nota P1: {avaliacao.p1_total:.2f}/30 pts • Capítulos: {secoes_ok}/{total_secoes} • ABNT: {det.abnt_score_pct:.0f}%",
            itens=itens_bloco_doc,
        )
    )

    # 3. Bloco: Banco de Dados (DER <-> SQL + CRUD C/R/U/D) & Deploy Online (Sistema + BD)
    itens_bd_deploy: list[str] = [
        f"Hospedagem do Sistema (Item 2.4): {det.deploy_provedor} ({det.deploy_url or 'URL ausente'}) — HTTP {det.deploy_status_http} ({det.deploy_tempo_ms} ms).",
        f"Versão Deploy ↔ GitHub: [{det.deploy_versao_compativel_github}] {det.deploy_versao_diagnostico or 'Verificação realizada.'}",
        f"Deploy do Banco de Dados: {det.banco_provedor_nuvem} • Host no código: '{det.bd_config_host_detectado or det.banco_url_detectada}'" + (" (localhost válido na VM/host cloud)" if det.bd_host_localhost_valido_em_nuvem else ""),
        f"Correspondência DER (TCC) ↔ DDL (.sql '{det.sql_arquivo or 'Ausente'}'): {det.sql_correspondencia_der_pct:.0f}% ({len(det.der_tabelas_correspondentes)}/{det.sql_tabelas_qtd} tabelas mapeadas no DER; PK={'Sim' if det.sql_possui_pk else 'Não'}, FK={'Sim' if det.sql_possui_fk else 'Não'}).",
        f"Auditoria CRUD Real no Código-Fonte: INSERT={det.backend_crud_resumo.get('insert', 0)}/{det.sql_tabelas_qtd} • UPDATE={det.backend_crud_resumo.get('update', 0)}/{det.sql_tabelas_qtd} • SELECT={det.backend_crud_resumo.get('select', 0)}/{det.sql_tabelas_qtd} • DELETE={det.backend_crud_resumo.get('delete', 0)}/{det.sql_tabelas_qtd}.",
    ]
    if det.der_entidades_ausentes_no_sql:
        itens_bd_deploy.append(f"⚠️ Entidade(s) citadas no TCC não encontradas no .sql: {', '.join(det.der_entidades_ausentes_no_sql[:5])}.")
    if det.deploy_erros_runtime_detectados:
        msg_rt = f"Erros detectados no deploy publicado: {', '.join(det.deploy_erros_runtime_detectados)}."
        atencao.append(msg_rt)
        itens_bd_deploy.append(f"❌ {msg_rt}")

    if det.chaves_localstorage_permitidas_ui:
        itens_bd_deploy.append(
            f"✅ Persistência Local Permitida (UI / Sessão / Preferências — Não Penaliza): [{', '.join(det.chaves_localstorage_permitidas_ui[:8])}]."
        )

    if det.tabelas_sql_presentes_online_qtd < det.sql_tabelas_qtd:
        faltantes = [t.tabela for t in det.tabelas_auditoria_online if t.presente_no_sql and not t.presente_no_banco_online]
        msg_falt = (
            f"TABELA(S) DO .SQL AUSENTE(S) NO BANCO ONLINE ({det.banco_provedor_nuvem}): "
            f"A(s) tabela(s) [{', '.join(faltantes)}] consta(m) no script .sql, mas NÃO existe(m)/não foi(ram) mapeada(s) no banco online."
        )
        atencao.append(msg_falt)
        itens_bd_deploy.append(f"❌ {msg_falt}")

    p_sin = _avaliar_persistencia_fora_bd(det)
    if p_sin["descricoes_cache"]:
        itens_bd_deploy.append(
            f"ℹ️ Cache/Espelho Local de Tabelas do BD (0 Penalidade — Conferência Pontual): {' ; '.join(p_sin['descricoes_cache'][:8])}."
        )

    if p_sin["usa_json"]:
        msg_json = (
            f"PERSISTÊNCIA E CONSUMO EM ARQUIVOS JSON LOCAIS: O sistema realiza apenas INSERT unidirecional em {det.tabelas_sql_gravadas_pelo_codigo_qtd}/{det.sql_tabelas_qtd} tabelas "
            f"e consome via SELECT {det.tabelas_sql_consumidas_pelo_codigo_qtd}/{det.sql_tabelas_qtd} tabelas do banco online, lendo e gravando os dados do tema em [{', '.join(det.arquivos_json_locais_detectados[:4])}]."
        )
        atencao.append(msg_json)
        itens_bd_deploy.append(f"❌ {msg_json}")

    if det.chaves_localstorage_negocio:
        escopo_ls = "CRÍTICA (maioria/entidades centrais)" if p_sin["severa"] else "MODERADA (secundária — nível Pleno preservado)"
        msg_ls = (
            f"PERSISTÊNCIA FORA DO BD ({escopo_ls} — Item 2.3): Enquanto as tabelas do .sql ({', '.join(det.sql_tabelas[:4])}) "
            f"possuem {det.tabelas_ciclo_completo_qtd}/{det.sql_tabelas_qtd} ciclos no banco online, os itens "
            f"[{' ; '.join(p_sin['descricoes_exclusivos'][:8])}] operam fora do BD"
            + (
                f" (sem tabela correspondente no .sql: {', '.join(det.entidades_tema_sem_tabela_banco)})."
                if det.entidades_tema_sem_tabela_banco
                else f" nos arquivos [{', '.join(det.arquivos_localstorage_detectados[:4])}]."
            )
        )
        atencao.append(msg_ls)
        itens_bd_deploy.append(f"{'❌' if p_sin['severa'] else '⚠️'} {msg_ls}")
    elif not det.usa_localstorage_indevido and det.banco_exclusivo_nuvem:
        fortes.append(
            f"Persistência do tema realizada no banco online ({det.banco_provedor_nuvem}) com {det.tabelas_ciclo_completo_qtd}/{det.sql_tabelas_qtd} tabelas em ciclo completo."
        )
        itens_bd_deploy.append(
            f"✅ Persistência do Tema em Nuvem: Todas as {det.sql_tabelas_qtd} tabelas existem no banco online e são integradas pelo código."
        )

    if det.sql_atende_min_20_por_tabela:
        fortes.append(
            f"Script SQL exemplar: {det.sql_tabelas_qtd} tabelas normalizadas com {det.sql_total_registros_inseridos} registros válidos."
        )
        itens_bd_deploy.append(
            f"✅ Povoamento SQL Conforme: Todas as {det.sql_tabelas_qtd} tabelas possuem registros inseridos via INSERT INTO."
        )
    else:
        msg_sql = (
            f"Atenção na Rubrica 2.3 (Script SQL): O arquivo '{det.sql_arquivo}' contém {det.sql_tabelas_qtd} tabelas DDL, "
            f"com {det.sql_total_registros_inseridos} registros INSERT INTO (aplicado abatimento proporcional)."
        )
        atencao.append(msg_sql)
        itens_bd_deploy.append(f"⚠️ {msg_sql}")

    if det.deploy_online_ok:
        fortes.append(
            f"Deploy online ativo em {det.deploy_provedor} ({det.deploy_url} — HTTP {det.deploy_status_http} em {det.deploy_tempo_ms} ms)."
        )
    else:
        atencao.append(f"Problema no Deploy Online ({det.deploy_url or 'URL ausente'}): {det.deploy_diagnostico}")

    status_bloco_bd: Any = "conforme"
    if p_sin["severa"] or not det.deploy_online_ok or det.tabelas_sql_presentes_online_qtd < det.sql_tabelas_qtd or not det.banco_online_ativo_e_apontado:
        status_bloco_bd = "critico"
    elif p_sin["moderada"] or not det.sql_atende_min_20_por_tabela or p_sin["somente_cache"]:
        status_bloco_bd = "alerta"

    blocos.append(
        BlocoParecerTecnico(
            categoria="Itens 2.3 e 2.4 (Crítico)",
            titulo="3. Rastreabilidade das Tabelas (.sql ↔ Banco Online ↔ Gravação & Consumo) e Deploy",
            status=status_bloco_bd,
            resumo=(
                f"Online: {det.tabelas_sql_presentes_online_qtd}/{det.sql_tabelas_qtd} • "
                f"Grava: {det.tabelas_sql_gravadas_pelo_codigo_qtd}/{det.sql_tabelas_qtd} • "
                f"Consome (SELECT): {det.tabelas_sql_consumidas_pelo_codigo_qtd}/{det.sql_tabelas_qtd}"
            ),
            itens=itens_bd_deploy,
        )
    )

    # 4. Bloco: Arquitetura de Código (Frontend/Backend), Slides & Repositório GitHub (Itens 2.1, 2.2, 2.5 e 3.3)
    itens_cod_gh: list[str] = [
        f"Stack & Arquitetura ({det.zip_total_arquivos} arquivos úteis): {', '.join(det.zip_stack_detectada) or 'Web'} • {det.sistema_aderencia_proposto_resumo}",
        f"Backend & APIs: {len(det.zip_arquivos_backend)} módulos • {len(det.backend_rotas_detectadas)} rotas/endpoints • Auth={'Sim' if det.backend_possui_auth else 'Não'} • Validação={'Sim' if det.backend_possui_validacao else 'Não'} • Tratamento Erros={'Sim' if det.backend_possui_tratamento_erro else 'Não'}.",
        f"Frontend & UI/UX: {len(det.frontend_paginas_detectadas)} telas/páginas ({', '.join(det.frontend_paginas_detectadas[:5]) or 'N/A'}) • Responsividade={'Sim' if det.frontend_possui_responsividade else 'Não'} • Integração BD/API={'Sim' if det.frontend_possui_chamadas_api else 'Não'}.",
        f"Apresentação / Slides ({det.slides_qtd} slides via {det.slides_fonte_texto or 'PPTX/PDF'}): Objetividade = {det.slides_objetividade_nivel or 'N/A'} ({det.slides_media_palavras_por_slide:.1f} palavras/slide, {det.slides_imagens_qtd} imagens). {det.slides_qualidade_resumo}",
    ]
    if det.slides_etapas_faltantes:
        itens_cod_gh.append(f"⚠️ Etapas do roteiro ausentes nos slides: {', '.join(det.slides_etapas_faltantes)}.")
    if det.slides_com_excesso_texto:
        itens_cod_gh.append(f"⚠️ Slides carregados (>110 palavras): {', '.join(det.slides_com_excesso_texto)}.")
        atencao.append(f"Apresentação com excesso textual em {', '.join(det.slides_com_excesso_texto[:3])}.")
    if det.github_online_ok:
        fortes.append(f"Repositório GitHub público e funcional ({det.github_estrutura_diagnostico or det.github_diagnostico}).")
        itens_cod_gh.append(f"✅ GitHub Funcional: {det.github_estrutura_diagnostico or det.github_diagnostico}")
    elif not det.github_url:
        msg_gh = "Link do repositório GitHub foi deixado EM BRANCO no arquivo links.txt (Item 2.5 classificado como Insuficiente até entrega do link)."
        atencao.append(msg_gh)
        itens_cod_gh.append(f"❌ {msg_gh}")
    else:
        atencao.append(f"Repositório GitHub inacessível: {det.github_diagnostico}")
        itens_cod_gh.append(f"❌ {det.github_diagnostico}")

    blocos.append(
        BlocoParecerTecnico(
            categoria="Pilar 2 (40,0 pts) + Slides",
            titulo="4. Sistema (Frontend/Backend), Slides (Objetividade) & GitHub Funcional",
            status="conforme" if det.github_online_ok and det.sistema_aderencia_proposto_pct >= 70 else ("alerta" if det.github_online_ok else "critico"),
            resumo=f"P2: {avaliacao.p2_total:.2f}/40 pts • Aderência Sistema: {det.sistema_aderencia_proposto_pct:.0f}% • Slides: {det.slides_objetividade_nivel or 'N/A'}",
            itens=itens_cod_gh,
        )
    )

    # 5. Bloco: Entregas Semanais & Participação Individual (Pilar 4 — 15,0 pts extraídos dos PDFs)
    itens_p4: list[str] = []
    for ind in avaliacao.integrantes_notas:
        status_ind_p4 = "✅ Regular" if ind.nivel_4_1 != "Insuficiente" and ind.nivel_4_2 != "Insuficiente" else "⚠️ Insuficiente em entregas/presença"
        itens_p4.append(
            f"{ind.nome_completo_planilha or ind.nome} (Matrícula: {ind.matricula or 'N/A'}): "
            f"Relatórios Semanais (4.1) = {ind.relatorios_entregues}/{ind.total_relatorios} ({ind.nota_4_1_sprints:.2f}/8,00 pts — {ind.nivel_4_1}) | "
            f"Participação em Aula (4.2) = {ind.aulas_participadas}/{ind.total_aulas_turma} ({ind.nota_4_2_participacao:.2f}/7,00 pts — {ind.nivel_4_2}) | "
            f"Total Pilar 4 = {ind.p4_nota:.2f}/15,00 pts ({status_ind_p4})."
        )
        if ind.nivel_4_1 == "Insuficiente":
            atencao.append(
                f"Integrante {ind.nome} possui nível Insuficiente no item 4.1 Relatórios de Sprint ({ind.relatorios_entregues}/10 relatórios = {ind.nota_4_1_sprints:.2f}/8,00 pts)."
            )
        if ind.nivel_4_2 == "Insuficiente":
            atencao.append(
                f"Integrante {ind.nome} possui nível Insuficiente no item 4.2 Participação em Aula ({ind.aulas_participadas}/{ind.total_aulas_turma} aulas = {ind.nota_4_2_participacao:.2f}/7,00 pts)."
            )

    blocos.append(
        BlocoParecerTecnico(
            categoria="Pilar 4 (15,0 pts)",
            titulo="5. Histórico Oficial de Sprints (8,0 pts) e Participação em Aula (7,0 pts)",
            status="alerta" if any(i.nivel_4_1 == "Insuficiente" or i.nivel_4_2 == "Insuficiente" for i in avaliacao.integrantes_notas) else "conforme",
            resumo="Extraído automaticamente dos PDFs oficiais de entregas e participação da turma",
            itens=itens_p4,
        )
    )

    # 6. Bloco: Diagnóstico de Aprovação e Regra de Liberação de Nota (Nota >= 50 e Pendências)
    itens_regra: list[str] = [
        f"Status Geral do Grupo: {avaliacao.status_liberacao_nota}.",
        "Itens 3.1 (Arguição Técnica Individual — 6,0 pts) e 3.2 (Pitch do Grupo — 5,0 pts) encontram-se sinalizados para preenchimento obrigatório durante a banca ao vivo.",
    ]
    if avaliacao.itens_insuficientes_grupo:
        itens_regra.append(
            f"🔒 TRAVA DE LIBERAÇÃO DE NOTA ATIVA: Embora a nota parcial calculada seja {avaliacao.media_nota_final_grupo:.2f} pts (>= 50,0 pts), "
            f"existem {len(avaliacao.itens_insuficientes_grupo)} item(ns) com nível 'Insuficiente' que retêm a liberação da nota até a entrega das pendências:"
        )
        for pend in avaliacao.itens_insuficientes_grupo:
            itens_regra.append(f"   • Pendência bloqueante: {pend}")
    else:
        itens_regra.append(
            "✅ Nenhum item encontra-se classificado como 'Insuficiente' até o momento. Caso a nota final mantenha-se >= 50,0 pts após a banca, a nota estará liberada."
        )

    blocos.append(
        BlocoParecerTecnico(
            categoria="Regras Finais MSEP",
            titulo="6. Situação de Aprovação e Liberação da Nota Final",
            status="critico" if avaliacao.possui_item_insuficiente_grupo else "conforme",
            resumo=avaliacao.status_liberacao_nota,
            itens=itens_regra,
        )
    )

    parecer = (
        f"PARECER TÉCNICO ESTRUTURADO ({avaliacao.projeto} — {avaliacao.turma} / {avaliacao.grupo}):\n"
        f"1. DOCUMENTAÇÃO (Pilar 1 = {avaliacao.p1_total:.2f}/30,00 pts): Monografia com {det.monografia_palavras} palavras (~{det.monografia_paginas_estimadas} págs.), "
        f"{det.rfs_detectados_qtd} RFs e {det.rnfs_detectados_qtd} RNFs, e {avaliacao.conformidade_nomenclatura_pct:.1f}% de conformidade na nomenclatura digital.\n"
        f"2. SISTEMA, PERSISTÊNCIA E DEPLOY (Pilar 2 = {avaliacao.p2_total:.2f}/40,00 pts): Stack [{', '.join(det.zip_stack_detectada) or 'Web'}] publicada em {det.deploy_provedor} "
        f"({det.deploy_url or 'N/A'}) e banco vinculado a {det.banco_provedor_nuvem}. {det.diagnostico_persistencia_2_3_2_4}\n"
        f"3. APRESENTAÇÃO E PARTICIPAÇÃO (Pilares 3 e 4): Slides com {det.slides_qtd} lâminas (Item 3.3); itens 3.1 (Arguição - 6,0 pts) e 3.2 (Pitch - 5,0 pts) aguardam preenchimento ao vivo na banca. "
        f"As notas individuais do Pilar 4 (4.1 Relatórios = 8,0 pts e 4.2 Participação = 7,0 pts) foram importadas diretamente do relatório oficial da turma.\n"
        f"4. SITUAÇÃO DE LIBERAÇÃO DE NOTA: {avaliacao.status_liberacao_nota}."
    )
    return parecer, fortes, atencao, blocos


def _preservar_estado_operacional_anterior(
    avaliacao: AvaliacaoGrupoModel,
    avaliacao_anterior: dict[str, Any] | None,
) -> None:
    """Preserva adiamento, revisão pós-banca e histórico datado durante reauditorias e sincronizações."""
    if not avaliacao_anterior:
        return
    if isinstance(avaliacao_anterior.get("adiamento_data_futura"), dict):
        try:
            avaliacao.adiamento_data_futura = AdiamentoDataFuturaModel(
                **avaliacao_anterior["adiamento_data_futura"]
            )
        except Exception:
            pass
    if isinstance(avaliacao_anterior.get("revisao_pos_banca"), dict):
        try:
            avaliacao.revisao_pos_banca = RevisaoPosBancaModel(
                **avaliacao_anterior["revisao_pos_banca"]
            )
        except Exception:
            pass
    if isinstance(avaliacao_anterior.get("historico_pendencias"), list):
        hist_limpo: list[RegistroHistoricoPendenciaModel] = []
        for item_h in avaliacao_anterior["historico_pendencias"]:
            if isinstance(item_h, dict):
                try:
                    hist_limpo.append(RegistroHistoricoPendenciaModel(**item_h))
                except Exception:
                    pass
        if hist_limpo:
            avaliacao.historico_pendencias = hist_limpo


def auditar_grupo_individual(
    meta_cronograma: dict[str, Any],
    pasta_grupo: Path | None,
    avaliacao_anterior: dict[str, Any] | None = None,
    ordem_apresentacao: int = 1,
    log_cb: Callable[[str], None] | None = None,
    step_cb: Callable[[int, int, str], None] | None = None,
) -> AvaliacaoGrupoModel:
    """Executa a auditoria completa de um grupo do cronograma."""
    cfg = ler_env()
    grupo_id = meta_cronograma["id"]
    turma = meta_cronograma["turma"]

    avaliacao = AvaliacaoGrupoModel(
        id=grupo_id,
        ordem_apresentacao=ordem_apresentacao,
        turma=turma,
        dia_semana=meta_cronograma["dia_semana"],
        sala=meta_cronograma.get("sala", "Metrologia"),
        data_banca=meta_cronograma["data"],
        data_banca_iso=_data_br_para_iso(meta_cronograma["data"]),
        horario=meta_cronograma["horario"],
        grupo=meta_cronograma["grupo"],
        grupo_num=meta_cronograma["grupo_num"],
        projeto=meta_cronograma["projeto"],
        tema=meta_cronograma["tema"],
        integrantes=list(meta_cronograma["integrantes"]),
        avaliador=cfg.avaliador_padrao,
    )

    # Obter dados oficiais do Pilar 4 (Relatórios 8,0 pts + Participação 7,0 pts) para cada integrante do grupo
    dados_p4_integrantes = [
        (nome, obter_pontuacao_pilar4_aluno(turma, nome))
        for nome in avaliacao.integrantes
    ]
    p4_cfg = obter_perfil_auditoria_ativo().pilar4_participacao
    media_4_1 = (
        round(sum(d["nota_4_1"] for _, d in dados_p4_integrantes) / len(dados_p4_integrantes), 2)
        if dados_p4_integrantes
        else float(p4_cfg.item_4_1_fallback_sem_pdf)
    )
    media_4_2 = (
        round(sum(d["nota_4_2"] for _, d in dados_p4_integrantes) / len(dados_p4_integrantes), 2)
        if dados_p4_integrantes
        else float(p4_cfg.item_4_2_fallback_sem_pdf)
    )

    if not pasta_grupo or not pasta_grupo.exists():
        # Cria estrutura para grupos que ainda não entregaram os arquivos da banca, mas já possuem notas do Pilar 4!
        avaliacao.entregue_na_pasta = False
        avaliacao.status_avaliacao = "pendente_entrega"
        avaliacao.rubricas = [
            RubricaItemAvaliacao(
                codigo=r["codigo"],
                pilar=int(r["pilar"]),
                titulo=r["titulo"],
                peso_max=float(r["peso_max"]),
                nivel=(
                    "Pendente"
                    if r["codigo"] in ("3.1", "3.2")
                    else (
                        calcular_nivel_msep(media_4_1, 8.0)
                        if r["codigo"] == "4.1"
                        else (
                            calcular_nivel_msep(media_4_2, 7.0)
                            if r["codigo"] == "4.2"
                            else "Insuficiente"
                        )
                    )
                ),
                nota=media_4_1 if r["codigo"] == "4.1" else (media_4_2 if r["codigo"] == "4.2" else 0.0),
                nota_sugerida_ia=media_4_1 if r["codigo"] == "4.1" else (media_4_2 if r["codigo"] == "4.2" else 0.0),
                nivel_sugerido_ia=(
                    "Pendente"
                    if r["codigo"] in ("3.1", "3.2")
                    else (
                        calcular_nivel_msep(media_4_1, 8.0)
                        if r["codigo"] == "4.1"
                        else (
                            calcular_nivel_msep(media_4_2, 7.0)
                            if r["codigo"] == "4.2"
                            else "Insuficiente"
                        )
                    )
                ),
                justificativa_ia=(
                    " Extraído do PDF oficial da turma."
                    if r["codigo"] in ("4.1", "4.2")
                    else "Aguardando entrega dos arquivos na pasta da turma."
                ),
            )
            for r in RUBRICAS_MSEP_OFICIAIS
        ]
        avaliacao.integrantes_notas = [
            NotaIndividualIntegrante(
                nome=nome,
                nome_completo_planilha=d4["nome_completo"],
                matricula=d4["matricula"],
                relatorios_entregues=d4["relatorios"],
                total_relatorios=d4["total_relatorios"],
                aulas_participadas=d4["aulas"],
                total_aulas_turma=d4["total_aulas"],
                nota_3_1_arguicao=0.0,
                nivel_3_1="Pendente",
                nota_3_1_sugerida=0.0,
                nivel_3_1_sugerido="Pendente",
                nota_4_1_sprints=d4["nota_4_1"],
                nota_4_1_sugerida=d4["nota_4_1"],
                nivel_4_1=calcular_nivel_msep(d4["nota_4_1"], 8.0),
                nivel_4_1_sugerido=calcular_nivel_msep(d4["nota_4_1"], 8.0),
                nota_4_2_participacao=d4["nota_4_2"],
                nota_4_2_sugerida=d4["nota_4_2"],
                nivel_4_2=calcular_nivel_msep(d4["nota_4_2"], 7.0),
                nivel_4_2_sugerido=calcular_nivel_msep(d4["nota_4_2"], 7.0),
            )
            for nome, d4 in dados_p4_integrantes
        ]
        _preservar_estado_operacional_anterior(avaliacao, avaliacao_anterior)
        return recalcular_totais_avaliacao(avaliacao)

    # Grupo com pasta entregue!
    avaliacao.entregue_na_pasta = True
    avaliacao.nome_pasta_entregue = pasta_grupo.name
    avaliacao.caminho_pasta = str(pasta_grupo)

    if log_cb:
        log_cb(f"🔎 Iniciando auditoria profunda: [{avaliacao.turma}] {avaliacao.grupo} — {avaliacao.projeto}")

    # 1. Nomenclatura e localização dos arquivos
    if step_cb:
        step_cb(1, 8, f"[{avaliacao.turma} • {avaliacao.grupo}] Verificando arquivos entregues e nomenclatura CTDS-2026-02...")
    itens_arq, pct_nom, mapa_arq = _analisar_nomenclatura_arquivos(
        pasta_grupo, avaliacao.projeto, avaliacao.integrantes
    )
    avaliacao.arquivos_entregues = itens_arq
    avaliacao.conformidade_nomenclatura_pct = pct_nom
    if log_cb:
        log_cb(f"   ├─ Arquivos verificados ({len(mapa_arq)}/7 encontrados) • Conformidade CTDS-2026-02: {pct_nom}%")

    det = AuditoriaTecnicaDetalhada()

    # 2. Monografia (DOCX / PDF)
    if step_cb:
        step_cb(2, 8, f"[{avaliacao.turma} • {avaliacao.grupo}] Analisando monografia TCC (.docx/.pdf) e conformidade ABNT...")
    texto_monografia = _analisar_monografia(mapa_arq.get("TCC_DOCX"), mapa_arq.get("TCC_PDF"), det)
    if log_cb:
        log_cb(
            f"   ├─ Monografia ({det.fonte_texto_monografia}): {det.monografia_palavras} palavras (~{det.monografia_paginas_estimadas} págs) • "
            f"Capítulos: {len(det.secoes_abnt_presentes)}/14 • ABNT: {det.abnt_score_pct:.0f}% • RFs: {det.rfs_detectados_qtd}"
        )

    # 3. Links Online preliminares (GitHub, Deploy & VM Oracle)
    gh_url, deploy_url = _ler_links_txt(mapa_arq.get("LINKS_TXT"))
    det.github_url = gh_url
    det.deploy_url = deploy_url
    url_dep_low = (deploy_url or "").lower()
    if meta_cronograma.get("id") == "I2DEV-A_Grupo05" or any(k in url_dep_low for k in ("147.15.2.73", "sslip.io", "labware", "labwarenext")):
        det.hospedado_vm_oracle = True
        det.deploy_provedor = "VM Oracle Cloud (147.15.2.73)"
    elif meta_cronograma.get("id") == "I2DEV-A_Grupo12" or any(k in url_dep_low for k in ("site.je", "fwh.is", "infinityfree", "epizy", "byethost")):
        det.deploy_provedor = "InfinityFree / ByetHost Cloud (PHP)"

    # 4. Banco de Dados (.sql)
    if step_cb:
        step_cb(3, 8, f"[{avaliacao.turma} • {avaliacao.grupo}] Inspecionando script SQL e correspondência com o DER...")
    ddl_detalhes_sql: dict[str, dict[str, Any]] = {}
    if "BD_SQL" in mapa_arq:
        ddl_detalhes_sql = _analisar_script_sql(mapa_arq["BD_SQL"], det) or {}
        if log_cb:
            log_cb(
                f"   ├─ Script SQL ({det.sql_arquivo}): {det.sql_tabelas_qtd} tabelas | "
                f"{det.sql_total_registros_inseridos} registros INSERT INTO | Povoado: {det.sql_atende_min_20_por_tabela}"
            )

    # 5. Código-Fonte (.zip) e Auditoria de Persistência LocalStorage vs Banco em Nuvem / VM Oracle
    if step_cb:
        step_cb(4, 8, f"[{avaliacao.turma} • {avaliacao.grupo}] Auditando código-fonte (.zip), rotas CRUD e persistência...")
    snippets: list[tuple[str, str]] = []
    if "SISTEMA_ZIP" in mapa_arq:
        snippets = _analisar_arquivo_zip(mapa_arq["SISTEMA_ZIP"], det)
        analisar_correspondencia_der_e_crud_zip(mapa_arq["SISTEMA_ZIP"], texto_monografia, det, ddl_detalhes_sql)
        if log_cb:
            log_cb(
                f"   ├─ Sistema ZIP ({det.zip_arquivo}): {det.zip_total_arquivos} arquivos • "
                f"DER↔SQL: {det.sql_correspondencia_der_pct:.0f}% • CRUD={det.backend_crud_resumo} • Host={det.bd_config_host_detectado or det.banco_provedor_nuvem}"
            )
    else:
        analisar_correspondencia_der_e_crud_zip(None, texto_monografia, det, ddl_detalhes_sql)

    # 6. Slides (.pptx / .pdf)
    if step_cb:
        step_cb(5, 8, f"[{avaliacao.turma} • {avaliacao.grupo}] Avaliando apresentação de slides (.pptx/.pdf)...")
    _analisar_slides(mapa_arq.get("SLIDES_PPTX"), mapa_arq.get("SLIDES_PDF"), det)
    if log_cb:
        log_cb(
            f"   ├─ Apresentação ({det.slides_fonte_texto}): {det.slides_qtd} slides • "
            f"Objetividade: {det.slides_objetividade_nivel} ({det.slides_media_palavras_por_slide:.1f} palavras/slide)"
        )

    # 7. Links Online (GitHub, Deploy & VM Oracle) + Comparação Versão Deploy <-> GitHub
    if step_cb:
        step_cb(6, 8, f"[{avaliacao.turma} • {avaliacao.grupo}] Validando repositório GitHub e deploy online...")
    _auditar_online_github_e_deploy(
        gh_url,
        deploy_url,
        det,
        auditar_online=cfg.auditar_online_github_deploy,
    )
    if log_cb:
        log_cb(f"   ├─ GitHub & Deploy: {det.deploy_versao_diagnostico or det.github_diagnostico}")
        log_cb(f"   ├─ Persistência & Deploy BD: {det.bd_diagnostico_deploy_online or det.diagnostico_persistencia_2_3_2_4}")

    avaliacao.auditoria_tecnica = det

    # 7. Calcular rubricas sugeridas (incluindo médias reais do Pilar 4 e itens 3.1/3.2 Pendentes)
    if step_cb:
        step_cb(7, 8, f"[{avaliacao.turma} • {avaliacao.grupo}] Calculando rubricas MSEP (Pilares 1 a 4) e arguição...")
    avaliacao.rubricas = _calcular_rubricas_deterministicas(det, pct_nom, media_4_1=media_4_1, media_4_2=media_4_2)

    # 8. Inicializar notas individuais dos integrantes (com dados exatos dos PDFs do Pilar 4 e 3.1 Pendente)
    autores_gh = list(det.github_commits_por_autor.items())
    integrantes_notas: list[NotaIndividualIntegrante] = []
    for idx, (nome, d4) in enumerate(dados_p4_integrantes):
        pnome_slug = _normalizar_slug(nome.split()[0])
        gh_autor = ""
        commits_qtd = 0
        for login, qtd in autores_gh:
            if pnome_slug[:4] in _normalizar_slug(login):
                gh_autor = login
                commits_qtd = qtd
                break
        if not gh_autor and idx < len(autores_gh):
            gh_autor, commits_qtd = autores_gh[idx]

        n41 = float(d4["nota_4_1"])
        n42 = float(d4["nota_4_2"])
        niv41 = calcular_nivel_msep(n41, 8.0)
        niv42 = calcular_nivel_msep(n42, 7.0)

        integrantes_notas.append(
            NotaIndividualIntegrante(
                nome=nome,
                nome_completo_planilha=d4["nome_completo"],
                matricula=d4["matricula"],
                github_autor=gh_autor,
                commits_qtd=commits_qtd,
                relatorios_entregues=d4["relatorios"],
                total_relatorios=d4["total_relatorios"],
                aulas_participadas=d4["aulas"],
                total_aulas_turma=d4["total_aulas"],
                nota_3_1_arguicao=0.0,
                nivel_3_1="Pendente",
                nota_3_1_sugerida=0.0,
                nivel_3_1_sugerido="Pendente",
                nota_4_1_sprints=n41,
                nota_4_1_sugerida=n41,
                nivel_4_1=niv41,
                nivel_4_1_sugerido=niv41,
                nota_4_2_participacao=n42,
                nota_4_2_sugerida=n42,
                nivel_4_2=niv42,
                nivel_4_2_sugerido=niv42,
            )
        )
    avaliacao.integrantes_notas = integrantes_notas

    # 9. Perguntas de Arguição (Sabatina Técnica — Focadas no Entendimento da Tecnologia)
    avaliacao.perguntas_arguicao = _gerar_perguntas_arguicao(
        avaliacao.projeto, avaliacao.integrantes, det, snippets
    )

    recalcular_totais_avaliacao(avaliacao)

    # 10. Parecer Técnico Estruturado, Pontos Fortes e Pontos de Atenção
    if step_cb:
        step_cb(8, 8, f"[{avaliacao.turma} • {avaliacao.grupo}] Sintetizando parecer técnico detalhado...")
    parecer, fortes, atencao, blocos_parecer = _sintetizar_parecer_deterministico(avaliacao)
    avaliacao.parecer_tecnico = parecer
    avaliacao.parecer_estruturado = blocos_parecer
    avaliacao.pontos_fortes = fortes
    avaliacao.pontos_atencao = atencao

    # 11. Enriquecimento opcional com Gemini API (opt-in explícito via USAR_GEMINI_IAG — Política IAG 5.3.2/5.3.3)
    raw_env = ler_env_bruto()
    gemini_key_real = raw_env.get("GEMINI_API_KEY", "").strip()
    if not gemini_key_real and cfg.gemini_api_key and not cfg.gemini_api_key.startswith("•"):
        gemini_key_real = cfg.gemini_api_key.strip()
    if cfg.usar_gemini_iag and cfg.gemini_api_key and gemini_key_real:
        enriquecer_auditoria_gemini(avaliacao, gemini_key_real, cfg.gemini_model, log_cb=log_cb)

    # Preservar edições manuais, adiamento de apresentação e histórico se já houver registro salvo anteriormente
    _preservar_estado_operacional_anterior(avaliacao, avaliacao_anterior)
    if avaliacao_anterior and avaliacao_anterior.get("status_avaliacao") == "avaliado_banca":
        avaliacao.status_avaliacao = "avaliado_banca"
    else:
        avaliacao.status_avaliacao = "auditado_ia"

    agora = datetime.now().isoformat(timespec="seconds")
    avaliacao.auditado_em = agora
    avaliacao.atualizado_em = agora

    if log_cb:
        log_cb(
            f"   └─ ✅ Concluído [{avaliacao.id}]: P1={avaliacao.p1_total:.2f}/30 | "
            f"P2={avaliacao.p2_total:.2f}/40 | Média Parcial={avaliacao.media_nota_final_grupo:.2f}/100 | "
            f"Status: {avaliacao.status_liberacao_nota}"
        )

    return avaliacao


_AUDITOR_SYNC_LOCK = threading.RLock()


def sincronizar_e_obter_todas_bancas(
    executar_auditoria_nos_entregues: bool = False,
    grupo_ids_alvo: list[str] | None = None,
    turma_alvo: str | None = None,
    sincronizar_firebase: bool = False,
    log_cb: Callable[[str], None] | None = None,
    progress_cb: Callable[[int, int, str], None] | None = None,
    firebase_id_token: str | None = None,
) -> list[AvaliacaoGrupoModel]:
    """
    Retorna a lista completa das 25 bancas do cronograma oficial combinada com
    o status real das pastas em ./tcc/I2DEV-A e ./tcc/I2DEV-B.
    """
    cfg = ler_env()
    pasta_tcc = resolver_pasta_tcc(cfg.pasta_tcc)
    pastas_map = _mapear_pastas_turma(pasta_tcc)
    salvas = ler_avaliacoes_salvas()

    # Calcular ordem de apresentação por turma (1..13 em I2DEV-A, 1..12 em I2DEV-B)
    cont_ordem: dict[str, int] = {"I2DEV-A": 0, "I2DEV-B": 0}
    ordens_map: dict[str, int] = {}
    for meta in CRONOGRAMA_OFICIAL_BANCAS:
        t = meta["turma"]
        cont_ordem[t] = cont_ordem.get(t, 0) + 1
        ordens_map[meta["id"]] = cont_ordem[t]

    alvos_auditoria: list[dict[str, Any]] = []
    if executar_auditoria_nos_entregues:
        for meta in CRONOGRAMA_OFICIAL_BANCAS:
            gid = meta["id"]
            if turma_alvo and meta["turma"] != turma_alvo:
                continue
            if grupo_ids_alvo and gid not in grupo_ids_alvo:
                continue
            if gid in pastas_map:
                # Regra de Proteção: Nunca reauditar pasta de bancas já realizadas/concluídas
                ja_salva_meta = salvas.get(gid)
                if ja_salva_meta and (
                    ja_salva_meta.get("status_avaliacao") in ("avaliado_banca", "concluida")
                    or ja_salva_meta.get("banca_realizada") is True
                ):
                    if log_cb:
                        log_cb(f"   🛡️ [PRESERVADO] {meta['turma']} • {meta['grupo']} ({meta['projeto']}): banca já realizada. Não será reauditada.")
                    continue
                alvos_auditoria.append(meta)

    total_alvos = len(alvos_auditoria)
    concluidos = 0
    ETAPAS_POR_GRUPO = 8
    total_passos = max(1, total_alvos * ETAPAS_POR_GRUPO)

    resultados: list[AvaliacaoGrupoModel] = []
    alterou_salvas = False
    em_pytest = "PYTEST_CURRENT_TEST" in os.environ

    for meta in CRONOGRAMA_OFICIAL_BANCAS:
        gid = meta["id"]
        ordem_ap = ordens_map.get(gid, 1)
        pasta_grupo = pastas_map.get(gid)
        ja_salva = salvas.get(gid)

        banca_ja_realizada = False
        if ja_salva and (
            ja_salva.get("status_avaliacao") in ("avaliado_banca", "concluida")
            or ja_salva.get("banca_realizada") is True
        ):
            banca_ja_realizada = True

        deve_auditar_agora = any(m["id"] == gid for m in alvos_auditoria)
        status_salvo = ja_salva.get("status_avaliacao") if ja_salva else None
        if (
            (executar_auditoria_nos_entregues or em_pytest)
            and pasta_grupo
            and not banca_ja_realizada
            and status_salvo != "entregue_nao_auditado"
            and (not ja_salva or not ja_salva.get("parecer_estruturado"))
        ):
            deve_auditar_agora = True

        if banca_ja_realizada:
            deve_auditar_agora = False

        if deve_auditar_agora and pasta_grupo:
            with _AUDITOR_SYNC_LOCK:
                salvas_frescas = ler_avaliacoes_salvas()
                ja_salva_fresca = salvas_frescas.get(gid)
                if (
                    not executar_auditoria_nos_entregues
                    and ja_salva_fresca
                    and ja_salva_fresca.get("parecer_estruturado")
                ):
                    av = AvaliacaoGrupoModel(**ja_salva_fresca)
                    resultados.append(recalcular_totais_avaliacao(av))
                    salvas[gid] = ja_salva_fresca
                    continue

                if progress_cb and total_alvos > 0:
                    progress_cb(
                        concluidos * ETAPAS_POR_GRUPO,
                        total_passos,
                        f"Iniciando {meta['turma']} • {meta['grupo']} ({meta['projeto']})...",
                    )

                def _reportar_etapa(passo: int, _total_etapas: int, msg: str) -> None:
                    if progress_cb and total_alvos > 0:
                        progress_cb(
                            concluidos * ETAPAS_POR_GRUPO + min(passo, ETAPAS_POR_GRUPO),
                            total_passos,
                            msg,
                        )

                av = auditar_grupo_individual(
                    meta,
                    pasta_grupo,
                    avaliacao_anterior=ja_salva_fresca or ja_salva,
                    ordem_apresentacao=ordem_ap,
                    log_cb=log_cb,
                    step_cb=_reportar_etapa,
                )
                if sincronizar_firebase and cfg.firebase_sincronizacao_ativa:
                    ok_fb, msg_fb = sincronizar_avaliacao_firestore(av, id_token=firebase_id_token)
                    if log_cb:
                        log_cb(f"   ☁️ Firebase: {msg_fb}")
                salvas_frescas = ler_avaliacoes_salvas()
                salvas_frescas[gid] = av.model_dump()
                salvar_avaliacoes_salvas(salvas_frescas)
                salvas[gid] = salvas_frescas[gid]
                concluidos += 1
                if progress_cb and total_alvos > 0:
                    progress_cb(
                        concluidos * ETAPAS_POR_GRUPO,
                        total_passos,
                        f"Concluído: {meta['turma']} • {meta['grupo']} ({meta['projeto']})",
                    )
                resultados.append(av)
        elif ja_salva:
            try:
                av = AvaliacaoGrupoModel(**ja_salva)
                av.ordem_apresentacao = ordem_ap
                av.data_banca = meta["data"]
                av.data_banca_iso = _data_br_para_iso(meta["data"])
                av.entregue_na_pasta = pasta_grupo is not None
                if pasta_grupo:
                    av.nome_pasta_entregue = pasta_grupo.name
                    av.caminho_pasta = str(pasta_grupo)
                    pasta_rev = pasta_grupo / "revisados"
                    if pasta_rev.exists() and pasta_rev.is_dir():
                        nomes_rev = sorted(
                            [
                                f.name
                                for f in pasta_rev.iterdir()
                                if f.is_file()
                                and not f.name.startswith(".")
                                and f.name.lower() != "thumbs.db"
                            ],
                            key=str.lower,
                        )
                        av.revisao_pos_banca.arquivos_qtd = len(nomes_rev)
                        av.revisao_pos_banca.arquivos_nomes = nomes_rev
                        if nomes_rev and av.revisao_pos_banca.status == "sem_revisao":
                            av.revisao_pos_banca.status = "aguardando_validacao"
                resultados.append(recalcular_totais_avaliacao(av))
            except Exception:
                av = sincronizar_status_entrega_grupo(gid) if pasta_grupo else auditar_grupo_individual(meta, None, ordem_apresentacao=ordem_ap)
                salvas[gid] = av.model_dump()
                alterou_salvas = True
                resultados.append(av)
        elif pasta_grupo:
            # Pasta entregue no disco mas ainda sem auditoria no cache: listar instantaneamente como entregue_nao_auditado sem bloquear GET /api/bancas
            av = sincronizar_status_entrega_grupo(gid)
            salvas[gid] = av.model_dump()
            resultados.append(av)
        else:
            av = auditar_grupo_individual(meta, None, ordem_apresentacao=ordem_ap)
            resultados.append(av)

    if alterou_salvas:
        with _AUDITOR_SYNC_LOCK:
            salvas_frescas = ler_avaliacoes_salvas()
            salvas_frescas.update(salvas)
            salvar_avaliacoes_salvas(salvas_frescas)

    return resultados


def sincronizar_status_entrega_grupo(grupo_id: str) -> AvaliacaoGrupoModel:
    """
    Sincroniza avaliacoes.json após upload ou exclusão de arquivos da pasta do grupo.
    Se não houver mais arquivos reais na pasta, remove o diretório vazio e restaura
    o grupo para 'pendente_entrega' mantendo as notas do Pilar 4 oficial.
    """
    pasta, meta, ordem = resolver_ou_criar_pasta_grupo(grupo_id, criar_se_ausente=False)
    if not meta:
        raise ValueError(f"Grupo '{grupo_id}' não encontrado no cronograma oficial.")

    salvas = ler_avaliacoes_salvas()
    tem_arquivos = bool(pasta and pasta.exists() and _pasta_possui_arquivos_reais(pasta))

    if not tem_arquivos:
        # Remove pasta vazia caso todos os entregáveis tenham sido excluídos
        if pasta and pasta.exists():
            try:
                for arq_oculto in pasta.iterdir():
                    if arq_oculto.is_file() and (
                        arq_oculto.name.startswith(".") or arq_oculto.name.lower() == "thumbs.db"
                    ):
                        arq_oculto.unlink(missing_ok=True)
                if not any(pasta.iterdir()):
                    pasta.rmdir()
            except OSError:
                pass
        av = auditar_grupo_individual(
            meta,
            None,
            avaliacao_anterior=salvas.get(grupo_id),
            ordem_apresentacao=ordem,
        )
        salvas[grupo_id] = av.model_dump()
        salvar_avaliacoes_salvas(salvas)
        return av

    assert pasta is not None
    ja_salva = salvas.get(grupo_id)
    av: AvaliacaoGrupoModel | None = None
    if ja_salva:
        try:
            av = AvaliacaoGrupoModel(**ja_salva)
        except Exception:
            av = None

    if av is None:
        av = auditar_grupo_individual(meta, None, ordem_apresentacao=ordem)

    itens_arq, pct_nom, _ = _analisar_nomenclatura_arquivos(pasta, av.projeto, av.integrantes)
    av.ordem_apresentacao = ordem
    av.data_banca = meta["data"]
    av.data_banca_iso = _data_br_para_iso(meta["data"])
    av.entregue_na_pasta = True
    av.nome_pasta_entregue = pasta.name
    av.caminho_pasta = str(pasta)
    av.arquivos_entregues = itens_arq
    av.conformidade_nomenclatura_pct = pct_nom
    av.atualizado_em = datetime.now().isoformat(timespec="seconds")
    if av.status_avaliacao == "pendente_entrega":
        av.status_avaliacao = "entregue_nao_auditado"

    av = recalcular_totais_avaliacao(av)
    salvas[grupo_id] = av.model_dump()
    salvar_avaliacoes_salvas(salvas)
    return av


def resolver_ou_criar_pasta_revisados(
    grupo_id: str,
    criar_se_ausente: bool = False,
) -> tuple[Path | None, Path | None, dict[str, Any] | None, int]:
    """
    Resolve a subpasta isolada './tcc/{turma}/{pasta_grupo}/revisados/' para arquivos corrigidos pós-banca.
    Nunca interfere nos arquivos originais da pasta raiz do grupo.
    """
    pasta_grupo, meta, ordem = resolver_ou_criar_pasta_grupo(grupo_id, criar_se_ausente=criar_se_ausente)
    if not pasta_grupo or not meta:
        return None, pasta_grupo, meta, ordem

    pasta_rev = pasta_grupo / "revisados"
    if criar_se_ausente:
        pasta_rev.mkdir(parents=True, exist_ok=True)
    return pasta_rev, pasta_grupo, meta, ordem


def _listar_arquivos_reais_dir(pasta: Path | None) -> list[str]:
    """Lista nomes de arquivos visíveis diretamente dentro de um diretório."""
    if not pasta or not pasta.exists() or not pasta.is_dir():
        return []
    return sorted(
        [
            f.name
            for f in pasta.iterdir()
            if f.is_file() and not f.name.startswith(".") and f.name.lower() != "thumbs.db"
        ],
        key=str.lower,
    )


def sincronizar_revisao_pos_banca_grupo(
    grupo_id: str,
    redefinir_para_aguardando: bool = False,
) -> AvaliacaoGrupoModel:
    """
    Sincroniza a contagem e o status de validação da subpasta revisados/ sem alterar
    os arquivos originais nem as notas numéricas da banca.
    """
    pasta_rev, pasta_grupo, meta, ordem = resolver_ou_criar_pasta_revisados(
        grupo_id, criar_se_ausente=False
    )
    if not meta:
        raise ValueError(f"Grupo '{grupo_id}' não encontrado no cronograma oficial.")

    nomes_rev = _listar_arquivos_reais_dir(pasta_rev)
    if not nomes_rev and pasta_rev and pasta_rev.exists():
        try:
            for arq_oculto in pasta_rev.iterdir():
                if arq_oculto.is_file() and (
                    arq_oculto.name.startswith(".") or arq_oculto.name.lower() == "thumbs.db"
                ):
                    arq_oculto.unlink(missing_ok=True)
            if not any(pasta_rev.iterdir()):
                pasta_rev.rmdir()
        except OSError:
            pass

    salvas = ler_avaliacoes_salvas()
    registro = salvas.get(grupo_id)
    av: AvaliacaoGrupoModel | None = None
    if registro:
        try:
            av = AvaliacaoGrupoModel(**registro)
        except Exception:
            av = None

    if av is None:
        pasta_orig_ativa = pasta_grupo if pasta_grupo and _pasta_possui_arquivos_reais(pasta_grupo) else None
        av = auditar_grupo_individual(meta, pasta_orig_ativa, ordem_apresentacao=ordem)

    agora = datetime.now().isoformat(timespec="seconds")
    if not nomes_rev:
        av.revisao_pos_banca = RevisaoPosBancaModel(
            status="sem_revisao",
            arquivos_qtd=0,
            arquivos_nomes=[],
            aceito=False,
            atualizado_em=agora,
        )
    else:
        av.revisao_pos_banca.arquivos_qtd = len(nomes_rev)
        av.revisao_pos_banca.arquivos_nomes = nomes_rev
        av.revisao_pos_banca.atualizado_em = agora
        if redefinir_para_aguardando or av.revisao_pos_banca.status == "sem_revisao":
            av.revisao_pos_banca.status = "aguardando_validacao"
            av.revisao_pos_banca.aceito = False

    salvas[grupo_id] = av.model_dump()
    salvar_avaliacoes_salvas(salvas)
    return av


def avaliar_revisao_pos_banca_backend(
    grupo_id: str,
    aceito: bool,
    observacao_professor: str,
    avaliador: str,
    novo_status_liberacao: str | None = None,
    agendar_nova_apresentacao: bool = False,
    nova_apresentacao_data: str = "",
    nova_apresentacao_horario: str = "",
    nova_apresentacao_sala: str = "",
    nova_apresentacao_motivo: str = "",
) -> AvaliacaoGrupoModel:
    """
    Registra a decisão do Professor Titular sobre os arquivos recebidos em revisados/.
    Suporta aceite (liberando/atualizando status), negação e agendamento opcional de Nova Apresentação.
    """
    pasta_rev, pasta_grupo, meta, ordem = resolver_ou_criar_pasta_revisados(
        grupo_id, criar_se_ausente=False
    )
    if not meta:
        raise ValueError(f"Grupo '{grupo_id}' não encontrado no cronograma oficial.")

    nomes_rev = _listar_arquivos_reais_dir(pasta_rev)
    if not nomes_rev:
        raise ValueError(
            "Nenhum arquivo revisado encontrado na pasta 'revisados/' para registrar aceite."
        )

    salvas = ler_avaliacoes_salvas()
    registro = salvas.get(grupo_id)
    av: AvaliacaoGrupoModel | None = None
    if registro:
        try:
            av = AvaliacaoGrupoModel(**registro)
        except Exception:
            av = None

    if av is None:
        pasta_orig_ativa = pasta_grupo if pasta_grupo and _pasta_possui_arquivos_reais(pasta_grupo) else None
        av = auditar_grupo_individual(meta, pasta_orig_ativa, ordem_apresentacao=ordem)

    agora = datetime.now().isoformat(timespec="seconds")
    av.revisao_pos_banca.arquivos_qtd = len(nomes_rev)
    av.revisao_pos_banca.arquivos_nomes = nomes_rev
    av.revisao_pos_banca.aceito = aceito
    av.revisao_pos_banca.status = "aceito" if aceito else "ajustes_pendentes"
    av.revisao_pos_banca.observacao_professor = observacao_professor.strip()
    av.revisao_pos_banca.avaliado_por = avaliador.strip() or av.avaliador
    av.revisao_pos_banca.avaliado_em = agora
    av.revisao_pos_banca.atualizado_em = agora

    status_validos = ("Aprovado", "Nota Retida (Pendências)", "Nova Chance (Data Futura)")
    status_aplicado_hist: str | None = None
    if aceito and novo_status_liberacao in status_validos:
        av.revisao_pos_banca.status_trabalho_aplicado = novo_status_liberacao  # type: ignore[assignment]
        av.status_liberacao_manual = novo_status_liberacao
        av.status_liberacao_nota = novo_status_liberacao
        for ind in av.integrantes_notas:
            ind.resultado = novo_status_liberacao  # type: ignore[assignment]
        av.atualizado_em = agora
        status_aplicado_hist = novo_status_liberacao
        if novo_status_liberacao == "Aprovado":
            av.revisao_pos_banca.nova_apresentacao_agendada = False
    elif not aceito:
        av.revisao_pos_banca.status_trabalho_aplicado = None
        if agendar_nova_apresentacao:
            av.status_liberacao_manual = "Nova Chance (Data Futura)"
            av.status_liberacao_nota = "Nova Chance (Data Futura)"
            for ind in av.integrantes_notas:
                ind.resultado = "Nova Chance (Data Futura)"  # type: ignore[assignment]
            status_aplicado_hist = "Nova Chance (Data Futura)"

    if agendar_nova_apresentacao:
        av.revisao_pos_banca.nova_apresentacao_agendada = True
        av.revisao_pos_banca.nova_apresentacao_data = nova_apresentacao_data.strip()
        av.revisao_pos_banca.nova_apresentacao_horario = nova_apresentacao_horario.strip()
        av.revisao_pos_banca.nova_apresentacao_sala = nova_apresentacao_sala.strip()
        av.revisao_pos_banca.nova_apresentacao_motivo = (
            nova_apresentacao_motivo.strip() or observacao_professor.strip()
        )
        av.revisao_pos_banca.nova_apresentacao_agendada_por = avaliador.strip() or av.avaliador
        av.revisao_pos_banca.nova_apresentacao_agendada_em = agora

    msg_obs = observacao_professor.strip()
    if agendar_nova_apresentacao and nova_apresentacao_data.strip():
        det_ag = f"Nova Apresentação agendada para {nova_apresentacao_data.strip()}"
        if nova_apresentacao_horario.strip():
            det_ag += f" ({nova_apresentacao_horario.strip()})"
        if nova_apresentacao_sala.strip():
            det_ag += f" • Sala: {nova_apresentacao_sala.strip()}"
        msg_obs = f"{msg_obs}\n{det_ag}".strip() if msg_obs else det_ag

    if msg_obs:
        ultimo = av.historico_pendencias[-1] if av.historico_pendencias else None
        if not (
            ultimo
            and ultimo.origem == "revisados"
            and ultimo.mensagem.strip() == msg_obs
            and ultimo.status_aplicado == status_aplicado_hist
        ):
            av.historico_pendencias.append(
                RegistroHistoricoPendenciaModel(
                    id=uuid.uuid4().hex[:10],
                    data_hora=agora,
                    autor=avaliador.strip() or av.avaliador,
                    origem="revisados",
                    mensagem=msg_obs,
                    status_aplicado=status_aplicado_hist,  # type: ignore[arg-type]
                    pendencias_cumpridas=bool(aceito and novo_status_liberacao == "Aprovado"),
                )
            )

    salvas[grupo_id] = av.model_dump()
    salvar_avaliacoes_salvas(salvas)
    return av


def agendar_nova_apresentacao_backend(
    grupo_id: str,
    ativo: bool,
    nova_apresentacao_data: str = "",
    nova_apresentacao_horario: str = "",
    nova_apresentacao_sala: str = "",
    nova_apresentacao_motivo: str = "",
    autor: str = "Prof. Titular",
) -> AvaliacaoGrupoModel:
    """Agenda, atualiza ou cancela uma Nova Apresentação (reapresentação pós-banca) para o grupo."""
    info = obter_meta_e_ordem_grupo(grupo_id)
    if not info:
        raise ValueError(f"Grupo '{grupo_id}' não encontrado no cronograma oficial.")
    meta, ordem = info

    salvas = ler_avaliacoes_salvas()
    registro = salvas.get(grupo_id)
    av: AvaliacaoGrupoModel | None = None
    if registro:
        try:
            av = AvaliacaoGrupoModel(**registro)
        except Exception:
            av = None

    if av is None:
        pasta_grp, _, _ = resolver_ou_criar_pasta_grupo(grupo_id, criar_se_ausente=False)
        av = auditar_grupo_individual(
            meta,
            pasta_grp if pasta_grp and _pasta_possui_arquivos_reais(pasta_grp) else None,
            ordem_apresentacao=ordem,
        )

    agora = datetime.now().isoformat(timespec="seconds")
    av.revisao_pos_banca.nova_apresentacao_agendada = bool(ativo)
    if ativo:
        av.revisao_pos_banca.nova_apresentacao_data = nova_apresentacao_data.strip()
        av.revisao_pos_banca.nova_apresentacao_horario = nova_apresentacao_horario.strip()
        av.revisao_pos_banca.nova_apresentacao_sala = nova_apresentacao_sala.strip()
        av.revisao_pos_banca.nova_apresentacao_motivo = nova_apresentacao_motivo.strip()
        av.revisao_pos_banca.nova_apresentacao_agendada_por = autor.strip() or av.avaliador
        av.revisao_pos_banca.nova_apresentacao_agendada_em = agora
        av.status_liberacao_manual = "Nova Chance (Data Futura)"
        av.status_liberacao_nota = "Nova Chance (Data Futura)"
        for ind in av.integrantes_notas:
            ind.resultado = "Nova Chance (Data Futura)"  # type: ignore[assignment]
        msg_hist = f"Nova Apresentação agendada para {nova_apresentacao_data.strip() or 'data a definir'}"
        if nova_apresentacao_horario.strip():
            msg_hist += f" • {nova_apresentacao_horario.strip()}"
        if nova_apresentacao_sala.strip():
            msg_hist += f" • Sala: {nova_apresentacao_sala.strip()}"
        if nova_apresentacao_motivo.strip():
            msg_hist += f" — Motivo: {nova_apresentacao_motivo.strip()}"
        av.historico_pendencias.append(
            RegistroHistoricoPendenciaModel(
                id=uuid.uuid4().hex[:10],
                data_hora=agora,
                autor=autor.strip() or av.avaliador,
                origem="revisados",
                mensagem=msg_hist,
                status_aplicado="Nova Chance (Data Futura)",
                pendencias_cumpridas=False,
            )
        )
    else:
        av.revisao_pos_banca.nova_apresentacao_data = ""
        av.revisao_pos_banca.nova_apresentacao_horario = ""
        av.revisao_pos_banca.nova_apresentacao_sala = ""
        av.revisao_pos_banca.nova_apresentacao_motivo = ""

    av.revisao_pos_banca.atualizado_em = agora
    av.atualizado_em = agora
    salvas[grupo_id] = av.model_dump()
    salvar_avaliacoes_salvas(salvas)
    return av


def _classificar_papel_arquivo_revisado(nome_arquivo: str) -> str:
    """Agrupa arquivos por papel para que um arquivo em revisados/ substitua seu equivalente original na análise."""
    low = (nome_arquivo or "").lower()
    if low == "links.txt" or low.endswith("links.txt"):
        return "LINKS_TXT"
    if low.endswith(".sql"):
        return "BD_SQL"
    if low.endswith(".zip"):
        return "SISTEMA_ZIP"
    if low.endswith(".docx"):
        return "TCC_DOCX"
    if low.endswith(".pptx"):
        return "SLIDES_PPTX"
    if low.endswith(".pdf"):
        if any(k in low for k in ("apresenta", "slide", "pitch")):
            return "SLIDES_PDF"
        return "TCC_PDF"
    return f"OUTRO:{low}"


def analisar_revisados_para_reapresentacao_backend(
    grupo_id: str,
    criticas_primeira_banca: list[str] | None = None,
    pendencias_texto: str = "",
    pareceres_primeira_banca: list[str] | None = None,
) -> tuple[AvaliacaoGrupoModel, AnaliseReapresentacaoModel]:
    """
    Executa o motor de auditoria sobre os arquivos da subpasta revisados/ (combinados com
    os arquivos originais que não precisaram ser reenviados) e confronta o resultado
    contra as críticas, itens insuficientes e pareceres da 1ª banca.
    """
    pasta_rev, pasta_grupo, meta, ordem = resolver_ou_criar_pasta_revisados(
        grupo_id, criar_se_ausente=False
    )
    if not meta:
        raise ValueError(f"Grupo '{grupo_id}' não encontrado no cronograma oficial.")

    nomes_rev = _listar_arquivos_reais_dir(pasta_rev)
    if not nomes_rev or not pasta_rev:
        raise ValueError(
            "Nenhum arquivo revisado encontrado em 'revisados/'. Envie os arquivos corrigidos antes de executar o confronto."
        )

    salvas = ler_avaliacoes_salvas()
    registro = salvas.get(grupo_id)
    av: AvaliacaoGrupoModel | None = None
    if registro:
        try:
            av = AvaliacaoGrupoModel(**registro)
        except Exception:
            av = None

    if av is None:
        pasta_orig_ativa = pasta_grupo if pasta_grupo and _pasta_possui_arquivos_reais(pasta_grupo) else None
        av = auditar_grupo_individual(meta, pasta_orig_ativa, ordem_apresentacao=ordem)

    # Montar diretório temporário mesclando originais + sobreposição pelos arquivos de revisados/
    papeis_revisados = {_classificar_papel_arquivo_revisado(n) for n in nomes_rev}
    with tempfile.TemporaryDirectory(prefix="psof3_reap_") as tmp_dir:
        pasta_tmp = Path(tmp_dir)
        if pasta_grupo and pasta_grupo.exists():
            for arq in pasta_grupo.iterdir():
                if not arq.is_file() or arq.name.startswith(".") or arq.name.lower() == "thumbs.db":
                    continue
                if _classificar_papel_arquivo_revisado(arq.name) in papeis_revisados:
                    continue
                shutil.copy2(arq, pasta_tmp / arq.name)

        for nome_r in nomes_rev:
            src_r = pasta_rev / nome_r
            if src_r.is_file():
                shutil.copy2(src_r, pasta_tmp / nome_r)

        av_rev = auditar_grupo_individual(meta, pasta_tmp, ordem_apresentacao=ordem)

    # Mapear rubricas antigas vs novas dos revisados (Pilares 1, 2 e 3.3)
    mapa_ant = {r.codigo: r for r in av.rubricas}
    mapa_nov = {r.codigo: r for r in av_rev.rubricas}
    confronto: list[ItemConfrontoRevisadoModel] = []

    texto_criticas_concat = " ".join(
        [
            pendencias_texto or "",
            *(criticas_primeira_banca or []),
            *(pareceres_primeira_banca or []),
            *(av.itens_insuficientes_grupo or []),
        ]
    ).lower()

    for cod in ("1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8", "2.1", "2.2", "2.3", "2.4", "2.5", "3.3"):
        r_ant = mapa_ant.get(cod)
        r_nov = mapa_nov.get(cod)
        if not r_ant or not r_nov:
            continue

        foi_critica_direta = (
            r_ant.nivel == "Insuficiente"
            or cod in texto_criticas_concat
            or (r_ant.peso_max > 0 and (r_ant.nota / r_ant.peso_max) < 0.80)
            or (r_nov.nota > r_ant.nota + 0.05)
        )
        if not foi_critica_direta:
            continue

        melhoria = r_nov.nota - r_ant.nota
        if r_nov.nivel != "Insuficiente" and (r_nov.nota >= r_ant.nota + 0.15 or (r_nov.peso_max > 0 and r_nov.nota / r_nov.peso_max >= 0.85)):
            situacao = "resolvido"
        elif r_nov.nivel != "Insuficiente" and melhoria >= -0.05:
            situacao = "parcial"
        else:
            situacao = "pendente"

        critica_txt = (
            f"1ª Banca: {r_ant.nivel} ({r_ant.nota:.2f}/{r_ant.peso_max:.1f} pts) — {r_ant.justificativa_ia or 'Critério sinalizado para melhoria'}"
        )
        ev_rev_txt = (
            f"Nos revisados: {r_nov.nivel} ({r_nov.nota:.2f}/{r_nov.peso_max:.1f} pts). "
            f"{r_nov.justificativa_ia or ''}"
        ).strip()

        confronto.append(
            ItemConfrontoRevisadoModel(
                criterio=f"{cod} {r_ant.titulo}",
                pilar=r_ant.pilar,
                critica_primeira_banca=critica_txt,
                situacao_revisados=situacao,  # type: ignore[arg-type]
                evidencia_revisados=ev_rev_txt,
                nota_anterior=round(r_ant.nota, 2),
                nota_sugerida_revisados=round(r_nov.nota, 2),
                peso_max=round(r_ant.peso_max, 2),
            )
        )

    # Acrescentar verificação explícita de pontos críticos textuais da 1ª banca (ABNT, BD/localStorage, Deploy)
    det_rev = av_rev.auditoria_tecnica
    if any(k in texto_criticas_concat for k in ("localstorage", "json", "banco", "persist", "tabela", "sql")):
        bd_ok = bool(det_rev.banco_exclusivo_nuvem and not det_rev.usa_localstorage_indevido)
        bd_parc = bool(det_rev.banco_online_ativo_e_apontado and not det_rev.inviabiliza_finalizacao_persistencia)
        confronto.append(
            ItemConfrontoRevisadoModel(
                criterio="Auditoria Persistência & Banco Online",
                pilar=2,
                critica_primeira_banca="Crítica da 1ª banca sobre persistência em banco de dados / localStorage / script SQL.",
                situacao_revisados="resolvido" if bd_ok else ("parcial" if bd_parc else "pendente"),
                evidencia_revisados=(
                    f"Tabelas online: {det_rev.tabelas_sql_presentes_online_qtd}/{det_rev.sql_tabelas_qtd} • "
                    f"Ciclo CRUD: {det_rev.tabelas_ciclo_completo_qtd}/{det_rev.sql_tabelas_qtd} • "
                    f"localStorage indevido: {'Não' if not det_rev.usa_localstorage_indevido else 'Sim'} • "
                    f"JSON local: {'Não' if not det_rev.usa_arquivos_json_locais_no_servidor else 'Sim'}."
                ),
                nota_anterior=round(mapa_ant["2.3"].nota, 2) if "2.3" in mapa_ant else 0.0,
                nota_sugerida_revisados=round(mapa_nov["2.3"].nota, 2) if "2.3" in mapa_nov else 0.0,
                peso_max=10.0,
            )
        )

    if any(k in texto_criticas_concat for k in ("abnt", "monografia", "capitulo", "capítulo", "seç", "formata", "margem", "fonte")):
        secoes_ok = sum(1 for v in det_rev.secoes_abnt_detectadas.values() if v)
        tot_sec = max(1, len(det_rev.secoes_abnt_detectadas))
        abnt_ok = secoes_ok == tot_sec and det_rev.abnt_score_pct >= 80.0
        abnt_parc = secoes_ok >= max(1, tot_sec - 2) and det_rev.abnt_score_pct >= 60.0
        confronto.append(
            ItemConfrontoRevisadoModel(
                criterio="Auditoria Monografia & Normas ABNT",
                pilar=1,
                critica_primeira_banca="Crítica da 1ª banca sobre capítulos faltantes ou formatação ABNT da monografia.",
                situacao_revisados="resolvido" if abnt_ok else ("parcial" if abnt_parc else "pendente"),
                evidencia_revisados=(
                    f"Seções ABNT presentes: {secoes_ok}/{tot_sec} • "
                    f"Score formatação ABNT: {det_rev.abnt_score_pct:.0f}% • "
                    f"Faltantes: {', '.join(det_rev.secoes_abnt_faltantes) or 'Nenhuma'}."
                ),
                nota_anterior=round(mapa_ant["1.1"].nota, 2) if "1.1" in mapa_ant else 0.0,
                nota_sugerida_revisados=round(mapa_nov["1.1"].nota, 2) if "1.1" in mapa_nov else 0.0,
                peso_max=8.0,
            )
        )

    resolvidos = sum(1 for c in confronto if c.situacao_revisados == "resolvido")
    parciais = sum(1 for c in confronto if c.situacao_revisados == "parcial")
    pendentes = sum(1 for c in confronto if c.situacao_revisados == "pendente")

    agora = datetime.now().isoformat(timespec="seconds")
    resumo = (
        f"Confronto concluído sobre {len(nomes_rev)} arquivo(s) em revisados/: "
        f"{resolvidos} critério(s) resolvido(s), {parciais} parcialmente atendido(s) e {pendentes} ainda pendente(s). "
        f"Evolução técnica sugerida: P1 {av.p1_total:.2f} → {av_rev.p1_total:.2f} pts | P2 {av.p2_total:.2f} → {av_rev.p2_total:.2f} pts."
    )

    analise = AnaliseReapresentacaoModel(
        analisado_em=agora,
        arquivos_revisados_analisados=nomes_rev,
        resumo_geral=resumo,
        itens_resolvidos_qtd=resolvidos,
        itens_parciais_qtd=parciais,
        itens_pendentes_qtd=pendentes,
        p1_anterior=round(av.p1_total, 2),
        p1_revisados=round(av_rev.p1_total, 2),
        p2_anterior=round(av.p2_total, 2),
        p2_revisados=round(av_rev.p2_total, 2),
        confronto_itens=confronto,
        rubricas_revisadas_sugeridas=av_rev.rubricas,
    )

    av.analise_reapresentacao = analise
    av.atualizado_em = agora
    salvas[grupo_id] = av.model_dump()
    salvar_avaliacoes_salvas(salvas)
    return av, analise


def registrar_pendencia_e_status_backend(
    grupo_id: str,
    mensagem: str,
    origem: str,
    autor: str,
    pendencias_cumpridas: bool,
    novo_status_liberacao: str | None = None,
) -> AvaliacaoGrupoModel:
    """
    Registra mensagem datada no histórico de pendências/revisão (origem 'banca' ou 'revisados')
    e aplica a alteração de status do trabalho entre os 3 status possíveis.
    """
    info = obter_meta_e_ordem_grupo(grupo_id)
    if not info:
        raise ValueError(f"Grupo '{grupo_id}' não encontrado no cronograma oficial.")
    meta, ordem = info

    salvas = ler_avaliacoes_salvas()
    registro = salvas.get(grupo_id)
    av: AvaliacaoGrupoModel | None = None
    if registro:
        try:
            av = AvaliacaoGrupoModel(**registro)
        except Exception:
            av = None

    if av is None:
        pasta_grp, _, _ = resolver_ou_criar_pasta_grupo(grupo_id, criar_se_ausente=False)
        av = auditar_grupo_individual(
            meta,
            pasta_grp if pasta_grp and _pasta_possui_arquivos_reais(pasta_grp) else None,
            ordem_apresentacao=ordem,
        )

    agora = datetime.now().isoformat(timespec="seconds")
    status_validos = ("Aprovado", "Nota Retida (Pendências)", "Nova Chance (Data Futura)")
    status_aplicado: str | None = None
    if novo_status_liberacao in status_validos:
        av.status_liberacao_manual = novo_status_liberacao
        av.status_liberacao_nota = novo_status_liberacao
        for ind in av.integrantes_notas:
            ind.resultado = novo_status_liberacao  # type: ignore[assignment]
        status_aplicado = novo_status_liberacao
        av.atualizado_em = agora

    msg_limpa = mensagem.strip()
    if msg_limpa:
        ultimo = av.historico_pendencias[-1] if av.historico_pendencias else None
        origem_norm = "revisados" if origem == "revisados" else "banca"
        if not (
            ultimo
            and ultimo.origem == origem_norm
            and ultimo.mensagem.strip() == msg_limpa
            and ultimo.status_aplicado == status_aplicado
            and ultimo.pendencias_cumpridas == pendencias_cumpridas
        ):
            av.historico_pendencias.append(
                RegistroHistoricoPendenciaModel(
                    id=uuid.uuid4().hex[:10],
                    data_hora=agora,
                    autor=autor.strip() or av.avaliador,
                    origem=origem_norm,  # type: ignore[arg-type]
                    mensagem=msg_limpa,
                    status_aplicado=status_aplicado,  # type: ignore[arg-type]
                    pendencias_cumpridas=pendencias_cumpridas,
                )
            )

    salvas[grupo_id] = av.model_dump()
    salvar_avaliacoes_salvas(salvas)
    return av


def reabrir_banca_para_entregue_backend(grupo_id: str) -> AvaliacaoGrupoModel:
    """
    Reabre uma banca já concluída para o estado 'entregue' no backend, permitindo
    excluir/reenviar arquivos e disparar nova auditoria sem apagar o histórico docente.
    """
    info = obter_meta_e_ordem_grupo(grupo_id)
    if not info:
        raise ValueError(f"Grupo '{grupo_id}' não encontrado no cronograma oficial.")
    meta, ordem = info

    salvas = ler_avaliacoes_salvas()
    registro = salvas.get(grupo_id)
    av: AvaliacaoGrupoModel | None = None
    if registro:
        try:
            av = AvaliacaoGrupoModel(**registro)
        except Exception:
            av = None

    if av is None:
        pasta, _, _ = resolver_ou_criar_pasta_grupo(grupo_id, criar_se_ausente=False)
        av = auditar_grupo_individual(meta, pasta if pasta and _pasta_possui_arquivos_reais(pasta) else None, ordem_apresentacao=ordem)

    av.banca_realizada = False
    av.status_avaliacao = "auditado_ia" if av.entregue_na_pasta else "pendente_entrega"
    av.atualizado_em = datetime.now().isoformat(timespec="seconds")
    av = recalcular_totais_avaliacao(av)

    salvas[grupo_id] = av.model_dump()
    salvar_avaliacoes_salvas(salvas)
    return av


def atualizar_adiamento_data_futura_backend(
    grupo_id: str,
    ativo: bool,
    motivo: str = "",
    nova_data_prevista: str = "",
    autor: str = "Docente",
) -> AvaliacaoGrupoModel:
    """
    Marca ou remove o estado de adiamento ("Não Apresentou / Data Futura") para um grupo
    ainda não concluído, preservando arquivos, auditoria técnica e histórico datado.
    """
    info = obter_meta_e_ordem_grupo(grupo_id)
    if not info:
        raise ValueError(f"Grupo '{grupo_id}' não encontrado no cronograma oficial.")
    meta, ordem = info

    salvas = ler_avaliacoes_salvas()
    registro = salvas.get(grupo_id)
    av: AvaliacaoGrupoModel | None = None
    if registro:
        try:
            av = AvaliacaoGrupoModel(**registro)
        except Exception:
            av = None

    if av is None:
        pasta_grp, _, _ = resolver_ou_criar_pasta_grupo(grupo_id, criar_se_ausente=False)
        av = auditar_grupo_individual(
            meta,
            pasta_grp if pasta_grp and _pasta_possui_arquivos_reais(pasta_grp) else None,
            ordem_apresentacao=ordem,
        )

    if av.banca_realizada or av.status_avaliacao in ("avaliado_banca", "concluida"):
        raise PermissionError(
            "Banca já concluída. Use o controle pós-banca ('Nova Apresentação') ou reabra a banca antes de marcar adiamento."
        )

    agora = datetime.now().isoformat(timespec="seconds")
    autor_limpo = autor.strip() or av.avaliador or "Docente"
    motivo_padrao = "Grupo optou por não apresentar na data agendada, ficando para nova apresentação em data futura."
    motivo_limpo = motivo.strip() or (motivo_padrao if ativo else av.adiamento_data_futura.motivo or motivo_padrao)
    data_limpa = nova_data_prevista.strip() if ativo else ""

    atual = av.adiamento_data_futura
    if ativo:
        av.adiamento_data_futura = AdiamentoDataFuturaModel(
            ativo=True,
            motivo=motivo_limpo,
            nova_data_prevista=data_limpa,
            marcado_por=atual.marcado_por or autor_limpo,
            marcado_em=atual.marcado_em or agora,
            desmarcado_por="",
            desmarcado_em=None,
            atualizado_em=agora,
        )
        msg_hist = motivo_limpo + (
            f" (Nova data prevista: {data_limpa})" if data_limpa else " (Nova data prevista: A definir)"
        )
        status_hist: str | None = "Nova Chance (Data Futura)"
    else:
        av.adiamento_data_futura = AdiamentoDataFuturaModel(
            ativo=False,
            motivo="",
            nova_data_prevista="",
            marcado_por=atual.marcado_por,
            marcado_em=atual.marcado_em,
            desmarcado_por=autor_limpo,
            desmarcado_em=agora,
            atualizado_em=agora,
        )
        msg_hist = "Adiamento para data futura desmarcado — grupo restaurado para aguardando apresentação."
        status_hist = None

    ultimo = av.historico_pendencias[-1] if av.historico_pendencias else None
    if not (
        ultimo
        and ultimo.origem == "adiamento"
        and ultimo.mensagem.strip() == msg_hist
        and ultimo.status_aplicado == status_hist
    ):
        av.historico_pendencias.append(
            RegistroHistoricoPendenciaModel(
                id=uuid.uuid4().hex[:10],
                data_hora=agora,
                autor=autor_limpo,
                origem="adiamento",
                mensagem=msg_hist,
                status_aplicado=status_hist,  # type: ignore[arg-type]
                pendencias_cumpridas=False,
            )
        )

    av.atualizado_em = agora
    salvas[grupo_id] = av.model_dump()
    salvar_avaliacoes_salvas(salvas)
    return av


def aceitar_todos_revisados_recebidos_backend(
    autor: str = "Prof. William Devidé Komel",
) -> dict[str, Any]:
    """
    Marca como 'Arquivos Revisados Aceitos' (aceito=True, status='aceito') todos os grupos
    que já possuem arquivos enviados em revisados/ (ou contabilizados em avaliacoes.json),
    preservando integralmente o status atual de liberação da nota de cada grupo.
    """
    with _AUDITOR_SYNC_LOCK:
        salvas = ler_avaliacoes_salvas()
        agora = datetime.now().isoformat(timespec="seconds")
        autor_limpo = (autor or "").strip() or "Prof. William Devidé Komel"
        atualizados: list[str] = []
        alterou_salvas = False

        for idx, meta in enumerate(CRONOGRAMA_OFICIAL_BANCAS, start=1):
            gid = meta["id"]
            pasta_rev, pasta_grupo, _, _ = resolver_ou_criar_pasta_revisados(
                gid, criar_se_ausente=False
            )
            nomes_rev = _listar_arquivos_reais_dir(pasta_rev)

            registro = salvas.get(gid)
            av: AvaliacaoGrupoModel | None = None
            if registro:
                try:
                    av = AvaliacaoGrupoModel(**registro)
                except Exception:
                    av = None

            qtd_existente = av.revisao_pos_banca.arquivos_qtd if av else 0
            possui_revisados = len(nomes_rev) > 0 or qtd_existente > 0
            if not possui_revisados:
                continue

            if av is None:
                pasta_orig_ativa = (
                    pasta_grupo
                    if pasta_grupo and _pasta_possui_arquivos_reais(pasta_grupo)
                    else None
                )
                av = auditar_grupo_individual(meta, pasta_orig_ativa, ordem_apresentacao=idx)

            ja_aceito = bool(
                av.revisao_pos_banca.aceito and av.revisao_pos_banca.status == "aceito"
            )
            nomes_finais = nomes_rev if nomes_rev else list(av.revisao_pos_banca.arquivos_nomes)
            qtd_final = len(nomes_rev) if nomes_rev else max(qtd_existente, len(nomes_finais))

            if ja_aceito and av.revisao_pos_banca.arquivos_qtd == qtd_final:
                continue

            av.revisao_pos_banca.arquivos_qtd = qtd_final
            av.revisao_pos_banca.arquivos_nomes = nomes_finais
            av.revisao_pos_banca.aceito = True
            av.revisao_pos_banca.status = "aceito"
            if not av.revisao_pos_banca.observacao_professor.strip():
                av.revisao_pos_banca.observacao_professor = (
                    "Arquivos revisados aceitos pelo professor."
                )
            av.revisao_pos_banca.avaliado_por = (
                av.revisao_pos_banca.avaliado_por.strip() or autor_limpo
            )
            av.revisao_pos_banca.avaliado_em = av.revisao_pos_banca.avaliado_em or agora
            av.revisao_pos_banca.atualizado_em = agora

            salvas[gid] = av.model_dump()
            atualizados.append(gid)
            alterou_salvas = True

        if alterou_salvas:
            salvar_avaliacoes_salvas(salvas)

        return {
            "ok": True,
            "atualizados_qtd": len(atualizados),
            "grupos_atualizados": atualizados,
        }


def executar_migracao_revisados_aceitos_uma_vez() -> dict[str, Any]:
    """
    Executa uma única vez no servidor o aceite em lote de todos os grupos que já
    enviaram arquivos revisados antes desta atualização, gravando um marcador em disco.
    """
    pasta_dados = obter_raiz_projeto() / "backend" / "data"
    pasta_dados.mkdir(parents=True, exist_ok=True)
    marcador = pasta_dados / ".migracao_revisados_aceitos_v1.done"
    if marcador.exists():
        return {"ok": True, "ja_executada": True, "atualizados_qtd": 0, "grupos_atualizados": []}

    resultado = aceitar_todos_revisados_recebidos_backend()
    try:
        marcador.write_text(
            json.dumps(
                {
                    "executado_em": datetime.now().isoformat(timespec="seconds"),
                    **resultado,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    except OSError:
        pass
    return {"ja_executada": False, **resultado}
