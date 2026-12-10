/**
 * Controle de Versão Oficial — SENAI Ourinhos - Central de Agentes Inteligentes (Avaliador TCC PSOF3)
 */
export const APP_VERSION = '1.1.0';

export const APP_RELEASE_DATE = '2026-12-10';

export interface ReleaseNote {
  version: string;
  date: string;
  highlights: string[];
}

export const VERSION_HISTORY: ReleaseNote[] = [
  {
    version: '1.1.0',
    date: '10/12/2026',
    highlights: [
      'Onda 1 de Hardening e Conformidade Normativa (PSI v.05, LGPD Lei nº 13.709/2018 e Política de IAG SENAI-SP Dez/2025).',
      'Portal Discente com Cadastro/Login, vinculação por Matrícula e aceite obrigatório da Política de Acesso, Privacidade (LGPD) e Termos e Condições (v1.0).',
      'Visitantes sem login visualizam apenas o cronograma público; alunos autenticados com termos aceitos visualizam exclusivamente as notas e Critérios MSEP do próprio grupo.',
      'Autenticação backend fail-closed por padrão, proteção Bearer nas rotas de arquivos/configuração, criptografia Fernet no .env, mascaramento de chaves e selos de Transparência de IA.',
    ],
  },
  {
    version: '1.0.0',
    date: '14/11/2026',
    highlights: [
      'Lançamento oficial do Agente Avaliador de Bancas TCC (PSOF3) — SENAI Ourinhos (Unidade 7.94).',
      'Leitura automática das 25 Bancas do Cronograma Oficial (Turmas I2DEV-A e I2DEV-B) e auditoria profunda da pasta ./tcc.',
      'Validação determinística do padrão CTDS-2026-02, Monografia ABNT (.docx/.pdf), Script SQL com contagem de registros por tabela (>= 20/tabela), Código-Fonte (.zip), Slides (.pptx), GitHub API e Deploy Online.',
      'Ficha MSEP Interativa (4 Pilares = 100%), gerador de Perguntas de Arguição Individual, sincronização com Firebase e exportação em PDF Oficial, Dossiê Markdown/PDF e Planilha Consolidada XLSX.',
    ],
  },
];
