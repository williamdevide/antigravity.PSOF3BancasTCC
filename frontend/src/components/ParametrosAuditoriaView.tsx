import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Database,
  FileCheck2,
  Globe,
  Lock,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  Scale,
  ShieldAlert,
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

function calcularNivelSimulado(nota: number, pesoMax: number, perfil: PerfilAuditoriaConfig): NivelMSEP {
  if (pesoMax <= 0) return 'Pleno';
  const pct = (nota / pesoMax) * 100;
  if (pct < perfil.cortes_msep.corte_insuficiente_pct) return 'Insuficiente';
  if (pct < perfil.cortes_msep.corte_avancado_pct) return 'Pleno';
  return 'Avançado';
}

export function ParametrosAuditoriaView({
  isProfessorTitular,
  onAbrirReauditoriaPendentes,
}: ParametrosAuditoriaViewProps) {
  const [config, setConfig] = useState<AuditoriaParametrosConfigDoc | null>(null);
  const [snapshotSalvo, setSnapshotSalvo] = useState<string>('');
  const [perfilEditando, setPerfilEditando] = useState<NivelRigorAuditoria>('normal');
  const [carregando, setCarregando] = useState<boolean>(true);
  const [salvando, setSalvando] = useState<boolean>(false);
  const [confirmarReset, setConfirmarReset] = useState<boolean>(false);
  const [mensagem, setMensagem] = useState<{ tipo: 'ok' | 'erro'; texto: string } | null>(null);

  // Inputs para adicionar chips nas whitelists
  const [novaChaveWhitelist, setNovaChaveWhitelist] = useState('');
  const [novoHostWhitelist, setNovoHostWhitelist] = useState('');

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

  // Cálculo em tempo real do Simulador de Impacto
  const simulacao = useMemo(() => {
    if (!perfilAtual) return null;
    const pDoc = perfilAtual.monografia_abnt;
    const pBd = perfilAtual.banco_persistencia;
    const pDep = perfilAtual.deploy_github_slides;

    // 1.1 Monografia (máx 8.0)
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

    // 2.3 Banco de Dados (máx 10.0)
    let nota23Base = 9.4;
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

    // 2.4 Deploy Online (máx 5.0)
    const nota24 = simDeployAntibot
      ? pDep.tratar_antibot_ou_403_como_aviso
        ? 4.8
        : 2.0
      : 4.8;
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

  return (
    <div className="space-y-6">
      {/* Cabeçalho Explicativo + Ações Globais */}
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs lg:flex-row lg:items-center">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-red-50 text-red-600 ring-1 ring-red-200">
              <Sliders className="h-5 w-5" />
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-extrabold text-slate-900">
                  Parâmetros &amp; Critérios da Auditoria Técnica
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
                Ajuste limiares, descontos, cortes MSEP e whitelists anti-falso-negativo por perfil de rigor.
                O perfil ativo é aplicado imediatamente nas próximas auditorias e reauditorias de <code>./tcc</code>.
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

        <div className="flex flex-wrap items-center gap-2 shrink-0">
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
                  : 'border-slate-200 bg-white text-slate-900 hover:border-slate-400'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Scale className="h-4 w-4 shrink-0" />
                  <span className="text-sm font-extrabold">{meta.titulo}</span>
                </div>
                {ativoNoMotor ? (
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-extrabold uppercase ${
                      selecionado
                        ? 'border-white/40 bg-white/20 text-white'
                        : 'border-emerald-300 bg-emerald-100 text-emerald-800'
                    }`}
                  >
                    Ativo no Motor
                  </span>
                ) : (
                  isProfessorTitular && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setConfig((prev) => (prev ? { ...prev, perfil_ativo: nivel } : prev));
                        setPerfilEditando(nivel);
                      }}
                      className={`cursor-pointer rounded-full border px-2 py-0.5 text-[10px] font-bold transition ${
                        selecionado
                          ? 'border-white/40 bg-white/15 text-white hover:bg-white/25'
                          : 'border-slate-300 bg-slate-50 text-slate-700 hover:bg-slate-200'
                      }`}
                    >
                      Ativar este perfil
                    </button>
                  )
                )}
              </div>
              <p className={`text-[11px] leading-snug ${selecionado ? 'text-white/90' : 'text-slate-600'}`}>
                {meta.subtitulo}
              </p>
            </div>
          );
        })}
      </div>

      {/* Grade Principal: 5 Blocos de Regras (8 col) + Simulador em Tempo Real (4 col) */}
      <div className="grid gap-6 xl:grid-cols-12">
        <div className="space-y-5 xl:col-span-8">
          {/* Bloco 1 — Cortes MSEP & Aprovação */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="flex items-center gap-2 text-sm font-extrabold text-slate-900">
                <Scale className="h-4 w-4 text-red-600" />
                1. Cortes MSEP &amp; Regra de Aprovação / Retenção
              </h3>
              <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[10px] font-bold text-slate-600">
                Perfil: {perfilEditando.toUpperCase()}
              </span>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Nota Mínima Aprovação (pts)</span>
                <input
                  type="number"
                  min={0}
                  max={100}
                  step={1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.cortes_msep.nota_minima_aprovacao}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      cortes_msep: {
                        ...p.cortes_msep,
                        nota_minima_aprovacao: Number(e.target.value) || 0,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Corte Insuficiente (&lt; %)</span>
                <input
                  type="number"
                  min={10}
                  max={85}
                  step={1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.cortes_msep.corte_insuficiente_pct}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      cortes_msep: {
                        ...p.cortes_msep,
                        corte_insuficiente_pct: Number(e.target.value) || 50,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Corte Avançado (&ge; %)</span>
                <input
                  type="number"
                  min={55}
                  max={100}
                  step={1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.cortes_msep.corte_avancado_pct}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      cortes_msep: {
                        ...p.cortes_msep,
                        corte_avancado_pct: Number(e.target.value) || 90,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>
            </div>

            <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs">
              <div>
                <span className="font-bold text-slate-800">
                  Reter nota automaticamente quando houver item Insuficiente nos Pilares 1, 2 ou 3
                </span>
                <p className="text-[11px] text-slate-500">
                  Pilar 4 (Sprints/Frequência) nunca retém nota, conforme diretriz SENAI.
                </p>
              </div>
              <input
                type="checkbox"
                disabled={!isProfessorTitular}
                checked={perfilAtual.cortes_msep.reter_por_item_insuficiente_p1_p3}
                onChange={(e) =>
                  atualizarPerfil((p) => ({
                    ...p,
                    cortes_msep: {
                      ...p.cortes_msep,
                      reter_por_item_insuficiente_p1_p3: e.target.checked,
                    },
                  }))
                }
                className="h-4 w-4 accent-red-600"
              />
            </label>
          </section>

          {/* Bloco 2 — Entregas & Nomenclatura */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="flex items-center gap-2 text-sm font-extrabold text-slate-900">
                <FileCheck2 className="h-4 w-4 text-emerald-600" />
                2. Entregas &amp; Padrão de Nomenclatura (CTDS-2026-02)
              </h3>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs">
                <span className="font-semibold text-slate-800">
                  Tolerar sufixos (1), (2), vírgulas/pontos sem descontar
                </span>
                <input
                  type="checkbox"
                  disabled={!isProfessorTitular}
                  checked={perfilAtual.entregas_nomenclatura.tolerar_sufixos_duplicados_pontuacao}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      entregas_nomenclatura: {
                        ...p.entregas_nomenclatura,
                        tolerar_sufixos_duplicados_pontuacao: e.target.checked,
                      },
                    }))
                  }
                  className="h-4 w-4 accent-red-600"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                <span className="block font-bold text-slate-700">
                  Desconto na Rubrica 1.1 se nomenclatura &lt; 100% (%)
                </span>
                <input
                  type="number"
                  min={0}
                  max={30}
                  step={0.5}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.entregas_nomenclatura.desconto_nomenclatura_pct_1_1}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      entregas_nomenclatura: {
                        ...p.entregas_nomenclatura,
                        desconto_nomenclatura_pct_1_1: Number(e.target.value) || 0,
                      },
                    }))
                  }
                  className="mt-1 w-28 rounded-lg border border-slate-300 bg-white px-2.5 py-1 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>
            </div>
          </section>

          {/* Bloco 3 — Monografia & ABNT */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="flex items-center gap-2 text-sm font-extrabold text-slate-900">
                <BookOpen className="h-4 w-4 text-sky-600" />
                3. Monografia ABNT &amp; Engenharia de Requisitos (Pilar 1)
              </h3>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Mín. Seções ABNT p/ 100% (de 14)</span>
                <input
                  type="number"
                  min={4}
                  max={14}
                  step={1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.monografia_abnt.min_secoes_abnt_nota_cheia}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      monografia_abnt: {
                        ...p.monografia_abnt,
                        min_secoes_abnt_nota_cheia: Math.max(4, Math.min(14, Number(e.target.value) || 14)),
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Peso Capítulos ABNT (%)</span>
                <input
                  type="number"
                  min={10}
                  max={90}
                  step={5}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.monografia_abnt.peso_secoes_abnt_pct}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      monografia_abnt: {
                        ...p.monografia_abnt,
                        peso_secoes_abnt_pct: Number(e.target.value) || 55,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Peso Formatação NBR (%)</span>
                <input
                  type="number"
                  min={0}
                  max={60}
                  step={5}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.monografia_abnt.peso_formatacao_abnt_pct}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      monografia_abnt: {
                        ...p.monografia_abnt,
                        peso_formatacao_abnt_pct: Number(e.target.value) || 30,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Mín. Palavras (Avançado)</span>
                <input
                  type="number"
                  min={500}
                  max={20000}
                  step={250}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.monografia_abnt.min_palavras_avancado}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      monografia_abnt: {
                        ...p.monografia_abnt,
                        min_palavras_avancado: Number(e.target.value) || 3500,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Mín. RFs (Item 1.2)</span>
                <input
                  type="number"
                  min={1}
                  max={30}
                  step={1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.monografia_abnt.min_rfs_avancado}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      monografia_abnt: {
                        ...p.monografia_abnt,
                        min_rfs_avancado: Number(e.target.value) || 6,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Mín. RNFs (Item 1.2)</span>
                <input
                  type="number"
                  min={1}
                  max={20}
                  step={1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.monografia_abnt.min_rnfs_avancado}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      monografia_abnt: {
                        ...p.monografia_abnt,
                        min_rnfs_avancado: Number(e.target.value) || 4,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>
            </div>
          </section>

          {/* Bloco 4 — Banco de Dados, Persistência & Whitelists Anti-Falso-Negativo */}
          <section className="rounded-2xl border-2 border-amber-200 bg-white p-5 shadow-xs space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-100 pb-3">
              <h3 className="flex items-center gap-2 text-sm font-extrabold text-slate-900">
                <Database className="h-4 w-4 text-amber-600" />
                4. Banco de Dados &amp; Persistência (Principal Controle Anti-Falso-Negativo)
              </h3>
              <span className="rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-[10px] font-extrabold text-amber-900">
                Rubricas 2.3 e 2.4
              </span>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Ref. Mín. INSERTs/Tabela</span>
                <input
                  type="number"
                  min={0}
                  max={200}
                  step={1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.banco_persistencia.min_inserts_por_tabela_referencia}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      banco_persistencia: {
                        ...p.banco_persistencia,
                        min_inserts_por_tabela_referencia: Number(e.target.value) || 0,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Desconto 0 INSERTs .sql (pts)</span>
                <input
                  type="number"
                  min={0}
                  max={5}
                  step={0.1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.banco_persistencia.desconto_sql_zero_inserts}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      banco_persistencia: {
                        ...p.banco_persistencia,
                        desconto_sql_zero_inserts: Number(e.target.value) || 0,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Mín. Tabelas Ciclo CRUD (%)</span>
                <input
                  type="number"
                  min={10}
                  max={100}
                  step={5}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.banco_persistencia.percentual_min_ciclo_crud}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      banco_persistencia: {
                        ...p.banco_persistencia,
                        percentual_min_ciclo_crud: Number(e.target.value) || 70,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Desc. Base localStorage (pts)</span>
                <input
                  type="number"
                  min={0}
                  max={5}
                  step={0.1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.banco_persistencia.desconto_localstorage_base}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      banco_persistencia: {
                        ...p.banco_persistencia,
                        desconto_localstorage_base: Number(e.target.value) || 0,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Desc. por Chave Extra (pts)</span>
                <input
                  type="number"
                  min={0}
                  max={2}
                  step={0.05}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.banco_persistencia.desconto_localstorage_por_chave}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      banco_persistencia: {
                        ...p.banco_persistencia,
                        desconto_localstorage_por_chave: Number(e.target.value) || 0,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Teto Desc. localStorage (pts)</span>
                <input
                  type="number"
                  min={0}
                  max={6}
                  step={0.1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.banco_persistencia.desconto_localstorage_teto}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      banco_persistencia: {
                        ...p.banco_persistencia,
                        desconto_localstorage_teto: Number(e.target.value) || 0,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>
            </div>

            <div className="grid gap-2.5 sm:grid-cols-2">
              <label className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs">
                <span className="font-semibold text-slate-800">
                  Tolerar .sql sem INSERTs quando BD online estiver ativo
                </span>
                <input
                  type="checkbox"
                  disabled={!isProfessorTitular}
                  checked={perfilAtual.banco_persistencia.tolerar_sql_sem_inserts_se_bd_online}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      banco_persistencia: {
                        ...p.banco_persistencia,
                        tolerar_sql_sem_inserts_se_bd_online: e.target.checked,
                      },
                    }))
                  }
                  className="h-4 w-4 accent-red-600"
                />
              </label>

              <label className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs">
                <span className="font-semibold text-slate-800">
                  Aplicar desconto moderado em localStorage secundário
                </span>
                <input
                  type="checkbox"
                  disabled={!isProfessorTitular}
                  checked={perfilAtual.banco_persistencia.penalizar_localstorage_moderado}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      banco_persistencia: {
                        ...p.banco_persistencia,
                        penalizar_localstorage_moderado: e.target.checked,
                      },
                    }))
                  }
                  className="h-4 w-4 accent-red-600"
                />
              </label>
            </div>

            {/* Whitelist de Chaves localStorage */}
            <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-extrabold text-slate-800">
                  Whitelist de Chaves <code>localStorage</code> Permitidas (0 penalidade)
                </span>
                <span className="text-[11px] text-slate-500">
                  {perfilAtual.banco_persistencia.chaves_localstorage_whitelist.length} chave(s)
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {perfilAtual.banco_persistencia.chaves_localstorage_whitelist.map((ch) => (
                  <span
                    key={ch}
                    className="inline-flex items-center gap-1 rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-emerald-900"
                  >
                    {ch}
                    {isProfessorTitular && (
                      <button
                        type="button"
                        onClick={() => removerItemWhitelist('chaves_localstorage_whitelist', ch)}
                        className="cursor-pointer rounded-full p-0.5 hover:bg-emerald-200"
                        title={`Remover ${ch}`}
                      >
                        <X className="h-3 w-3" />
                      </button>
                    )}
                  </span>
                ))}
              </div>
              {isProfessorTitular && (
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={novaChaveWhitelist}
                    onChange={(e) => setNovaChaveWhitelist(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        adicionarItemWhitelist('chaves_localstorage_whitelist');
                      }
                    }}
                    placeholder="Ex: carrinho_rascunho, preferencia_tema..."
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-red-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => adicionarItemWhitelist('chaves_localstorage_whitelist')}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-800"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Adicionar
                  </button>
                </div>
              )}
            </div>

            {/* Whitelist de Hosts/VMs de Banco Confiáveis */}
            <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-extrabold text-slate-800">
                  Whitelist de Hosts / VMs de Banco Confiáveis
                </span>
                <span className="text-[11px] text-slate-500">
                  {perfilAtual.banco_persistencia.hosts_banco_confiaveis_whitelist.length} host(s)
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {perfilAtual.banco_persistencia.hosts_banco_confiaveis_whitelist.map((host) => (
                  <span
                    key={host}
                    className="inline-flex items-center gap-1 rounded-full border border-sky-300 bg-sky-50 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-sky-900"
                  >
                    {host}
                    {isProfessorTitular && (
                      <button
                        type="button"
                        onClick={() => removerItemWhitelist('hosts_banco_confiaveis_whitelist', host)}
                        className="cursor-pointer rounded-full p-0.5 hover:bg-sky-200"
                        title={`Remover ${host}`}
                      >
                        <X className="h-3 w-3" />
                      </button>
                    )}
                  </span>
                ))}
              </div>
              {isProfessorTitular && (
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={novoHostWhitelist}
                    onChange={(e) => setNovoHostWhitelist(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        adicionarItemWhitelist('hosts_banco_confiaveis_whitelist');
                      }
                    }}
                    placeholder="Ex: 147.15.2.73, meusite.oraclecloud.com..."
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-red-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => adicionarItemWhitelist('hosts_banco_confiaveis_whitelist')}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-800"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Adicionar
                  </button>
                </div>
              )}
            </div>
          </section>

          {/* Bloco 5 — Deploy Online, GitHub & Segurança */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="flex items-center gap-2 text-sm font-extrabold text-slate-900">
                <Globe className="h-4 w-4 text-emerald-600" />
                5. Deploy Online, GitHub, Slides &amp; Segurança (2.1, 2.4, 2.5, 3.3)
              </h3>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs">
                <span className="font-semibold text-slate-800">
                  Tratar HTTP 401/403 ou anti-bot no deploy como aviso (não zerar 2.4)
                </span>
                <input
                  type="checkbox"
                  disabled={!isProfessorTitular}
                  checked={perfilAtual.deploy_github_slides.tratar_antibot_ou_403_como_aviso}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      deploy_github_slides: {
                        ...p.deploy_github_slides,
                        tratar_antibot_ou_403_como_aviso: e.target.checked,
                      },
                    }))
                  }
                  className="h-4 w-4 accent-red-600"
                />
              </label>

              <label className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs">
                <span className="font-semibold text-slate-800">
                  Descontar em 2.1 quando houver alerta de segurança no código
                </span>
                <input
                  type="checkbox"
                  disabled={!isProfessorTitular}
                  checked={perfilAtual.deploy_github_slides.penalizar_alerta_seguranca_backend}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      deploy_github_slides: {
                        ...p.deploy_github_slides,
                        penalizar_alerta_seguranca_backend: e.target.checked,
                      },
                    }))
                  }
                  className="h-4 w-4 accent-red-600"
                />
              </label>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Desc. Alerta Segurança (pts)</span>
                <input
                  type="number"
                  min={0}
                  max={5}
                  step={0.1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.deploy_github_slides.desconto_alerta_seguranca_backend}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      deploy_github_slides: {
                        ...p.deploy_github_slides,
                        desconto_alerta_seguranca_backend: Number(e.target.value) || 0,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Mín. Commits (Avançado)</span>
                <input
                  type="number"
                  min={1}
                  max={200}
                  step={1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.deploy_github_slides.min_commits_avancado}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      deploy_github_slides: {
                        ...p.deploy_github_slides,
                        min_commits_avancado: Number(e.target.value) || 15,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>

              <label className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <span className="block font-bold text-slate-700">Mín. Slides (Avançado)</span>
                <input
                  type="number"
                  min={1}
                  max={40}
                  step={1}
                  disabled={!isProfessorTitular}
                  value={perfilAtual.deploy_github_slides.min_slides_avancado}
                  onChange={(e) =>
                    atualizarPerfil((p) => ({
                      ...p,
                      deploy_github_slides: {
                        ...p.deploy_github_slides,
                        min_slides_avancado: Number(e.target.value) || 8,
                      },
                    }))
                  }
                  className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono font-bold text-slate-900 disabled:bg-slate-100"
                />
              </label>
            </div>
          </section>
        </div>

        {/* Coluna Lateral: Simulador de Impacto em Tempo Real */}
        <aside className="xl:col-span-4">
          <div className="sticky top-20 space-y-4 rounded-2xl border-2 border-slate-900 bg-slate-950 p-5 text-white shadow-md">
            <div className="flex items-center gap-2 border-b border-white/10 pb-3">
              <Sparkles className="h-5 w-5 text-amber-400" />
              <div>
                <h3 className="text-sm font-extrabold text-white">
                  Simulador de Impacto em Tempo Real
                </h3>
                <p className="text-[11px] text-slate-400">
                  Teste como o perfil <strong className="text-amber-300">{perfilEditando.toUpperCase()}</strong> pontua cenários reais
                </p>
              </div>
            </div>

            <div className="space-y-3 text-xs">
              <label className="block">
                <span className="text-[11px] font-bold text-slate-300">
                  Seções ABNT detectadas: <strong className="text-white">{simSecoesAbnt}/14</strong>
                </span>
                <input
                  type="range"
                  min={4}
                  max={14}
                  value={simSecoesAbnt}
                  onChange={(e) => setSimSecoesAbnt(Number(e.target.value))}
                  className="mt-1 w-full accent-red-500"
                />
              </label>

              <label className="block">
                <span className="text-[11px] font-bold text-slate-300">
                  Score formatação ABNT: <strong className="text-white">{simFormatacaoPct}%</strong>
                </span>
                <input
                  type="range"
                  min={40}
                  max={100}
                  step={5}
                  value={simFormatacaoPct}
                  onChange={(e) => setSimFormatacaoPct(Number(e.target.value))}
                  className="mt-1 w-full accent-red-500"
                />
              </label>

              <label className="block">
                <span className="text-[11px] font-bold text-slate-300">
                  Palavras na Monografia: <strong className="text-white">{simPalavras}</strong>
                </span>
                <input
                  type="range"
                  min={800}
                  max={6000}
                  step={200}
                  value={simPalavras}
                  onChange={(e) => setSimPalavras(Number(e.target.value))}
                  className="mt-1 w-full accent-red-500"
                />
              </label>

              <label className="flex items-center justify-between rounded-xl border border-white/10 bg-white/5 px-3 py-2">
                <span className="text-[11px] font-semibold text-slate-200">
                  .sql com 0 INSERTs (BD online ativo)
                </span>
                <input
                  type="checkbox"
                  checked={simZeroInsertsSql}
                  onChange={(e) => setSimZeroInsertsSql(e.target.checked)}
                  className="h-4 w-4 accent-red-500"
                />
              </label>

              <label className="block">
                <span className="text-[11px] font-bold text-slate-300">
                  Chaves localStorage secundárias: <strong className="text-white">{simChavesLsMod}</strong>
                </span>
                <input
                  type="range"
                  min={0}
                  max={5}
                  value={simChavesLsMod}
                  onChange={(e) => setSimChavesLsMod(Number(e.target.value))}
                  className="mt-1 w-full accent-red-500"
                />
              </label>

              <label className="flex items-center justify-between rounded-xl border border-white/10 bg-white/5 px-3 py-2">
                <span className="text-[11px] font-semibold text-slate-200">
                  Deploy retorna 403 / proteção anti-bot
                </span>
                <input
                  type="checkbox"
                  checked={simDeployAntibot}
                  onChange={(e) => setSimDeployAntibot(e.target.checked)}
                  className="h-4 w-4 accent-red-500"
                />
              </label>
            </div>

            {simulacao && (
              <div className="space-y-2.5 border-t border-white/10 pt-3">
                <div className="flex items-center justify-between rounded-xl border border-white/10 bg-slate-900 px-3 py-2.5">
                  <div>
                    <span className="block text-[10px] font-bold uppercase text-slate-400">
                      Item 1.1 • Monografia ABNT
                    </span>
                    <span className="font-mono text-base font-black text-white">
                      {simulacao.nota11.toFixed(2)} / 8.00
                    </span>
                  </div>
                  {badgeNivelSim(simulacao.nivel11)}
                </div>

                <div className="flex items-center justify-between rounded-xl border border-white/10 bg-slate-900 px-3 py-2.5">
                  <div>
                    <span className="block text-[10px] font-bold uppercase text-slate-400">
                      Item 2.3 • Banco de Dados
                    </span>
                    <span className="font-mono text-base font-black text-white">
                      {simulacao.nota23.toFixed(2)} / 10.00
                    </span>
                  </div>
                  {badgeNivelSim(simulacao.nivel23)}
                </div>

                <div className="flex items-center justify-between rounded-xl border border-white/10 bg-slate-900 px-3 py-2.5">
                  <div>
                    <span className="block text-[10px] font-bold uppercase text-slate-400">
                      Item 2.4 • Deploy Online
                    </span>
                    <span className="font-mono text-base font-black text-white">
                      {simulacao.nota24.toFixed(2)} / 5.00
                    </span>
                  </div>
                  {badgeNivelSim(simulacao.nivel24)}
                </div>

                <div className="flex items-start gap-2 rounded-xl border border-amber-400/30 bg-amber-500/10 p-3 text-[11px] text-amber-100">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
                  <span>
                    Após salvar, clique em <strong>Reauditar Pendentes</strong> para recalcular apenas as bancas ainda não apresentadas com a nova calibragem.
                  </span>
                </div>
              </div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
