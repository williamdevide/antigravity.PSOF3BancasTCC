import type { ResultadoFinalTipo, RevisaoPosBanca } from '../types';

export type EstadoShapeRevisao =
  | 'nenhum'
  | 'aguardando_revisados'
  | 'revisados_recebidos'
  | 'revisados_aceitos'
  | 'revisados_negados';

export interface InfoShapeRevisao {
  estado: EstadoShapeRevisao;
  rotulo: string;
  rotuloCurto: string;
  badgeClass: string;
  dotClass: string;
}

/**
 * Resolve o segundo shape oficial (Ciclo de Revisão Pós-Banca) após a banca ser apresentada:
 * - "Aguardando Arquivos Revisados"
 * - "Arquivos Revisados Recebidos"
 * - "Arquivos Revisados Aceitos"
 * - "Arquivos Revisados Negados"
 */
export function resolverShapeRevisaoPosBanca(
  bancaRealizada: boolean,
  statusLiberacao: ResultadoFinalTipo | string,
  revisao?: RevisaoPosBanca | null,
): InfoShapeRevisao {
  if (!bancaRealizada) {
    return {
      estado: 'nenhum',
      rotulo: '',
      rotuloCurto: '',
      badgeClass: '',
      dotClass: '',
    };
  }

  const arquivosQtd = Number(revisao?.arquivos_qtd || 0);
  const stRev = revisao?.status || 'sem_revisao';

  if (stRev === 'aceito' || revisao?.aceito) {
    return {
      estado: 'revisados_aceitos',
      rotulo: 'Arquivos Revisados Aceitos',
      rotuloCurto: 'Revisados Aceitos',
      badgeClass: 'border-emerald-300 bg-emerald-100 text-emerald-900',
      dotClass: 'bg-emerald-500',
    };
  }

  if (stRev === 'ajustes_pendentes' || stRev === 'negado') {
    return {
      estado: 'revisados_negados',
      rotulo: 'Arquivos Revisados Negados',
      rotuloCurto: 'Revisados Negados',
      badgeClass: 'border-rose-300 bg-rose-100 text-rose-900',
      dotClass: 'bg-rose-600',
    };
  }

  if (stRev === 'aguardando_validacao' || arquivosQtd > 0) {
    return {
      estado: 'revisados_recebidos',
      rotulo: 'Arquivos Revisados Recebidos',
      rotuloCurto: `Revisados Recebidos (${arquivosQtd})`,
      badgeClass: 'border-sky-300 bg-sky-100 text-sky-900',
      dotClass: 'bg-sky-500',
    };
  }

  const precisaRevisao =
    statusLiberacao === 'Nota Retida (Pendências)' ||
    statusLiberacao === 'Nota Retida' ||
    statusLiberacao === 'Nova Chance (Data Futura)';

  if (precisaRevisao) {
    return {
      estado: 'aguardando_revisados',
      rotulo: 'Aguardando Arquivos Revisados',
      rotuloCurto: 'Aguardando Revisados',
      badgeClass: 'border-amber-300 bg-amber-100 text-amber-900',
      dotClass: 'bg-amber-500',
    };
  }

  return {
    estado: 'nenhum',
    rotulo: '',
    rotuloCurto: '',
    badgeClass: '',
    dotClass: '',
  };
}

/**
 * Formata uma data ISO YYYY-MM-DD ou BR DD/MM/YYYY para exibição legível em PT-BR.
 */
export function formatarDataCurtaBr(data?: string | null): string {
  const limpa = (data || '').trim();
  if (!limpa) return 'A definir';
  const m = limpa.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (m) return `${m[3]}/${m[2]}/${m[1]}`;
  return limpa;
}

function timestampRevisaoMs(rev?: RevisaoPosBanca | null): number {
  if (!rev) return 0;
  const t1 = rev.atualizado_em ? Date.parse(rev.atualizado_em) : 0;
  const t2 = rev.avaliado_em ? Date.parse(rev.avaliado_em) : 0;
  return Math.max(Number.isNaN(t1) ? 0 : t1, Number.isNaN(t2) ? 0 : t2);
}

/**
 * Concilia o estado de revisão pós-banca entre Firestore (sessão) e Backend (avaliacoes.json),
 * escolhendo sempre o registro mais recente (ou o que possuir arquivos/validação real).
 */
export function resolverRevisaoPosBancaMaisRecente(
  revSessao?: RevisaoPosBanca | null,
  revBackend?: RevisaoPosBanca | null,
): RevisaoPosBanca | null {
  if (!revSessao && !revBackend) return null;
  if (!revSessao) return revBackend || null;
  if (!revBackend) return revSessao || null;

  const qtdSessao = Number(revSessao.arquivos_qtd || 0);
  const qtdBackend = Number(revBackend.arquivos_qtd || 0);
  if (qtdBackend > 0 && qtdSessao === 0) return revBackend;
  if (qtdSessao > 0 && qtdBackend === 0) return revSessao;

  const tsSessao = timestampRevisaoMs(revSessao);
  const tsBackend = timestampRevisaoMs(revBackend);
  if (tsBackend > tsSessao) return revBackend;
  if (tsSessao > tsBackend) return revSessao;

  if (revBackend.aceito && !revSessao.aceito) return revBackend;
  return revSessao;
}
