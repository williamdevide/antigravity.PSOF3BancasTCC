"""
Testes automatizados do Backend e Motor de Auditoria de Bancas TCC (PSOF3 — SENAI Ourinhos).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fastapi.testclient import TestClient

from backend.app.main import app


client = TestClient(app)


def test_health_check():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_listar_agentes_e_regras():
    r_ag = client.get("/api/agents")
    assert r_ag.status_code == 200
    agentes = r_ag.json()["agentes"]
    assert len(agentes) == 1
    assert agentes[0]["id"] == "avaliador-bancas-tcc"
    assert agentes[0]["total_bancas_cronograma"] == 25
    assert agentes[0]["grupos_entregues_qtd"] >= 3

    r_reg = client.get("/api/regras")
    assert r_reg.status_code == 200
    dados_reg = r_reg.json()
    assert len(dados_reg["documentos_regras"]) == 4
    assert len(dados_reg["rubricas_msep"]) == 18
    assert len(dados_reg["cronograma_oficial"]) == 25


def test_auditoria_dos_3_grupos_entregues():
    r_bancas = client.get("/api/bancas")
    assert r_bancas.status_code == 200
    payload = r_bancas.json()
    assert payload["total"] == 25
    assert payload["entregues"] >= 3

    mapa = {b["id"]: b for b in payload["bancas"]}

    # 1. Banca 01 - Grupo 08 - OrganizAI
    g08 = mapa["I2DEV-B_Grupo08"]
    assert g08["entregue_na_pasta"] is True
    assert g08["ordem_apresentacao"] >= 1
    assert g08["data_banca_iso"] == "2026-11-16"
    assert g08["auditoria_tecnica"]["sql_tabelas_qtd"] == 3
    assert g08["auditoria_tecnica"]["tabelas_sql_presentes_online_qtd"] == 3
    assert g08["auditoria_tecnica"]["tabelas_ciclo_completo_qtd"] == 3
    assert "temaEscuro" in g08["auditoria_tecnica"]["chaves_localstorage_permitidas_ui"]
    assert "ocultarValores" in g08["auditoria_tecnica"]["chaves_localstorage_permitidas_ui"]
    assert "boletos" in g08["auditoria_tecnica"]["chaves_localstorage_negocio"]
    assert g08["auditoria_tecnica"]["sql_total_registros_inseridos"] == 0
    assert g08["auditoria_tecnica"]["sql_atende_min_20_por_tabela"] is False
    assert g08["auditoria_tecnica"]["usa_localstorage_indevido"] is True
    assert g08["auditoria_tecnica"]["inviabiliza_finalizacao_persistencia"] is True
    assert g08["status_liberacao_nota"] == "Nota Retida (Pendências)"
    assert len(g08["parecer_estruturado"]) >= 5

    # Verificar que 3.1 e 3.2 iniciam como Pendente (0.0)
    rub_g08 = {r["codigo"]: r for r in g08["rubricas"]}
    assert rub_g08["3.1"]["nivel"] == "Pendente"
    assert rub_g08["3.1"]["nota"] == 0.0
    assert rub_g08["3.2"]["nivel"] == "Pendente"
    assert rub_g08["3.2"]["nota"] == 0.0

    # Verificar notas oficiais do Pilar 4 carregadas do PDF para OrganizAI
    notas_ind_g08 = {i["nome"]: i for i in g08["integrantes_notas"]}
    assert notas_ind_g08["Leonardo"]["nota_4_1_sprints"] == 6.4
    assert notas_ind_g08["Leonardo"]["nota_4_2_participacao"] == 6.6
    assert notas_ind_g08["João Sergio"]["nota_4_1_sprints"] == 1.6
    assert notas_ind_g08["João Sergio"]["nivel_4_1"] == "Insuficiente"

    # 2. Banca 02 - Grupo 03 - Guardião Animal
    g03 = mapa["I2DEV-B_Grupo03"]
    assert g03["entregue_na_pasta"] is True
    assert g03["auditoria_tecnica"]["sql_tabelas_qtd"] == 12
    assert g03["auditoria_tecnica"]["tabelas_sql_presentes_online_qtd"] == 11
    assert g03["auditoria_tecnica"]["tabelas_sql_gravadas_pelo_codigo_qtd"] == 5
    assert g03["auditoria_tecnica"]["tabelas_sql_consumidas_pelo_codigo_qtd"] == 0
    assert g03["auditoria_tecnica"]["usa_arquivos_json_locais_no_servidor"] is True
    assert g03["auditoria_tecnica"]["sql_total_registros_inseridos"] == 0
    assert g03["auditoria_tecnica"]["sql_atende_min_20_por_tabela"] is False
    assert g03["auditoria_tecnica"]["inviabiliza_finalizacao_persistencia"] is True
    assert "Supabase" in g03["auditoria_tecnica"]["banco_provedor_nuvem"]
    assert g03["status_liberacao_nota"] == "Nota Retida (Pendências)"

    # 3. Banca 03 - Grupo 05 - Risk Zero
    g05 = mapa["I2DEV-B_Grupo05"]
    assert g05["entregue_na_pasta"] is True
    assert g05["auditoria_tecnica"]["sql_tabelas_qtd"] == 8
    assert g05["auditoria_tecnica"]["tabelas_ciclo_completo_qtd"] == 6
    assert "rz_welcome_dismissed" in g05["auditoria_tecnica"]["chaves_localstorage_permitidas_ui"]
    assert g05["auditoria_tecnica"]["sql_total_registros_inseridos"] == 176
    assert g05["auditoria_tecnica"]["sql_atende_min_20_por_tabela"] is True
    assert "github.com" in g05["auditoria_tecnica"]["github_url"]
    assert "Firebase" in g05["auditoria_tecnica"]["banco_provedor_nuvem"]
    assert g05["status_liberacao_nota"] == "Nota Retida (Pendências)"
    assert len(g05["perguntas_arguicao"]) >= 3


def test_auditoria_grupos_i2dev_a():
    r_bancas = client.get("/api/bancas")
    assert r_bancas.status_code == 200
    mapa = {b["id"]: b for b in r_bancas.json()["bancas"]}

    # Grupo 05 - LabwareNext (Hospedado na VM Oracle 147.15.2.73)
    g_lab = mapa["I2DEV-A_Grupo05"]
    assert g_lab["entregue_na_pasta"] is True
    assert "LabWare" in g_lab["projeto"] or "Labware" in g_lab["projeto"]
    assert len(g_lab["perguntas_arguicao"]) >= 3
    assert g_lab["auditoria_tecnica"]["hospedado_vm_oracle"] is True
    assert "VM Oracle" in g_lab["auditoria_tecnica"]["deploy_provedor"]
    assert g_lab["auditoria_tecnica"]["deploy_online_ok"] is True
    assert g_lab["auditoria_tecnica"]["sql_tabelas_qtd"] == 8
    assert g_lab["auditoria_tecnica"]["tabelas_sql_presentes_online_qtd"] == 8
    assert g_lab["auditoria_tecnica"]["tabelas_ciclo_completo_qtd"] == 8
    # Validação da Introdução e seções ABNT
    assert g_lab["auditoria_tecnica"]["secoes_abnt_detectadas"]["Introdução & Justificativa"] is True
    assert "Introdução & Justificativa" not in g_lab["auditoria_tecnica"]["secoes_abnt_faltantes"]
    assert len(g_lab["auditoria_tecnica"]["secoes_abnt_faltantes"]) == 0
    assert sum(1 for v in g_lab["auditoria_tecnica"]["secoes_abnt_detectadas"].values() if v) == 14
    rub_lab = {r["codigo"]: r for r in g_lab["rubricas"]}
    assert rub_lab["2.3"]["nota"] >= 9.0
    assert rub_lab["2.4"]["nota"] >= 4.4

    # Grupo 12 - BRIO
    g_brio = mapa["I2DEV-A_Grupo12"]
    assert g_brio["entregue_na_pasta"] is True
    assert g_brio["projeto"] == "BRIO"
    assert "github.com" in g_brio["auditoria_tecnica"]["github_url"]
    assert "brio.site.je" in g_brio["auditoria_tecnica"]["deploy_url"]

    # Grupo 03 - Fitlink
    g_fit = mapa["I2DEV-A_Grupo03"]
    assert g_fit["entregue_na_pasta"] is True
    assert g_fit["projeto"] == "Fitlink"
    assert g_fit["auditoria_tecnica"]["sql_tabelas_qtd"] == 11
    assert g_fit["auditoria_tecnica"]["sql_total_registros_inseridos"] == 403


def test_exportar_relatorios_endpoints():
    r_ficha = client.post("/api/bancas/I2DEV-A_Grupo05/exportar/ficha-pdf")
    assert r_ficha.status_code == 200
    dados_ficha = r_ficha.json()
    assert dados_ficha["arquivo"].endswith(".pdf")
    p_ficha = Path(dados_ficha["caminho"])
    assert p_ficha.exists()
    assert p_ficha.stat().st_size > 5000
    conteudo_ficha = p_ficha.read_bytes()
    assert conteudo_ficha.startswith(b"%PDF-1.")

    # Validar que a Ficha MSEP respeita rigorosamente o limite de 2 páginas
    try:
        import fitz  # PyMuPDF

        doc = fitz.open(str(p_ficha))
        num_paginas = len(doc)
        doc.close()
    except ImportError:
        from pypdf import PdfReader

        num_paginas = len(PdfReader(str(p_ficha)).pages)
    assert num_paginas == 2, f"Ficha MSEP deve ter exatamente 2 páginas, mas tem {num_paginas}"

    # Testar download do arquivo gerado via GET
    r_dl = client.get(dados_ficha["url_download"])
    assert r_dl.status_code == 200
    assert r_dl.content.startswith(b"%PDF-1.")

    r_dossie = client.post("/api/bancas/I2DEV-B_Grupo05/exportar/dossie")
    assert r_dossie.status_code == 200
    dados_dossie = r_dossie.json()
    assert dados_dossie["arquivo_pdf"].endswith(".pdf")
    assert dados_dossie["arquivo_md"].endswith(".md")
    r_dl_pdf = client.get(dados_dossie["url_pdf"])
    assert r_dl_pdf.status_code == 200
    assert r_dl_pdf.content.startswith(b"%PDF-1.")
    assert len(r_dl_pdf.content) > 5000
    r_dl_md = client.get(dados_dossie["url_md"])
    assert r_dl_md.status_code == 200
    assert len(r_dl_md.text) > 500

    r_xlsx = client.post("/api/exportar/consolidado-xlsx?turma=I2DEV-B")
    assert r_xlsx.status_code == 200
    assert r_xlsx.json()["arquivo"].endswith(".xlsx")


def test_protecao_bancas_ja_realizadas_e_escopo_reauditoria():
    from backend.app.tcc_auditor import (
        sincronizar_e_obter_todas_bancas,
        ler_avaliacoes_salvas,
        salvar_avaliacoes_salvas,
    )

    salvas = ler_avaliacoes_salvas()
    gid = "I2DEV-B_Grupo08"
    assert gid in salvas

    # Simular que a banca do Grupo 08 já foi realizada pelos professores avaliadores
    original = dict(salvas[gid])
    salvas[gid]["banca_realizada"] = True
    salvas[gid]["status_avaliacao"] = "avaliado_banca"
    salvas[gid]["parecer_tecnico"] = "PARECER_OFICIAL_BANCA_CONCLUIDA_NAO_SOBRESCREVER"
    salvar_avaliacoes_salvas(salvas)

    logs: list[str] = []
    # Disparar sincronização com executar_auditoria_nos_entregues=True
    resultados = sincronizar_e_obter_todas_bancas(
        executar_auditoria_nos_entregues=True,
        grupo_ids_alvo=[gid],
        log_cb=logs.append,
    )

    mapa = {b.id: b for b in resultados}
    # Grupo 08 deve ter sido preservado sem reanálise da pasta
    assert mapa[gid].banca_realizada is True
    assert mapa[gid].status_avaliacao == "avaliado_banca"
    assert mapa[gid].parecer_tecnico == "PARECER_OFICIAL_BANCA_CONCLUIDA_NAO_SOBRESCREVER"
    assert any("PRESERVADO" in log and "banca já realizada" in log for log in logs)

    # Restaurar avaliação original
    salvas[gid] = original
    salvar_avaliacoes_salvas(salvas)


def test_auditoria_profunda_v2():
    res = client.get("/api/bancas")
    assert res.status_code == 200
    mapa = {g["id"]: g for g in res.json()["bancas"]}

    # 1. Fitlink (I2DEV-A_Grupo03): DOCX somente imagens com fallback PDF + 13/14 capítulos + DER 100%
    g_fit = mapa["I2DEV-A_Grupo03"]
    aud_fit = g_fit["auditoria_tecnica"]
    assert aud_fit["docx_somente_imagens"] is True
    assert len(aud_fit["secoes_abnt_presentes"]) + len(aud_fit["secoes_abnt_faltantes"]) == 14
    assert "Fundamentação Teórica" in aud_fit["secoes_abnt_faltantes"]
    assert aud_fit["sql_correspondencia_der_pct"] == 100.0

    # 2. LabWareNext (I2DEV-A_Grupo05): 14/14 capítulos, checklist ABNT, GitHub funcional, VM Oracle co-host e CRUD separado
    g_lab = mapa["I2DEV-A_Grupo05"]
    aud_lab = g_lab["auditoria_tecnica"]
    assert len(aud_lab["secoes_abnt_presentes"]) == 14
    assert len(aud_lab["secoes_abnt_faltantes"]) == 0
    assert len(aud_lab["checklist_abnt"]) >= 8
    assert aud_lab["github_sistema_funcional"] is True
    assert aud_lab["bd_host_localhost_valido_em_nuvem"] is True
    assert len(aud_lab["tabelas_auditoria_online"]) > 0
    for tab in aud_lab["tabelas_auditoria_online"]:
        assert "codigo_faz_insert" in tab
        assert "codigo_faz_update" in tab
        assert "codigo_faz_select" in tab
        assert "codigo_faz_delete" in tab

    # 3. Guardião Animal (I2DEV-B_Grupo03): fallback PDF de slides + objetividade
    g_guard = mapa["I2DEV-B_Grupo03"]
    aud_guard = g_guard["auditoria_tecnica"]
    assert "PDF" in aud_guard["slides_fonte_texto"].upper()
    assert aud_guard["slides_qtd"] >= 10
    assert aud_guard["slides_objetividade_nivel"] != ""

    # 4. OrganizAI (I2DEV-B_Grupo08): capítulos faltantes explícitos + localStorage indevido
    g_org = mapa["I2DEV-B_Grupo08"]
    aud_org = g_org["auditoria_tecnica"]
    assert "Metodologia" in aud_org["secoes_abnt_faltantes"]
    assert "Backlog & Cronograma Ágil" in aud_org["secoes_abnt_faltantes"]
    assert aud_org["usa_localstorage_indevido"] is True

    # 5. Sem trava paralela automática exclusiva de formatação ABNT quando rubrica 1.1 >= 50%
    for g in mapa.values():
        if not g.get("entregue_na_pasta"):
            continue
        r11 = next((r for r in g.get("rubricas", []) if r.get("codigo") == "1.1"), None)
        if r11 and r11["nota"] >= r11["peso_max"] * 0.5:
            assert not any("Formatação ABNT" in item for item in g.get("itens_insuficientes_grupo", []))


def test_upload_gerenciamento_arquivos_e_reabertura_banca():
    import shutil
    from backend.app.config_manager import ler_avaliacoes_salvas, salvar_avaliacoes_salvas
    from backend.app.tcc_auditor import resolver_ou_criar_pasta_grupo

    gid = "I2DEV-A_Grupo01"  # Grupo do cronograma sem entrega na pasta
    salvas_orig = ler_avaliacoes_salvas()
    registro_orig = dict(salvas_orig[gid]) if gid in salvas_orig else None

    pasta_criada = None
    try:
        # 1. Listagem inicial vazia
        r_ini = client.get(f"/api/bancas/{gid}/arquivos")
        assert r_ini.status_code == 200
        d_ini = r_ini.json()
        assert d_ini["total_arquivos"] == 0
        assert d_ini["entregue_na_pasta"] is False

        # 2. Rejeitar extensão proibida e path traversal
        r_ext = client.post(
            f"/api/bancas/{gid}/arquivos",
            files=[("arquivos", ("malware.exe", b"MZ", "application/octet-stream"))],
        )
        assert r_ext.status_code == 400

        r_trav_up = client.post(
            f"/api/bancas/{gid}/arquivos",
            files=[("arquivos", ("../evil.txt", b"x", "text/plain"))],
        )
        assert r_trav_up.status_code == 400

        r_trav = client.delete(f"/api/bancas/{gid}/arquivos/..%2Flinks.txt")
        assert r_trav.status_code in (400, 404, 405)

        # 3. Enviar dois arquivos válidos (.txt e .sql)
        r_up = client.post(
            f"/api/bancas/{gid}/arquivos",
            files=[
                ("arquivos", ("links.txt", b"GitHub: https://github.com/org/repo\n", "text/plain")),
                (
                    "arquivos",
                    ("CTDS-2026-02-BD-Teste.sql", b"CREATE TABLE usuarios (id INT PRIMARY KEY);", "text/plain"),
                ),
            ],
        )
        assert r_up.status_code == 200
        d_up = r_up.json()
        assert d_up["ok"] is True
        assert sorted(d_up["enviados"]) == ["CTDS-2026-02-BD-Teste.sql", "links.txt"]
        assert d_up["banca"]["entregue_na_pasta"] is True
        assert d_up["banca"]["status_avaliacao"] == "entregue_nao_auditado"

        pasta_criada, _, _ = resolver_ou_criar_pasta_grupo(gid, criar_se_ausente=False)
        assert pasta_criada is not None and pasta_criada.exists()

        # 4. Substituir arquivo existente pelo mesmo nome e validar download
        r_sub = client.post(
            f"/api/bancas/{gid}/arquivos",
            files=[("arquivos", ("links.txt", b"Deploy: https://teste.example.com\n", "text/plain"))],
        )
        assert r_sub.status_code == 200
        assert "links.txt" in r_sub.json()["substituidos"]

        r_dl = client.get(f"/api/bancas/{gid}/arquivos/links.txt")
        assert r_dl.status_code == 200
        assert b"https://teste.example.com" in r_dl.content

        # 5. Simular banca concluída -> bloqueia upload e exclusão (409), libera download (200) e permite reabertura
        salvas_tmp = ler_avaliacoes_salvas()
        salvas_tmp[gid]["banca_realizada"] = True
        salvas_tmp[gid]["status_avaliacao"] = "avaliado_banca"
        salvar_avaliacoes_salvas(salvas_tmp)

        r_blk_up = client.post(
            f"/api/bancas/{gid}/arquivos",
            files=[("arquivos", ("links.txt", b"bloqueado", "text/plain"))],
        )
        assert r_blk_up.status_code == 409

        r_blk_del = client.delete(f"/api/bancas/{gid}/arquivos/links.txt")
        assert r_blk_del.status_code == 409

        r_dl_concluida = client.get(f"/api/bancas/{gid}/arquivos/links.txt")
        assert r_dl_concluida.status_code == 200

        # 6. Reabrir banca (voltar para entregue) -> desbloqueia exclusão e upload
        r_reabrir = client.post(f"/api/bancas/{gid}/reabrir")
        assert r_reabrir.status_code == 200
        assert r_reabrir.json()["banca"]["banca_realizada"] is False
        assert r_reabrir.json()["banca"]["status_avaliacao"] == "auditado_ia"

        # 7. Excluir arquivo individual
        r_del_one = client.delete(f"/api/bancas/{gid}/arquivos/links.txt")
        assert r_del_one.status_code == 200
        assert r_del_one.json()["pasta_vazia"] is False
        assert len(r_del_one.json()["arquivos"]) == 1

        # 8. Excluir todos os arquivos -> remove pasta vazia e retorna para pendente_entrega
        r_del_all = client.delete(f"/api/bancas/{gid}/arquivos")
        assert r_del_all.status_code == 200
        d_all = r_del_all.json()
        assert d_all["removidos_qtd"] == 1
        assert d_all["banca"]["entregue_na_pasta"] is False
        assert d_all["banca"]["status_avaliacao"] == "pendente_entrega"
        assert not pasta_criada.exists()
    finally:
        if pasta_criada and pasta_criada.exists():
            shutil.rmtree(pasta_criada, ignore_errors=True)
        salvas_rest = ler_avaliacoes_salvas()
        if registro_orig is not None:
            salvas_rest[gid] = registro_orig
        else:
            salvas_rest.pop(gid, None)
        salvar_avaliacoes_salvas(salvas_rest)


def test_arquivos_revisados_pos_banca_e_aceite_status():
    import shutil
    from backend.app.config_manager import ler_avaliacoes_salvas, salvar_avaliacoes_salvas
    from backend.app.tcc_auditor import resolver_ou_criar_pasta_grupo

    gid = "I2DEV-A_Grupo01"
    salvas_orig = ler_avaliacoes_salvas()
    registro_orig = dict(salvas_orig[gid]) if gid in salvas_orig else None
    pasta_criada = None

    try:
        # 1. Criar entrega original e concluir a banca no status Nota Retida
        r_orig = client.post(
            f"/api/bancas/{gid}/arquivos",
            files=[("arquivos", ("links.txt", b"CONTEUDO_ORIGINAL_BANCA", "text/plain"))],
        )
        assert r_orig.status_code == 200
        pasta_criada, _, _ = resolver_ou_criar_pasta_grupo(gid, criar_se_ausente=False)
        assert pasta_criada is not None

        salvas_tmp = ler_avaliacoes_salvas()
        salvas_tmp[gid]["banca_realizada"] = True
        salvas_tmp[gid]["status_avaliacao"] = "avaliado_banca"
        salvas_tmp[gid]["media_nota_final_grupo"] = 72.5
        salvas_tmp[gid]["status_liberacao_nota"] = "Nota Retida (Pendências)"
        salvar_avaliacoes_salvas(salvas_tmp)

        # 2. Enviar arquivos corrigidos com o mesmo nome -> salva em revisados/ SEM sobrescrever o original
        r_rev_up = client.post(
            f"/api/bancas/{gid}/revisados",
            files=[
                ("arquivos", ("links.txt", b"CONTEUDO_REVISADO_POS_BANCA", "text/plain")),
                ("arquivos", ("CTDS-2026-02-BD-Corrigido.sql", b"CREATE TABLE x (id INT PRIMARY KEY);", "text/plain")),
            ],
        )
        assert r_rev_up.status_code == 200
        d_rev = r_rev_up.json()
        assert d_rev["revisao_pos_banca"]["arquivos_qtd"] == 2
        assert d_rev["revisao_pos_banca"]["status"] == "aguardando_validacao"
        assert d_rev["revisao_pos_banca"]["aceito"] is False

        # Garantir que o arquivo original foi 100% preservado e que revisados/ existe isolado
        assert (pasta_criada / "links.txt").read_bytes() == b"CONTEUDO_ORIGINAL_BANCA"
        assert (pasta_criada / "revisados" / "links.txt").read_bytes() == b"CONTEUDO_REVISADO_POS_BANCA"

        # Download de arquivo revisado
        r_rev_dl = client.get(f"/api/bancas/{gid}/revisados/links.txt")
        assert r_rev_dl.status_code == 200
        assert r_rev_dl.content == b"CONTEUDO_REVISADO_POS_BANCA"

        # 3. Professor indica que precisa de novos ajustes (aceito=False) -> não altera status do trabalho
        r_recusa = client.post(
            f"/api/bancas/{gid}/revisados/avaliar",
            json={
                "aceito": False,
                "observacao_professor": "Faltou ajustar chave estrangeira.",
                "avaliador": "Prof. William",
                "novo_status_liberacao": None,
            },
        )
        assert r_recusa.status_code == 200
        assert r_recusa.json()["revisao_pos_banca"]["status"] == "ajustes_pendentes"
        assert r_recusa.json()["banca"]["status_liberacao_nota"] == "Nota Retida (Pendências)"

        # 4. Professor aceita arquivos revisados e altera status para Aprovado (mantendo notas numéricas)
        r_aceite = client.post(
            f"/api/bancas/{gid}/revisados/avaliar",
            json={
                "aceito": True,
                "observacao_professor": "Correções validadas.",
                "avaliador": "Prof. William",
                "novo_status_liberacao": "Aprovado",
            },
        )
        assert r_aceite.status_code == 200
        d_ac = r_aceite.json()
        assert d_ac["revisao_pos_banca"]["aceito"] is True
        assert d_ac["revisao_pos_banca"]["status"] == "aceito"
        assert d_ac["banca"]["status_liberacao_nota"] == "Aprovado"
        assert d_ac["banca"]["media_nota_final_grupo"] == 72.5
        assert all(i["resultado"] == "Aprovado" for i in d_ac["banca"]["integrantes_notas"])

        # 5. Permite alternar para qualquer um dos 3 status (ex.: Nova Chance)
        r_nova = client.post(
            f"/api/bancas/{gid}/revisados/avaliar",
            json={
                "aceito": True,
                "observacao_professor": "Necessária nova apresentação.",
                "avaliador": "Prof. William",
                "novo_status_liberacao": "Nova Chance (Data Futura)",
            },
        )
        assert r_nova.status_code == 200
        assert r_nova.json()["banca"]["status_liberacao_nota"] == "Nova Chance (Data Futura)"

        # Garantir persistência após GET /api/bancas (recalcular_totais_avaliacao respeita status manual)
        r_get = client.get(f"/api/bancas/{gid}")
        assert r_get.status_code == 200
        assert r_get.json()["status_liberacao_nota"] == "Nova Chance (Data Futura)"
        assert r_get.json()["revisao_pos_banca"]["arquivos_qtd"] == 2

        # 6. Excluir arquivos revisados não afeta o arquivo original
        r_del1 = client.delete(f"/api/bancas/{gid}/revisados/links.txt")
        assert r_del1.status_code == 200
        assert r_del1.json()["revisao_pos_banca"]["arquivos_qtd"] == 1
        r_del2 = client.delete(f"/api/bancas/{gid}/revisados/CTDS-2026-02-BD-Corrigido.sql")
        assert r_del2.status_code == 200
        assert r_del2.json()["revisao_pos_banca"]["status"] == "sem_revisao"
        assert not (pasta_criada / "revisados").exists()
        assert (pasta_criada / "links.txt").read_bytes() == b"CONTEUDO_ORIGINAL_BANCA"
    finally:
        if pasta_criada and pasta_criada.exists():
            shutil.rmtree(pasta_criada, ignore_errors=True)
        salvas_rest = ler_avaliacoes_salvas()
        if registro_orig is not None:
            salvas_rest[gid] = registro_orig
        else:
            salvas_rest.pop(gid, None)
        salvar_avaliacoes_salvas(salvas_rest)


def test_explorador_arquivos_tcc_e_historico_pendencias():
    """Valida endpoints do explorador de arquivos ./tcc e histórico datado de pendências."""
    import io
    import shutil
    import zipfile
    from backend.app.config_manager import ler_avaliacoes_salvas, salvar_avaliacoes_salvas
    from backend.app.tcc_auditor import resolver_ou_criar_pasta_grupo

    bancas = client.get("/api/bancas").json()["bancas"]
    grupo = next(b for b in bancas if not b.get("entregue_na_pasta") and not b.get("banca_realizada"))
    gid = grupo["id"]
    salvas_orig = ler_avaliacoes_salvas()
    registro_orig = salvas_orig.get(gid)
    pasta_criada = None

    try:
        # Prepara arquivos de teste (txt e zip) na pasta do grupo
        buf_zip = io.BytesIO()
        with zipfile.ZipFile(buf_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("src/app.ts", "export const ok = true;\n")
        buf_zip.seek(0)

        r_up = client.post(
            f"/api/bancas/{gid}/arquivos",
            files=[
                ("arquivos", ("notas_teste.txt", b"Linha 1\nLinha 2\n", "text/plain")),
                ("arquivos", ("projeto.zip", buf_zip.read(), "application/zip")),
            ],
        )
        assert r_up.status_code == 200
        pasta_nome = r_up.json()["pasta_nome"]
        pasta_criada, _, _ = resolver_ou_criar_pasta_grupo(gid, criar_se_ausente=False)
        assert pasta_criada is not None
        caminho_txt_rel = f"{grupo['turma']}/{pasta_nome}/notas_teste.txt"
        caminho_zip_rel = f"{grupo['turma']}/{pasta_nome}/projeto.zip"

        # 1. Árvore de diretórios inclui pasta da turma, grupo e arquivos enviados
        r_tree = client.get("/api/arquivos/arvore")
        assert r_tree.status_code == 200
        tree = r_tree.json()
        assert tree["raiz_nome"]
        assert tree["total_arquivos"] >= 2

        # 2. Visualizar arquivo texto
        r_prev_txt = client.get("/api/arquivos/visualizar", params={"caminho": caminho_txt_rel})
        assert r_prev_txt.status_code == 200
        d_txt = r_prev_txt.json()
        assert d_txt["modo"] == "texto"
        assert "Linha 1" in d_txt["conteudo_texto"]

        # 3. Visualizar listagem ZIP e depois arquivo interno do ZIP
        r_prev_zip = client.get("/api/arquivos/visualizar", params={"caminho": caminho_zip_rel})
        assert r_prev_zip.status_code == 200
        d_zip = r_prev_zip.json()
        assert d_zip["modo"] == "zip"
        assert any(e["caminho"] == "src/app.ts" for e in d_zip["entradas_zip"])

        r_prev_zip_in = client.get(
            "/api/arquivos/visualizar",
            params={"caminho": caminho_zip_rel, "entrada_zip": "src/app.ts"},
        )
        assert r_prev_zip_in.status_code == 200
        d_zip_in = r_prev_zip_in.json()
        assert d_zip_in["modo"] == "texto"
        assert d_zip_in["subtipo"] == "ZIP :: src/app.ts"
        assert "export const ok = true" in d_zip_in["conteudo_texto"]

        # 4. Raw inline streaming, download attachment e bloqueio de path traversal (400)
        r_raw = client.get("/api/arquivos/raw", params={"caminho": caminho_txt_rel})
        assert r_raw.status_code == 200
        assert "inline" in r_raw.headers.get("content-disposition", "")

        r_raw_dl = client.get(
            "/api/arquivos/raw",
            params={"caminho": caminho_txt_rel, "download": "true"},
        )
        assert r_raw_dl.status_code == 200
        assert "attachment" in r_raw_dl.headers.get("content-disposition", "")

        r_trav = client.get("/api/arquivos/visualizar", params={"caminho": "../../.env"})
        assert r_trav.status_code == 400

        # 5. Bloqueio de exclusão em arquivos protegidos de regras (403)
        r_regras_tree = [n for n in tree["filhos"] if n["nome"] == "regras"]
        if r_regras_tree and r_regras_tree[0]["filhos"]:
            regra_arq = r_regras_tree[0]["filhos"][0]["caminho_relativo"]
            r_del_prot = client.delete("/api/arquivos", params={"caminho": regra_arq})
            assert r_del_prot.status_code == 403

        # 6. Histórico cronológico datado em /pendencias (banca + revisados)
        r_p1 = client.post(
            f"/api/bancas/{gid}/pendencias",
            json={
                "mensagem": "Remover uso de localStorage nos agendamentos.",
                "origem": "banca",
                "autor": "Prof. William",
                "possui_pendencias": True,
                "pendencias_cumpridas": False,
                "novo_status_liberacao": "Nota Retida (Pendências)",
            },
        )
        assert r_p1.status_code == 200
        r_p2 = client.post(
            f"/api/bancas/{gid}/pendencias",
            json={
                "mensagem": "Arquivos revisados aceitos e banco online validado.",
                "origem": "revisados",
                "autor": "Prof. William",
                "possui_pendencias": False,
                "pendencias_cumpridas": True,
                "novo_status_liberacao": "Aprovado",
            },
        )
        assert r_p2.status_code == 200
        hist = r_p2.json()["banca"]["historico_pendencias"]
        assert len(hist) >= 2
        assert hist[-2]["origem"] == "banca"
        assert hist[-1]["origem"] == "revisados"
        assert hist[-1]["data_hora"]
        assert r_p2.json()["banca"]["status_liberacao_nota"] == "Aprovado"

        # 7. Exclusão segura via DELETE /api/arquivos
        r_del_txt = client.delete("/api/arquivos", params={"caminho": caminho_txt_rel})
        assert r_del_txt.status_code == 200
    finally:
        if pasta_criada and pasta_criada.exists():
            shutil.rmtree(pasta_criada, ignore_errors=True)
        salvas_rest = ler_avaliacoes_salvas()
        if registro_orig is not None:
            salvas_rest[gid] = registro_orig
        else:
            salvas_rest.pop(gid, None)
        salvar_avaliacoes_salvas(salvas_rest)


def test_upload_nao_bloqueia_get_bancas_e_auditoria_reporta_progresso_granular():
    """Garante que GET /api/bancas não bloqueia em entrega recém-enviada e que a auditoria emite 8 etapas + níveis MSEP."""
    import shutil
    from backend.app.config_manager import ler_avaliacoes_salvas, salvar_avaliacoes_salvas
    from backend.app.regras_msep import CRONOGRAMA_OFICIAL_BANCAS
    from backend.app.tcc_auditor import auditar_grupo_individual, calcular_nivel_msep, resolver_ou_criar_pasta_grupo

    gid = "I2DEV-A_Grupo01"
    meta = next(m for m in CRONOGRAMA_OFICIAL_BANCAS if m["id"] == gid)
    salvas_orig = ler_avaliacoes_salvas()
    registro_orig = dict(salvas_orig[gid]) if gid in salvas_orig else None
    pasta_criada = None

    try:
        r_up = client.post(
            f"/api/bancas/{gid}/arquivos",
            files=[
                ("arquivos", ("links.txt", b"GitHub: https://github.com/exemplo/repo\n", "text/plain")),
                ("arquivos", ("CTDS-2026-02-BD-Teste.sql", b"CREATE TABLE usuarios (id INT PRIMARY KEY);", "text/plain")),
            ],
        )
        assert r_up.status_code == 200
        pasta_criada, _, _ = resolver_ou_criar_pasta_grupo(gid, criar_se_ausente=False)
        assert pasta_criada is not None

        # GET /api/bancas deve preservar 'entregue_nao_auditado' sem disparar auditoria síncrona bloqueante
        r_list = client.get("/api/bancas")
        assert r_list.status_code == 200
        b_item = next(b for b in r_list.json()["bancas"] if b["id"] == gid)
        assert b_item["status_avaliacao"] == "entregue_nao_auditado"
        assert b_item["entregue_na_pasta"] is True

        # Auditoria reporta exatamente 8 sub-etapas granulares e preenche níveis MSEP em todas as parciais
        etapas_registradas: list[tuple[int, int, str]] = []
        av = auditar_grupo_individual(
            meta,
            pasta_criada,
            ordem_apresentacao=1,
            step_cb=lambda passo, total, msg: etapas_registradas.append((passo, total, msg)),
        )
        assert len(etapas_registradas) == 8
        assert [e[0] for e in etapas_registradas] == [1, 2, 3, 4, 5, 6, 7, 8]
        assert all(e[1] == 8 and bool(e[2]) for e in etapas_registradas)
        assert av.p1_total > 0 or av.p2_total > 0
        for rub in av.rubricas:
            if rub.codigo in ("3.1", "3.2"):
                continue
            assert rub.nivel in ("Avançado", "Pleno", "Insuficiente")
            assert rub.nivel == calcular_nivel_msep(rub.nota, rub.peso_max)
            assert rub.nivel_sugerido_ia == rub.nivel
    finally:
        if pasta_criada and pasta_criada.exists():
            shutil.rmtree(pasta_criada, ignore_errors=True)
        salvas_rest = ler_avaliacoes_salvas()
        if registro_orig is not None:
            salvas_rest[gid] = registro_orig
        else:
            salvas_rest.pop(gid, None)
        salvar_avaliacoes_salvas(salvas_rest)


def test_calibragem_rubrica_2_3_e_persistencia_fora_bd(tmp_path, monkeypatch):
    import zipfile
    import httpx
    from backend.app.models import AuditoriaTecnicaDetalhada
    from backend.app.report_generator import gerar_html_dossie_analitico, gerar_markdown_dossie_analitico
    from backend.app.tcc_auditor import (
        _analisar_arquivo_zip,
        _analisar_script_sql,
        _calcular_rubricas_deterministicas,
        auditar_grupo_individual,
    )

    # 1. Cenário ECOA-like: auth.users no .sql, 0 INSERTs, Supabase HTTP 200 e 206, localStorage espelhando tabelas e auth.updateUser
    pasta_ecoa = tmp_path / "Banca05-Grupo09-ECOA"
    pasta_ecoa.mkdir(parents=True)
    (pasta_ecoa / "links.txt").write_text(
        "GitHub: https://github.com/ecoa/ecoa\nDeploy: https://ecoa-app.vercel.app\n",
        encoding="utf-8",
    )
    sql_ecoa = pasta_ecoa / "CTDS-2026-02-BD-ECOA.sql"
    sql_ecoa.write_text(
        """
        CREATE TABLE IF NOT EXISTS auth.users (id uuid PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS public.assinatura (id serial PRIMARY KEY, status text);
        CREATE TABLE IF NOT EXISTS public.meta (id serial PRIMARY KEY, titulo text);
        CREATE TABLE IF NOT EXISTS public.aporte_meta (id serial PRIMARY KEY, meta_id int REFERENCES meta(id), valor numeric);
        CREATE TABLE IF NOT EXISTS public.humor_financeiro (id serial PRIMARY KEY, humor text);
        CREATE INDEX idx_meta_titulo ON public.meta(titulo);
        """,
        encoding="utf-8",
    )
    zip_ecoa = pasta_ecoa / "CTDS-2026-02-Sistema-ECOA.zip"
    with zipfile.ZipFile(zip_ecoa, "w") as zf:
        zf.writestr("ecoa/package.json", '{"dependencies": {"@supabase/supabase-js": "^2.45.0", "@ionic/angular": "^8.0.0"}}')
        zf.writestr("ecoa/README.md", "# ECOA\nSistema financeiro integrado ao Supabase.\n" + ("detalhes " * 80))
        zf.writestr(
            "ecoa/src/environments/environment.ts",
            "export const environment = { supabaseUrl: 'https://ecoaprod.supabase.co', supabaseKey: 'sb_publishable_abcdefghijklmnopqrstuvwxyz1234' };",
        )
        zf.writestr(
            "ecoa/src/app/services/plano.service.ts",
            """
            export class PlanoService {
              async sync() {
                await supabase.from('assinatura').select('*');
                await supabase.from('assinatura').insert({ status: 'pro' });
                localStorage.setItem(`ecoa_assinatura_ativa_${user.id}`, JSON.stringify({ status: 'pro' }));
              }
            }
            """,
        )
        zf.writestr(
            "ecoa/src/app/tab4/tab4.page.ts",
            """
            export class Tab4Page {
              async load() {
                await supabase.from('meta').select('*');
                await supabase.from('meta').insert({ titulo: 'Reserva' });
                await supabase.from('aporte_meta').select('*');
                await supabase.from('aporte_meta').insert({ valor: 100 });
                localStorage.setItem(`metas_${userId}`, '[]');
                localStorage.setItem(`aportes_${userId}`, '[]');
              }
            }
            """,
        )
        zf.writestr(
            "ecoa/src/app/tab1/tab1.page.ts",
            """
            export class Tab1Page {
              async registrarHumor(user: any) {
                localStorage.setItem(`humor_${user.id}`, 'feliz');
                await this.supabaseService.client.auth.updateUser({ data: { humor: 'feliz' } });
              }
            }
            """,
        )

    class _FakeHttpResponse:
        def __init__(self, status_code: int, text: str = "[]", headers: dict[str, str] | None = None):
            self.status_code = status_code
            self.text = text
            self.headers = headers or {"Content-Range": "0-0/2"}

    class _FakeHttpxClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url: str, *args, **kwargs):
            if "/rest/v1/meta?" in url:
                return _FakeHttpResponse(206, "[]", {"Content-Range": "0-0/5"})
            if "/rest/v1/" in url:
                return _FakeHttpResponse(200, "[]", {"Content-Range": "*/0"})
            return _FakeHttpResponse(200, "<title>ECOA App</title>")

    monkeypatch.setattr(httpx, "Client", _FakeHttpxClient)

    det_ecoa = AuditoriaTecnicaDetalhada()
    _analisar_script_sql(sql_ecoa, det_ecoa)
    assert det_ecoa.sql_tabelas == ["assinatura", "meta", "aporte_meta", "humor_financeiro"]
    assert "users" not in det_ecoa.sql_tabelas

    _analisar_arquivo_zip(zip_ecoa, det_ecoa)
    assert det_ecoa.tabelas_sql_presentes_online_qtd == 4
    assert det_ecoa.chaves_localstorage_negocio == []
    assert det_ecoa.usa_localstorage_indevido is False
    assert set(det_ecoa.chaves_localstorage_cache_bd) == {
        "ecoa_assinatura_ativa_${user.id}",
        "metas_${userId}",
        "aportes_${userId}",
        "humor_${user.id}",
    }
    assert len(det_ecoa.itens_persistencia_fora_bd) == 4
    assert all(it.classificacao == "cache_espelho_bd" for it in det_ecoa.itens_persistencia_fora_bd)

    det_ecoa.banco_online_ativo_e_apontado = True
    rubs_ecoa = _calcular_rubricas_deterministicas(det_ecoa, 100.0)
    r23_ecoa = next(r for r in rubs_ecoa if r.codigo == "2.3")
    assert r23_ecoa.nivel == "Pleno"
    assert abs(r23_ecoa.nota - 7.9) < 0.01
    ev_joined = "\n".join(r23_ecoa.evidencias)
    assert "-1,50 pt" in ev_joined
    assert "ecoa_assinatura_ativa_${user.id}" in ev_joined
    assert "humor_${user.id}" in ev_joined

    # Validar também Dossiê MD e HTML listando itens persistidos fora do BD
    av_ecoa = auditar_grupo_individual(
        {
            "id": "ECOA_Teste",
            "turma": "I2DEV-B",
            "dia_semana": "Quinta-feira",
            "grupo": "Grupo 09",
            "grupo_num": 9,
            "projeto": "ECOA",
            "tema": "Fintech",
            "data": "21/11/2026",
            "horario": "15:00",
            "integrantes": ["Luiza", "Maria", "Sophia"],
        },
        pasta_ecoa,
        ordem_apresentacao=5,
    )
    r23_real = next(r for r in av_ecoa.rubricas if r.codigo == "2.3")
    assert r23_real.nivel == "Pleno"
    assert abs(r23_real.nota - 7.9) < 0.01
    md_ecoa = gerar_markdown_dossie_analitico(av_ecoa)
    html_ecoa = gerar_html_dossie_analitico(av_ecoa)
    assert "Itens Persistidos Fora do Banco de Dados" in md_ecoa
    assert "ecoa_assinatura_ativa_${user.id}" in md_ecoa
    assert "3.1. Persistência Fora do Banco de Dados" in html_ecoa
    assert "humor_${user.id}" in html_ecoa

    # 2. Cenário Moderado: BD online povoado + 2 chaves secundárias exclusivas fora do BD -> Pleno (>= 5.0)
    det_mod = AuditoriaTecnicaDetalhada(
        sql_tabelas=["usuarios", "pedidos", "produtos", "itens", "pagamentos"],
        sql_tabelas_qtd=5,
        sql_inserts_por_tabela={"usuarios": 20, "pedidos": 20, "produtos": 20, "itens": 20, "pagamentos": 20},
        sql_total_registros_inseridos=100,
        sql_possui_indices=True,
        banco_provedor_nuvem="Supabase (PostgreSQL Cloud)",
        banco_url_detectada="https://mod.supabase.co",
        banco_online_ativo_e_apontado=True,
        tabelas_sql_presentes_online_qtd=5,
        tabelas_sql_consumidas_pelo_codigo_qtd=5,
        tabelas_sql_gravadas_pelo_codigo_qtd=5,
        usa_localstorage_indevido=True,
        chaves_localstorage_negocio=["rascunho_cupom", "historico_calculo"],
        arquivos_localstorage_detectados=["src/cupom.ts"],
    )
    r23_mod = next(r for r in _calcular_rubricas_deterministicas(det_mod, 100.0) if r.codigo == "2.3")
    assert r23_mod.nivel == "Pleno"
    assert 5.0 <= r23_mod.nota < 9.0
    assert "rascunho_cupom" in "\n".join(r23_mod.evidencias)

    # 3. Cenário Severo: JSON local no servidor ou maioria exclusiva sem SELECT -> Insuficiente (< 5.0)
    det_json = AuditoriaTecnicaDetalhada(
        sql_tabelas=["usuarios", "animais"],
        sql_tabelas_qtd=2,
        sql_inserts_por_tabela={"usuarios": 20, "animais": 20},
        sql_total_registros_inseridos=40,
        banco_provedor_nuvem="Supabase (PostgreSQL Cloud)",
        banco_online_ativo_e_apontado=True,
        tabelas_sql_presentes_online_qtd=1,
        usa_localstorage_indevido=True,
        usa_arquivos_json_locais_no_servidor=True,
        arquivos_json_locais_detectados=["api/store.php"],
    )
    r23_json = next(r for r in _calcular_rubricas_deterministicas(det_json, 100.0) if r.codigo == "2.3")
    assert r23_json.nivel == "Insuficiente"
    assert r23_json.nota < 5.0

    det_sem_sel = AuditoriaTecnicaDetalhada(
        sql_tabelas=["a", "b", "c"],
        sql_tabelas_qtd=3,
        sql_inserts_por_tabela={"a": 0, "b": 0, "c": 0},
        sql_total_registros_inseridos=0,
        banco_provedor_nuvem="Supabase (PostgreSQL Cloud)",
        banco_online_ativo_e_apontado=True,
        tabelas_sql_presentes_online_qtd=3,
        tabelas_sql_consumidas_pelo_codigo_qtd=0,
        usa_localstorage_indevido=True,
        chaves_localstorage_negocio=["k1", "k2", "k3", "k4", "k5"],
    )
    r23_sev = next(r for r in _calcular_rubricas_deterministicas(det_sem_sel, 100.0) if r.codigo == "2.3")
    assert r23_sev.nivel == "Insuficiente"
    assert r23_sev.nota < 5.0


def test_adiamento_data_futura_fluxo_completo():
    import shutil
    from backend.app.config_manager import ler_avaliacoes_salvas, salvar_avaliacoes_salvas
    from backend.app.tcc_auditor import resolver_ou_criar_pasta_grupo

    gid = "I2DEV-A_Grupo02"
    salvas_orig = ler_avaliacoes_salvas()
    registro_orig = dict(salvas_orig[gid]) if gid in salvas_orig else None
    pasta_criada = None

    try:
        # 1. Marcar grupo sem arquivos como "Não Apresentou / Data Futura"
        r_mark = client.post(
            f"/api/bancas/{gid}/adiamento-data-futura",
            json={
                "ativo": True,
                "motivo": "",
                "nova_data_prevista": "",
                "autor": "Prof. William",
            },
        )
        assert r_mark.status_code == 200
        d_mark = r_mark.json()
        assert d_mark["ok"] is True
        assert d_mark["adiamento_data_futura"]["ativo"] is True
        assert "não apresentar" in d_mark["adiamento_data_futura"]["motivo"].lower()
        assert d_mark["adiamento_data_futura"]["nova_data_prevista"] == ""
        assert d_mark["banca"]["banca_realizada"] is False
        assert any(h["origem"] == "adiamento" for h in d_mark["banca"]["historico_pendencias"])

        # 2. Editar motivo e nova data prevista
        r_edit = client.post(
            f"/api/bancas/{gid}/adiamento-data-futura",
            json={
                "ativo": True,
                "motivo": "Grupo solicitou apresentação na próxima semana.",
                "nova_data_prevista": "2026-12-03",
                "autor": "Prof. William",
            },
        )
        assert r_edit.status_code == 200
        assert r_edit.json()["adiamento_data_futura"]["nova_data_prevista"] == "2026-12-03"

        # 3. Upload e exclusão de arquivos permanecem liberados e preservam o adiamento
        r_up = client.post(
            f"/api/bancas/{gid}/arquivos",
            files=[("arquivos", ("links.txt", b"GitHub: https://github.com/org/repo\n", "text/plain"))],
        )
        assert r_up.status_code == 200
        pasta_criada, _, _ = resolver_ou_criar_pasta_grupo(gid, criar_se_ausente=False)
        assert r_up.json()["banca"]["adiamento_data_futura"]["ativo"] is True

        r_del = client.delete(f"/api/bancas/{gid}/arquivos")
        assert r_del.status_code == 200
        assert r_del.json()["banca"]["adiamento_data_futura"]["ativo"] is True
        assert r_del.json()["banca"]["adiamento_data_futura"]["nova_data_prevista"] == "2026-12-03"

        # 4. Desmarcar adiamento e restaurar para Aguardando
        r_unmark = client.post(
            f"/api/bancas/{gid}/adiamento-data-futura",
            json={"ativo": False, "motivo": "", "nova_data_prevista": "", "autor": "Prof. William"},
        )
        assert r_unmark.status_code == 200
        assert r_unmark.json()["adiamento_data_futura"]["ativo"] is False

        # 5. Remarcar adiamento e depois concluir a avaliação -> limpa adiamento automaticamente e bloqueia nova marcação (409)
        r_remark = client.post(
            f"/api/bancas/{gid}/adiamento-data-futura",
            json={
                "ativo": True,
                "motivo": "Remarcado antes da banca oficial",
                "nova_data_prevista": "2026-12-05",
                "autor": "Prof. William",
            },
        )
        assert r_remark.status_code == 200
        banca_atual = r_remark.json()["banca"]

        r_save = client.put(
            f"/api/bancas/{gid}/avaliacao",
            json={
                "avaliador": "Prof. William",
                "rubricas": banca_atual["rubricas"],
                "integrantes_notas": banca_atual["integrantes_notas"],
                "parecer_tecnico": "Apresentação concluída na nova data.",
                "status_liberacao_manual": "Aprovado",
                "sincronizar_firebase": False,
            },
        )
        assert r_save.status_code == 200
        assert r_save.json()["banca_realizada"] is True
        assert r_save.json()["adiamento_data_futura"]["ativo"] is False
        assert len(r_save.json()["historico_pendencias"]) >= 2

        r_blk = client.post(
            f"/api/bancas/{gid}/adiamento-data-futura",
            json={"ativo": True, "motivo": "Tentativa pós-banca", "autor": "Prof. William"},
        )
        assert r_blk.status_code == 409
    finally:
        if pasta_criada and pasta_criada.exists():
            shutil.rmtree(pasta_criada, ignore_errors=True)
        salvas_rest = ler_avaliacoes_salvas()
        if registro_orig is not None:
            salvas_rest[gid] = registro_orig
        else:
            salvas_rest.pop(gid, None)
        salvar_avaliacoes_salvas(salvas_rest)


def test_autenticacao_titular_e_convidados_autorizados_backend(monkeypatch):
    import backend.app.firebase_service as fb_svc
    from fastapi import HTTPException

    class FakeResp:
        def __init__(self, status_code, data):
            self.status_code = status_code
            self._data = data

        def json(self):
            return self._data

    class FakeClient:
        def __init__(self, users, firestore_docs=None):
            self.users = users
            self.firestore_docs = firestore_docs or {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None):
            return FakeResp(200, {"users": self.users})

        def get(self, url, headers=None):
            doc_email = (
                url.split("/psof3_docentes_autorizados/")[-1]
                .split("?")[0]
                .replace("%40", "@")
                .lower()
            )
            if doc_email in self.firestore_docs:
                return FakeResp(
                    200,
                    {"fields": {"status": {"stringValue": self.firestore_docs[doc_email]}}},
                )
            return FakeResp(404, {"error": {"code": 404}})

    monkeypatch.setattr(fb_svc, "obter_credenciais_firebase", lambda: ("proj-id", "fake-api-key"))
    monkeypatch.setenv("EXIGIR_AUTH_FIREBASE_BACKEND", "true")

    cfg_payload = {
        "escola": "X",
        "disciplina": "Y",
        "avaliador_padrao": "Z",
        "pasta_tcc": "./tcc",
        "pasta_destino": "./downloads_relatorios",
        "github_token_configurado": False,
        "github_token_preview": "",
        "gemini_api_key": "",
    }
    eval_payload = {
        "avaliador": "Prof. Convidado",
        "rubricas": [],
        "integrantes_notas": [],
        "parecer_tecnico": "",
        "sincronizar_firebase": False,
    }

    # 1. Sem token -> endpoints mutáveis retornam 401
    assert client.put("/api/config", json=cfg_payload).status_code == 401
    assert client.post("/api/bancas/auditar", json={}).status_code == 401
    assert client.post(
        "/api/bancas/I2DEV-A_Grupo05/adiamento-data-futura",
        json={"ativo": True, "motivo": "Teste"},
    ).status_code == 401

    # 2. Novo @gmail.com ainda não autorizado (sem registro no Firestore) -> 403 em tudo (inclusive PUT /avaliacao)
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient([{"email": "novo.professor@gmail.com", "emailVerified": True}]),
    )
    headers_pendente = {"Authorization": "Bearer tok-pendente"}
    assert client.put("/api/config", json=cfg_payload, headers=headers_pendente).status_code == 403
    assert client.put(
        "/api/bancas/GRUPO_INEXISTENTE/avaliacao",
        json=eval_payload,
        headers=headers_pendente,
    ).status_code == 403

    # 3. Convidado pré-autorizado (Joao - joaopaulooliveiira@hotmail.com): bloqueado como Titular (403), liberado para avaliar (passa da auth e cai no 404 do grupo)
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient([{"email": "joaopaulooliveiira@hotmail.com", "emailVerified": False}]),
    )
    headers_joao = {"Authorization": "Bearer tok-joao"}
    assert client.put("/api/config", json=cfg_payload, headers=headers_joao).status_code == 403
    assert client.post("/api/bancas/I2DEV-A_Grupo05/reabrir", headers=headers_joao).status_code == 403
    assert client.post(
        "/api/bancas/I2DEV-A_Grupo05/adiamento-data-futura",
        json={"ativo": True, "motivo": "Teste"},
        headers=headers_joao,
    ).status_code == 403
    assert client.post("/api/firebase/sync-all", headers=headers_joao).status_code == 403
    assert client.put(
        "/api/bancas/GRUPO_INEXISTENTE/avaliacao",
        json=eval_payload,
        headers=headers_joao,
    ).status_code == 404

    # 4. Edivan revogado explicitamente no Firestore -> passa a receber 403 mesmo em /avaliacao
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient(
            [{"email": "edivan.andrade2025@gmail.com", "emailVerified": True}],
            firestore_docs={"edivan.andrade2025@gmail.com": "revogado"},
        ),
    )
    assert client.put(
        "/api/bancas/GRUPO_INEXISTENTE/avaliacao",
        json=eval_payload,
        headers={"Authorization": "Bearer tok-edivan"},
    ).status_code == 403

    # 5. Qualquer e-mail (@docente.senai.br ou @gmail.com) com status 'autorizado' no Firestore -> liberado como Convidado
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient(
            [{"email": "convidado@docente.senai.br", "emailVerified": True}],
            firestore_docs={"convidado@docente.senai.br": "autorizado"},
        ),
    )
    headers_convidado = {"Authorization": "Bearer tok-convidado"}
    assert client.put("/api/config", json=cfg_payload, headers=headers_convidado).status_code == 403
    assert client.put(
        "/api/bancas/GRUPO_INEXISTENTE/avaliacao",
        json=eval_payload,
        headers=headers_convidado,
    ).status_code == 404

    # 6. Titular williamdevide@gmail.com não verificado é bloqueado; verificado possui poder total
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient([{"email": "WilliamDevide@gmail.com", "emailVerified": False}]),
    )
    try:
        fb_svc.validar_permissao_docente_backend("Bearer tok-titular-unverified", exigir_titular=True)
        raise AssertionError("Titular sem emailVerified deveria falhar com 403.")
    except HTTPException as exc:
        assert exc.status_code == 403

    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient([{"email": "WilliamDevide@gmail.com", "emailVerified": True}]),
    )
    tok_t, user_t = fb_svc.validar_permissao_docente_backend("Bearer tok-titular", exigir_titular=True)
    assert tok_t == "tok-titular"
    assert str(user_t["email"]).lower() == fb_svc.EMAIL_PROFESSOR_TITULAR

    # 7. Titular secundário institucional (william.komel@docente.senai.br) segue a mesma regra
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient([{"email": "William.Komel@docente.senai.br", "emailVerified": False}]),
    )
    try:
        fb_svc.validar_permissao_docente_backend("Bearer tok-titular2-unverified", exigir_titular=True)
        raise AssertionError("Titular @docente.senai.br sem emailVerified deveria falhar com 403.")
    except HTTPException as exc:
        assert exc.status_code == 403

    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient([{"email": "william.komel@docente.senai.br", "emailVerified": True}]),
    )
    tok_t2, user_t2 = fb_svc.validar_permissao_docente_backend("Bearer tok-titular2", exigir_titular=True)
    assert tok_t2 == "tok-titular2"
    assert fb_svc.eh_email_professor_titular(user_t2["email"]) is True
    assert client.put("/api/config", json=cfg_payload, headers={"Authorization": "Bearer tok-titular2"}).status_code == 200


def test_escrita_atomica_e_autocura_avaliacoes_json_corrompido(tmp_path, monkeypatch):
    """
    Garante que escritas concorrentes em avaliacoes.json sejam atômicas e que,
    caso o arquivo sofra truncamento/corrupção ('Extra data'), ler_avaliacoes_salvas()
    recupere automaticamente os grupos a partir do backup e dos blocos JSON íntegros.
    """
    import json
    import threading
    from backend.app import config_manager as cfg_mgr

    monkeypatch.setattr(cfg_mgr, "obter_pasta_data", lambda: tmp_path)

    mapa_inicial = {
        "I2DEV-A_Grupo03": {"id": "I2DEV-A_Grupo03", "projeto": "Fitlink", "banca_realizada": True, "media_nota_final_grupo": 95.87},
        "I2DEV-B_Grupo08": {"id": "I2DEV-B_Grupo08", "projeto": "OrganizAI", "banca_realizada": True, "media_nota_final_grupo": 82.38},
    }
    cfg_mgr.salvar_avaliacoes_salvas(mapa_inicial)

    arq_principal = tmp_path / "avaliacoes.json"
    arq_backup = tmp_path / "avaliacoes.backup.json"
    assert arq_principal.exists()
    assert arq_backup.exists()

    # Simular corrupção "Extra data" no arquivo principal + um novo grupo válido no trecho extra
    bloco_g08 = json.dumps({"I2DEV-B_Grupo08": mapa_inicial["I2DEV-B_Grupo08"]}, ensure_ascii=False, indent=2)
    bloco_ecoa = '"I2DEV-B_Grupo09": ' + json.dumps(
        {"id": "I2DEV-B_Grupo09", "projeto": "ECOA", "banca_realizada": False, "media_nota_final_grupo": 82.13},
        ensure_ascii=False,
    )
    arq_principal.write_text(bloco_g08 + "....lixo_intermediario...." + bloco_ecoa, encoding="utf-8")

    recuperado = cfg_mgr.ler_avaliacoes_salvas()
    assert "I2DEV-A_Grupo03" in recuperado
    assert "I2DEV-B_Grupo08" in recuperado
    assert "I2DEV-B_Grupo09" in recuperado
    assert recuperado["I2DEV-B_Grupo09"]["projeto"] == "ECOA"

    # O arquivo principal deve ter sido autocurado para JSON 100% válido
    re_lido = json.loads(arq_principal.read_text(encoding="utf-8"))
    assert len(re_lido) == 3

    # Testar escritas concorrentes em múltiplas threads sem corromper o JSON
    erros: list[Exception] = []

    def _writer(idx: int) -> None:
        try:
            for _ in range(5):
                m = dict(recuperado)
                m[f"I2DEV-A_Grupo{idx:02d}"] = {"id": f"I2DEV-A_Grupo{idx:02d}", "projeto": f"Proj{idx}"}
                cfg_mgr.salvar_avaliacoes_salvas(m)
                lido = cfg_mgr.ler_avaliacoes_salvas()
                assert isinstance(lido, dict) and len(lido) >= 3
        except Exception as exc:
            erros.append(exc)

    threads = [threading.Thread(target=_writer, args=(i,)) for i in range(1, 6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert erros == []


def test_auditoria_php_supabase_rest_sem_falso_positivo_json_e_alerta_sb_secret(tmp_path, monkeypatch):
    """
    Garante que um projeto PHP migrado para PostgREST/Supabase (com STORAGE_PATH mantido apenas
    para upload/compatibilidade, caminhos Windows '\\' no ZIP e chave sb_secret_ em config privada):
    1) Não gere falso positivo de persistência local 'storage/*.json';
    2) Detecte CRUD completo via cliente REST genérico (ga_db_request + $map + rpc/*next*id);
    3) Consulte as tabelas online no Supabase via apikey e não trave com 4/5 tabelas online;
    4) Dispare alerta de segurança para sb_secret_ exposta no arquivo privado, ignorando .example.php.
    """
    import zipfile
    from backend.app import tcc_auditor
    from backend.app.auditoria_profunda import analisar_correspondencia_der_e_crud_zip
    from backend.app.models import AuditoriaTecnicaDetalhada

    zip_path = tmp_path / "guardiao_v36.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr(
            "includes\\bootstrap.php",
            """<?php
define('ROOT_PATH', dirname(__DIR__));
define('STORAGE_PATH', ROOT_PATH.'/storage');
require_once ROOT_PATH.'/config/supabase.php';
require_once __DIR__.'/supabase_server.php';
function read_store(string $name): array { return ga_db_read_store($name); }
function add_store(string $name, array $row): int { return ga_db_create($name, $row); }
function mutate_store(string $name, callable $action) { return $action(read_store($name)); }
""",
        )
        zf.writestr(
            "config\\supabase.php",
            """<?php
define('SUPABASE_URL', 'https://exemplo123456.supabase.co');
function supabase_insert(string $table, array $row): array {
    $allowed = ['denuncias', 'contatos'];
    return [];
}
""",
        )
        zf.writestr(
            "config\\guardiao_supabase_private.php",
            """<?php
return ['secret_key' => 'sb_secret_FakeKeyParaTesteAutomatizado9999'];
""",
        )
        zf.writestr(
            "config\\guardiao_supabase_private.example.php",
            """<?php
// Preencha com sua chave service_role no servidor
return ['secret_key' => 'SUA_CHAVE_SERVICE_ROLE_DO_SUPABASE'];
""",
        )
        zf.writestr(
            "includes\\supabase_server.php",
            """<?php
function ga_db_request(string $method, string $path, array $query = [], ?array $body = null): array {
    $base = rtrim(SUPABASE_URL, '/').'/rest/v1/';
    return [];
}
function ga_store_table(string $name): string {
    $map = [
        'ong_accounts' => 'ongs',
        'denuncias' => 'denuncias',
    ];
    return $map[$name] ?? '';
}
function ga_db_read_store(string $name): array {
    $table = ga_store_table($name);
    return ga_db_request('GET', $table, ['select' => '*']);
}
function ga_db_create(string $name, array $row): int {
    $table = ga_store_table($name);
    $id = (int)(ga_db_request('POST', 'rpc/ga_next_local_id', [], ['p_store' => $name])[0]['ga_next_local_id'] ?? 0);
    ga_db_request('POST', $table, [], $row);
    ga_db_request('POST', 'auditoria', [], ['entidade' => $name]);
    return $id;
}
function ga_db_update_row(string $name, int $id, array $row): void {
    $table = ga_store_table($name);
    ga_db_request('PATCH', $table, ['local_id' => 'eq.'.$id], $row);
}
function ga_db_remove_row(string $name, int $id): void {
    $table = ga_store_table($name);
    ga_db_request('DELETE', $table, ['local_id' => 'eq.'.$id]);
}
""",
        )

    class FakeSupaResp:
        def __init__(self, status_code: int, content_range: str = ""):
            self.status_code = status_code
            self.headers = {"Content-Range": content_range} if content_range else {}
            self.text = '{"code":"PGRST205"}' if status_code == 404 else "[]"

    class FakeSupaClient:
        def __init__(self, timeout=6.0):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, headers=None):
            assert headers and headers.get("apikey") == "sb_secret_FakeKeyParaTesteAutomatizado9999"
            if "/solicitacoes_adocao?" in url:
                return FakeSupaResp(404)
            return FakeSupaResp(206, "0-0/5")

    monkeypatch.setattr(tcc_auditor.httpx, "Client", FakeSupaClient)

    det = AuditoriaTecnicaDetalhada(
        sql_tabelas=["ongs", "denuncias", "auditoria", "ga_id_sequences", "solicitacoes_adocao"],
        sql_tabelas_qtd=5,
        sql_inserts_por_tabela={
            "ongs": 5,
            "denuncias": 9,
            "auditoria": 48,
            "ga_id_sequences": 9,
            "solicitacoes_adocao": 0,
        },
        sql_total_registros_inseridos=71,
    )
    tcc_auditor._analisar_arquivo_zip(zip_path, det)
    analisar_correspondencia_der_e_crud_zip(zip_path, "ongs denuncias auditoria ga_id_sequences", det, {})

    assert det.usa_arquivos_json_locais_no_servidor is False
    assert det.usa_localstorage_indevido is False
    assert det.tabelas_sql_presentes_online_qtd == 4
    assert det.tabelas_sql_gravadas_pelo_codigo_qtd == 4
    assert det.tabelas_sql_consumidas_pelo_codigo_qtd == 3
    assert det.tabelas_ciclo_completo_qtd == 3
    assert det.inviabiliza_finalizacao_persistencia is False
    assert det.backend_crud_resumo["select"] >= 3
    assert det.backend_crud_resumo["insert"] >= 4
    assert det.backend_crud_resumo["update"] >= 3
    assert det.backend_crud_resumo["delete"] >= 2
    assert any("sb_secret_" in a and "guardiao_supabase_private.php" in a for a in det.zip_alertas_seguranca)
    assert not any(".example.php" in a for a in det.zip_alertas_seguranca)


def test_fernet_criptografia_e_mascaramento_config(tmp_path, monkeypatch):
    """Valida criptografia Fernet no .env, mascaramento de gemini_api_key e preservação ao reenviar máscara."""
    from backend.app import config_manager as cfg_mgr
    from backend.app import crypto_utils
    from backend.app.models import ConfigEnvModel

    chave_tmp = tmp_path / "data" / ".secret.key"
    monkeypatch.setattr(crypto_utils, "obter_caminho_chave_fernet", lambda: chave_tmp)
    monkeypatch.setattr(cfg_mgr, "obter_raiz_projeto", lambda: tmp_path)

    # 1. Criptografia Fernet isolada
    cifrado = crypto_utils.criptografar_segredo("AIzaSySecretKeyTest123")
    assert cifrado.startswith("enc:fernet:")
    assert "AIzaSySecretKeyTest123" not in cifrado
    assert crypto_utils.criptografar_segredo(cifrado) == cifrado  # idempotente
    assert crypto_utils.descriptografar_segredo(cifrado) == "AIzaSySecretKeyTest123"
    assert crypto_utils.descriptografar_segredo("plain_legacy_value") == "plain_legacy_value"
    assert chave_tmp.exists()

    # 2. salvar_env cifra GEMINI_API_KEY e GITHUB_TOKEN no .env e usa USAR_GEMINI_IAG=false por padrão
    cfg_ini = ConfigEnvModel(
        gemini_api_key="AIzaSyChaveRealParaCriptografar",
        usar_gemini_iag=False,
    )
    cfg_mgr.salvar_env(cfg_ini, novo_github_token="ghp_TokenSecretoGitHub12345")

    conteudo_env = (tmp_path / ".env").read_text(encoding="utf-8")
    assert "AIzaSyChaveRealParaCriptografar" not in conteudo_env
    assert "ghp_TokenSecretoGitHub12345" not in conteudo_env
    assert "GEMINI_API_KEY=enc:fernet:" in conteudo_env
    assert "GITHUB_TOKEN=enc:fernet:" in conteudo_env
    assert "USAR_GEMINI_IAG=false" in conteudo_env

    # 3. ler_env_bruto descriptografa para uso interno, enquanto ler_env() mascara
    bruto = cfg_mgr.ler_env_bruto()
    assert bruto["GEMINI_API_KEY"] == "AIzaSyChaveRealParaCriptografar"
    assert bruto["GITHUB_TOKEN"] == "ghp_TokenSecretoGitHub12345"

    cfg_lida = cfg_mgr.ler_env()
    assert cfg_lida.gemini_api_key == "••••••••"
    assert cfg_lida.gemini_api_key_configurada is True
    assert cfg_lida.usar_gemini_iag is False
    assert cfg_lida.github_token_configurado is True

    # 4. Enviar o valor mascarado via PUT /api/config não sobrescreve o segredo armazenado
    payload_put = cfg_lida.model_dump()
    payload_put["usar_gemini_iag"] = True
    r_put = client.put("/api/config", json=payload_put)
    assert r_put.status_code == 200
    d_put = r_put.json()
    assert d_put["gemini_api_key"] == "••••••••"
    assert d_put["gemini_api_key_configurada"] is True
    assert d_put["usar_gemini_iag"] is True
    assert cfg_mgr.ler_env_bruto()["GEMINI_API_KEY"] == "AIzaSyChaveRealParaCriptografar"


def test_fail_closed_auth_config_e_arquivos(monkeypatch):
    """Valida fail-closed padrão fora do pytest e proteção de /api/config, /api/arquivos/* e anexos de bancas."""
    import backend.app.firebase_service as fb_svc

    # 1. Fora do pytest, _deve_exigir_auth_backend() é True por padrão e só desativa com 'false' explícito
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("EXIGIR_AUTH_FIREBASE_BACKEND", raising=False)
    monkeypatch.setattr(fb_svc, "ler_env_bruto", lambda: {})
    assert fb_svc._deve_exigir_auth_backend() is True
    monkeypatch.setattr(fb_svc, "ler_env_bruto", lambda: {"EXIGIR_AUTH_FIREBASE_BACKEND": "false"})
    assert fb_svc._deve_exigir_auth_backend() is False

    # Restaurar ambiente pytest + EXIGIR_AUTH_FIREBASE_BACKEND=true para testar rotas HTTP
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "test_fail_closed_auth_config_e_arquivos")
    monkeypatch.setenv("EXIGIR_AUTH_FIREBASE_BACKEND", "true")
    monkeypatch.setattr(fb_svc, "obter_credenciais_firebase", lambda: ("proj-id", "fake-api-key"))

    rotas_protegidas = [
        "/api/config",
        "/api/arquivos/arvore",
        "/api/arquivos/visualizar?caminho=regras",
        "/api/arquivos/raw?caminho=regras",
        "/api/bancas/I2DEV-A_Grupo05/arquivos",
        "/api/bancas/I2DEV-A_Grupo05/revisados",
    ]
    for rota in rotas_protegidas:
        assert client.get(rota).status_code == 401, f"Esperado 401 sem token em {rota}"

    class FakeResp:
        def __init__(self, status_code, data):
            self.status_code = status_code
            self._data = data

        def json(self):
            return self._data

    class FakeClient:
        def __init__(self, users, firestore_docs=None):
            self.users = users
            self.firestore_docs = firestore_docs or {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None):
            return FakeResp(200, {"users": self.users})

        def get(self, url, headers=None):
            doc_email = (
                url.split("/psof3_docentes_autorizados/")[-1]
                .split("?")[0]
                .replace("%40", "@")
                .lower()
            )
            if doc_email in self.firestore_docs:
                return FakeResp(
                    200,
                    {"fields": {"status": {"stringValue": self.firestore_docs[doc_email]}}},
                )
            return FakeResp(404, {"error": {"code": 404}})

    # Aluno autenticado (não docente) -> 403 nas rotas administrativas/arquivos
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient([{"localId": "uid-aluno", "email": "aluno@senai.br", "emailVerified": True}]),
    )
    for rota in rotas_protegidas:
        assert (
            client.get(rota, headers={"Authorization": "Bearer tok-aluno"}).status_code == 403
        ), f"Esperado 403 para aluno em {rota}"

    # Docente autorizado -> 200 nas rotas de leitura permitidas
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient(
            [{"localId": "uid-doc", "email": "convidado@docente.senai.br", "emailVerified": True}],
            firestore_docs={"convidado@docente.senai.br": "autorizado"},
        ),
    )
    h_doc = {"Authorization": "Bearer tok-doc"}
    assert client.get("/api/config", headers=h_doc).status_code == 200
    assert client.get("/api/arquivos/arvore", headers=h_doc).status_code == 200
    assert client.get("/api/bancas/I2DEV-A_Grupo05/arquivos", headers=h_doc).status_code == 200
    assert client.get("/api/bancas/I2DEV-A_Grupo05/revisados", headers=h_doc).status_code == 200


def test_sanitizacao_lgpd_bancas_anonimo_aluno_docente(monkeypatch):
    """Valida sanitização LGPD de /api/bancas e /api/bancas/{id} para anônimo, aluno (com/sem termos) e docente."""
    import backend.app.firebase_service as fb_svc

    # Obter matrícula real de um integrante do Grupo 08 (OrganizAI) antes de ativar auth estrita
    g08_full = client.get("/api/bancas/I2DEV-B_Grupo08").json()
    ind_leonardo = next(i for i in g08_full["integrantes_notas"] if "Leonardo" in i["nome"])
    matricula_leonardo = ind_leonardo["matricula"]
    assert matricula_leonardo

    monkeypatch.setenv("EXIGIR_AUTH_FIREBASE_BACKEND", "true")
    monkeypatch.setattr(fb_svc, "obter_credenciais_firebase", lambda: ("proj-id", "fake-api-key"))

    # 1. Anônimo (sem token) -> apenas cronograma público; zero PII e notas
    r_anon = client.get("/api/bancas")
    assert r_anon.status_code == 200
    mapa_anon = {b["id"]: b for b in r_anon.json()["bancas"]}
    g08_anon = mapa_anon["I2DEV-B_Grupo08"]
    assert g08_anon["projeto"] == "OrganizAI"
    assert g08_anon["data_banca_iso"] == "2026-11-16"
    assert g08_anon["integrantes"] == []
    assert g08_anon["integrantes_notas"] == []
    assert g08_anon["rubricas"] == []
    assert g08_anon["perguntas_arguicao"] == []
    assert g08_anon["p1_total"] == 0.0
    assert g08_anon["p2_total"] == 0.0
    assert g08_anon["p3_grupo_base"] == 0.0
    assert g08_anon["media_nota_final_grupo"] == 0.0
    assert g08_anon["parecer_tecnico"] == ""
    assert g08_anon["parecer_estruturado"] == []
    assert g08_anon["pontos_fortes"] == []
    assert g08_anon["pontos_atencao"] == []
    assert g08_anon["itens_insuficientes_grupo"] == []

    r_anon_det = client.get("/api/bancas/I2DEV-B_Grupo08")
    assert r_anon_det.status_code == 200
    assert r_anon_det.json()["integrantes"] == []
    assert r_anon_det.json()["media_nota_final_grupo"] == 0.0

    class FakeResp:
        def __init__(self, status_code, data):
            self.status_code = status_code
            self._data = data

        def json(self):
            return self._data

    class FakeClient:
        def __init__(self, users, alunos_termos=None, docentes_docs=None):
            self.users = users
            self.alunos_termos = alunos_termos or {}
            self.docentes_docs = docentes_docs or {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None):
            return FakeResp(200, {"users": self.users})

        def get(self, url, headers=None):
            if "/psof3_docentes_autorizados/" in url:
                doc_email = (
                    url.split("/psof3_docentes_autorizados/")[-1]
                    .split("?")[0]
                    .replace("%40", "@")
                    .lower()
                )
                if doc_email in self.docentes_docs:
                    return FakeResp(
                        200,
                        {"fields": {"status": {"stringValue": self.docentes_docs[doc_email]}}},
                    )
                return FakeResp(404, {})
            if "/psof3_alunos_termos/" in url:
                uid = url.split("/psof3_alunos_termos/")[-1].split("?")[0]
                if uid in self.alunos_termos:
                    reg = self.alunos_termos[uid]
                    return FakeResp(
                        200,
                        {
                            "fields": {
                                "matricula": {"stringValue": reg["matricula"]},
                                "termos_aceitos": {"booleanValue": reg["termos_aceitos"]},
                            }
                        },
                    )
                return FakeResp(404, {})
            return FakeResp(404, {})

    # 2. Aluno autenticado SEM termos aceitos -> bloqueado como público (sem PII/notas)
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient(
            [{"localId": "uid-leo", "email": "leo@aluno.senai.br", "emailVerified": True}],
            alunos_termos={"uid-leo": {"matricula": matricula_leonardo, "termos_aceitos": False}},
        ),
    )
    r_sem_termos = client.get("/api/bancas/I2DEV-B_Grupo08", headers={"Authorization": "Bearer tok-leo"})
    assert r_sem_termos.status_code == 200
    assert r_sem_termos.json()["integrantes_notas"] == []
    assert r_sem_termos.json()["media_nota_final_grupo"] == 0.0

    # 3. Aluno autenticado COM termos aceitos -> vê seu próprio grupo (com PII dos colegas mascarada) e outros sanitizados
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient(
            [{"localId": "uid-leo", "email": "leo@aluno.senai.br", "emailVerified": True}],
            alunos_termos={"uid-leo": {"matricula": matricula_leonardo, "termos_aceitos": True}},
        ),
    )
    r_aluno = client.get("/api/bancas", headers={"Authorization": "Bearer tok-leo"})
    assert r_aluno.status_code == 200
    mapa_aluno = {b["id"]: b for b in r_aluno.json()["bancas"]}

    g08_aluno = mapa_aluno["I2DEV-B_Grupo08"]
    assert g08_aluno["p1_total"] > 0.0
    assert len(g08_aluno["rubricas"]) > 0
    assert len(g08_aluno["integrantes_notas"]) >= 2
    for ind in g08_aluno["integrantes_notas"]:
        if "Leonardo" in ind["nome"]:
            assert ind["matricula"] == matricula_leonardo
            assert ind["nome_completo_planilha"] != ""
        else:
            assert ind["matricula"] == ""
            assert ind["nome_completo_planilha"] == ""

    # Outro grupo permanece 100% sanitizado para o aluno
    g05_aluno = mapa_aluno["I2DEV-A_Grupo05"]
    assert g05_aluno["integrantes"] == []
    assert g05_aluno["integrantes_notas"] == []
    assert g05_aluno["media_nota_final_grupo"] == 0.0

    # 4. Docente autorizado -> acesso integral a todos os grupos e matrículas
    monkeypatch.setattr(
        fb_svc.httpx,
        "Client",
        lambda timeout=10.0: FakeClient(
            [{"localId": "uid-doc", "email": "convidado@docente.senai.br", "emailVerified": True}],
            docentes_docs={"convidado@docente.senai.br": "autorizado"},
        ),
    )
    r_doc = client.get("/api/bancas", headers={"Authorization": "Bearer tok-doc"})
    assert r_doc.status_code == 200
    mapa_doc = {b["id"]: b for b in r_doc.json()["bancas"]}
    assert all(ind["matricula"] != "" for ind in mapa_doc["I2DEV-B_Grupo08"]["integrantes_notas"])
    assert mapa_doc["I2DEV-A_Grupo05"]["p1_total"] > 0.0


def test_transparencia_iag_relatorios_e_gate_gemini(monkeypatch):
    """Valida remoção do legado Gemini, opt-in via USAR_GEMINI_IAG e aviso explícito Política IAG nos relatórios."""
    from backend.app import tcc_auditor
    from backend.app.models import AvaliacaoGrupoModel, ConfigEnvModel
    from backend.app.report_generator import (
        gerar_html_dossie_analitico,
        gerar_html_ficha_msep,
        gerar_markdown_dossie_analitico,
    )

    assert not hasattr(tcc_auditor, "_enriquecer_com_gemini_opcional")

    av = AvaliacaoGrupoModel(
        id="I2DEV-A_Grupo99",
        turma="I2DEV-A",
        dia_semana="Segunda-feira",
        data_banca="16/11/2026",
        horario="Primeiro Horário",
        grupo="Grupo 99",
        grupo_num=99,
        projeto="ProjetoTeste",
        tema="Tema Teste",
        integrantes=["Ana", "Bruno"],
        usou_llm_gemini=False,
    )
    ficha_html = gerar_html_ficha_msep(av)
    dossie_html = gerar_html_dossie_analitico(av)
    dossie_md = gerar_markdown_dossie_analitico(av)

    for conteudo in (ficha_html, dossie_html, dossie_md):
        assert "5.3.2" in conteudo and "5.3.3" in conteudo
        assert "Política" in conteudo
        assert "soberana" in conteudo.lower()

    # Garantir que enriquecer_auditoria_gemini NÃO é chamado quando usar_gemini_iag=False
    chamado = {"qtd": 0}
    monkeypatch.setattr(
        tcc_auditor,
        "enriquecer_auditoria_gemini",
        lambda *args, **kwargs: chamado.__setitem__("qtd", chamado["qtd"] + 1),
    )
    monkeypatch.setattr(
        tcc_auditor,
        "ler_env",
        lambda: ConfigEnvModel(gemini_api_key="••••••••", gemini_api_key_configurada=True, usar_gemini_iag=False),
    )
    monkeypatch.setattr(tcc_auditor, "ler_env_bruto", lambda: {"GEMINI_API_KEY": "AIzaRealKey"})
    tcc_auditor.auditar_grupo_individual(
        {
            "id": "I2DEV-A_Grupo99",
            "turma": "I2DEV-A",
            "dia_semana": "Segunda-feira",
            "grupo": "Grupo 99",
            "grupo_num": 99,
            "projeto": "ProjetoTeste",
            "tema": "Tema Teste",
            "data": "16/11/2026",
            "horario": "Primeiro Horário",
            "integrantes": ["Ana"],
        },
        None,
        ordem_apresentacao=1,
    )
    assert chamado["qtd"] == 0


def test_simulacao_aluno_temporaria_exclusiva_titular(monkeypatch):
    """Garante que apenas o Professor Titular pode simular visão de aluno/__ANONIMO__ via header e que a flag desabilita."""
    from backend.app import main as main_mod
    from backend.app.firebase_service import EMAIL_PROFESSOR_TITULAR

    g08_full = client.get("/api/bancas/I2DEV-B_Grupo08").json()
    ind_leonardo = next(i for i in g08_full["integrantes_notas"] if "Leonardo" in i["nome"])
    matricula_leonardo = ind_leonardo["matricula"]
    assert matricula_leonardo

    # 1. Titular simulando Visitante Anônimo (__ANONIMO__) -> tudo sanitizado
    monkeypatch.setattr(
        main_mod,
        "resolver_identidade_requisicao",
        lambda _auth: {
            "tipo": "titular",
            "email": EMAIL_PROFESSOR_TITULAR,
            "uid": "uid-titular",
            "matricula": "",
            "termos_aceitos": False,
        },
    )
    r_sim_anon = client.get(
        "/api/bancas",
        headers={
            "Authorization": "Bearer tok-titular",
            "X-Simular-Aluno-Matricula": "__ANONIMO__",
        },
    )
    assert r_sim_anon.status_code == 200
    for b in r_sim_anon.json()["bancas"]:
        assert b["integrantes"] == []
        assert b["integrantes_notas"] == []
        assert b["media_nota_final_grupo"] == 0.0

    # 2. Titular simulando um aluno específico por matrícula -> vê apenas o grupo do aluno e mascara colegas
    r_sim_aluno = client.get(
        "/api/bancas",
        headers={
            "Authorization": "Bearer tok-titular",
            "X-Simular-Aluno-Matricula": matricula_leonardo,
        },
    )
    assert r_sim_aluno.status_code == 200
    mapa_sim = {b["id"]: b for b in r_sim_aluno.json()["bancas"]}
    g08 = mapa_sim["I2DEV-B_Grupo08"]
    assert g08["p1_total"] > 0.0
    assert len(g08["integrantes_notas"]) >= 2
    for ind in g08["integrantes_notas"]:
        if "Leonardo" in ind["nome"]:
            assert ind["matricula"] == matricula_leonardo
            assert ind["nome_completo_planilha"] != ""
        else:
            assert ind["matricula"] == ""
            assert ind["nome_completo_planilha"] == ""

    g05 = mapa_sim["I2DEV-A_Grupo05"]
    assert g05["integrantes"] == []
    assert g05["integrantes_notas"] == []
    assert g05["media_nota_final_grupo"] == 0.0

    # Detalhe de grupo fora do vínculo do aluno simulado também permanece sanitizado
    r_det_outro = client.get(
        "/api/bancas/I2DEV-A_Grupo05",
        headers={
            "Authorization": "Bearer tok-titular",
            "X-Simular-Aluno-Matricula": matricula_leonardo,
        },
    )
    assert r_det_outro.status_code == 200
    assert r_det_outro.json()["integrantes_notas"] == []

    # 3. Feature flag desabilitada (PERMITIR_SIMULACAO_ALUNO_TITULAR=false) -> ignora o header
    monkeypatch.setenv("PERMITIR_SIMULACAO_ALUNO_TITULAR", "false")
    r_flag_off = client.get(
        "/api/bancas",
        headers={
            "Authorization": "Bearer tok-titular",
            "X-Simular-Aluno-Matricula": "__ANONIMO__",
        },
    )
    assert r_flag_off.status_code == 200
    mapa_flag_off = {b["id"]: b for b in r_flag_off.json()["bancas"]}
    assert all(ind["matricula"] != "" for ind in mapa_flag_off["I2DEV-B_Grupo08"]["integrantes_notas"])

    # 4. Usuário anônimo ou docente convidado com header forjado -> header completamente ignorado
    monkeypatch.delenv("PERMITIR_SIMULACAO_ALUNO_TITULAR", raising=False)
    monkeypatch.setattr(
        main_mod,
        "resolver_identidade_requisicao",
        lambda _auth: {
            "tipo": "anonimo",
            "email": "",
            "uid": "",
            "matricula": "",
            "termos_aceitos": False,
        },
    )
    r_forjado = client.get(
        "/api/bancas",
        headers={"X-Simular-Aluno-Matricula": matricula_leonardo},
    )
    assert r_forjado.status_code == 200
    for b in r_forjado.json()["bancas"]:
        assert b["integrantes"] == []
        assert b["integrantes_notas"] == []
        assert b["media_nota_final_grupo"] == 0.0


def test_parametros_auditoria_crud_perfis_e_aplicacao_no_motor(monkeypatch, tmp_path):
    """Valida GET/PUT/RESET de /api/auditoria/parametros e efeito real no cálculo de rubricas e whitelist."""
    from backend.app import auditoria_parametros as ap_mod
    from backend.app.models import AuditoriaTecnicaDetalhada
    from backend.app.tcc_auditor import _calcular_rubricas_deterministicas, _classificar_chave_persistencia_fora_bd

    arq_tmp = tmp_path / "auditoria_parametros.json"
    monkeypatch.setattr(ap_mod, "_caminho_arquivo_parametros", lambda: arq_tmp)

    # 1. GET inicial retorna 3 perfis com normal ativo
    r_get = client.get("/api/auditoria/parametros")
    assert r_get.status_code == 200
    doc = r_get.json()
    assert doc["perfil_ativo"] == "normal"
    assert set(doc["perfis"].keys()) == {"leve", "normal", "rigoroso"}

    # 2. Mudar perfil ativo para 'leve' + adicionar chave customizada na whitelist -> 0 penalidade de 0 INSERTs e chave liberada
    doc["perfil_ativo"] = "leve"
    doc["perfis"]["leve"]["banco_persistencia"]["chaves_localstorage_whitelist"].append("cache_personalizado_xyz")
    r_put = client.put("/api/auditoria/parametros", json=doc)
    assert r_put.status_code == 200
    assert r_put.json()["perfil_ativo"] == "leve"
    assert arq_tmp.exists()

    det = AuditoriaTecnicaDetalhada(
        sql_tabelas=["usuarios", "pedidos"],
        sql_tabelas_qtd=2,
        sql_inserts_por_tabela={"usuarios": 0, "pedidos": 0},
        sql_total_registros_inseridos=0,
        banco_provedor_nuvem="Supabase (PostgreSQL Cloud)",
        banco_url_detectada="https://demo.supabase.co",
        banco_online_ativo_e_apontado=True,
        tabelas_sql_presentes_online_qtd=2,
    )
    r23_leve = next(r for r in _calcular_rubricas_deterministicas(det, 100.0) if r.codigo == "2.3")
    assert r23_leve.nota == 9.4  # No perfil leve, 0 INSERTs no .sql com BD online é tolerado (0 desconto)

    cls_wl, _, _ = _classificar_chave_persistencia_fora_bd(
        chave="cache_personalizado_xyz",
        arquivo="src/app.ts",
        tem_cloud_auth_no_arquivo=False,
        tabelas_auditadas_map={},
        tabelas_explicitamente_ausentes=set(),
        possui_banco_nuvem=True,
    )
    assert cls_wl == "cache_espelho_bd"

    # 3. Reset restaura padrão normal (desconto -1.50 pt por 0 INSERTs -> 7.9)
    r_rst = client.post("/api/auditoria/parametros/reset")
    assert r_rst.status_code == 200
    assert r_rst.json()["perfil_ativo"] == "normal"
    r23_norm = next(r for r in _calcular_rubricas_deterministicas(det, 100.0) if r.codigo == "2.3")
    assert abs(r23_norm.nota - 7.9) < 0.01


def test_fluxo_revisados_negado_agendamento_e_confronto_reapresentacao():
    """Valida negação de revisados com agendamento de nova apresentação e confronto automático revisados/ vs 1ª banca."""
    import shutil
    from backend.app.config_manager import ler_avaliacoes_salvas, salvar_avaliacoes_salvas
    from backend.app.tcc_auditor import resolver_ou_criar_pasta_revisados

    gid = "I2DEV-A_Grupo01"
    salvas_orig = ler_avaliacoes_salvas()
    registro_orig = dict(salvas_orig[gid]) if gid in salvas_orig else None
    pasta_rev = None
    pasta_grupo = None

    try:
        # 1. Enviar arquivo revisado (.sql completo com inserts)
        r_up = client.post(
            f"/api/bancas/{gid}/revisados",
            files=[
                (
                    "arquivos",
                    (
                        "CTDS-2026-02-BD-Revisado.sql",
                        b"CREATE TABLE usuarios (id INT PRIMARY KEY, nome VARCHAR(80));\nINSERT INTO usuarios VALUES (1, 'Ana'), (2, 'Bruno');",
                        "text/plain",
                    ),
                ),
                (
                    "arquivos",
                    (
                        "links.txt",
                        b"GitHub: https://github.com/exemplo/repo\nDeploy: https://exemplo.vercel.app\n",
                        "text/plain",
                    ),
                ),
            ],
        )
        assert r_up.status_code == 200
        pasta_rev, pasta_grupo, _, _ = resolver_ou_criar_pasta_revisados(gid, criar_se_ausente=False)

        # 2. Negar revisados já agendando Nova Apresentação
        r_neg = client.post(
            f"/api/bancas/{gid}/revisados/avaliar",
            json={
                "aceito": False,
                "observacao_professor": "Faltou corrigir deploy online.",
                "avaliador": "Prof. William",
                "agendar_nova_apresentacao": True,
                "nova_apresentacao_data": "2026-12-15",
                "nova_apresentacao_horario": "14:00",
                "nova_apresentacao_sala": "Lab 03",
                "nova_apresentacao_motivo": "Reapresentação técnica do sistema e BD.",
            },
        )
        assert r_neg.status_code == 200
        rev_data = r_neg.json()["revisao_pos_banca"]
        assert rev_data["aceito"] is False
        assert rev_data["status"] == "ajustes_pendentes"
        assert rev_data["nova_apresentacao_agendada"] is True
        assert rev_data["nova_apresentacao_data"] == "2026-12-15"
        assert rev_data["nova_apresentacao_sala"] == "Lab 03"

        # 3. Executar confronto automático de revisados/ vs críticas da 1ª banca
        r_conf = client.post(
            f"/api/bancas/{gid}/reapresentacao/analisar-revisados",
            json={
                "criticas_primeira_banca": ["Script SQL ausente ou sem registros"],
                "pendencias_texto": "Corrigir script SQL e persistência de banco de dados.",
                "pareceres_primeira_banca": ["Necessário entregar BD SQL completo."],
            },
        )
        assert r_conf.status_code == 200
        analise = r_conf.json()["analise_reapresentacao"]
        assert len(analise["arquivos_revisados_analisados"]) == 2
        assert len(analise["confronto_itens"]) >= 1
        assert len(analise["rubricas_revisadas_sugeridas"]) > 0

        # 4. Cancelar agendamento via endpoint dedicado
        r_ag = client.post(
            f"/api/bancas/{gid}/reapresentacao/agendar",
            json={"ativo": False, "autor": "Prof. William"},
        )
        assert r_ag.status_code == 200
        assert r_ag.json()["revisao_pos_banca"]["nova_apresentacao_agendada"] is False
    finally:
        if pasta_rev and pasta_rev.exists():
            shutil.rmtree(pasta_rev, ignore_errors=True)
        if pasta_grupo and pasta_grupo.exists() and not any(pasta_grupo.iterdir()):
            shutil.rmtree(pasta_grupo, ignore_errors=True)
        salvas_rest = ler_avaliacoes_salvas()
        if registro_orig is not None:
            salvas_rest[gid] = registro_orig
        else:
            salvas_rest.pop(gid, None)
        salvar_avaliacoes_salvas(salvas_rest)


def test_aceitar_todos_revisados_em_lote_preservando_status_nota():
    """Garante que o aceite em lote marca grupos com revisados/ como aceitos sem alterar status_liberacao_nota."""
    import shutil
    from backend.app.config_manager import ler_avaliacoes_salvas, salvar_avaliacoes_salvas
    from backend.app.tcc_auditor import resolver_ou_criar_pasta_revisados

    gid = "I2DEV-A_Grupo01"
    salvas_orig = ler_avaliacoes_salvas()
    registro_orig = dict(salvas_orig[gid]) if gid in salvas_orig else None
    pasta_rev = None
    pasta_grupo = None

    try:
        r_up = client.post(
            f"/api/bancas/{gid}/revisados",
            files=[("arquivos", ("correcao_tcc.pdf", b"%PDF-1.4\ncorrecao", "application/pdf"))],
        )
        assert r_up.status_code == 200
        pasta_rev, pasta_grupo, _, _ = resolver_ou_criar_pasta_revisados(gid, criar_se_ausente=False)

        # Forçar status inicial 'Nota Retida (Pendências)' para garantir que não será alterado
        salvas_mid = ler_avaliacoes_salvas()
        salvas_mid[gid]["status_liberacao_nota"] = "Nota Retida (Pendências)"
        salvas_mid[gid]["status_liberacao_manual"] = "Nota Retida (Pendências)"
        salvar_avaliacoes_salvas(salvas_mid)

        r_lote = client.post("/api/bancas/revisados/aceitar-todos-recebidos")
        assert r_lote.status_code == 200
        dados = r_lote.json()
        assert dados["ok"] is True
        assert gid in dados["grupos_atualizados"]

        r_banca = client.get(f"/api/bancas/{gid}").json()
        assert r_banca["revisao_pos_banca"]["aceito"] is True
        assert r_banca["revisao_pos_banca"]["status"] == "aceito"
        assert r_banca["revisao_pos_banca"]["arquivos_qtd"] == 1
        assert r_banca["status_liberacao_nota"] == "Nota Retida (Pendências)"
    finally:
        if pasta_rev and pasta_rev.exists():
            shutil.rmtree(pasta_rev, ignore_errors=True)
        if pasta_grupo and pasta_grupo.exists() and not any(pasta_grupo.iterdir()):
            shutil.rmtree(pasta_grupo, ignore_errors=True)
        salvas_rest = ler_avaliacoes_salvas()
        if registro_orig is not None:
            salvas_rest[gid] = registro_orig
        else:
            salvas_rest.pop(gid, None)
        salvar_avaliacoes_salvas(salvas_rest)


def test_parametros_granulares_4_pilares_e_detalhamento_regras(monkeypatch, tmp_path):
    """
    Valida retrocompatibilidade v1 -> v2, aplicação real dos parâmetros granulares dos 4 pilares
    (1.2, 1.4, 2.1 BaaS, 2.5 commits e 3.3 slides) e geração de detalhamento_regras em todas as 18 rubricas.
    """
    import json
    from backend.app import auditoria_parametros as ap_mod
    from backend.app.models import AuditoriaTecnicaDetalhada
    from backend.app.tcc_auditor import _calcular_rubricas_deterministicas, _gerar_perguntas_arguicao

    arq_tmp = tmp_path / "auditoria_parametros.json"
    monkeypatch.setattr(ap_mod, "_caminho_arquivo_parametros", lambda: arq_tmp)

    # 1. Retrocompatibilidade com JSON v1 sem blocos pilar1_tcc..pilar4_participacao
    arq_tmp.write_text(
        json.dumps(
            {
                "versao": 1,
                "perfil_ativo": "normal",
                "perfis": {
                    "normal": {
                        "id": "normal",
                        "nome": "Normal (Padrão SENAI)",
                        "descricao": "V1 legado",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    doc_carregado = ap_mod.ler_parametros_auditoria()
    assert "pilar1_tcc" in doc_carregado.perfis["normal"].model_dump()
    assert len(doc_carregado.perfis["normal"].pilar1_tcc.secoes_abnt_obrigatorias) == 14
    assert len(doc_carregado.perfis["normal"].pilar3_apresentacao.item_3_3.etapas_obrigatorias_roteiro) == 7

    # 2. Alteração granular de parâmetros nos Pilares 1, 2 e 3 reflete nas notas + detalhamento_regras
    doc = doc_carregado.model_dump()
    doc["perfil_ativo"] = "normal"
    doc["perfis"]["normal"]["pilar1_tcc"]["item_1_2"]["nota_avancado"] = 2.95
    doc["perfis"]["normal"]["pilar1_tcc"]["item_1_4"]["aceitar_telas_sem_link_externo"] = True
    doc["perfis"]["normal"]["pilar1_tcc"]["item_1_4"]["nota_link_direto"] = 2.95
    doc["perfis"]["normal"]["pilar2_sistema"]["item_2_1"]["reconhecer_baas_serverless"] = True
    doc["perfis"]["normal"]["pilar2_sistema"]["item_2_1"]["bonus_baas_serverless"] = 1.8
    doc["perfis"]["normal"]["pilar2_sistema"]["item_2_5"]["bonus_commits_avancado"] = 0.25
    doc["perfis"]["normal"]["deploy_github_slides"]["min_commits_avancado"] = 10
    doc["perfis"]["normal"]["pilar3_apresentacao"]["item_3_1"]["qtd_perguntas_geradas"] = 6
    doc["perfis"]["normal"]["pilar3_apresentacao"]["item_3_3"]["etapas_obrigatorias_roteiro"] = [
        "1. Capa & Identificação (1 min)",
        "2. Contexto & Dor (1.5 min)",
        "3. Solução & Proposta (1.5 min)",
        "4. Arquitetura, Stack & BD (1.5 min)",
        "6. Demonstração / Protótipo (5-8 min)",
    ]
    doc["perfis"]["normal"]["pilar3_apresentacao"]["item_3_3"]["min_etapas_avancado"] = 5

    r_put = client.put("/api/auditoria/parametros", json=doc)
    assert r_put.status_code == 200
    assert r_put.json()["versao"] == 2

    det = AuditoriaTecnicaDetalhada(
        secoes_abnt_detectadas={"Requisitos (RF / RNF)": True},
        rfs_detectados_qtd=8,
        rnfs_detectados_qtd=5,
        possui_link_figma=True,
        links_figma_encontrados=[],
        zip_stack_detectada=["React", "Supabase"],
        banco_provedor_nuvem="Supabase (PostgreSQL Cloud)",
        zip_arquivos_backend=[],
        backend_rotas_detectadas=[],
        backend_possui_auth=True,
        github_url="https://github.com/exemplo/repo",
        github_online_ok=True,
        github_sistema_funcional=True,
        github_commits_total=15,
        zip_possui_readme=True,
        zip_readme_tamanho=1200,
        slides_qtd=8,
        slides_media_palavras_por_slide=45.0,
        slides_objetividade_nivel="Excelente",
        slides_etapas_roteiro={
            "1. Capa & Identificação (1 min)": True,
            "2. Contexto & Dor (1.5 min)": True,
            "3. Solução & Proposta (1.5 min)": True,
            "4. Arquitetura, Stack & BD (1.5 min)": True,
            "5. Plano de Negócio (2.5 min)": False,
            "6. Demonstração / Protótipo (5-8 min)": True,
            "7. Conclusão & Encerramento (1 min)": False,
        },
    )

    rubricas = _calcular_rubricas_deterministicas(det, 100.0)
    assert len(rubricas) == 18
    assert all(len(r.detalhamento_regras) >= 1 for r in rubricas)

    mapa = {r.codigo: r for r in rubricas}
    assert mapa["1.2"].nota == 2.95
    assert mapa["1.4"].nota == 2.95  # Telas sem link externo aceitas com nota cheia
    assert abs(mapa["2.1"].nota - 8.2) < 0.01  # 5.2 base + 1.8 BaaS + 1.2 Auth
    assert mapa["2.5"].nota == 5.0  # 4.85 + 0.25 commits (cap 5.0)
    assert mapa["3.3"].nota == 3.9  # 5/5 etapas obrigatórias selecionadas -> Excelente

    perguntas = _gerar_perguntas_arguicao("Projeto Teste", ["Alice", "Bruno"], det, [])
    assert len(perguntas) == 6












