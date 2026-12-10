import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  BadgeCheck,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  GraduationCap,
  KeyRound,
  Lock,
  LogIn,
  LogOut,
  Mail,
  ShieldCheck,
  Sparkles,
  UserCheck,
  UserPlus,
  X,
} from 'lucide-react';
import type { User } from '../services/firebase';
import {
  VERSAO_TERMOS_ALUNO,
  auth,
  cadastrarComEmailSenha,
  loginComEmailSenha,
  loginComGoogle,
  normalizarMatricula,
  obterTermosAlunoFirestore,
  salvarTermosAlunoFirestore,
  signOut,
  validarMatriculaAluno,
  type RegistroTermosAluno,
} from '../services/alunoAuth';

interface ModalAcessoAlunoProps {
  aberto: boolean;
  apenasLeitura?: boolean;
  usuarioAtual: User | null;
  alunoTermos: RegistroTermosAluno | null;
  onFechar: () => void;
  onAlunoTermosAtualizado: (registro: RegistroTermosAluno | null) => void;
  onRecarregarBancas: () => Promise<void> | void;
}

const SECOES_POLITICA_TERMOS = [
  {
    titulo: '1. Segurança da Informação e Credenciais Pessoais (PSI v.05 — SENAI-SP)',
    texto:
      'O acesso autenticado ao Portal das Bancas TCC é individual, pessoal e intransferível. O estudante compromete-se a manter suas credenciais (e-mail, senha ou conta Google vinculada) sob sigilo absoluto, sendo expressamente vedado o compartilhamento de conta, a consulta mediante matrícula de terceiros ou qualquer tentativa de acesso não autorizado a registros de outros discentes ou grupos.',
  },
  {
    titulo: '2. Privacidade e Proteção de Dados Pessoais (LGPD — Lei nº 13.709/2018)',
    texto:
      'Os dados cadastrais coletados (nome completo, endereço de e-mail, UID de autenticação, número de matrícula e registro cronológico do aceite deste termo) destinam-se exclusivamente à identificação acadêmica do discente, auditoria de segurança e liberação segura de resultados da disciplina PSOF3 na Escola SENAI Ourinhos. Não há comercialização, cessão a terceiros ou exposição pública de notas individuais.',
  },
  {
    titulo: '3. Escopo de Visualização das Notas e Boletim MSEP',
    texto:
      'Após a autenticação e o aceite expresso desta política, o sistema desbloqueia exclusivamente os resultados do grupo correspondente à matrícula vinculada e o detalhamento individual nos critérios da rubrica MSEP (Pilares 1 a 4). Os demais grupos permanecem exibidos apenas em modo de cronograma público, sem exposição de nomes, matrículas ou notas.',
  },
  {
    titulo: '4. Política de Inteligência Artificial Generativa (IAG — SENAI-SP, Dez/2025) e Soberania Humana',
    texto:
      'Recursos automatizados e eventuais análises com apoio de Inteligência Artificial Generativa (IAG) atuam estritamente como suporte diagnóstico prévio sobre documentação e código-fonte. Conforme as diretrizes institucionais do SENAI-SP, a avaliação final, o lançamento das notas, a definição de pendências e a deliberação sobre aprovação são integralmente soberanos e conduzidos exclusivamente pelos docentes da banca examinadora.',
  },
] as const;

export const ModalAcessoAluno: React.FC<ModalAcessoAlunoProps> = ({
  aberto,
  apenasLeitura = false,
  usuarioAtual,
  alunoTermos,
  onFechar,
  onAlunoTermosAtualizado,
  onRecarregarBancas,
}) => {
  const [modoAuth, setModoAuth] = useState<'login' | 'cadastro'>('cadastro');
  const [nome, setNome] = useState<string | null>(null);
  const [matricula, setMatricula] = useState<string | null>(null);
  const [email, setEmail] = useState('');
  const [senha, setSenha] = useState('');
  const [termosAceitos, setTermosAceitos] = useState(false);
  const [politicaExpandida, setPoliticaExpandida] = useState(false);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);

  const nomeValor = nome ?? usuarioAtual?.displayName ?? '';
  const matriculaValor = matricula ?? alunoTermos?.matricula ?? '';

  const precisaCompletarCadastro = Boolean(
    !apenasLeitura &&
      usuarioAtual &&
      (!alunoTermos?.termos_aceitos || !normalizarMatricula(alunoTermos?.matricula)),
  );

  const fecharLimpo = () => {
    setErro(null);
    setSucesso(null);
    setNome(null);
    setMatricula(null);
    onFechar();
  };

  useEffect(() => {
    if (!aberto) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !carregando) {
        setErro(null);
        setSucesso(null);
        onFechar();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [aberto, carregando, onFechar]);

  if (!aberto) return null;

  const finalizarComSucesso = async (registro: RegistroTermosAluno, mensagem: string) => {
    onAlunoTermosAtualizado(registro);
    await onRecarregarBancas();
    setSucesso(mensagem);
    setTimeout(() => {
      fecharLimpo();
    }, 550);
  };

  const handleLoginGoogle = async () => {
    setErro(null);
    setSucesso(null);

    if (modoAuth === 'cadastro' && (matriculaValor.trim() || termosAceitos)) {
      if (!validarMatriculaAluno(matriculaValor)) {
        setErro('Informe um número de matrícula válido antes de continuar ou deixe-o em branco para preencher na etapa seguinte.');
        return;
      }
      if (!termosAceitos) {
        setErro('Marque o aceite da Política de Acesso, LGPD e Termos e Condições para concluir o cadastro.');
        return;
      }
    }

    setCarregando(true);
    try {
      const user = await loginComGoogle();
      const existente = await obterTermosAlunoFirestore(user.uid);
      if (existente?.termos_aceitos && normalizarMatricula(existente.matricula)) {
        await finalizarComSucesso(
          existente,
          `Acesso liberado para ${existente.nome} (Matrícula ${existente.matricula}).`,
        );
        return;
      }

      if (modoAuth === 'cadastro' && validarMatriculaAluno(matriculaValor) && termosAceitos) {
        const reg = await salvarTermosAlunoFirestore(user, {
          nome: nomeValor.trim() || user.displayName || user.email?.split('@')[0] || 'Aluno',
          matricula: matriculaValor,
          provedor: 'google.com',
        });
        await finalizarComSucesso(
          reg,
          `Cadastro concluído! Consulta liberada para a matrícula ${reg.matricula}.`,
        );
        return;
      }

      // Usuário autenticado via Google, mas sem matrícula/termos registrados no Firestore
      setNome(user.displayName || '');
      setPoliticaExpandida(true);
      setSucesso('Conta Google conectada! Informe sua matrícula e aceite os termos abaixo para concluir.');
    } catch (err: unknown) {
      setErro(err instanceof Error ? err.message : String(err));
    } finally {
      setCarregando(false);
    }
  };

  const handleSubmitEmailSenha = async (e: React.FormEvent) => {
    e.preventDefault();
    setErro(null);
    setSucesso(null);

    if (modoAuth === 'cadastro') {
      if (nomeValor.trim().length < 2) {
        setErro('Informe seu nome completo (mínimo de 2 caracteres).');
        return;
      }
      if (!validarMatriculaAluno(matriculaValor)) {
        setErro('Informe um número de matrícula válido (mínimo de 3 caracteres alfanuméricos).');
        return;
      }
      if (!termosAceitos) {
        setErro('É obrigatório ler e aceitar a Política de Acesso, Privacidade (LGPD) e os Termos e Condições.');
        return;
      }
    }

    setCarregando(true);
    try {
      if (modoAuth === 'login') {
        const user = await loginComEmailSenha(email, senha);
        const existente = await obterTermosAlunoFirestore(user.uid);
        if (existente?.termos_aceitos && normalizarMatricula(existente.matricula)) {
          await finalizarComSucesso(
            existente,
            `Bem-vindo(a), ${existente.nome}! Notas liberadas para a matrícula ${existente.matricula}.`,
          );
        } else {
          setNome(user.displayName || '');
          setPoliticaExpandida(true);
          setSucesso('Login efetuado! Complete sua matrícula e aceite os termos para acessar suas notas.');
        }
      } else {
        const user = await cadastrarComEmailSenha(nomeValor.trim(), email, senha);
        const registro = await salvarTermosAlunoFirestore(user, {
          nome: nomeValor.trim(),
          matricula: matriculaValor,
          provedor: 'password',
        });
        await finalizarComSucesso(
          registro,
          `Cadastro realizado e termos registrados (v${VERSAO_TERMOS_ALUNO})!`,
        );
      }
    } catch (err: unknown) {
      setErro(err instanceof Error ? err.message : String(err));
    } finally {
      setCarregando(false);
    }
  };

  const handleCompletarCadastro = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!usuarioAtual) return;
    setErro(null);
    setSucesso(null);

    if (nomeValor.trim().length < 2) {
      setErro('Informe seu nome completo.');
      return;
    }
    if (!validarMatriculaAluno(matriculaValor)) {
      setErro('Informe um número de matrícula válido (ex.: 25129435).');
      return;
    }
    if (!termosAceitos) {
      setErro('Você precisa aceitar a Política de Acesso, Privacidade (LGPD) e os Termos e Condições.');
      return;
    }

    setCarregando(true);
    try {
      const registro = await salvarTermosAlunoFirestore(usuarioAtual, {
        nome: nomeValor.trim(),
        matricula: matriculaValor,
        provedor: usuarioAtual.providerData?.[0]?.providerId || 'google.com',
      });
      await finalizarComSucesso(
        registro,
        `Termos aceitos e matrícula ${registro.matricula} vinculada com sucesso!`,
      );
    } catch (err: unknown) {
      setErro(err instanceof Error ? err.message : String(err));
    } finally {
      setCarregando(false);
    }
  };

  const handleTrocarConta = async () => {
    setErro(null);
    setSucesso(null);
    setCarregando(true);
    try {
      await signOut(auth);
      onAlunoTermosAtualizado(null);
      await onRecarregarBancas();
      setTermosAceitos(false);
      setMatricula('');
    } catch (err: unknown) {
      setErro(err instanceof Error ? err.message : String(err));
    } finally {
      setCarregando(false);
    }
  };

  const renderBlocoPolitica = (sempreVisivel: boolean) => (
    <div className="rounded-2xl border border-slate-700/80 bg-slate-950/80 p-3.5 text-xs text-slate-300">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 font-bold text-white">
          <FileText className="h-4 w-4 shrink-0 text-red-400" />
          <span>Política de Acesso, LGPD &amp; IAG (v{VERSAO_TERMOS_ALUNO})</span>
        </div>
        {!sempreVisivel && (
          <button
            type="button"
            onClick={() => setPoliticaExpandida((prev) => !prev)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] font-bold text-slate-200 transition hover:border-slate-500 hover:text-white"
          >
            <span>{politicaExpandida ? 'Recolher texto' : 'Ler na íntegra'}</span>
            {politicaExpandida ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>
        )}
      </div>

      {!sempreVisivel && !politicaExpandida && (
        <p className="mt-2 text-[11px] leading-relaxed text-slate-400">
          Credenciais pessoais e intransferíveis (PSI v.05), tratamento restrito sob LGPD (Lei
          13.709/18), acesso exclusivo às notas da própria matrícula/grupo e avaliação humana
          soberana com transparência de apoio de IAG (Política SENAI-SP Dez/2025).
        </p>
      )}

      {(sempreVisivel || politicaExpandida) && (
        <div className="mt-3 max-h-60 space-y-2.5 overflow-y-auto pr-1 text-[11px] leading-relaxed">
          {SECOES_POLITICA_TERMOS.map((sec) => (
            <div
              key={sec.titulo}
              className="rounded-xl border border-slate-800 bg-slate-900/90 p-3"
            >
              <h4 className="font-extrabold text-slate-100">{sec.titulo}</h4>
              <p className="mt-1 text-slate-300">{sec.texto}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="modal-acesso-aluno-titulo"
      onClick={() => !carregando && fecharLimpo()}
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="flex max-h-[92vh] w-full max-w-xl flex-col overflow-hidden rounded-3xl border border-slate-700 bg-slate-900 text-slate-100 shadow-2xl"
      >
        {/* Cabeçalho */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 bg-slate-950 px-5 py-4">
          <div className="flex items-start gap-3">
            <div className="rounded-xl bg-red-600/20 p-2.5 text-red-400 ring-1 ring-red-500/30">
              {apenasLeitura ? (
                <ShieldCheck className="h-5 w-5" />
              ) : (
                <GraduationCap className="h-5 w-5" />
              )}
            </div>
            <div>
              <h3
                id="modal-acesso-aluno-titulo"
                className="text-sm font-black uppercase tracking-wider text-white sm:text-base"
              >
                {apenasLeitura
                  ? 'Política de Acesso, Privacidade (LGPD) e Termos'
                  : precisaCompletarCadastro
                  ? 'Concluir Cadastro Discente'
                  : 'Portal do Aluno — Entrar ou Cadastrar'}
              </h3>
              <p className="mt-0.5 text-[11px] text-slate-400">
                {apenasLeitura
                  ? 'PSI v.05 • LGPD (Lei 13.709/18) • Política de IAG SENAI-SP (Dez/2025)'
                  : 'Acesso individual e intransferível para consulta de notas e critérios MSEP'}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={fecharLimpo}
            disabled={carregando}
            aria-label="Fechar janela"
            className="cursor-pointer rounded-xl p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white disabled:opacity-50"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Corpo rolável */}
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {apenasLeitura ? (
            <>
              {alunoTermos?.termos_aceitos && (
                <div className="flex items-start gap-2.5 rounded-2xl border border-emerald-500/40 bg-emerald-950/50 p-3.5 text-xs text-emerald-200">
                  <BadgeCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                  <div className="space-y-0.5">
                    <p className="font-bold text-emerald-100">
                      Termo aceito e registrado nesta conta
                    </p>
                    <p className="text-[11px] text-emerald-200/90">
                      Discente: <strong>{alunoTermos.nome}</strong> • Matrícula:{' '}
                      <strong className="font-mono">{alunoTermos.matricula}</strong> • Versão{' '}
                      {alunoTermos.versao_termos}
                      {alunoTermos.aceito_em
                        ? ` em ${new Date(alunoTermos.aceito_em).toLocaleString('pt-BR')}`
                        : ''}
                    </p>
                  </div>
                </div>
              )}

              <div className="space-y-3 text-xs leading-relaxed text-slate-300">
                {SECOES_POLITICA_TERMOS.map((sec) => (
                  <div
                    key={sec.titulo}
                    className="rounded-2xl border border-slate-800 bg-slate-950/80 p-4"
                  >
                    <h4 className="font-extrabold text-white">{sec.titulo}</h4>
                    <p className="mt-1.5 text-[11px] leading-relaxed text-slate-300">{sec.texto}</p>
                  </div>
                ))}
              </div>

              <div className="flex items-start gap-2.5 rounded-2xl border border-sky-500/30 bg-sky-950/40 p-3.5 text-[11px] text-sky-200">
                <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
                <p>
                  <strong>Transparência de IAG (SENAI-SP Dez/2025):</strong> A análise prévia
                  automatizada não substitui a banca examinadora. Todas as notas e pareceres oficiais
                  têm validação humana soberana dos professores avaliadores.
                </p>
              </div>

              <div className="flex justify-end pt-1">
                <button
                  type="button"
                  onClick={fecharLimpo}
                  className="cursor-pointer rounded-xl bg-red-600 px-4 py-2 text-xs font-extrabold text-white transition hover:bg-red-500"
                >
                  Entendi e Fechar
                </button>
              </div>
            </>
          ) : (
            <>
              {erro && (
                <div className="flex items-start gap-2 rounded-xl border border-red-500/50 bg-red-950/60 p-3 text-xs text-red-200">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
                  <span>{erro}</span>
                </div>
              )}

              {sucesso && (
                <div className="flex items-start gap-2 rounded-xl border border-emerald-500/50 bg-emerald-950/50 p-3 text-xs text-emerald-200">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                  <span>{sucesso}</span>
                </div>
              )}

              {precisaCompletarCadastro && usuarioAtual ? (
                <form onSubmit={handleCompletarCadastro} className="space-y-4">
                  <div className="flex items-start gap-2.5 rounded-2xl border border-amber-500/40 bg-amber-950/40 p-3.5 text-xs text-amber-200">
                    <Lock className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                    <div>
                      <p className="font-bold text-amber-100">
                        Conta autenticada: {usuarioAtual.email || usuarioAtual.displayName}
                      </p>
                      <p className="mt-0.5 text-[11px] leading-snug text-amber-200/90">
                        Para desbloquear as notas do seu grupo, vincule seu número de matrícula e
                        aceite a Política de Acesso e Termos (LGPD).
                      </p>
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-[11px] font-bold uppercase tracking-wider text-slate-400">
                        Nome Completo
                      </label>
                      <input
                        type="text"
                        required
                        value={nomeValor}
                        onChange={(e) => setNome(e.target.value)}
                        placeholder="Seu nome completo"
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-red-500 focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-bold uppercase tracking-wider text-slate-400">
                        Número de Matrícula (RA)
                      </label>
                      <input
                        type="text"
                        required
                        value={matriculaValor}
                        onChange={(e) => setMatricula(e.target.value)}
                        placeholder="Ex.: 25129435"
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white placeholder:text-slate-500 focus:border-red-500 focus:outline-none"
                      />
                    </div>
                  </div>

                  {renderBlocoPolitica(false)}

                  <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-slate-700 bg-slate-950/70 p-3 text-xs text-slate-200">
                    <input
                      type="checkbox"
                      checked={termosAceitos}
                      onChange={(e) => setTermosAceitos(e.target.checked)}
                      className="mt-0.5 h-4 w-4 shrink-0 accent-red-600"
                    />
                    <span className="leading-relaxed">
                      Declaro que li e aceito a{' '}
                      <strong>Política de Acesso, Privacidade (LGPD) e Termos e Condições</strong>{' '}
                      (PSI v.05 e Política de IAG SENAI-SP Dez/2025), confirmando que a matrícula
                      informada é de minha titularidade.
                    </span>
                  </label>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <button
                      type="button"
                      onClick={handleTrocarConta}
                      disabled={carregando}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-bold text-slate-300 transition hover:border-slate-500 hover:text-white disabled:opacity-50"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Trocar conta / Sair
                    </button>

                    <button
                      type="submit"
                      disabled={carregando}
                      className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-red-600 px-4 py-2.5 text-xs font-extrabold uppercase tracking-wider text-white shadow-md transition hover:bg-red-500 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <UserCheck className="h-4 w-4" />
                      {carregando ? 'Salvando...' : 'Concluir e Acessar Notas'}
                    </button>
                  </div>
                </form>
              ) : (
                <>
                  {/* Abas Entrar / Cadastrar */}
                  <div className="grid grid-cols-2 rounded-xl border border-slate-800 bg-slate-950 p-1 text-xs font-bold">
                    <button
                      type="button"
                      onClick={() => {
                        setModoAuth('login');
                        setErro(null);
                      }}
                      className={`flex cursor-pointer items-center justify-center gap-1.5 rounded-lg py-2 transition ${
                        modoAuth === 'login'
                          ? 'bg-red-600 text-white shadow-xs'
                          : 'text-slate-400 hover:text-white'
                      }`}
                    >
                      <LogIn className="h-3.5 w-3.5" />
                      Já tenho cadastro
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setModoAuth('cadastro');
                        setErro(null);
                      }}
                      className={`flex cursor-pointer items-center justify-center gap-1.5 rounded-lg py-2 transition ${
                        modoAuth === 'cadastro'
                          ? 'bg-red-600 text-white shadow-xs'
                          : 'text-slate-400 hover:text-white'
                      }`}
                    >
                      <UserPlus className="h-3.5 w-3.5" />
                      Cadastrar Aluno
                    </button>
                  </div>

                  {/* Botão Google */}
                  <button
                    type="button"
                    onClick={handleLoginGoogle}
                    disabled={carregando}
                    className="flex w-full cursor-pointer items-center justify-center gap-3 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-extrabold text-slate-900 shadow-md transition hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <svg className="h-4 w-4 shrink-0" viewBox="0 0 24 24">
                      <path
                        fill="#4285F4"
                        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                      />
                      <path
                        fill="#34A853"
                        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                      />
                      <path
                        fill="#FBBC05"
                        d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
                      />
                      <path
                        fill="#EA4335"
                        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
                      />
                    </svg>
                    <span>Continuar com Conta Google</span>
                  </button>

                  <div className="flex items-center gap-3">
                    <div className="h-px flex-1 bg-slate-800" />
                    <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                      ou com e-mail e senha
                    </span>
                    <div className="h-px flex-1 bg-slate-800" />
                  </div>

                  <form onSubmit={handleSubmitEmailSenha} className="space-y-3">
                    {modoAuth === 'cadastro' && (
                      <div className="grid gap-3 sm:grid-cols-2">
                        <div>
                          <label className="mb-1 block text-[11px] font-bold uppercase tracking-wider text-slate-400">
                            Nome Completo
                          </label>
                          <input
                            type="text"
                            required
                            value={nomeValor}
                            onChange={(e) => setNome(e.target.value)}
                            placeholder="Nome completo do aluno"
                            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-red-500 focus:outline-none"
                          />
                        </div>
                        <div>
                          <label className="mb-1 block text-[11px] font-bold uppercase tracking-wider text-slate-400">
                            Matrícula (RA SENAI)
                          </label>
                          <input
                            type="text"
                            required
                            value={matriculaValor}
                            onChange={(e) => setMatricula(e.target.value)}
                            placeholder="Ex.: 25129435"
                            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white placeholder:text-slate-500 focus:border-red-500 focus:outline-none"
                          />
                        </div>
                      </div>
                    )}

                    <div>
                      <label className="mb-1 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                        <Mail className="h-3.5 w-3.5" />
                        E-mail
                      </label>
                      <input
                        type="email"
                        required
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="aluno@exemplo.com"
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-red-500 focus:outline-none"
                      />
                    </div>

                    <div>
                      <label className="mb-1 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                        <KeyRound className="h-3.5 w-3.5" />
                        Senha
                      </label>
                      <input
                        type="password"
                        required
                        minLength={6}
                        value={senha}
                        onChange={(e) => setSenha(e.target.value)}
                        placeholder="Mínimo de 6 caracteres"
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-red-500 focus:outline-none"
                      />
                    </div>

                    {modoAuth === 'cadastro' && (
                      <>
                        {renderBlocoPolitica(false)}
                        <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-slate-700 bg-slate-950/70 p-3 text-xs text-slate-200">
                          <input
                            type="checkbox"
                            checked={termosAceitos}
                            onChange={(e) => setTermosAceitos(e.target.checked)}
                            className="mt-0.5 h-4 w-4 shrink-0 accent-red-600"
                          />
                          <span className="leading-relaxed">
                            Li e aceito a{' '}
                            <strong>
                              Política de Acesso, Privacidade (LGPD) e Termos e Condições
                            </strong>{' '}
                            (PSI v.05, Lei 13.709/2018 e Política de IAG SENAI-SP Dez/2025).
                          </span>
                        </label>
                      </>
                    )}

                    <button
                      type="submit"
                      disabled={carregando}
                      className="w-full cursor-pointer rounded-xl bg-red-600 px-4 py-2.5 text-xs font-extrabold uppercase tracking-wider text-white shadow-md transition hover:bg-red-500 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {carregando
                        ? 'Processando...'
                        : modoAuth === 'login'
                        ? 'Entrar para Consultar Minhas Notas'
                        : 'Criar Conta, Aceitar Termos e Entrar'}
                    </button>
                  </form>

                  <div className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-[11px] text-slate-400">
                    <BookOpen className="h-3.5 w-3.5 shrink-0 text-slate-500" />
                    <span>
                      Suas credenciais são pessoais e dão acesso exclusivo às notas da sua matrícula.
                    </span>
                  </div>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
