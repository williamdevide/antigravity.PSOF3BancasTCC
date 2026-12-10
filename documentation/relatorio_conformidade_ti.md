# Relatório Técnico de Viabilidade, Segurança e Conformidade Normativa
## Projeto: Central de Agentes Inteligentes SENAI — Avaliador e Gestor de Bancas de TCC (`PSOF3BancasTCC`)

**Data:** 10/12/2026  
**Versão do Sistema:** `v1.1.0` (**Piloto Educacional — Onda 1 de Hardening & LGPD Concluída** • Unidade 794 • SENAI Ourinhos)  
**Responsável Técnico:** Prof. William Devidé Komel  
**Destinatário:** Gerência Sênior de Tecnologia da Informação (GSTI) e Coordenação Pedagógica — SENAI-SP  
**Documentos de Referência Analisados:**
1. **PSI v.05** — *Política de Segurança da Informação e Privacidade* (SESI-SP / SENAI-SP, publicação 25/02/2021)
2. **Política de Uso de Inteligência Artificial Generativa na Educação do SENAI-SP** (1ª Edição — Dezembro/2025, Gerência de Educação)

---

## 1. Sumário Executivo e Objetivo da Validação

Este relatório apresenta à **Gerência Sênior de Tecnologia da Informação (GSTI)** e à **Coordenação Pedagógica** a auditoria técnica, os controles de segurança implementados (incluindo a **conclusão integral e verificada da Onda 1 de Hardening, LGPD e Transparência IAG**) e o confronto normativo do sistema **Avaliador e Gestor de Bancas de TCC (`antigravity.PSOF3BancasTCC`)**, desenvolvido na Escola SENAI Ourinhos (Unidade 794) para apoiar a auditoria prévia, condução ao vivo e consolidação das bancas de Trabalho de Conclusão de Curso da disciplina **Projetos de Software III (PSOF3)** — Curso Técnico em Desenvolvimento de Sistemas (`I2DEV-A` e `I2DEV-B`, 25 bancas).

**Síntese do Diagnóstico de Conformidade (Pós-Onda 1):**
1. **Arquitetura Híbrida sob Supervisão Humana Soberana:** O núcleo de auditoria do sistema é **100% determinístico por padrão** (Camada 1 em Python: validação de estrutura ABNT, scripts `.sql`, código `.zip`, slides `.pptx`, GitHub e disponibilidade HTTP do deploy), mantendo a Camada 2 opcional de IA Generativa (`USAR_GEMINI_IAG=false` por padrão) desativada até homologação da GSTI. **Nenhuma nota final é atribuída automaticamente pela IA:** os itens de banca ao vivo (`3.1` e `3.2`) iniciam bloqueados como `Pendente (0.0)` e exigem avaliação e validação expressa dos docentes.
2. **Onda 1 Concluída e Verificada (10/12/2026):** As 4 não conformidades de código/aplicação identificadas na auditoria inicial (**ACH-01, ACH-02, ACH-03 e ACH-06**) foram **sanadas e validadas** em código e regras de banco (`pytest backend/tests/test_backend.py -v`: **20/20 testes aprovados**; `oxlint`: **0 erros**; `vite build`: **2.122 módulos compilados sem falhas**):
   - Autenticação backend **fail-closed por padrão** e proteção Bearer docente em `GET /api/config`, `GET /api/arquivos/*`, `GET /api/bancas/{id}/arquivos` e `GET /api/bancas/{id}/revisados`;
   - Criptografia **Fernet (`AES-128-CBC + HMAC-SHA256`)** para `GEMINI_API_KEY` e `GITHUB_TOKEN` no `.env` (`backend/data/.secret.key`) e mascaramento `••••••••` em `GET /api/config`;
   - **Portal Discente com Cadastro/Login, Aceite LGPD e Isolamento por Matrícula:** criação da coleção `psof3_alunos_termos/{uid}`, restrição de leitura nas regras do Firestore (`hasAcceptedStudentTerms()`), sanitização de `GET /api/bancas` por identidade e bloqueio de visualização cruzada de notas/nomes/matrículas entre grupos;
   - **Higienização e Transparência de IAG:** remoção da função legada `_enriquecer_com_gemini_opcional()`, bloqueio padrão via `USAR_GEMINI_IAG=false` e inclusão de selos de transparência IAG (Itens 5.3.2 e 5.3.3) no Portal dos Alunos, Modal de Termos, Ficha MSEP (PDF) e Dossiê Analítico (PDF/MD).
3. **Pendências Remanescentes para Onda 2 (GSTI) e Onda 3 (Coordenação):**
   - **ACH-04 (Alto — Onda 2):** Hospedagem em nuvem externa pessoal (VM Oracle Cloud `147.15.2.73`, Firebase externo) e login docente/discente com contas pessoais aguardam migração para infraestrutura institucional SENAI-SP e identidade corporativa (**Microsoft Entra ID** ou **Google Workspace for Education / Portal Meu Senai**).
   - **ACH-05 (Alto — Residual / Onda 2):** Embora `GITHUB_TOKEN` no `.env` agora esteja cifrado com Fernet, `./tcc/`, `backend/data/avaliacoes.json` e `downloads_relatorios/` (`78` arquivos rastreados no Git) permanecem no repositório para viabilizar o fluxo atual de auto-deploy na VM Oracle, e o `.git/config` local ainda mantém token OAuth nas URLs remotas até migração para repositório institucional privado.

---

## 2. Caracterização Técnica: Motor Determinístico vs. Uso de IAG

| Critério | Camada 1 — Motor Determinístico (Padrão em Produção) | Camada 2 — IAG Opcional (`USAR_GEMINI_IAG=false` por padrão) |
| :--- | :--- | :--- |
| **Implementação** | `backend/app/tcc_auditor.py` e `auditoria_profunda.py` (Python + FastAPI) | `enriquecer_auditoria_gemini()` em `backend/app/auditoria_profunda.py` |
| **Funcionamento** | Regras fixas para 14 seções ABNT, 9 regras XML/DOCX, DDL/DML `.sql`, análise estática `.zip`, slides `.pptx`, GitHub API e ping HTTP | Síntese qualitativa estruturada em JSON a partir do resumo técnico consolidado pela Camada 1 (apenas via *opt-in* explícito `USAR_GEMINI_IAG=true` + chave configurada) |
| **Dados Enviados à IAG** | **Zero envio a LLMs** (execução 100% determinística) | Apenas métricas técnicas anonimizadas (`projeto`, `tema`, scores ABNT/SQL/CRUD/deploy) — **sem nomes de alunos ou matrículas** *(função legada `_enriquecer_com_gemini_opcional` removida na Onda 1)* |
| **Autonomia Decisória** | Apenas sugere pré-notas para Pilares 1 e 2; Pilares 3 (`3.1`/`3.2`) iniciam `0.0 (Pendente)` | **Zero autonomia decisória** — apenas enriquece rascunho de parecer técnico, totalmente editável e substituível pelo docente |
| **Uso de IA e Transparência** | Assistido por Google Antigravity com revisão humana integral, `documentation/promptHistory.md` e **20 testes `pytest`** | Selos visíveis de transparência (Política IAG 5.3.2/5.3.3) no Portal (`StudentLandingPage.tsx`, `ModalAcessoAluno.tsx`), Ficha MSEP PDF e Dossiê PDF/MD |

---

## 3. Controles de Segurança, Privacidade e Qualidade Implementados

* **Regras Granulares e Proteção LGPD no Cloud Firestore (`firestore.rules` — 821 linhas):**
  * Bloqueio padrão (*Default Deny* em `match /{document=**}`).
  * Papéis distintos entre **Professor Titular** (`email_verified == true`), **Docentes Pré-Autorizados / Aprovados** (`psof3_docentes_autorizados`) e **Alunos com Aceite LGPD** (`hasAcceptedStudentTerms()`).
  * Nova coleção `psof3_alunos_termos/{uid}` com validação estrita de schema (`isValidAlunoTermos` exigindo `uid == auth.uid`, `termos_aceitos == true`, `matricula`, `versao_termos`, timestamps e provedor). Leitura das coleções `psof3_sessoes_banca`, `psof3_analises_automaticas` e `psof3_avaliacoes_tcc` restrita a `isAuthorizedDocente() || hasAcceptedStudentTerms()`.
* **Hardening Backend, Fail-Closed Auth e Criptografia Fernet (`backend/app/`):**
  * `crypto_utils.py`: criptografia **Fernet (`AES-128-CBC + HMAC-SHA256`)** com prefixo `enc:fernet:` e chave em `backend/data/.secret.key` (ACL NTFS / `chmod 0600`) protegendo `GEMINI_API_KEY` e `GITHUB_TOKEN` no `.env`.
  * `config_manager.py`: mascaramento (`••••••••`) de `gemini_api_key` em `GET /api/config` (com preservação do segredo no `PUT /api/config`) e flag `usar_gemini_iag` (`false` por padrão).
  * `firebase_service.py` e `main.py`: `validar_permissao_docente_backend()` operando em **fail-closed por padrão** fora do `pytest`; Bearer Token docente obrigatório em `GET /api/config`, `GET /api/arquivos/arvore`, `GET /api/arquivos/visualizar`, `GET /api/arquivos/raw`, `GET /api/bancas/{grupo_id}/arquivos` e `GET /api/bancas/{grupo_id}/revisados`; sanitização LGPD por identidade (`resolver_identidade_requisicao` + `_sanitizar_banca_por_identidade`) em `GET /api/bancas` e `GET /api/bancas/{grupo_id}`.
* **Portal Discente LGPD, Termos e Transparência IAG (`frontend/src/`):**
  * `alunoAuth.ts` e `ModalAcessoAluno.tsx` (`VERSAO_TERMOS_ALUNO = '1.0'`): cadastro/login discente (Google ou E-mail/Senha + Nome + Matrícula) com aceite expresso da **Política de Acesso, Privacidade (LGPD) e Termos e Condições** (PSI v.05, Lei 13.709/2018 e Política de IAG SENAI-SP Dez/2025) e acesso permanente em modo leitura no cabeçalho e rodapé.
  * `StudentLandingPage.tsx`: visitantes não autenticados visualizam apenas o cronograma público (sem nomes, matrículas, notas ou detalhamento); alunos autenticados com termos aceitos desbloqueiam exclusivamente o card correspondente à sua matrícula (`Expandir` e `Critérios MSEP` focados no próprio integrante), mantendo os colegas e demais grupos em sigilo.
* **Integridade, Uploads Seguros e Cobertura Automatizada:**
  * Whitelist de 11 extensões, limite de `200 MB`, proteção contra *path traversal*, `threading.RLock()`, gravação atômica + `avaliacoes.backup.json`, consenso multi-avaliador e **20 testes automatizados (`pytest`)** (16 funcionais/acesso + 4 de segurança Onda 1).

---

## 4. Achados da Auditoria Interna e Situação Pós-Onda 1

| ID | Severidade | Situação Atual | Achado Técnico e Evidência Verificada Pós-Onda 1 | Cláusula / Norma |
| :--- | :---: | :---: | :--- | :--- |
| **ACH-01** | **CRÍTICO** | **RESOLVIDO (Onda 1)** | Sanitização LGPD em `GET /api/bancas` e `GET /api/bancas/{id}` (`_sanitizar_banca_por_identidade`), `firestore.rules` com `hasAcceptedStudentTerms()` e `psof3_alunos_termos/{uid}`, e isolamento por matrícula no `StudentLandingPage.tsx` + `ModalAcessoAluno.tsx`. | PSI v.05 **5.4.1, 5.4.5, 5.4.5.2.3** • LGPD • IAG **5.7.1, 6.6** |
| **ACH-02** | **CRÍTICO** | **RESOLVIDO (Onda 1)** | `validar_permissao_docente_backend()` aplicado em `GET /api/arquivos/arvore`, `/visualizar`, `/raw`, `GET /api/bancas/{grupo_id}/arquivos` e `GET /api/bancas/{grupo_id}/revisados`, bloqueando listagem e download anônimos. | PSI v.05 **5.3, 5.4.5, 5.7.2** • OWASP **A01** |
| **ACH-03** | **CRÍTICO** | **RESOLVIDO (Onda 1)** | Autenticação backend **fail-closed por padrão** fora do `pytest`; `GET /api/config` exige Bearer docente e mascara `gemini_api_key` (`••••••••`); segredos no `.env` cifrados em repouso com **Fernet** (`crypto_utils.py`). | PSI v.05 **5.6.2, 6.2** • OWASP **A02, A04, A10** |
| **ACH-04** | **ALTO** | **ABERTO (Onda 2 / GSTI)** | Hospedagem em VM Oracle Cloud particular (`147.15.2.73`), Firebase externo e autenticação via contas pessoais (`@gmail.com`/`@hotmail.com`) aguardam migração para nuvem e SSO corporativos. *Mitigação:* `USAR_GEMINI_IAG=false` por padrão. | PSI v.05 **5.4.4, 6.2, 6.3** • IAG **4.1, 4.3, 5.6.6** |
| **ACH-05** | **ALTO** | **PARCIAL (Onda 2)** | `GITHUB_TOKEN` no `.env` agora cifrado com Fernet; contudo, `./tcc/`, `avaliacoes.json` e `downloads_relatorios/` (`78` arquivos) seguem rastreados no Git para o auto-deploy atual da VM Oracle, e `.git/config` local mantém token OAuth nas URLs remotas. | PSI v.05 **5.4.5, 5.7.2, 6.2.3** • LGPD |
| **ACH-06** | **MÉDIO** | **RESOLVIDO (Onda 1)\*** | Função legada `_enriquecer_com_gemini_opcional()` removida; gate `USAR_GEMINI_IAG=false` aplicado; avisos IAG 5.3.2/5.3.3 inseridos no Portal, Ficha MSEP PDF e Dossiê PDF/MD. *(\*Resta apenas arquivo formal dos certificados 5.10.1 na Onda 3).* | Política de IAG **5.3.2, 5.3.3, 5.7.1, 5.10.1** |

---

## 5. Matriz de Conformidade Normativa (Atualizada Pós-Onda 1)

### 5.1. Conformidade com a PSI v.05 (SESI-SP / SENAI-SP — Publicação 25/02/2021)

| Cláusula PSI v.05 | Requisito da Norma | Situação Atual | Evidência / Lacuna Remanescente |
| :--- | :--- | :---: | :--- |
| **5.3.1 (Integridade — Documentação)** | Documentação de necessidade, justificativa e finalidade do sistema | **Conforme** | Documentado em `README.md`, `documentation/promptHistory.md` (Sessões 1–44) e `/regras`. |
| **5.3.2 (Trilhas de Auditoria)** | Logs identificando autor, dados modificados, data/hora, meio e dispositivo | **Parcial** | Registra autor, data/hora, histórico de pendências e aceite em `psof3_alunos_termos`; falta captura de IP/dispositivo em trilha imutável no backend. |
| **5.4.1 / 5.4.2 (LGPD e Finalidade)** | Cumprimento integral da Lei 13.709/18 e base legal para coleta/divulgação | **Parcial (Onda 1 OK)** | Login discente, aceite explícito LGPD e sanitização por matrícula concluídos; pendente remoção de `./tcc/` do repositório Git externo (Onda 2). |
| **5.4.4 (Relações Contratuais / Terceiros)** | Cláusulas contratuais de proteção de dados com provedores/parceiros | **Não Conforme (Onda 2)** | Uso de VM Oracle Cloud pessoal e Firebase externo sem vínculo contratual institucional SENAI-SP (ACH-04). |
| **5.4.5 / 5.4.5.2.3 (Classificação e Sigilo)** | Classificação da informação e bloqueio de compartilhamento não autorizado | **Parcial (App Conforme)** | Portal, APIs e Firestore bloqueiam acesso não autorizado; apenas o rastreamento de `./tcc/` no GitHub aguarda desacoplamento na Onda 2 (ACH-05). |
| **5.5.2 / 5.5.3 (Disponibilidade e DR)** | Padrões de qualidade e Plano de Recuperação de Desastres | **Parcial** | Escrita atômica, backup espelhado (`avaliacoes.backup.json`) e Firestore; falta plano formal de DR em infraestrutura homologada. |
| **5.6.2 (Autenticidade e Criptografia)** | Mecanismos criptográficos e identificação inequívoca de manipulação | **Conforme** | HTTPS/TLS, JWT Firebase, backend *fail-closed* por padrão, mascaramento de API key e **Fernet** (`enc:fernet:`) para segredos no `.env` (ACH-03). |
| **5.7.2 / 5.7.3 (Propriedade Intelectual)** | Ativos e códigos sob titularidade SESI-SP/SENAI-SP; vedada cópia indevida | **Parcial (Onda 2)** | Código institucional, porém ainda hospedado em conta GitHub pessoal e com entregas `./tcc/` rastreadas para deploy da VM (ACH-05). |
| **6.2 (Login e Senha)** | Credenciais individuais, intransferíveis e sob gestão corporativa | **Parcial (Onda 2)** | Termo discente e Firestore exigem credencial individual intransferível; aguarda SSO Entra ID / Meu Senai e rotação do token em `.git/config`. |
| **6.3 / 7 (Ativos e Monitoramento)** | Uso exclusivo corporativo em ativos homologados sob monitoramento | **Não Conforme (Onda 2)** | Execução em VM externa particular fora da governança e monitoramento da GSTI (ACH-04). |

### 5.2. Conformidade com a Política de Uso de IAG na Educação do SENAI-SP (Dez/2025)

| Item da Política de IAG | Requisito da Norma | Situação Atual | Evidência / Lacuna Remanescente |
| :--- | :--- | :---: | :--- |
| **4.1 / 4.2 (Ferramentas Homologadas)** | Proibido uso de IAG não preconizada/homologada pela GSTI | **Parcial (Onda 2)** | Camada 2 (Gemini) **desativada por padrão** (`USAR_GEMINI_IAG=false`), operando em modo 100% determinístico até homologação da GSTI. |
| **4.3 / 5.6.6 (Contas Institucionais)** | Uso exclusivo via Google Workspace for Education ou Microsoft Enterprise | **Parcial (Onda 2)** | Sem chamadas IAG em modo padrão; caso ativada, requer migração de chave pessoal para endpoint corporativo homologado (ACH-04). |
| **5.2 (Supervisão Humana)** | Tecnologia complementar; decisão pedagógica e autoria final sempre humanas | **Conforme** | Itens `3.1`/`3.2` iniciam bloqueados (`0.0`); notas, rubricas e pareceres são revisados e validados pela banca docente. |
| **5.3.2 / 5.3.3 (Transparência)** | Declaração visível de ferramenta, finalidade e grau de intervenção humana | **Conforme** | Avisos explícitos inseridos no `StudentLandingPage.tsx`, `ModalAcessoAluno.tsx`, Ficha MSEP (PDF) e Dossiê Analítico (PDF/MD) (ACH-06). |
| **5.3.4 (Reporte à Coordenação)** | Práticas recorrentes/inovadoras com IAG reportadas à Coordenação | **Em Andamento** | Relatório técnico formalizado para submissão à Coordenação Pedagógica e à GSTI. |
| **5.6.5 / 5.7.1 (LGPD na IAG / Anonimização)** | Proibida inserção de nomes/matrículas em IAG; anonimização obrigatória | **Conforme** | Função legada `_enriquecer_com_gemini_opcional` removida; `enriquecer_auditoria_gemini` envia apenas métricas técnicas anonimizadas. |
| **5.8 / 5.9 (Viés e Equidade Digital)** | Análise ética contra vieses e acesso equitativo na infraestrutura SENAI-SP | **Conforme** | Auditoria baseada em rubricas MSEP objetivas revisadas por banca plural; interface web responsiva compatível com laboratórios. |
| **5.10.1 (Formação Continuada)** | Curso obrigatório *"Ética na Inteligência Artificial"* (Escola SENAI Online) | **A Comprovar (Onda 3)** | Formalizar arquivamento do certificado dos docentes participantes junto à Coordenação Pedagógica. |
| **6.5 / 6.8 (Avaliação e Documentação)** | IAG como apoio sem substituir avaliação humana; revisão das atas/fichas | **Conforme** | Gera pré-diagnóstico técnico e perguntas de arguição; emissão final de fichas e atas é 100% validada pela banca. |
| **6.6 (Análise de Dados Educacionais)** | Vedado expor ranking ou comparativo público de desempenho de alunos | **Conforme** | Visitantes veem apenas cronograma público; aluno autenticado acessa exclusivamente o próprio grupo e critérios individuais MSEP (ACH-01). |

---

## 6. Plano de Adequação em 3 Ondas — Status Atualizado

### Onda 1 — Hardening Técnico, LGPD Discente e Transparência IAG (**CONCLUÍDA E VERIFICADA — 10/12/2026**)
1. **Proteção de Endpoints, *Fail-Closed* e Fernet (ACH-02 e ACH-03 — Concluído):** `validar_permissao_docente_backend()` alterado para *fail-closed* por padrão; Bearer Token docente obrigatório em `GET /api/config`, `GET /api/arquivos/*`, `GET /api/bancas/{id}/arquivos` e `GET /api/bancas/{id}/revisados`; `gemini_api_key` mascarada (`••••••••`) e segredos do `.env` cifrados em repouso com **Fernet** (`crypto_utils.py`).
2. **Privacidade LGPD e Termos Discentes (ACH-01 — Concluído):** Cadastro/login de aluno (`ModalAcessoAluno.tsx` / `alunoAuth.ts`), coleção `psof3_alunos_termos/{uid}` e trava `hasAcceptedStudentTerms()` no `firestore.rules`, sanitização de `GET /api/bancas` por identidade e desbloqueio exclusivo do grupo da matrícula no `StudentLandingPage.tsx`.
3. **Higienização e Transparência IAG (ACH-06 — Concluído):** Função legada `_enriquecer_com_gemini_opcional()` removida; Camada 2 desativada por padrão (`USAR_GEMINI_IAG=false`); avisos 5.3.2/5.3.3 aplicados ao Portal, Ficha MSEP PDF e Dossiê PDF/MD.
4. **Evidência de Verificação Técnica:** `pytest backend/tests/test_backend.py -v` (**20 passed in 17.56s**); `npx oxlint` (**0 errors**); `npx vite build` (**2.122 módulos compilados em 3.49s**).

### Onda 2 — Alinhamento Institucional, Infraestrutura e Repositório (**Pendente — Deliberação GSTI**)
1. **Hospedagem e Banco de Dados Homologados (ACH-04 — PSI 5.4.4 / 6.3):** Migrar a VM Oracle Cloud (`147.15.2.73`) e o Firebase externo para ambiente institucional SENAI-SP (Azure / GCP corporativo com backup gerenciado e DR).
2. **Identidade Única Corporativa (ACH-04 — PSI 6.2 / IAG 4.3):** Integrar autenticação docente e discente via **Microsoft Entra ID (`@docente.senai.br` / `@aluno.senai.br`)** ou **Google Workspace for Education (Portal Meu Senai)**, aposentando contas `@gmail.com` / `@hotmail.com`.
3. **Desacoplamento de `./tcc/` no Git e Rotação de Token (ACH-05 — PSI 5.4.5 / 5.7.2):** Migrar o repositório para organização institucional privada, desacoplar `./tcc/`, `avaliacoes.json` e `downloads_relatorios/` (`78` arquivos atualmente versionados para o auto-deploy da VM) para storage corporativo persistente, e revogar/rotacionar o token OAuth presente nas URLs remotas de `.git/config`.
4. **Definição sobre IAG em Produção (IAG 4.1 / 5.6.6):** Deliberação da GSTI entre conectar a Camada 2 a endpoint corporativo homologado (Azure OpenAI / Vertex AI institucional) ou manter o sistema em **Modo 100% Determinístico (`USAR_GEMINI_IAG=false`)**.

### Onda 3 — Governança Pedagógica (**Em Andamento — Coordenação Pedagógica • Unidade 794**)
1. **Registro Formal e Formação Continuada:** Protocolar este relatório na Coordenação Pedagógica (IAG 5.3.4) e arquivar os certificados do curso obrigatório *"Ética na Inteligência Artificial"* (IAG 5.10.1) dos docentes participantes.
2. **Termo de Ciência Discente (Operacionalizado):** Já implementado diretamente no fluxo de acesso do Portal dos Alunos (`ModalAcessoAluno.tsx` / `psof3_alunos_termos`), garantindo ciência formal sobre auditoria automatizada, supervisão humana soberana e sigilo LGPD.
