# HANDOFF — Sistema de Auditoria & Bancas TCC (PSOF3 — SENAI Ourinhos)

## 1. Estado Atual e Versão
- **Versão:** `v1.1.0` • **Branch principal:** `master` (espelhada em `main` nos remotes `origin` e `bancas_remote`).
- **Produção VM Oracle Cloud:** `https://bancas.147.15.2.73.sslip.io/` (FastAPI + React/Vite servidos via HTTPS/Caddy).
- **Saúde:** 25/25 testes automatizados no backend (`pytest`) e build frontend (`oxlint` + `vite build`) aprovados.

## 2. Concluído na Sessão 52 (14/12/2026)
- **Parâmetros da Auditoria no padrão da Ficha de Avaliação (`ParametrosAuditoriaView.tsx`):** sub-abas por Pilar (`Pilar 1 • TCC`, `Pilar 2 • Sistema`, `Pilar 3 • Apresentação`, `Pilar 4 • Participação` e `Todos`), linhas espelho para os 18 itens (`1.1` a `4.2`) com expansão inline, 14 checkboxes ABNT (`1.1`), 7 checkboxes de roteiro de slides (`3.3`), guia editável do Pitch (`3.2`) e whitelists (`2.3`).
- **Motor 100% Configurável + Detalhamento Regra-a-Regra (`auditoria_parametros.py`, `tcc_auditor.py`, `auditoria_profunda.py`, `models.py`):** cálculo de todos os itens (`1.1`–`4.2`) lido do perfil ativo (incluindo reconhecimento BaaS/Serverless no `2.1`, subtópicos de viabilidade no `1.6`, Backlog/Cronograma no `1.8` e bônus/desconto por commits no `2.5`), com retrocompatibilidade automática v1 → v2.
- **Transparência na Ficha de Avaliação (`App.tsx`):** bloco expansível **"Detalhamento do Cálculo — Regra a Regra"** mostrando parcelas somadas e descontadas por critério.

## 3. Decisões Técnicas e Arquivos Principais
- `backend/app/models.py`: adicionado `DetalheRegraRubrica` em `RubricaItemAvaliacao`.
- `backend/app/auditoria_parametros.py`: modelos granulares `ParametrosPilar1Tcc`..`ParametrosPilar4Participacao` hidratados de fábrica em `leve`, `normal` e `rigoroso`.
- `backend/app/tcc_auditor.py`: motor determinístico parametrizado com `detalhamento_regras` e quantidade configurável de perguntas da sabatina (`3.1`).
- `frontend/src/components/ParametrosAuditoriaView.tsx` e `frontend/src/types.ts`: interface espelho da Ficha MSEP.

## 4. Próximos Passos Imediatos
- Realizar reauditoria nas bancas pendentes pela aba `Parâmetros da Auditoria` para popular o detalhamento regra-a-regra nos grupos ativos, se desejado.
- Desabilitar futuramente a flag temporária `HABILITAR_MODO_SIMULACAO_ALUNO` após encerrar os testes de visão LGPD do portal do aluno.
