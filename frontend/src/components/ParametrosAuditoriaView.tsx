import { Fragment, useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Award,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  Lock,
  Plus,
  Presentation,
  RefreshCw,
  RotateCcw,
  Save,
  Scale,
  Sliders,
  Sparkles,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { salvarParametrosAuditoriaFirestore } from '../services/bancaMultiAvaliador';
import type {
  AuditoriaParametrosConfigDoc,
  NivelMSEP,
  NivelRigorAuditoria,
  PerfilAuditoriaConfig,
} from '../types';

interface ParametrosAuditoriaViewProps {
  isProfessorTitular: boolean;
  onAbrirReauditoriaPendentes?: () => void;
}

type AbaPilarParametros = 'todos' | 'p1' | 'p2' | 'p3' | 'p4';

const SECOES_ABNT_OFICIAIS: string[] = [
  'Capa & Folha de Rosto',
  'Resumo & Abstract',
  'Sumário',
  'Introdução & Justificativa',
  'Fundamentação Teórica',
  'Metodologia',
  'Requisitos (RF / RNF)',
  'Modelagem de BD (MER/DER & Dicionário)',
  'Prototipação & Wireframes (Figma)',
  'Arquitetura & Stack',
  'Plano de Negócios & Viabilidade',
  'Rotinas e Relatório de Testes',
  'Backlog & Cronograma Ágil',
  'Conclusão & Referências ABNT',
];

const SECOES_ABNT_ESSENCIAIS = new Set<string>([
  'Capa & Folha de Rosto',
  'Sumário',
  'Introdução & Justificativa',
  'Metodologia',
  'Requisitos (RF / RNF)',
  'Modelagem de BD (MER/DER & Dicionário)',
  'Arquitetura & Stack',
  'Rotinas e Relatório de Testes',
  'Conclusão & Referências ABNT',
]);

const ETAPAS_ROTEIRO_OFICIAIS: string[] = [
  '1. Capa & Identificação (1 min)',
  '2. Contexto & Dor (1.5 min)',
  '3. Solução & Proposta (1.5 min)',
  '4. Arquitetura, Stack & BD (1.5 min)',
  '5. Plano de Negócio (2.5 min)',
  '6. Demonstração / Protótipo (5-8 min)',
  '7. Conclusão & Encerramento (1 min)',
];

const META_PERFIL: Record<
  NivelRigorAuditoria,
  {
    titulo: string;
    subtitulo: string;
    ativoClass: string;
    badgeClass: string;
  }
> = {
  leve: {
    titulo: 'Leve (Anti-Falso-Negativo)',
    subtitulo: 'Prioriza sistema e banco online funcionando, com descontos suaves em desvios formais.',
    ativoClass: 'border-sky-600 bg-sky-600 text-white shadow-md',
    badgeClass: 'border-sky-200 bg-sky-50 text-sky-800',
  },
  normal: {
    titulo: 'Normal (Padrão SENAI)',
    subtitulo: 'Equilíbrio oficial PSOF3 entre ABNT, banco em nuvem, CRUD e evidências de código.',
    ativoClass: 'border-slate-900 bg-slate-900 text-white shadow-md',
    badgeClass: 'border-slate-200 bg-slate-100 text-slate-800',
  },
  rigoroso: {
    titulo: 'Rigoroso (Auditoria Estrita)',
    subtitulo: 'Cobrança estrita em ABNT, massa de dados SQL, nomenclatura e segurança.',
    ativoClass: 'border-red-600 bg-red-600 text-white shadow-md',
    badgeClass: 'border-red-200 bg-red-50 text-red-800',
  },
};

interface DefinicaoItemRubrica {
  codigo: string;
  pilar: 1 | 2 | 3 | 4;
  titulo: string;
  pesoMax: number;
  modo: 'Automático IA' | 'Híbrido (Banca)' | 'PDF Oficial Turma';
}

const ITENS_FICHA_ESPELHO: DefinicaoItemRubrica[] = [
  { codigo: '1.1', pilar: 1, titulo: '1.1 Monografia & Normas ABNT / Entregas', pesoMax: 8.0, modo: 'Automático IA' },
  { codigo: '1.2', pilar: 1, titulo: '1.2 Engenharia de Requisitos (RF / RNF)', pesoMax: 3.0, modo: 'Automático IA' },
  { codigo: '1.3', pilar: 1, titulo: '1.3 Modelagem de Banco de Dados (MER / DER)', pesoMax: 3.0, modo: 'Automático IA' },
  { codigo: '1.4', pilar: 1, titulo: '1.4 Prototipação & UX/UI (Figma)', pesoMax: 3.0, modo: 'Automático IA' },
  { codigo: '1.5', pilar: 1, titulo: '1.5 Arquitetura & Justificativa da Stack', pesoMax: 3.0, modo: 'Automático IA' },
  { codigo: '1.6', pilar: 1, titulo: '1.6 Plano de Negócio & Viabilidade', pesoMax: 3.0, modo: 'Automático IA' },
  { codigo: '1.7', pilar: 1, titulo: '1.7 Rotinas e Relatório de Testes', pesoMax: 3.0, modo: 'Automático IA' },
  { codigo: '1.8', pilar: 1, titulo: '1.8 Backlog, Cronograma & Gestão Ágil', pesoMax: 4.0, modo: 'Automático IA' },
  { codigo: '2.1', pilar: 2, titulo: '2.1 Arquitetura Backend, APIs & Segurança', pesoMax: 10.0, modo: 'Automático IA' },
  { codigo: '2.2', pilar: 2, titulo: '2.2 Frontend, UI/UX & Integração API', pesoMax: 10.0, modo: 'Automático IA' },
  { codigo: '2.3', pilar: 2, titulo: '2.3 Banco de Dados Físico, CRUD & Persistência', pesoMax: 10.0, modo: 'Automático IA' },
  { codigo: '2.4', pilar: 2, titulo: '2.4 Deploy Online & Execução em Nuvem', pesoMax: 5.0, modo: 'Automático IA' },
  { codigo: '2.5', pilar: 2, titulo: '2.5 GitHub, Commits & Documentação README', pesoMax: 5.0, modo: 'Automático IA' },
  { codigo: '3.1', pilar: 3, titulo: '3.1 Sabatina Técnica & Arguição Individual', pesoMax: 6.0, modo: 'Híbrido (Banca)' },
  { codigo: '3.2', pilar: 3, titulo: '3.2 Pitch da Equipe & Tempo de Defesa', pesoMax: 5.0, modo: 'Híbrido (Banca)' },
  { codigo: '3.3', pilar: 3, titulo: '3.3 Material de Apresentação (Slides PPTX/PDF)', pesoMax: 4.0, modo: 'Automático IA' },
  { codigo: '4.1', pilar: 4, titulo: '4.1 Relatórios Semanais & Sprints', pesoMax: 8.0, modo: 'PDF Oficial Turma' },
  { codigo: '4.2', pilar: 4, titulo: '4.2 Participação Ativa & Frequência nas Aulas', pesoMax: 7.0, modo: 'PDF Oficial Turma' },
];

const BLOCOS_PILARES: {
  aba: Exclude<AbaPilarParametros, 'todos'>;
  pilar: 1 | 2 | 3 | 4;
  titulo: string;
  pesoLabel: string;
  regraGeral: string;
}[] = [
  {
    aba: 'p1',
    pilar: 1,
    titulo: '1. Pilar Documentação Técnica / TCC (Peso: 30,0 pts)',
    pesoLabel: '8 itens • Peso 30,00 pts',
    regraGeral: 'Qualquer item < corte Insuficiente retém a nota até correção',
  },
  {
    aba: 'p2',
    pilar: 2,
    titulo: '2. Pilar Sistema e Aplicação Desenvolvida (Peso: 40,0 pts)',
    pesoLabel: '5 itens • Peso 40,00 pts',
    regraGeral: 'Inclui Backend/BaaS, Frontend, BD Físico + Whitelists, Deploy e GitHub',
  },
  {
    aba: 'p3',
    pilar: 3,
    titulo: '3. Pilar Apresentação e Defesa para a Banca (Peso: 15,0 pts)',
    pesoLabel: '3 itens • Peso 15,00 pts',
    regraGeral: '3.1 e 3.2 iniciam Pendentes na banca ao vivo; 3.3 auditado automaticamente',
  },
  {
    aba: 'p4',
    pilar: 4,
    titulo: '4. Pilar Entregas Semanais e Participação (Peso: 15,0 pts)',
    pesoLabel: '2 itens • Peso 15,00 pts',
    regraGeral: 'Importado dos PDFs oficiais da turma por integrante',
  },
];

function calcularNivelSimulado(nota: number, pesoMax: number, perfil: PerfilAuditoriaConfig): NivelMSEP {
  if (pesoMax <= 0) return 'Pleno';
  const pct = (nota / pesoMax) * 100;
  if (pct < perfil.cortes_msep.corte_insuficiente_pct) return 'Insuficiente';
  if (pct < perfil.cortes_msep.corte_avancado_pct) return 'Pleno';
  return 'Avançado';
}

interface CampoNumeroProps {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  suffix?: string;
  disabled: boolean;
  onChange: (val: number) => void;
}

function CampoNumero({
  label,
  value,
  min,
  max,
  step = 0.05,
  suffix,
  disabled,
  onChange,
}: CampoNumeroProps) {
  return (
    <label className="block rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs">
      <span className="block font-semibold text-slate-700">
        {label}
        {suffix ? <span className="ml-1 text-[10px] font-normal text-slate-400">({suffix})</span> : null}
      </span>
      <input
        type="number"
        min={min}
        max={max}
        step={step}
        disabled={disabled}
        value={value}
        onChange={(e) => {
          const parsed = Number(e.target.value);
          onChange(Number.isFinite(parsed) ? parsed : min);
        }}
        className="mt-1 w-full rounded-md border border-slate-300 bg-slate-50 px-2 py-1 font-mono text-xs font-bold text-slate-900 focus:border-red-500 focus:bg-white focus:outline-none disabled:opacity-60"
      />
    </label>
  );
}

interface CampoToggleProps {
  label: string;
  hint?: string;
  checked: boolean;
  disabled: boolean;
  destaque?: 'padrao' | 'alerta';
  onChange: (val: boolean) => void;
}

function CampoToggle({
  label,
  hint,
  checked,
  disabled,
  destaque = 'padrao',
  onChange,
}: CampoToggleProps) {
  const cls =
    destaque === 'alerta'
      ? 'border-amber-300 bg-amber-50/70'
      : 'border-slate-200 bg-white';
  return (
    <label className={`flex cursor-pointer items-start justify-between gap-3 rounded-lg border px-3 py-2 text-xs ${cls}`}>
      <span>
        <span className="block font-semibold text-slate-800">{label}</span>
        {hint ? <span className="mt-0.5 block text-[10px] text-slate-500">{hint}</span> : null}
      </span>
      <input
        type="checkbox"
        disabled={disabled}
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 h-4 w-4 shrink-0 accent-red-600"
      />
    </label>
  );
}

function resumoRegraItem(codigo: string, p: PerfilAuditoriaConfig): string[] {
  const doc = p.monografia_abnt;
  const ent = p.entregas_nomenclatura;
  const bd = p.banco_persistencia;
  const dep = p.deploy_github_slides;
  const p1 = p.pilar1_tcc;
  const p2 = p.pilar2_sistema;
  const p3 = p.pilar3_apresentacao;
  const p4 = p.pilar4_participacao;

  switch (codigo) {
    case '1.1':
      return [
        `${p1.secoes_abnt_obrigatorias.length}/14 seções obrigatórias (alvo nota cheia: ${doc.min_secoes_abnt_nota_cheia})`,
        `Pesos: ${doc.peso_secoes_abnt_pct}% Seções + ${doc.peso_formatacao_abnt_pct}% ABNT + ${Math.max(0, 100 - doc.peso_secoes_abnt_pct - doc.peso_formatacao_abnt_pct)}% Texto (≥${doc.min_palavras_avancado} pal.)`,
        `${ent.tolerar_sufixos_duplicados_pontuacao ? 'Tolera (1)/(2) nos nomes' : 'Exige nome literal'} • Desconto nom.: -${ent.desconto_nomenclatura_pct_1_1}%${p1.reter_por_formatacao_abnt_critica ? ' • Retém se ABNT crítica' : ''}`,
      ];
    case '1.2':
      return [
        `Avançado: ≥${doc.min_rfs_avancado} RFs + ≥${doc.min_rnfs_avancado} RNFs (${p1.item_1_2.nota_avancado.toFixed(2)} pts) • Excelência ≥${p1.item_1_2.min_rfs_excelencia} RFs (${p1.item_1_2.nota_excelencia.toFixed(2)} pts)`,
        `Só capítulo: ${p1.item_1_2.nota_pleno_secao.toFixed(2)} pts • Ausente: ${p1.item_1_2.nota_ausente.toFixed(2)} pts`,
      ];
    case '1.3':
      return [
        `MER/DER + ${p1.item_1_3.exigir_dicionario_dados ? 'Dicionário obrigatório + ' : ''}≥${p1.item_1_3.min_tabelas_pleno} tabelas SQL (Avançado ≥${p1.item_1_3.min_tabelas_avancado})`,
        `Aderência DER↔SQL mín: ${p1.item_1_3.min_der_aderencia_pct}% • Notas: ${p1.item_1_3.nota_completo_avancado.toFixed(2)} / ${p1.item_1_3.nota_completo_base.toFixed(2)} / ${p1.item_1_3.nota_parcial.toFixed(2)}`,
      ];
    case '1.4':
      return [
        `Link direto Figma: ${p1.item_1_4.nota_link_direto.toFixed(2)} pts • Telas/doc sem URL: ${p1.item_1_4.aceitar_telas_sem_link_externo ? `Nota cheia (${p1.item_1_4.nota_link_direto.toFixed(2)})` : `${p1.item_1_4.nota_mencao_telas.toFixed(2)} pts`}`,
        `Ausente: ${p1.item_1_4.nota_ausente.toFixed(2)} pts`,
      ];
    case '1.5':
      return [
        `Capítulo Arquitetura + Stack no código: ${p1.item_1_5.nota_completo.toFixed(2)} pts (${p1.item_1_5.exigir_capitulo_arquitetura ? 'Capítulo obrigatório' : 'Stack no código já basta'})`,
        `Só código: ${p1.item_1_5.nota_so_codigo.toFixed(2)} • Só doc: ${p1.item_1_5.nota_so_doc.toFixed(2)} • Ausente: ${p1.item_1_5.nota_ausente.toFixed(2)}`,
      ];
    case '1.6':
      return [
        `${p1.item_1_6.exigir_subtopicos_viabilidade ? `Exige ≥${p1.item_1_6.min_subtopicos_avancado} subtópicos (Público, Preço, Custos, Mercado)` : 'Seção de Plano de Negócio presente já pontua cheio'}`,
        `Completo: ${p1.item_1_6.nota_completo.toFixed(2)} • Parcial: ${p1.item_1_6.nota_parcial.toFixed(2)} • Ausente: ${p1.item_1_6.nota_ausente.toFixed(2)}`,
      ];
    case '1.7':
      return [
        `Relatório de Testes + ${p1.item_1_7.exigir_scripts_teste_zip_para_avancado ? 'scripts no .zip p/ Avançado' : 'sem obrigatoriedade de scripts no .zip'}`,
        `Doc+ZIP: ${p1.item_1_7.nota_doc_e_codigo.toFixed(2)} • Só Doc: ${p1.item_1_7.nota_somente_doc.toFixed(2)} • Só ZIP: ${p1.item_1_7.nota_somente_codigo.toFixed(2)}`,
      ];
    case '1.8':
      return [
        `${p1.item_1_8.exigir_backlog_e_cronograma ? 'Exige Backlog + Cronograma completos juntos' : 'Aceita Backlog ou Cronograma unificado'}`,
        `Completo: ${p1.item_1_8.nota_completo.toFixed(2)} • Parcial: ${p1.item_1_8.nota_parcial.toFixed(2)} • Ausente: ${p1.item_1_8.nota_ausente.toFixed(2)}`,
      ];
    case '2.1':
      return [
        `Base ${p2.item_2_1.nota_base.toFixed(1)} + ≥${p2.item_2_1.min_modulos_ou_rotas} módulos/rotas (+${p2.item_2_1.bonus_modulos_rotas.toFixed(1)}) + Auth (+${p2.item_2_1.bonus_auth.toFixed(1)}) + Valid (+${p2.item_2_1.bonus_validacao.toFixed(1)}) + Erros (+${p2.item_2_1.bonus_tratamento_erro.toFixed(1)})`,
        `${p2.item_2_1.reconhecer_baas_serverless ? `Reconhece BaaS/Serverless (+${p2.item_2_1.bonus_baas_serverless.toFixed(1)})` : 'Exige rotas backend dedicadas'} • Seg.: ${dep.penalizar_alerta_seguranca_backend ? `-${dep.desconto_alerta_seguranca_backend.toFixed(1)} pt` : 'Aviso'}`,
      ];
    case '2.2':
      return [
        `Base ${p2.item_2_2.nota_base.toFixed(1)} + Avançado (≥${p2.item_2_2.min_arquivos_avancado} arqs ou ≥${p2.item_2_2.min_paginas_avancado} págs: +${p2.item_2_2.bonus_estrutura_avancado.toFixed(1)})`,
        `Responsividade (+${p2.item_2_2.bonus_responsividade.toFixed(1)}) • Integração API/BD (+${p2.item_2_2.bonus_integracao_api.toFixed(1)})`,
      ];
    case '2.3':
      return [
        `BD Online (${p2.item_2_3.nota_bd_online_base.toFixed(1)} / RLS ${p2.item_2_3.nota_bd_online_com_rls_indices.toFixed(1)}) • 0 INSERTs: ${bd.tolerar_sql_sem_inserts_se_bd_online ? 'Tolerado (0)' : `-${bd.desconto_sql_zero_inserts.toFixed(2)} pt`}`,
        `Whitelists: ${bd.chaves_localstorage_whitelist.length} chaves UI/sessão • ${bd.hosts_banco_confiaveis_whitelist.length} hosts Cloud/VM`,
      ];
    case '2.4':
      return [
        `Deploy+BD rápido (<${p2.item_2_4.tempo_max_rapido_ms}ms): ${p2.item_2_4.nota_deploy_e_bd_rapido.toFixed(2)} • Lento: ${p2.item_2_4.nota_deploy_e_bd_lento.toFixed(2)} • Sem BD online: ${p2.item_2_4.nota_deploy_sem_bd_online.toFixed(2)}`,
        `Anti-bot / HTTP 401-403: ${dep.tratar_antibot_ou_403_como_aviso ? 'Tratado como aviso (OK)' : 'Penalizado como falha'}`,
      ];
    case '2.5':
      return [
        `Completo (README >${p2.item_2_5.min_readme_bytes_completo}B): ${p2.item_2_5.nota_completo_avancado.toFixed(2)} • Commits ≥${dep.min_commits_avancado} (+${p2.item_2_5.bonus_commits_avancado.toFixed(2)}) | <${dep.min_commits_pleno} (-${p2.item_2_5.desconto_poucos_commits.toFixed(2)})`,
        `Sem README: ${p2.item_2_5.nota_sem_readme.toFixed(2)} • Sem URL GitHub: ${p2.item_2_5.nota_sem_link_github.toFixed(2)}`,
      ];
    case '3.1':
      return [
        `Inicia Pendente (ao vivo) • Gera ${p3.item_3_1.qtd_perguntas_geradas} perguntas (${p3.item_3_1.foco_conceitual_arquitetura ? 'Foco Conceitual & Arquitetura' : 'Código'})`,
        `Atalhos na Banca: Insuf. ${p3.item_3_1.pct_sugerido_insuficiente}% • Pleno ${p3.item_3_1.pct_sugerido_pleno}% • Avanç. ${p3.item_3_1.pct_sugerido_avancado}%`,
      ];
    case '3.2':
      return [
        `Inicia Pendente (ao vivo) • Tempo alvo da apresentação: ${p3.item_3_2.tempo_minimo_min} a ${p3.item_3_2.tempo_maximo_min} min`,
        `${p3.item_3_2.criterios_guia_avaliador.length} critérios guia exibidos para a banca`,
      ];
    case '3.3':
      return [
        `${p3.item_3_3.etapas_obrigatorias_roteiro.length}/7 etapas obrigatórias • Avançado ≥${dep.min_slides_avancado} slides e ≥${p3.item_3_3.min_etapas_avancado} etapas (${p3.item_3_3.nota_excelente.toFixed(2)} / ${p3.item_3_3.nota_boa.toFixed(2)})`,
        `Máx ${p3.item_3_3.max_palavras_media_slide} palavras/slide • ${ent.exigir_pptx_alem_pdf ? 'Exige PPTX além do PDF' : 'Aceita só PDF'}`,
      ];
    case '4.1':
      return [
        `Importação automática dos PDFs de entregas semanais • Fallback sem PDF: ${p4.item_4_1_fallback_sem_pdf.toFixed(2)} pts`,
        `Retenção por Insuficiente no P4: ${p4.reter_nota_por_insuficiente_p4 ? 'Ativada' : 'Desativada (Diretriz SENAI)'}`,
      ];
    case '4.2':
      return [
        `Importação automática dos PDFs de frequência e participação • Fallback sem PDF: ${p4.item_4_2_fallback_sem_pdf.toFixed(2)} pts`,
        `Retenção por Insuficiente no P4: ${p4.reter_nota_por_insuficiente_p4 ? 'Ativada' : 'Desativada (Diretriz SENAI)'}`,
      ];
    default:
      return [];
  }
}

export function ParametrosAuditoriaView({
  isProfessorTitular,
  onAbrirReauditoriaPendentes,
}: ParametrosAuditoriaViewProps) {
  const [config, setConfig] = useState<AuditoriaParametrosConfigDoc | null>(null);
  const [snapshotSalvo, setSnapshotSalvo] = useState<string>('');
  const [perfilEditando, setPerfilEditando] = useState<NivelRigorAuditoria>('normal');
  const [abaPilar, setAbaPilar] = useState<AbaPilarParametros>('p1');
  const [itensAbertos, setItensAbertos] = useState<Record<string, boolean>>({ '1.1': true });
  const [simuladorAberto, setSimuladorAberto] = useState<boolean>(false);

  const [carregando, setCarregando] = useState<boolean>(true);
  const [salvando, setSalvando] = useState<boolean>(false);
  const [confirmarReset, setConfirmarReset] = useState<boolean>(false);
  const [mensagem, setMensagem] = useState<{ tipo: 'ok' | 'erro'; texto: string } | null>(null);

  // Inputs para adicionar chips nas whitelists (2.3) e critérios guia do Pitch (3.2)
  const [novaChaveWhitelist, setNovaChaveWhitelist] = useState('');
  const [novoHostWhitelist, setNovoHostWhitelist] = useState('');
  const [novoCriterioPitch, setNovoCriterioPitch] = useState('');

  // Estados do Simulador de Impacto em Tempo Real
  const [simSecoesAbnt, setSimSecoesAbnt] = useState<number>(12);
  const [simFormatacaoPct, setSimFormatacaoPct] = useState<number>(85);
  const [simPalavras, setSimPalavras] = useState<number>(3600);
  const [simZeroInsertsSql, setSimZeroInsertsSql] = useState<boolean>(true);
  const [simChavesLsMod, setSimChavesLsMod] = useState<number>(1);
  const [simDeployAntibot, setSimDeployAntibot] = useState<boolean>(true);

  const carregarParametros = useCallback(async () => {
    setCarregando(true);
    setMensagem(null);
    try {
      const dados = await api.getParametrosAuditoria();
      setConfig(dados);
      setPerfilEditando(dados.perfil_ativo || 'normal');
      setSnapshotSalvo(JSON.stringify({ perfil_ativo: dados.perfil_ativo, perfis: dados.perfis }));
    } catch (err) {
      setMensagem({
        tipo: 'erro',
        texto: err instanceof Error ? err.message : 'Falha ao carregar parâmetros da auditoria.',
      });
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => {
    void carregarParametros();
  }, [carregarParametros]);

  const possuiAlteracoes = useMemo(() => {
    if (!config || !snapshotSalvo) return false;
    return JSON.stringify({ perfil_ativo: config.perfil_ativo, perfis: config.perfis }) !== snapshotSalvo;
  }, [config, snapshotSalvo]);

  const perfilAtual = config ? config.perfis[perfilEditando] : null;

  const atualizarPerfil = (mutador: (p: PerfilAuditoriaConfig) => PerfilAuditoriaConfig) => {
    if (!isProfessorTitular) return;
    setConfig((prev) => {
      if (!prev) return prev;
      const atual = prev.perfis[perfilEditando];
      return {
        ...prev,
        perfis: {
          ...prev.perfis,
          [perfilEditando]: mutador(atual),
        },
      };
    });
  };

  const handleSalvar = async () => {
    if (!config || !isProfessorTitular) return;
    setSalvando(true);
    setMensagem(null);
    try {
      const salvo = await api.saveParametrosAuditoria(config);
      setConfig(salvo);
      setSnapshotSalvo(JSON.stringify({ perfil_ativo: salvo.perfil_ativo, perfis: salvo.perfis }));
      void salvarParametrosAuditoriaFirestore(salvo);
      setMensagem({
        tipo: 'ok',
        texto: `Parâmetros salvos com sucesso! Perfil ativo no motor: "${META_PERFIL[salvo.perfil_ativo].titulo}".`,
      });
    } catch (err) {
      setMensagem({
        tipo: 'erro',
        texto: err instanceof Error ? err.message : 'Erro ao salvar parâmetros da auditoria.',
      });
    } finally {
      setSalvando(false);
    }
  };

  const handleResetar = async () => {
    if (!isProfessorTitular) return;
    setSalvando(true);
    setConfirmarReset(false);
    setMensagem(null);
    try {
      const restaurado = await api.resetParametrosAuditoria();
      setConfig(restaurado);
      setPerfilEditando(restaurado.perfil_ativo);
      setSnapshotSalvo(
        JSON.stringify({ perfil_ativo: restaurado.perfil_ativo, perfis: restaurado.perfis }),
      );
      void salvarParametrosAuditoriaFirestore(restaurado);
      setMensagem({
        tipo: 'ok',
        texto: 'Todos os 3 perfis foram restaurados para os padrões de fábrica SENAI.',
      });
    } catch (err) {
      setMensagem({
        tipo: 'erro',
        texto: err instanceof Error ? err.message : 'Falha ao restaurar padrões.',
      });
    } finally {
      setSalvando(false);
    }
  };

  const simulacao = useMemo(() => {
    if (!perfilAtual) return null;
    const pDoc = perfilAtual.monografia_abnt;
    const pBd = perfilAtual.banco_persistencia;
    const pDep = perfilAtual.deploy_github_slides;
    const p23 = perfilAtual.pilar2_sistema.item_2_3;
    const p24 = perfilAtual.pilar2_sistema.item_2_4;

    const alvoSec = Math.max(1, Math.min(14, pDoc.min_secoes_abnt_nota_cheia));
    const ratioSec = Math.min(1, simSecoesAbnt / alvoSec);
    const ratioAbnt = Math.min(1, simFormatacaoPct / 100);
    const wSec = pDoc.peso_secoes_abnt_pct / 100;
    const wForm = pDoc.peso_formatacao_abnt_pct / 100;
    const wTxtMax = Math.max(0, 1 - wSec - wForm);
    const wTxt =
      simPalavras >= pDoc.min_palavras_avancado
        ? wTxtMax
        : simPalavras >= pDoc.min_palavras_pleno
        ? wTxtMax * 0.53
        : 0;
    const nota11 = Number((8.0 * Math.min(1, ratioSec * wSec + ratioAbnt * wForm + wTxt)).toFixed(2));
    const nivel11 = calcularNivelSimulado(nota11, 8.0, perfilAtual);

    let nota23Base = p23.nota_bd_online_base;
    if (simZeroInsertsSql && !pBd.tolerar_sql_sem_inserts_se_bd_online) {
      nota23Base = Math.max(4.5, Number((nota23Base - pBd.desconto_sql_zero_inserts).toFixed(2)));
    }
    let nota23 = nota23Base;
    if (simChavesLsMod > 0 && pBd.penalizar_localstorage_moderado) {
      const descMod = Math.min(
        pBd.desconto_localstorage_teto,
        Number((pBd.desconto_localstorage_base + pBd.desconto_localstorage_por_chave * simChavesLsMod).toFixed(2)),
      );
      nota23 = Math.max(5.0, Number((nota23Base - descMod).toFixed(2)));
    }
    const nivel23 = calcularNivelSimulado(nota23, 10.0, perfilAtual);

    const nota24 = simDeployAntibot
      ? pDep.tratar_antibot_ou_403_como_aviso
        ? p24.nota_deploy_e_bd_rapido
        : p24.nota_deploy_offline
      : p24.nota_deploy_e_bd_rapido;
    const nivel24 = calcularNivelSimulado(nota24, 5.0, perfilAtual);

    return { nota11, nivel11, nota23, nivel23, nota24, nivel24 };
  }, [
    perfilAtual,
    simSecoesAbnt,
    simFormatacaoPct,
    simPalavras,
    simZeroInsertsSql,
    simChavesLsMod,
    simDeployAntibot,
  ]);

  const badgeNivelSim = (nivel: NivelMSEP) => {
    const cls =
      nivel === 'Avançado'
        ? 'border-emerald-300 bg-emerald-100 text-emerald-800'
        : nivel === 'Pleno'
        ? 'border-sky-300 bg-sky-100 text-sky-800'
        : 'border-red-300 bg-red-100 text-red-800';
    return (
      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-extrabold uppercase ${cls}`}>
        {nivel}
      </span>
    );
  };

  if (carregando && !config) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center text-xs font-semibold text-slate-500">
        Carregando parâmetros e perfis de rigor da auditoria...
      </div>
    );
  }

  if (!config || !perfilAtual) {
    return (
      <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-xs text-red-800">
        {mensagem?.texto || 'Não foi possível carregar os parâmetros da auditoria.'}
      </div>
    );
  }

  const toggleItemAberto = (codigo: string) => {
    setItensAbertos((prev) => ({ ...prev, [codigo]: !prev[codigo] }));
  };

  const toggleTodosDoPilar = (pilar: 1 | 2 | 3 | 4, abrir: boolean) => {
    setItensAbertos((prev) => {
      const next = { ...prev };
      ITENS_FICHA_ESPELHO.filter((i) => i.pilar === pilar).forEach((i) => {
        next[i.codigo] = abrir;
      });
      return next;
    });
  };

  const adicionarItemWhitelist = (campo: 'chaves_localstorage_whitelist' | 'hosts_banco_confiaveis_whitelist') => {
    if (!isProfessorTitular) return;
    const bruto = campo === 'chaves_localstorage_whitelist' ? novaChaveWhitelist : novoHostWhitelist;
    const limpo = bruto.trim().toLowerCase();
    if (!limpo) return;
    atualizarPerfil((p) => {
      const listaAtual = p.banco_persistencia[campo];
      if (listaAtual.includes(limpo)) return p;
      return {
        ...p,
        banco_persistencia: {
          ...p.banco_persistencia,
          [campo]: [...listaAtual, limpo],
        },
      };
    });
    if (campo === 'chaves_localstorage_whitelist') setNovaChaveWhitelist('');
    else setNovoHostWhitelist('');
  };

  const removerItemWhitelist = (
    campo: 'chaves_localstorage_whitelist' | 'hosts_banco_confiaveis_whitelist',
    item: string,
  ) => {
    if (!isProfessorTitular) return;
    atualizarPerfil((p) => ({
      ...p,
      banco_persistencia: {
        ...p.banco_persistencia,
        [campo]: p.banco_persistencia[campo].filter((x) => x !== item),
      },
    }));
  };

  const toggleSecaoAbnt = (secao: string) => {
    if (!isProfessorTitular) return;
    atualizarPerfil((p) => {
      const atual = p.pilar1_tcc.secoes_abnt_obrigatorias;
      const existe = atual.includes(secao);
      const nova = existe
        ? atual.length > 1
          ? atual.filter((s) => s !== secao)
          : atual
        : SECOES_ABNT_OFICIAIS.filter((s) => s === secao || atual.includes(s));
      return {
        ...p,
        pilar1_tcc: {
          ...p.pilar1_tcc,
          secoes_abnt_obrigatorias: nova,
        },
      };
    });
  };

  const toggleEtapaRoteiroSlide = (etapa: string) => {
    if (!isProfessorTitular) return;
    atualizarPerfil((p) => {
      const atual = p.pilar3_apresentacao.item_3_3.etapas_obrigatorias_roteiro;
      const existe = atual.includes(etapa);
      const nova = existe
        ? atual.length > 1
          ? atual.filter((e) => e !== etapa)
          : atual
        : ETAPAS_ROTEIRO_OFICIAIS.filter((e) => e === etapa || atual.includes(e));
      return {
        ...p,
        pilar3_apresentacao: {
          ...p.pilar3_apresentacao,
          item_3_3: {
            ...p.pilar3_apresentacao.item_3_3,
            etapas_obrigatorias_roteiro: nova,
          },
        },
      };
    });
  };

  const renderPainelExpandidoItem = (codigo: string) => {
    const dis = !isProfessorTitular;
    const p1 = perfilAtual.pilar1_tcc;
    const doc = perfilAtual.monografia_abnt;
    const ent = perfilAtual.entregas_nomenclatura;
    const p2 = perfilAtual.pilar2_sistema;
    const bd = perfilAtual.banco_persistencia;
    const dep = perfilAtual.deploy_github_slides;
    const p3 = perfilAtual.pilar3_apresentacao;
    const p4 = perfilAtual.pilar4_participacao;

    switch (codigo) {
      case '1.1': {
        const pesoTextoRestante = Math.max(0, 100 - doc.peso_secoes_abnt_pct - doc.peso_formatacao_abnt_pct);
        return (
          <div className="space-y-4">
            <div className="rounded-xl border border-slate-200 bg-white p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-xs font-extrabold text-slate-900">
                    14 Seções / Capítulos ABNT Obrigatórios na Monografia
                  </h4>
                  <p className="text-[11px] text-slate-500">
                    Desmarque seções opcionais neste perfil de rigor ({p1.secoes_abnt_obrigatorias.length}/14 ativas).
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={dis}
                    onClick={() =>
                      atualizarPerfil((p) => ({
                        ...p,
                        pilar1_tcc: { ...p.pilar1_tcc, secoes_abnt_obrigatorias: [...SECOES_ABNT_OFICIAIS] },
                      }))
                    }
                    className="cursor-pointer rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1 text-[11px] font-bold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                  >
                    Marcar todas (14)
                  </button>
                  <button
                    type="button"
                    disabled={dis}
                    onClick={() =>
                      atualizarPerfil((p) => ({
                        ...p,
                        pilar1_tcc: {
                          ...p.pilar1_tcc,
                          secoes_abnt_obrigatorias: SECOES_ABNT_OFICIAIS.filter((s) => SECOES_ABNT_ESSENCIAIS.has(s)),
                        },
                      }))
                    }
                    className="cursor-pointer rounded-lg border border-sky-300 bg-sky-50 px-2.5 py-1 text-[11px] font-bold text-sky-800 hover:bg-sky-100 disabled:opacity-50"
                  >
                    Somente essenciais ({SECOES_ABNT_ESSENCIAIS.size})
                  </button>
                </div>
              </div>
              <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {SECOES_ABNT_OFICIAIS.map((sec) => {
                  const marcada = p1.secoes_abnt_obrigatorias.includes(sec);
                  return (
                    <label
                      key={sec}
                      className={`flex cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition ${
                        marcada
                          ? 'border-emerald-300 bg-emerald-50/70 text-emerald-950'
                          : 'border-slate-200 bg-slate-50 text-slate-500'
                      }`}
                    >
                      <input
                        type="checkbox"
                        disabled={dis}
                        checked={marcada}
                        onChange={() => toggleSecaoAbnt(sec)}
                        className="h-3.5 w-3.5 accent-emerald-600"
                      />
                      <span>{sec}</span>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <CampoNumero
                label="Mín. seções para nota cheia"
                value={doc.min_secoes_abnt_nota_cheia}
                min={4}
                max={14}
                step={1}
                suffix="4–14"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    monografia_abnt: { ...p.monografia_abnt, min_secoes_abnt_nota_cheia: Math.round(v) },
                  }))
                }
              />
              <CampoNumero
                label="Peso Seções ABNT"
                value={doc.peso_secoes_abnt_pct}
                min={10}
                max={90}
                step={1}
                suffix="%"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    monografia_abnt: { ...p.monografia_abnt, peso_secoes_abnt_pct: v },
                  }))
                }
              />
              <CampoNumero
                label="Peso Formatação ABNT"
                value={doc.peso_formatacao_abnt_pct}
                min={0}
                max={60}
                step={1}
                suffix="%"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    monografia_abnt: { ...p.monografia_abnt, peso_formatacao_abnt_pct: v },
                  }))
                }
              />
              <div className="rounded-lg border border-slate-200 bg-slate-100 px-2.5 py-2 text-xs">
                <span className="block font-semibold text-slate-700">Peso Extensão Textual (auto)</span>
                <p className="mt-1 font-mono text-sm font-extrabold text-slate-900">{pesoTextoRestante}%</p>
              </div>
              <CampoNumero
                label="Mín. palavras Avançado"
                value={doc.min_palavras_avancado}
                min={500}
                max={20000}
                step={100}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    monografia_abnt: { ...p.monografia_abnt, min_palavras_avancado: Math.round(v) },
                  }))
                }
              />
              <CampoNumero
                label="Mín. palavras Pleno"
                value={doc.min_palavras_pleno}
                min={200}
                max={10000}
                step={100}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    monografia_abnt: { ...p.monografia_abnt, min_palavras_pleno: Math.round(v) },
                  }))
                }
              />
              <CampoNumero
                label="Mín. Formatação ABNT s/ alerta"
                value={p1.min_abnt_score_sem_alerta_pct}
                min={30}
                max={100}
                step={1}
                suffix="%"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, min_abnt_score_sem_alerta_pct: v },
                  }))
                }
              />
              <CampoNumero
                label="Desconto nomenclatura CTDS"
                value={ent.desconto_nomenclatura_pct_1_1}
                min={0}
                max={30}
                step={0.5}
                suffix="% em 1.1"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    entregas_nomenclatura: { ...p.entregas_nomenclatura, desconto_nomenclatura_pct_1_1: v },
                  }))
                }
              />
              <CampoNumero
                label="Desconto DOCX só imagens"
                value={doc.desconto_docx_imagens_pct}
                min={0}
                max={40}
                step={1}
                suffix="%"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    monografia_abnt: { ...p.monografia_abnt, desconto_docx_imagens_pct: v },
                  }))
                }
              />
            </div>

            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              <CampoToggle
                label="Tolerar sufixos (1), (2) e pontuação extra nos nomes"
                hint="Gera aviso no parecer, mas não desconta pontos na rubrica 1.1."
                checked={ent.tolerar_sufixos_duplicados_pontuacao}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    entregas_nomenclatura: { ...p.entregas_nomenclatura, tolerar_sufixos_duplicados_pontuacao: v },
                  }))
                }
              />
              <CampoToggle
                label="Exigir arquivo editável .DOCX além do .PDF"
                checked={ent.exigir_docx_alem_pdf}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    entregas_nomenclatura: { ...p.entregas_nomenclatura, exigir_docx_alem_pdf: v },
                  }))
                }
              />
              <CampoToggle
                label="Exigir arquivo links.txt na entrega"
                checked={ent.exigir_links_txt}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    entregas_nomenclatura: { ...p.entregas_nomenclatura, exigir_links_txt: v },
                  }))
                }
              />
              <CampoToggle
                label="Penalizar DOCX composto apenas por imagens"
                checked={doc.penalizar_docx_somente_imagens}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    monografia_abnt: { ...p.monografia_abnt, penalizar_docx_somente_imagens: v },
                  }))
                }
              />
              <CampoToggle
                label="Reter nota automaticamente se ABNT ficar abaixo do mínimo"
                hint="Quando ativo, rebaixa 1.1 para Insuficiente caso formatação < mínimo sem alerta."
                checked={p1.reter_por_formatacao_abnt_critica}
                disabled={dis}
                destaque="alerta"
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, reter_por_formatacao_abnt_critica: v },
                  }))
                }
              />
            </div>
          </div>
        );
      }

      case '1.2':
        return (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <CampoNumero
              label="Mín. RFs p/ Avançado"
              value={doc.min_rfs_avancado}
              min={1}
              max={30}
              step={1}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  monografia_abnt: { ...p.monografia_abnt, min_rfs_avancado: Math.round(v) },
                }))
              }
            />
            <CampoNumero
              label="Mín. RFs p/ Nota Máxima (Excelência)"
              value={p1.item_1_2.min_rfs_excelencia}
              min={1}
              max={40}
              step={1}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_2: { ...p.pilar1_tcc.item_1_2, min_rfs_excelencia: Math.round(v) } },
                }))
              }
            />
            <CampoNumero
              label="Mín. RNFs p/ Avançado"
              value={doc.min_rnfs_avancado}
              min={1}
              max={20}
              step={1}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  monografia_abnt: { ...p.monografia_abnt, min_rnfs_avancado: Math.round(v) },
                }))
              }
            />
            <CampoNumero
              label="Nota Excelência"
              value={p1.item_1_2.nota_excelencia}
              min={0}
              max={3}
              suffix="máx 3,00"
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_2: { ...p.pilar1_tcc.item_1_2, nota_excelencia: v } },
                }))
              }
            />
            <CampoNumero
              label="Nota Avançado"
              value={p1.item_1_2.nota_avancado}
              min={0}
              max={3}
              suffix="máx 3,00"
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_2: { ...p.pilar1_tcc.item_1_2, nota_avancado: v } },
                }))
              }
            />
            <CampoNumero
              label="Nota Só Seção (Pleno)"
              value={p1.item_1_2.nota_pleno_secao}
              min={0}
              max={3}
              suffix="máx 3,00"
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_2: { ...p.pilar1_tcc.item_1_2, nota_pleno_secao: v } },
                }))
              }
            />
            <CampoNumero
              label="Nota Ausente"
              value={p1.item_1_2.nota_ausente}
              min={0}
              max={3}
              suffix="máx 3,00"
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_2: { ...p.pilar1_tcc.item_1_2, nota_ausente: v } },
                }))
              }
            />
          </div>
        );

      case '1.3':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <CampoNumero
                label="Mín. tabelas SQL (Pleno)"
                value={p1.item_1_3.min_tabelas_pleno}
                min={1}
                max={20}
                step={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_3: { ...p.pilar1_tcc.item_1_3, min_tabelas_pleno: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Mín. tabelas SQL (Avançado)"
                value={p1.item_1_3.min_tabelas_avancado}
                min={1}
                max={30}
                step={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_3: { ...p.pilar1_tcc.item_1_3, min_tabelas_avancado: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Mín. Aderência DER ↔ SQL"
                value={p1.item_1_3.min_der_aderencia_pct}
                min={0}
                max={100}
                step={5}
                suffix="%"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_3: { ...p.pilar1_tcc.item_1_3, min_der_aderencia_pct: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Completa + Avançado"
                value={p1.item_1_3.nota_completo_avancado}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_3: { ...p.pilar1_tcc.item_1_3, nota_completo_avancado: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Completa (Base Pleno/Av.)"
                value={p1.item_1_3.nota_completo_base}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_3: { ...p.pilar1_tcc.item_1_3, nota_completo_base: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Parcial"
                value={p1.item_1_3.nota_parcial}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_3: { ...p.pilar1_tcc.item_1_3, nota_parcial: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Ausente"
                value={p1.item_1_3.nota_ausente}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_3: { ...p.pilar1_tcc.item_1_3, nota_ausente: v } },
                  }))
                }
              />
            </div>
            <CampoToggle
              label="Exigir Dicionário de Dados além do diagrama MER/DER"
              hint="Se desmarcado, grupos com MER/DER e SQL válido não caem para parcial por falta do Dicionário."
              checked={p1.item_1_3.exigir_dicionario_dados}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_3: { ...p.pilar1_tcc.item_1_3, exigir_dicionario_dados: v } },
                }))
              }
            />
          </div>
        );

      case '1.4':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <CampoNumero
                label="Nota Link Direto Figma"
                value={p1.item_1_4.nota_link_direto}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_4: { ...p.pilar1_tcc.item_1_4, nota_link_direto: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Telas/Wireframes no Doc (sem URL)"
                value={p1.item_1_4.nota_mencao_telas}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_4: { ...p.pilar1_tcc.item_1_4, nota_mencao_telas: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Ausente"
                value={p1.item_1_4.nota_ausente}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_4: { ...p.pilar1_tcc.item_1_4, nota_ausente: v } },
                  }))
                }
              />
            </div>
            <CampoToggle
              label="Aceitar prints/wireframes no TCC com nota cheia mesmo sem link externo do Figma"
              hint="Útil quando o grupo exportou as telas direto no DOCX/PDF sem colocar a URL clicável."
              checked={p1.item_1_4.aceitar_telas_sem_link_externo}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_4: { ...p.pilar1_tcc.item_1_4, aceitar_telas_sem_link_externo: v } },
                }))
              }
            />
          </div>
        );

      case '1.5':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <CampoNumero
                label="Nota Completa (Doc + Stack)"
                value={p1.item_1_5.nota_completo}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_5: { ...p.pilar1_tcc.item_1_5, nota_completo: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Só Stack no Código"
                value={p1.item_1_5.nota_so_codigo}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_5: { ...p.pilar1_tcc.item_1_5, nota_so_codigo: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Só Capítulo no TCC"
                value={p1.item_1_5.nota_so_doc}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_5: { ...p.pilar1_tcc.item_1_5, nota_so_doc: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Ausente"
                value={p1.item_1_5.nota_ausente}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_5: { ...p.pilar1_tcc.item_1_5, nota_ausente: v } },
                  }))
                }
              />
            </div>
            <CampoToggle
              label="Exigir capítulo dedicado de Arquitetura & Stack no TCC"
              hint="Se desmarcado, stack comprovada no código (.zip) já recebe Nota Completa."
              checked={p1.item_1_5.exigir_capitulo_arquitetura}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_5: { ...p.pilar1_tcc.item_1_5, exigir_capitulo_arquitetura: v } },
                }))
              }
            />
          </div>
        );

      case '1.6':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <CampoNumero
                label="Mín. subtópicos (de 4)"
                value={p1.item_1_6.min_subtopicos_avancado}
                min={1}
                max={4}
                step={1}
                suffix="Público/Preço/Custo/Mercado"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_6: { ...p.pilar1_tcc.item_1_6, min_subtopicos_avancado: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Completa"
                value={p1.item_1_6.nota_completo}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_6: { ...p.pilar1_tcc.item_1_6, nota_completo: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Parcial"
                value={p1.item_1_6.nota_parcial}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_6: { ...p.pilar1_tcc.item_1_6, nota_parcial: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Ausente"
                value={p1.item_1_6.nota_ausente}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_6: { ...p.pilar1_tcc.item_1_6, nota_ausente: v } },
                  }))
                }
              />
            </div>
            <CampoToggle
              label="Exigir subtópicos de viabilidade (Público-Alvo, Precificação, Custos/ROI e Canvas/SWOT)"
              checked={p1.item_1_6.exigir_subtopicos_viabilidade}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_6: { ...p.pilar1_tcc.item_1_6, exigir_subtopicos_viabilidade: v } },
                }))
              }
            />
          </div>
        );

      case '1.7':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <CampoNumero
                label="Nota Doc + ZIP"
                value={p1.item_1_7.nota_doc_e_codigo}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_7: { ...p.pilar1_tcc.item_1_7, nota_doc_e_codigo: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Somente no TCC"
                value={p1.item_1_7.nota_somente_doc}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_7: { ...p.pilar1_tcc.item_1_7, nota_somente_doc: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Somente no Código"
                value={p1.item_1_7.nota_somente_codigo}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_7: { ...p.pilar1_tcc.item_1_7, nota_somente_codigo: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Ausente"
                value={p1.item_1_7.nota_ausente}
                min={0}
                max={3}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_7: { ...p.pilar1_tcc.item_1_7, nota_ausente: v } },
                  }))
                }
              />
            </div>
            <CampoToggle
              label="Exigir arquivos de teste automatizados no .zip para alcançar Nota Máxima"
              hint="Se desmarcado, grupos com casos de teste bem documentados no TCC já recebem nota máxima."
              checked={p1.item_1_7.exigir_scripts_teste_zip_para_avancado}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_7: { ...p.pilar1_tcc.item_1_7, exigir_scripts_teste_zip_para_avancado: v } },
                }))
              }
            />
          </div>
        );

      case '1.8':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <CampoNumero
                label="Nota Completa (Backlog + Cronograma)"
                value={p1.item_1_8.nota_completo}
                min={0}
                max={4}
                suffix="máx 4,00"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_8: { ...p.pilar1_tcc.item_1_8, nota_completo: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Parcial (Apenas um deles)"
                value={p1.item_1_8.nota_parcial}
                min={0}
                max={4}
                suffix="máx 4,00"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_8: { ...p.pilar1_tcc.item_1_8, nota_parcial: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Ausente"
                value={p1.item_1_8.nota_ausente}
                min={0}
                max={4}
                suffix="máx 4,00"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar1_tcc: { ...p.pilar1_tcc, item_1_8: { ...p.pilar1_tcc.item_1_8, nota_ausente: v } },
                  }))
                }
              />
            </div>
            <CampoToggle
              label="Exigir evidência explícita de Backlog/Sprints E Cronograma/Datas juntos"
              checked={p1.item_1_8.exigir_backlog_e_cronograma}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar1_tcc: { ...p.pilar1_tcc, item_1_8: { ...p.pilar1_tcc.item_1_8, exigir_backlog_e_cronograma: v } },
                }))
              }
            />
          </div>
        );

      case '2.1':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <CampoNumero
                label="Nota Base Backend"
                value={p2.item_2_1.nota_base}
                min={0}
                max={10}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_1: { ...p.pilar2_sistema.item_2_1, nota_base: v } },
                  }))
                }
              />
              <CampoNumero
                label="Mín. módulos ou rotas"
                value={p2.item_2_1.min_modulos_ou_rotas}
                min={1}
                max={20}
                step={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_1: { ...p.pilar2_sistema.item_2_1, min_modulos_ou_rotas: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Bônus Módulos/Rotas"
                value={p2.item_2_1.bonus_modulos_rotas}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_1: { ...p.pilar2_sistema.item_2_1, bonus_modulos_rotas: v } },
                  }))
                }
              />
              <CampoNumero
                label="Bônus Autenticação"
                value={p2.item_2_1.bonus_auth}
                min={0}
                max={4}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_1: { ...p.pilar2_sistema.item_2_1, bonus_auth: v } },
                  }))
                }
              />
              <CampoNumero
                label="Bônus Validação Inputs"
                value={p2.item_2_1.bonus_validacao}
                min={0}
                max={4}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_1: { ...p.pilar2_sistema.item_2_1, bonus_validacao: v } },
                  }))
                }
              />
              <CampoNumero
                label="Bônus Tratamento Erros"
                value={p2.item_2_1.bonus_tratamento_erro}
                min={0}
                max={4}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_1: { ...p.pilar2_sistema.item_2_1, bonus_tratamento_erro: v } },
                  }))
                }
              />
              <CampoNumero
                label="Bônus BaaS / Serverless"
                value={p2.item_2_1.bonus_baas_serverless}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_1: { ...p.pilar2_sistema.item_2_1, bonus_baas_serverless: v } },
                  }))
                }
              />
              <CampoNumero
                label="Desconto Alerta Segurança"
                value={dep.desconto_alerta_seguranca_backend}
                min={0}
                max={5}
                step={0.1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    deploy_github_slides: { ...p.deploy_github_slides, desconto_alerta_seguranca_backend: v },
                  }))
                }
              />
              <CampoNumero
                label="Piso c/ Alerta Segurança"
                value={p2.item_2_1.piso_com_alerta_seguranca}
                min={0}
                max={9}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_1: { ...p.pilar2_sistema.item_2_1, piso_com_alerta_seguranca: v } },
                  }))
                }
              />
            </div>
            <div className="grid gap-2.5 sm:grid-cols-2">
              <CampoToggle
                label="Reconhecer arquiteturas BaaS / Serverless (Supabase e Firebase)"
                hint="Evita falso negativo quando SPA React consome Supabase/Firebase diretamente sem servidor Express/PHP."
                checked={p2.item_2_1.reconhecer_baas_serverless}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_1: { ...p.pilar2_sistema.item_2_1, reconhecer_baas_serverless: v } },
                  }))
                }
              />
              <CampoToggle
                label="Aplicar desconto automático em alertas de segurança no código"
                hint="Ex.: chaves privadas expostas ou credenciais fixas detectadas."
                checked={dep.penalizar_alerta_seguranca_backend}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    deploy_github_slides: { ...p.deploy_github_slides, penalizar_alerta_seguranca_backend: v },
                  }))
                }
              />
            </div>
          </div>
        );

      case '2.2':
        return (
          <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <CampoNumero
              label="Nota Base Frontend"
              value={p2.item_2_2.nota_base}
              min={0}
              max={10}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar2_sistema: { ...p.pilar2_sistema, item_2_2: { ...p.pilar2_sistema.item_2_2, nota_base: v } },
                }))
              }
            />
            <CampoNumero
              label="Mín. arquivos (Avançado)"
              value={p2.item_2_2.min_arquivos_avancado}
              min={1}
              max={50}
              step={1}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar2_sistema: { ...p.pilar2_sistema, item_2_2: { ...p.pilar2_sistema.item_2_2, min_arquivos_avancado: Math.round(v) } },
                }))
              }
            />
            <CampoNumero
              label="Mín. páginas (Avançado)"
              value={p2.item_2_2.min_paginas_avancado}
              min={1}
              max={30}
              step={1}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar2_sistema: { ...p.pilar2_sistema, item_2_2: { ...p.pilar2_sistema.item_2_2, min_paginas_avancado: Math.round(v) } },
                }))
              }
            />
            <CampoNumero
              label="Bônus Estrutura Avanç."
              value={p2.item_2_2.bonus_estrutura_avancado}
              min={0}
              max={5}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar2_sistema: { ...p.pilar2_sistema, item_2_2: { ...p.pilar2_sistema.item_2_2, bonus_estrutura_avancado: v } },
                }))
              }
            />
            <CampoNumero
              label="Mín. arquivos (Pleno)"
              value={p2.item_2_2.min_arquivos_pleno}
              min={1}
              max={30}
              step={1}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar2_sistema: { ...p.pilar2_sistema, item_2_2: { ...p.pilar2_sistema.item_2_2, min_arquivos_pleno: Math.round(v) } },
                }))
              }
            />
            <CampoNumero
              label="Mín. páginas (Pleno)"
              value={p2.item_2_2.min_paginas_pleno}
              min={1}
              max={20}
              step={1}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar2_sistema: { ...p.pilar2_sistema, item_2_2: { ...p.pilar2_sistema.item_2_2, min_paginas_pleno: Math.round(v) } },
                }))
              }
            />
            <CampoNumero
              label="Bônus Estrutura Pleno"
              value={p2.item_2_2.bonus_estrutura_pleno}
              min={0}
              max={5}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar2_sistema: { ...p.pilar2_sistema, item_2_2: { ...p.pilar2_sistema.item_2_2, bonus_estrutura_pleno: v } },
                }))
              }
            />
            <CampoNumero
              label="Bônus Responsividade"
              value={p2.item_2_2.bonus_responsividade}
              min={0}
              max={4}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar2_sistema: { ...p.pilar2_sistema, item_2_2: { ...p.pilar2_sistema.item_2_2, bonus_responsividade: v } },
                }))
              }
            />
            <CampoNumero
              label="Bônus Integração API/BD"
              value={p2.item_2_2.bonus_integracao_api}
              min={0}
              max={4}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar2_sistema: { ...p.pilar2_sistema, item_2_2: { ...p.pilar2_sistema.item_2_2, bonus_integracao_api: v } },
                }))
              }
            />
          </div>
        );

      case '2.3':
        return (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <CampoNumero
                label="Nota BD Online + RLS/Índices"
                value={p2.item_2_3.nota_bd_online_com_rls_indices}
                min={0}
                max={10}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_3: { ...p.pilar2_sistema.item_2_3, nota_bd_online_com_rls_indices: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota BD Online Base"
                value={p2.item_2_3.nota_bd_online_base}
                min={0}
                max={10}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_3: { ...p.pilar2_sistema.item_2_3, nota_bd_online_base: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota SQL Local c/ INSERTs"
                value={p2.item_2_3.nota_sql_local_com_inserts}
                min={0}
                max={10}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_3: { ...p.pilar2_sistema.item_2_3, nota_sql_local_com_inserts: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Sem Tabelas SQL"
                value={p2.item_2_3.nota_sem_tabelas_sql}
                min={0}
                max={10}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_3: { ...p.pilar2_sistema.item_2_3, nota_sem_tabelas_sql: v } },
                  }))
                }
              />
              <CampoNumero
                label="Mín. INSERTs ref./tabela"
                value={bd.min_inserts_por_tabela_referencia}
                min={0}
                max={200}
                step={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, min_inserts_por_tabela_referencia: Math.round(v) },
                  }))
                }
              />
              <CampoNumero
                label="Desconto .sql c/ 0 INSERTs"
                value={bd.desconto_sql_zero_inserts}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, desconto_sql_zero_inserts: v },
                  }))
                }
              />
              <CampoNumero
                label="Desconto tabela sem INSERT"
                value={bd.desconto_tabela_sem_insert}
                min={0}
                max={2}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, desconto_tabela_sem_insert: v },
                  }))
                }
              />
              <CampoNumero
                label="Teto desc. parcial INSERTs"
                value={bd.teto_desconto_parcial_inserts}
                min={0}
                max={4}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, teto_desconto_parcial_inserts: v },
                  }))
                }
              />
              <CampoNumero
                label="Mín. Ciclo CRUD no código"
                value={bd.percentual_min_ciclo_crud}
                min={10}
                max={100}
                step={5}
                suffix="%"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, percentual_min_ciclo_crud: Math.round(v) },
                  }))
                }
              />
              <CampoNumero
                label="LocalStorage mod. (Base / Chave / Teto)"
                value={bd.desconto_localstorage_base}
                min={0}
                max={5}
                suffix={`+${bd.desconto_localstorage_por_chave}/ch`}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, desconto_localstorage_base: v },
                  }))
                }
              />
              <CampoNumero
                label="LocalStorage: acréscimo/chave"
                value={bd.desconto_localstorage_por_chave}
                min={0}
                max={2}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, desconto_localstorage_por_chave: v },
                  }))
                }
              />
              <CampoNumero
                label="Teto desc. LocalStorage mod."
                value={bd.desconto_localstorage_teto}
                min={0}
                max={6}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, desconto_localstorage_teto: v },
                  }))
                }
              />
            </div>

            <div className="grid gap-2.5 sm:grid-cols-3">
              <CampoToggle
                label="Tolerar .sql sem INSERTs se BD online ativo"
                checked={bd.tolerar_sql_sem_inserts_se_bd_online}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, tolerar_sql_sem_inserts_se_bd_online: v },
                  }))
                }
              />
              <CampoToggle
                label="Penalizar localStorage secundário (moderado)"
                checked={bd.penalizar_localstorage_moderado}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, penalizar_localstorage_moderado: v },
                  }))
                }
              />
              <CampoToggle
                label="Penalizar JSON local como banco no servidor"
                checked={bd.penalizar_json_local_servidor}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    banco_persistencia: { ...p.banco_persistencia, penalizar_json_local_servidor: v },
                  }))
                }
              />
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                <h4 className="text-xs font-extrabold text-slate-900">
                  Whitelist de Chaves <code>localStorage</code> (UI / Sessão / Preferências)
                </h4>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Chaves contendo estes termos são tratadas como interface/autenticação e geram 0 penalidade.
                </p>
                <div className="mt-2.5 flex gap-2">
                  <input
                    type="text"
                    disabled={dis}
                    value={novaChaveWhitelist}
                    onChange={(e) => setNovaChaveWhitelist(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        adicionarItemWhitelist('chaves_localstorage_whitelist');
                      }
                    }}
                    placeholder="Ex.: cart_ui, sidebar_open..."
                    className="flex-1 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs focus:border-red-500 focus:bg-white focus:outline-none disabled:opacity-60"
                  />
                  <button
                    type="button"
                    disabled={dis}
                    onClick={() => adicionarItemWhitelist('chaves_localstorage_whitelist')}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-800 disabled:opacity-50"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Adicionar
                  </button>
                </div>
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {bd.chaves_localstorage_whitelist.map((item) => (
                    <span
                      key={item}
                      className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-emerald-900"
                    >
                      {item}
                      {isProfessorTitular && (
                        <button
                          type="button"
                          onClick={() => removerItemWhitelist('chaves_localstorage_whitelist', item)}
                          aria-label={`Remover ${item}`}
                          className="cursor-pointer rounded-full p-0.5 text-emerald-700 hover:bg-emerald-200/70"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      )}
                    </span>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-3.5">
                <h4 className="text-xs font-extrabold text-slate-900">
                  Whitelist de Hosts Cloud &amp; VMs Confiáveis para Banco de Dados
                </h4>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Domínios/IPs reconhecidos automaticamente (ex.: VM Oracle 147.15.2.73, sslip.io, site.je, supabase.co).
                </p>
                <div className="mt-2.5 flex gap-2">
                  <input
                    type="text"
                    disabled={dis}
                    value={novoHostWhitelist}
                    onChange={(e) => setNovoHostWhitelist(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        adicionarItemWhitelist('hosts_banco_confiaveis_whitelist');
                      }
                    }}
                    placeholder="Ex.: vercel-storage.com, tidbcloud.com..."
                    className="flex-1 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs focus:border-red-500 focus:bg-white focus:outline-none disabled:opacity-60"
                  />
                  <button
                    type="button"
                    disabled={dis}
                    onClick={() => adicionarItemWhitelist('hosts_banco_confiaveis_whitelist')}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-800 disabled:opacity-50"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Adicionar
                  </button>
                </div>
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {bd.hosts_banco_confiaveis_whitelist.map((item) => (
                    <span
                      key={item}
                      className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-indigo-900"
                    >
                      {item}
                      {isProfessorTitular && (
                        <button
                          type="button"
                          onClick={() => removerItemWhitelist('hosts_banco_confiaveis_whitelist', item)}
                          aria-label={`Remover ${item}`}
                          className="cursor-pointer rounded-full p-0.5 text-indigo-700 hover:bg-indigo-200/70"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      )}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>
        );

      case '2.4':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <CampoNumero
                label="Latência rápida máx"
                value={p2.item_2_4.tempo_max_rapido_ms}
                min={300}
                max={15000}
                step={100}
                suffix="ms"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_4: { ...p.pilar2_sistema.item_2_4, tempo_max_rapido_ms: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Deploy + BD Rápido"
                value={p2.item_2_4.nota_deploy_e_bd_rapido}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_4: { ...p.pilar2_sistema.item_2_4, nota_deploy_e_bd_rapido: v } },
                  }))
                }
              />
              <CampoNumero
                label="Deploy + BD Lento"
                value={p2.item_2_4.nota_deploy_e_bd_lento}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_4: { ...p.pilar2_sistema.item_2_4, nota_deploy_e_bd_lento: v } },
                  }))
                }
              />
              <CampoNumero
                label="Deploy sem BD Online"
                value={p2.item_2_4.nota_deploy_sem_bd_online}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_4: { ...p.pilar2_sistema.item_2_4, nota_deploy_sem_bd_online: v } },
                  }))
                }
              />
              <CampoNumero
                label="Deploy Offline"
                value={p2.item_2_4.nota_deploy_offline}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_4: { ...p.pilar2_sistema.item_2_4, nota_deploy_offline: v } },
                  }))
                }
              />
              <CampoNumero
                label="Sem URL de Deploy"
                value={p2.item_2_4.nota_sem_url_deploy}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_4: { ...p.pilar2_sistema.item_2_4, nota_sem_url_deploy: v } },
                  }))
                }
              />
            </div>
            <CampoToggle
              label="Tratar desafio anti-bot / HTTP 401/403 (InfinityFree, Vercel) como aviso (não falha)"
              checked={dep.tratar_antibot_ou_403_como_aviso}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  deploy_github_slides: { ...p.deploy_github_slides, tratar_antibot_ou_403_como_aviso: v },
                }))
              }
            />
          </div>
        );

      case '2.5':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
              <CampoNumero
                label="Mín. commits Avançado"
                value={dep.min_commits_avancado}
                min={1}
                max={200}
                step={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    deploy_github_slides: { ...p.deploy_github_slides, min_commits_avancado: Math.round(v) },
                  }))
                }
              />
              <CampoNumero
                label="Mín. commits Pleno"
                value={dep.min_commits_pleno}
                min={0}
                max={100}
                step={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    deploy_github_slides: { ...p.deploy_github_slides, min_commits_pleno: Math.round(v) },
                  }))
                }
              />
              <CampoNumero
                label="Bônus commits Avançado"
                value={p2.item_2_5.bonus_commits_avancado}
                min={0}
                max={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_5: { ...p.pilar2_sistema.item_2_5, bonus_commits_avancado: v } },
                  }))
                }
              />
              <CampoNumero
                label="Desconto poucos commits"
                value={p2.item_2_5.desconto_poucos_commits}
                min={0}
                max={2}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_5: { ...p.pilar2_sistema.item_2_5, desconto_poucos_commits: v } },
                  }))
                }
              />
              <CampoNumero
                label="Mín. tamanho README"
                value={p2.item_2_5.min_readme_bytes_completo}
                min={100}
                max={10000}
                step={100}
                suffix="bytes"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_5: { ...p.pilar2_sistema.item_2_5, min_readme_bytes_completo: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Completo + README grande"
                value={p2.item_2_5.nota_completo_avancado}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_5: { ...p.pilar2_sistema.item_2_5, nota_completo_avancado: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Completo (README enxuto)"
                value={p2.item_2_5.nota_completo_base}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_5: { ...p.pilar2_sistema.item_2_5, nota_completo_base: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota GitHub + README simples"
                value={p2.item_2_5.nota_github_e_readme_simples}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_5: { ...p.pilar2_sistema.item_2_5, nota_github_e_readme_simples: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Sem README"
                value={p2.item_2_5.nota_sem_readme}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_5: { ...p.pilar2_sistema.item_2_5, nota_sem_readme: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Sem Link GitHub"
                value={p2.item_2_5.nota_sem_link_github}
                min={0}
                max={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar2_sistema: { ...p.pilar2_sistema, item_2_5: { ...p.pilar2_sistema.item_2_5, nota_sem_link_github: v } },
                  }))
                }
              />
            </div>
            <CampoToggle
              label="Penalizar quando o link do GitHub não foi preenchido no links.txt"
              checked={p2.item_2_5.penalizar_github_ausente_no_links}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar2_sistema: { ...p.pilar2_sistema, item_2_5: { ...p.pilar2_sistema.item_2_5, penalizar_github_ausente_no_links: v } },
                }))
              }
            />
          </div>
        );

      case '3.1':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <CampoNumero
                label="Qtd perguntas geradas (Sabatina)"
                value={p3.item_3_1.qtd_perguntas_geradas}
                min={2}
                max={6}
                step={1}
                suffix="2 a 6"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_1: { ...p.pilar3_apresentacao.item_3_1, qtd_perguntas_geradas: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="% Sugerido — Insuficiente"
                value={p3.item_3_1.pct_sugerido_insuficiente}
                min={0}
                max={60}
                step={5}
                suffix="% de 6,0"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_1: { ...p.pilar3_apresentacao.item_3_1, pct_sugerido_insuficiente: v } },
                  }))
                }
              />
              <CampoNumero
                label="% Sugerido — Pleno"
                value={p3.item_3_1.pct_sugerido_pleno}
                min={40}
                max={90}
                step={5}
                suffix="% de 6,0"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_1: { ...p.pilar3_apresentacao.item_3_1, pct_sugerido_pleno: v } },
                  }))
                }
              />
              <CampoNumero
                label="% Sugerido — Avançado"
                value={p3.item_3_1.pct_sugerido_avancado}
                min={70}
                max={100}
                step={5}
                suffix="% de 6,0"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_1: { ...p.pilar3_apresentacao.item_3_1, pct_sugerido_avancado: v } },
                  }))
                }
              />
            </div>
            <CampoToggle
              label="Priorizar perguntas de entendimento conceitual e arquitetura (cliente-servidor, nuvem, auth)"
              checked={p3.item_3_1.foco_conceitual_arquitetura}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_1: { ...p.pilar3_apresentacao.item_3_1, foco_conceitual_arquitetura: v } },
                }))
              }
            />
          </div>
        );

      case '3.2':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <CampoNumero
                label="Tempo Mínimo de Apresentação"
                value={p3.item_3_2.tempo_minimo_min}
                min={5}
                max={40}
                step={1}
                suffix="min"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_2: { ...p.pilar3_apresentacao.item_3_2, tempo_minimo_min: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Tempo Máximo de Apresentação"
                value={p3.item_3_2.tempo_maximo_min}
                min={10}
                max={60}
                step={1}
                suffix="min"
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_2: { ...p.pilar3_apresentacao.item_3_2, tempo_maximo_min: Math.round(v) } },
                  }))
                }
              />
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-3.5">
              <h4 className="text-xs font-extrabold text-slate-900">
                Critérios Guia Exibidos para o Avaliador no Pitch (3.2)
              </h4>
              <div className="mt-2 flex gap-2">
                <input
                  type="text"
                  disabled={dis}
                  value={novoCriterioPitch}
                  onChange={(e) => setNovoCriterioPitch(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      const limpo = novoCriterioPitch.trim();
                      if (!limpo || dis) return;
                      atualizarPerfil((p) => ({
                        ...p,
                        pilar3_apresentacao: {
                          ...p.pilar3_apresentacao,
                          item_3_2: {
                            ...p.pilar3_apresentacao.item_3_2,
                            criterios_guia_avaliador: [...p.pilar3_apresentacao.item_3_2.criterios_guia_avaliador, limpo],
                          },
                        },
                      }));
                      setNovoCriterioPitch('');
                    }
                  }}
                  placeholder="Adicionar critério guia do Pitch..."
                  className="flex-1 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs focus:border-red-500 focus:bg-white focus:outline-none disabled:opacity-60"
                />
                <button
                  type="button"
                  disabled={dis}
                  onClick={() => {
                    const limpo = novoCriterioPitch.trim();
                    if (!limpo || dis) return;
                    atualizarPerfil((p) => ({
                      ...p,
                      pilar3_apresentacao: {
                        ...p.pilar3_apresentacao,
                        item_3_2: {
                          ...p.pilar3_apresentacao.item_3_2,
                          criterios_guia_avaliador: [...p.pilar3_apresentacao.item_3_2.criterios_guia_avaliador, limpo],
                        },
                      },
                    }));
                    setNovoCriterioPitch('');
                  }}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Adicionar
                </button>
              </div>
              <ul className="mt-2.5 space-y-1.5">
                {p3.item_3_2.criterios_guia_avaliador.map((crit, cIdx) => (
                  <li
                    key={`${crit}-${cIdx}`}
                    className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-800"
                  >
                    <span>• {crit}</span>
                    {isProfessorTitular && (
                      <button
                        type="button"
                        onClick={() =>
                          atualizarPerfil((p) => ({
                            ...p,
                            pilar3_apresentacao: {
                              ...p.pilar3_apresentacao,
                              item_3_2: {
                                ...p.pilar3_apresentacao.item_3_2,
                                criterios_guia_avaliador: p.pilar3_apresentacao.item_3_2.criterios_guia_avaliador.filter(
                                  (_, idx2) => idx2 !== cIdx,
                                ),
                              },
                            },
                          }))
                        }
                        className="cursor-pointer rounded p-0.5 text-slate-500 hover:bg-slate-200"
                        aria-label="Remover critério"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        );

      case '3.3':
        return (
          <div className="space-y-4">
            <div className="rounded-xl border border-slate-200 bg-white p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-xs font-extrabold text-slate-900">
                    Etapas Obrigatórias do Roteiro Oficial de Banca (Slides)
                  </h4>
                  <p className="text-[11px] text-slate-500">
                    {p3.item_3_3.etapas_obrigatorias_roteiro.length}/7 etapas marcadas como obrigatórias neste perfil.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={dis}
                  onClick={() =>
                    atualizarPerfil((p) => ({
                      ...p,
                      pilar3_apresentacao: {
                        ...p.pilar3_apresentacao,
                        item_3_3: {
                          ...p.pilar3_apresentacao.item_3_3,
                          etapas_obrigatorias_roteiro: [...ETAPAS_ROTEIRO_OFICIAIS],
                        },
                      },
                    }))
                  }
                  className="cursor-pointer rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1 text-[11px] font-bold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                >
                  Marcar todas (7)
                </button>
              </div>
              <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {ETAPAS_ROTEIRO_OFICIAIS.map((etapa) => {
                  const marcada = p3.item_3_3.etapas_obrigatorias_roteiro.includes(etapa);
                  return (
                    <label
                      key={etapa}
                      className={`flex cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition ${
                        marcada
                          ? 'border-emerald-300 bg-emerald-50/70 text-emerald-950'
                          : 'border-slate-200 bg-slate-50 text-slate-500'
                      }`}
                    >
                      <input
                        type="checkbox"
                        disabled={dis}
                        checked={marcada}
                        onChange={() => toggleEtapaRoteiroSlide(etapa)}
                        className="h-3.5 w-3.5 accent-emerald-600"
                      />
                      <span>{etapa}</span>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <CampoNumero
                label="Mín. slides (Avançado)"
                value={dep.min_slides_avancado}
                min={1}
                max={40}
                step={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    deploy_github_slides: { ...p.deploy_github_slides, min_slides_avancado: Math.round(v) },
                  }))
                }
              />
              <CampoNumero
                label="Mín. slides (Pleno)"
                value={p3.item_3_3.min_slides_pleno}
                min={1}
                max={20}
                step={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_3: { ...p.pilar3_apresentacao.item_3_3, min_slides_pleno: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Mín. etapas (Avançado)"
                value={p3.item_3_3.min_etapas_avancado}
                min={1}
                max={7}
                step={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_3: { ...p.pilar3_apresentacao.item_3_3, min_etapas_avancado: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Mín. etapas (Pleno)"
                value={p3.item_3_3.min_etapas_pleno}
                min={1}
                max={7}
                step={1}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_3: { ...p.pilar3_apresentacao.item_3_3, min_etapas_pleno: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Máx. palavras/slide"
                value={p3.item_3_3.max_palavras_media_slide}
                min={40}
                max={300}
                step={5}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_3: { ...p.pilar3_apresentacao.item_3_3, max_palavras_media_slide: Math.round(v) } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Excelente"
                value={p3.item_3_3.nota_excelente}
                min={0}
                max={4}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_3: { ...p.pilar3_apresentacao.item_3_3, nota_excelente: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Boa"
                value={p3.item_3_3.nota_boa}
                min={0}
                max={4}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_3: { ...p.pilar3_apresentacao.item_3_3, nota_boa: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Regular"
                value={p3.item_3_3.nota_regular}
                min={0}
                max={4}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_3: { ...p.pilar3_apresentacao.item_3_3, nota_regular: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Mínima Pleno"
                value={p3.item_3_3.nota_minima_pleno}
                min={0}
                max={4}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_3: { ...p.pilar3_apresentacao.item_3_3, nota_minima_pleno: v } },
                  }))
                }
              />
              <CampoNumero
                label="Nota Insuficiente"
                value={p3.item_3_3.nota_insuficiente}
                min={0}
                max={4}
                disabled={dis}
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar3_apresentacao: { ...p.pilar3_apresentacao, item_3_3: { ...p.pilar3_apresentacao.item_3_3, nota_insuficiente: v } },
                  }))
                }
              />
            </div>

            <CampoToggle
              label="Exigir arquivo editável .PPTX além do .PDF na entrega de slides"
              checked={ent.exigir_pptx_alem_pdf}
              disabled={dis}
              onChange={(v) =>
                atualizarPerfil((p) => ({
                  ...p,
                  entregas_nomenclatura: { ...p.entregas_nomenclatura, exigir_pptx_alem_pdf: v },
                }))
              }
            />
          </div>
        );

      case '4.1':
      case '4.2':
        return (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              {codigo === '4.1' ? (
                <CampoNumero
                  label="Nota Fallback 4.1 caso aluno não conste no PDF oficial"
                  value={p4.item_4_1_fallback_sem_pdf}
                  min={0}
                  max={8}
                  suffix="máx 8,00"
                  disabled={dis}
                  onChange={(v) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      pilar4_participacao: { ...p.pilar4_participacao, item_4_1_fallback_sem_pdf: v },
                    }))
                  }
                />
              ) : (
                <CampoNumero
                  label="Nota Fallback 4.2 caso aluno não conste no PDF oficial"
                  value={p4.item_4_2_fallback_sem_pdf}
                  min={0}
                  max={7}
                  suffix="máx 7,00"
                  disabled={dis}
                  onChange={(v) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      pilar4_participacao: { ...p.pilar4_participacao, item_4_2_fallback_sem_pdf: v },
                    }))
                  }
                />
              )}
              <CampoToggle
                label="Notas Insuficientes no Pilar 4 (4.1 / 4.2) retêm a liberação?"
                hint="Diretriz SENAI padrão: DESLIGADO (compõe a média final, mas NÃO retém a nota)."
                checked={p4.reter_nota_por_insuficiente_p4}
                disabled={dis}
                destaque="alerta"
                onChange={(v) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    pilar4_participacao: { ...p.pilar4_participacao, reter_nota_por_insuficiente_p4: v },
                  }))
                }
              />
            </div>
          </div>
        );

      default:
        return null;
    }
  };

  const blocosVisiveis =
    abaPilar === 'todos' ? BLOCOS_PILARES : BLOCOS_PILARES.filter((b) => b.aba === abaPilar);

  return (
    <div className="space-y-5">
      {/* Cabeçalho Explicativo + Ações Globais */}
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:flex-row lg:items-center">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-red-50 text-red-600 ring-1 ring-red-200">
              <Sliders className="h-5 w-5" />
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-extrabold text-slate-900">
                  Parâmetros &amp; Critérios da Auditoria (Espelho da Ficha MSEP)
                </h2>
                {possuiAlteracoes && (
                  <span className="rounded-full border border-amber-300 bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-900">
                    Alterações não salvas
                  </span>
                )}
                {!isProfessorTitular && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-slate-300 bg-slate-100 px-2.5 py-0.5 text-[11px] font-bold text-slate-700">
                    <Lock className="h-3 w-3" />
                    Somente Leitura (Docente Convidado)
                  </span>
                )}
              </div>
              <p className="mt-0.5 max-w-3xl text-xs leading-relaxed text-slate-600">
                Configure item a item (<strong className="text-slate-800">1.1 a 4.2</strong>) as regras, faixas de nota,
                bônus, descontos e whitelists no mesmo padrão da Ficha de Avaliação &amp; Defesa.
              </p>
            </div>
          </div>
          {config.atualizado_em && (
            <p className="text-[11px] text-slate-500">
              Última gravação em{' '}
              <strong className="text-slate-800">
                {new Date(config.atualizado_em).toLocaleString('pt-BR')}
              </strong>
              {config.atualizado_por ? ` por ${config.atualizado_por}` : ''}
            </p>
          )}
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void carregarParametros()}
            disabled={carregando || salvando}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${carregando ? 'animate-spin' : ''}`} />
            Recarregar
          </button>

          {isProfessorTitular && !confirmarReset && (
            <button
              type="button"
              onClick={() => setConfirmarReset(true)}
              disabled={salvando}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-rose-300 bg-rose-50 px-3.5 py-2 text-xs font-bold text-rose-800 transition hover:bg-rose-100 disabled:opacity-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Restaurar Padrões
            </button>
          )}

          {isProfessorTitular && confirmarReset && (
            <div className="flex items-center gap-1.5 rounded-xl border border-rose-300 bg-rose-50 px-2.5 py-1.5">
              <span className="text-[11px] font-bold text-rose-800">Confirmar?</span>
              <button
                type="button"
                onClick={() => void handleResetar()}
                disabled={salvando}
                className="cursor-pointer rounded-lg bg-rose-600 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-rose-700"
              >
                Sim
              </button>
              <button
                type="button"
                onClick={() => setConfirmarReset(false)}
                className="cursor-pointer rounded-lg border border-slate-300 bg-white px-2 py-1 text-[11px] font-bold text-slate-700"
              >
                Não
              </button>
            </div>
          )}

          {isProfessorTitular && (
            <button
              type="button"
              onClick={() => void handleSalvar()}
              disabled={salvando}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-red-600 px-4 py-2 text-xs font-extrabold text-white shadow-xs transition hover:bg-red-700 disabled:opacity-50"
            >
              <Save className="h-4 w-4" />
              {salvando ? 'Salvando...' : 'Salvar Parâmetros'}
            </button>
          )}

          {isProfessorTitular && onAbrirReauditoriaPendentes && (
            <button
              type="button"
              onClick={onAbrirReauditoriaPendentes}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white transition hover:bg-slate-800"
            >
              <Sparkles className="h-3.5 w-3.5 text-amber-400" />
              Reauditar Pendentes
            </button>
          )}
        </div>
      </div>

      {mensagem && (
        <div
          className={`flex items-center gap-2 rounded-xl border px-4 py-3 text-xs font-semibold ${
            mensagem.tipo === 'ok'
              ? 'border-emerald-300 bg-emerald-50 text-emerald-900'
              : 'border-red-300 bg-red-50 text-red-900'
          }`}
        >
          {mensagem.tipo === 'ok' ? (
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
          ) : (
            <AlertTriangle className="h-4 w-4 shrink-0 text-red-600" />
          )}
          <span>{mensagem.texto}</span>
        </div>
      )}

      {/* Seletor dos 3 Perfis de Rigor */}
      <div className="grid gap-3 sm:grid-cols-3">
        {(['leve', 'normal', 'rigoroso'] as NivelRigorAuditoria[]).map((nivel) => {
          const meta = META_PERFIL[nivel];
          const selecionado = perfilEditando === nivel;
          const ativoNoMotor = config.perfil_ativo === nivel;
          return (
            <div
              key={nivel}
              onClick={() => setPerfilEditando(nivel)}
              className={`flex cursor-pointer flex-col justify-between gap-2.5 rounded-2xl border p-4 transition ${
                selecionado
                  ? meta.ativoClass
                  : 'border-slate-200 bg-white text-slate-800 hover:border-slate-300 hover:bg-slate-50'
              }`}
            >
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-extrabold">{meta.titulo}</span>
                  {ativoNoMotor && (
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-black uppercase ${
                        selecionado
                          ? 'bg-white/20 text-white ring-1 ring-white/40'
                          : 'bg-emerald-100 text-emerald-800'
                      }`}
                    >
                      Ativo no Motor
                    </span>
                  )}
                </div>
                <p className={`mt-1 text-[11px] leading-relaxed ${selecionado ? 'text-white/90' : 'text-slate-600'}`}>
                  {meta.subtitulo}
                </p>
              </div>
              <div className="flex items-center justify-between gap-2 border-t border-black/10 pt-2">
                <span className={`text-[10px] font-bold ${selecionado ? 'text-white/80' : 'text-slate-500'}`}>
                  {selecionado ? 'Editando este perfil' : 'Clique para editar'}
                </span>
                {isProfessorTitular && !ativoNoMotor && (
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setPerfilEditando(nivel);
                      setConfig((prev) => (prev ? { ...prev, perfil_ativo: nivel } : prev));
                    }}
                    className={`cursor-pointer rounded-lg px-2.5 py-1 text-[11px] font-extrabold transition ${
                      selecionado
                        ? 'bg-white text-slate-900 hover:bg-slate-100'
                        : 'bg-slate-900 text-white hover:bg-slate-800'
                    }`}
                  >
                    Ativar no Motor
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Barra Global de Cortes MSEP + Simulador Recolhível */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Scale className="h-4 w-4 text-red-600" />
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-slate-900">
              Cortes Globais MSEP &amp; Regra de Retenção (Perfil {perfilAtual.nome})
            </h3>
          </div>
          <button
            type="button"
            onClick={() => setSimuladorAberto((s) => !s)}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1 text-[11px] font-bold text-indigo-800 transition hover:bg-indigo-100"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {simuladorAberto ? 'Ocultar Simulador de Impacto' : 'Abrir Simulador de Impacto em Tempo Real'}
          </button>
        </div>

        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <CampoNumero
            label="Nota mínima de aprovação"
            value={perfilAtual.cortes_msep.nota_minima_aprovacao}
            min={0}
            max={100}
            step={1}
            suffix="0–100 pts"
            disabled={!isProfessorTitular}
            onChange={(v) =>
              atualizarPerfil((p) => ({
                ...p,
                cortes_msep: { ...p.cortes_msep, nota_minima_aprovacao: v },
              }))
            }
          />
          <CampoNumero
            label="Corte Insuficiente (< %)"
            value={perfilAtual.cortes_msep.corte_insuficiente_pct}
            min={10}
            max={90}
            step={1}
            suffix="%"
            disabled={!isProfessorTitular}
            onChange={(v) =>
              atualizarPerfil((p) => ({
                ...p,
                cortes_msep: { ...p.cortes_msep, corte_insuficiente_pct: v },
              }))
            }
          />
          <CampoNumero
            label="Corte Avançado (≥ %)"
            value={perfilAtual.cortes_msep.corte_avancado_pct}
            min={55}
            max={100}
            step={1}
            suffix="%"
            disabled={!isProfessorTitular}
            onChange={(v) =>
              atualizarPerfil((p) => ({
                ...p,
                cortes_msep: { ...p.cortes_msep, corte_avancado_pct: v },
              }))
            }
          />
          <CampoToggle
            label="Reter nota por item Insuficiente nos Pilares 1 a 3"
            checked={perfilAtual.cortes_msep.reter_por_item_insuficiente_p1_p3}
            disabled={!isProfessorTitular}
            onChange={(v) =>
              atualizarPerfil((p) => ({
                ...p,
                cortes_msep: { ...p.cortes_msep, reter_por_item_insuficiente_p1_p3: v },
              }))
            }
          />
        </div>

        {simuladorAberto && simulacao && (
          <div className="mt-4 rounded-xl border border-indigo-200 bg-indigo-50/50 p-4">
            <div className="grid gap-4 lg:grid-cols-12">
              <div className="grid gap-2.5 sm:grid-cols-3 lg:col-span-7">
                <CampoNumero
                  label="Simular Seções ABNT"
                  value={simSecoesAbnt}
                  min={0}
                  max={14}
                  step={1}
                  suffix="/ 14"
                  disabled={false}
                  onChange={(v) => setSimSecoesAbnt(Math.round(v))}
                />
                <CampoNumero
                  label="Simular Formatação ABNT"
                  value={simFormatacaoPct}
                  min={0}
                  max={100}
                  step={5}
                  suffix="%"
                  disabled={false}
                  onChange={setSimFormatacaoPct}
                />
                <CampoNumero
                  label="Simular Palavras TCC"
                  value={simPalavras}
                  min={0}
                  max={12000}
                  step={200}
                  disabled={false}
                  onChange={(v) => setSimPalavras(Math.round(v))}
                />
                <CampoNumero
                  label="Chaves localStorage fora BD"
                  value={simChavesLsMod}
                  min={0}
                  max={5}
                  step={1}
                  disabled={false}
                  onChange={(v) => setSimChavesLsMod(Math.round(v))}
                />
                <CampoToggle
                  label="0 INSERTs no .sql (c/ BD online)"
                  checked={simZeroInsertsSql}
                  disabled={false}
                  onChange={setSimZeroInsertsSql}
                />
                <CampoToggle
                  label="Deploy c/ anti-bot HTTP 403"
                  checked={simDeployAntibot}
                  disabled={false}
                  onChange={setSimDeployAntibot}
                />
              </div>

              <div className="space-y-2 lg:col-span-5">
                <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs">
                  <span className="font-bold text-slate-800">1.1 Monografia (8,0)</span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-black text-slate-900">{simulacao.nota11.toFixed(2)}</span>
                    {badgeNivelSim(simulacao.nivel11)}
                  </div>
                </div>
                <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs">
                  <span className="font-bold text-slate-800">2.3 Banco de Dados (10,0)</span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-black text-slate-900">{simulacao.nota23.toFixed(2)}</span>
                    {badgeNivelSim(simulacao.nivel23)}
                  </div>
                </div>
                <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs">
                  <span className="font-bold text-slate-800">2.4 Deploy Online (5,0)</span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-black text-slate-900">{simulacao.nota24.toFixed(2)}</span>
                    {badgeNivelSim(simulacao.nivel24)}
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Sub-abas Rápidas por Pilar (Mesmo padrão de pills da Ficha de Avaliação & Defesa) */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-xs">
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { id: 'p1' as const, label: 'Pilar 1 • TCC (30 pts)', icon: BookOpen },
            { id: 'p2' as const, label: 'Pilar 2 • Sistema (40 pts)', icon: Cpu },
            { id: 'p3' as const, label: 'Pilar 3 • Apresentação (15 pts)', icon: Presentation },
            { id: 'p4' as const, label: 'Pilar 4 • Participação (15 pts)', icon: Award },
            { id: 'todos' as const, label: 'Todos os 4 Pilares (100 pts)', icon: Sliders },
          ].map((tab) => {
            const Icone = tab.icon;
            const ativa = abaPilar === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setAbaPilar(tab.id)}
                className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-extrabold transition ${
                  ativa
                    ? 'bg-slate-900 text-white shadow-xs'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                <Icone className="h-3.5 w-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
        <span className="text-[11px] font-semibold text-slate-500">
          Clique em qualquer critério abaixo para expandir e editar todas as suas regras
        </span>
      </div>

      {/* Blocos dos Pilares no Espelho Exato da Ficha de Avaliação & Defesa */}
      <div className="space-y-6">
        {blocosVisiveis.map((bloco) => {
          const itens = ITENS_FICHA_ESPELHO.filter((it) => it.pilar === bloco.pilar);
          const todosAbertos = itens.every((it) => Boolean(itensAbertos[it.codigo]));
          return (
            <div key={bloco.pilar} className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-900 px-4 py-3 text-white">
                <div>
                  <span className="block text-xs font-bold uppercase tracking-wider">{bloco.titulo}</span>
                  <span className="text-[11px] text-slate-300">{bloco.regraGeral}</span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-red-600 px-2.5 py-0.5 text-xs font-bold">
                    {bloco.pesoLabel}
                  </span>
                  <button
                    type="button"
                    onClick={() => toggleTodosDoPilar(bloco.pilar, !todosAbertos)}
                    className="cursor-pointer rounded-lg border border-white/25 bg-white/10 px-2.5 py-1 text-[11px] font-bold text-white transition hover:bg-white/20"
                  >
                    {todosAbertos ? 'Recolher todos' : 'Expandir todos'}
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-bold text-slate-600">
                      <th className="p-3" style={{ width: '24%' }}>Critério / Item</th>
                      <th className="p-3" style={{ width: '48%' }}>Regras Ativas &amp; Possibilidades (Perfil {perfilAtual.id})</th>
                      <th className="p-3 text-center" style={{ width: '12%' }}>Modo</th>
                      <th className="p-3 text-center" style={{ width: '8%' }}>Peso Máx</th>
                      <th className="p-3 text-center" style={{ width: '8%' }}>Configurar</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {itens.map((item) => {
                      const aberto = Boolean(itensAbertos[item.codigo]);
                      const resumos = resumoRegraItem(item.codigo, perfilAtual);
                      const modoCls =
                        item.modo === 'Automático IA'
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                          : item.modo === 'Híbrido (Banca)'
                          ? 'border-amber-200 bg-amber-50 text-amber-900'
                          : 'border-indigo-200 bg-indigo-50 text-indigo-800';
                      return (
                        <Fragment key={item.codigo}>
                          <tr
                            onClick={() => toggleItemAberto(item.codigo)}
                            className={`cursor-pointer transition ${
                              aberto ? 'bg-red-50/40' : 'hover:bg-slate-50/90'
                            }`}
                          >
                            <td className="p-3 font-bold text-slate-900">
                              <div>{item.titulo}</div>
                            </td>
                            <td className="p-3 text-slate-600">
                              <ul className="list-disc space-y-0.5 pl-4 text-[11px]">
                                {resumos.map((lin, lIdx) => (
                                  <li key={lIdx}>{lin}</li>
                                ))}
                              </ul>
                            </td>
                            <td className="p-3 text-center">
                              <span className={`inline-block whitespace-nowrap rounded-full border px-2 py-0.5 text-[10px] font-bold ${modoCls}`}>
                                {item.modo}
                              </span>
                            </td>
                            <td className="p-3 text-center font-mono font-extrabold text-slate-800">
                              {item.pesoMax.toFixed(2)}
                            </td>
                            <td className="p-3 text-center">
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  toggleItemAberto(item.codigo);
                                }}
                                className={`inline-flex cursor-pointer items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-bold transition ${
                                  aberto
                                    ? 'bg-red-600 text-white'
                                    : 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-100'
                                }`}
                              >
                                {aberto ? (
                                  <>
                                    <span>Fechar</span>
                                    <ChevronUp className="h-3.5 w-3.5" />
                                  </>
                                ) : (
                                  <>
                                    <span>Editar</span>
                                    <ChevronDown className="h-3.5 w-3.5" />
                                  </>
                                )}
                              </button>
                            </td>
                          </tr>
                          {aberto && (
                            <tr className="bg-slate-50/90">
                              <td colSpan={5} className="border-t border-slate-200 p-4">
                                {renderPainelExpandidoItem(item.codigo)}
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
