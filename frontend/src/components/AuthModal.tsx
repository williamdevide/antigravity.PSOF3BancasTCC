import React, { useState } from 'react';
import {
  EMAILS_PROFESSOR_TITULAR,
  cadastrarComEmailSenha,
  isUsuarioProfessorTitular,
  loginComEmailSenha,
  loginComGoogle,
  type User,
} from '../services/firebase';
import {
  X,
  Shield,
  CheckCircle,
  AlertCircle,
  ArrowLeft,
  Crown,
  Lock,
  Mail,
  KeyRound,
  UserPlus,
  LogIn,
} from 'lucide-react';

interface AuthModalProps {
  aberto: boolean;
  onClose?: () => void;
  onFechar?: () => void;
  onVoltarPortal?: () => void;
  usuarioAtual?: User | null;
  onSucesso?: (user: User) => void;
  onLoginSucesso?: (user: User) => void;
  obrigatorio?: boolean;
  erroExterno?: string | null;
}

export const AuthModal: React.FC<AuthModalProps> = ({
  aberto,
  onClose,
  onFechar,
  onVoltarPortal,
  onSucesso,
  onLoginSucesso,
  obrigatorio = false,
  erroExterno = null,
}) => {
  const fechar = onClose || onFechar || (() => {});
  const sucessoLogin = onSucesso || onLoginSucesso || (() => {});
  const [modoAuth, setModoAuth] = useState<'login' | 'cadastro'>('login');
  const [nomeCadastro, setNomeCadastro] = useState('');
  const [emailInput, setEmailInput] = useState('');
  const [senhaInput, setSenhaInput] = useState('');
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [sucesso, setSucesso] = useState<string | null>(null);

  if (!aberto) return null;

  const erroExibido = erro || erroExterno;

  const concluirAutenticacao = (user: User) => {
    const ehTitular = isUsuarioProfessorTitular(user);
    setSucesso(
      `Autenticado (${ehTitular ? 'Professor Titular' : 'Verificando autorização'}): ${
        user.displayName || user.email
      }`,
    );
    sucessoLogin(user);
    setTimeout(fechar, 400);
  };

  const handleLoginGoogle = async () => {
    setErro(null);
    setSucesso(null);
    setCarregando(true);
    try {
      const user = await loginComGoogle();
      concluirAutenticacao(user);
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
    setCarregando(true);
    try {
      const user =
        modoAuth === 'login'
          ? await loginComEmailSenha(emailInput, senhaInput)
          : await cadastrarComEmailSenha(nomeCadastro, emailInput, senhaInput);
      concluirAutenticacao(user);
    } catch (err: unknown) {
      setErro(err instanceof Error ? err.message : String(err));
    } finally {
      setCarregando(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-xs">
      <div className="w-full max-w-md overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 text-slate-100 shadow-2xl">
        {/* Cabeçalho */}
        <div className="flex items-center justify-between border-b border-slate-800 bg-slate-950/80 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-red-600/20 p-2 text-red-500">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-sm font-extrabold uppercase tracking-wider text-white">
                Acesso dos Professores
              </h3>
              <p className="text-[11px] text-slate-400">
                Google (@gmail.com / @docente.senai.br) ou E-mail e Senha
              </p>
            </div>
          </div>
          {obrigatorio ? (
            <span className="rounded-full border border-amber-500/40 bg-amber-500/20 px-2.5 py-1 text-[10px] font-extrabold uppercase tracking-wider text-amber-300">
              Área Restrita
            </span>
          ) : (
            <button
              type="button"
              onClick={fechar}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
              aria-label="Fechar modal"
            >
              <X className="h-5 w-5" />
            </button>
          )}
        </div>

        {/* Corpo */}
        <div className="space-y-4 p-5">
          {obrigatorio && (
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
              <Lock className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <p className="leading-snug">
                Entre com sua conta para continuar. Novos professores ficam em{' '}
                <strong>aguardando autorização única</strong> até o Prof. Titular liberar o acesso.
              </p>
            </div>
          )}

          {erroExibido && (
            <div className="flex items-start gap-2 rounded-lg border border-red-500/50 bg-red-950/60 p-3 text-xs text-red-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
              <span>{erroExibido}</span>
            </div>
          )}

          {sucesso && (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-500/50 bg-emerald-950/50 p-3 text-xs text-emerald-200">
              <CheckCircle className="h-4 w-4 shrink-0 text-emerald-400" />
              <span>{sucesso}</span>
            </div>
          )}

          {/* Regras de Perfil */}
          <div className="space-y-1.5 rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-[11px] text-slate-300">
            <div className="flex items-center gap-2 font-bold text-amber-300">
              <Crown className="h-3.5 w-3.5 shrink-0" />
              <span>Professor Titular: {EMAILS_PROFESSOR_TITULAR.join(' ou ')}</span>
            </div>
            <p className="leading-relaxed text-slate-400">
              Aceita <code>@gmail.com</code>, <code>@docente.senai.br</code> e e-mails
              pré-autorizados (Prof. Edivan e Prof. João). Após autorizado uma vez pelo Titular, o
              acesso como <strong>Professor Convidado</strong> é permanente.
            </p>
          </div>

          {/* Botão Google sem trava de domínio */}
          <button
            type="button"
            onClick={handleLoginGoogle}
            disabled={carregando}
            className="flex w-full items-center justify-center gap-3 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-extrabold text-slate-900 shadow-md transition hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer"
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
            <span>Entrar com Conta Google (@gmail.com / @docente.senai.br)</span>
          </button>

          <div className="flex items-center gap-3">
            <div className="h-px flex-1 bg-slate-800" />
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
              ou via e-mail e senha
            </span>
            <div className="h-px flex-1 bg-slate-800" />
          </div>

          {/* Abas Entrar / Criar Conta */}
          <div className="grid grid-cols-2 rounded-xl border border-slate-800 bg-slate-950 p-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => {
                setModoAuth('login');
                setErro(null);
              }}
              className={`flex items-center justify-center gap-1.5 rounded-lg py-1.5 transition cursor-pointer ${
                modoAuth === 'login'
                  ? 'bg-red-600 text-white shadow-xs'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              <LogIn className="h-3.5 w-3.5" />
              Entrar
            </button>
            <button
              type="button"
              onClick={() => {
                setModoAuth('cadastro');
                setErro(null);
              }}
              className={`flex items-center justify-center gap-1.5 rounded-lg py-1.5 transition cursor-pointer ${
                modoAuth === 'cadastro'
                  ? 'bg-red-600 text-white shadow-xs'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              <UserPlus className="h-3.5 w-3.5" />
              Solicitar Acesso
            </button>
          </div>

          <form onSubmit={handleSubmitEmailSenha} className="space-y-3">
            {modoAuth === 'cadastro' && (
              <div>
                <label className="mb-1 block text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  Nome Completo do Professor
                </label>
                <input
                  type="text"
                  required
                  value={nomeCadastro}
                  onChange={(e) => setNomeCadastro(e.target.value)}
                  placeholder="Ex: Prof. Nome Sobrenome"
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-red-500 focus:outline-none"
                />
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
                value={emailInput}
                onChange={(e) => setEmailInput(e.target.value)}
                placeholder="seu.email@gmail.com ou @docente.senai.br"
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
                value={senhaInput}
                onChange={(e) => setSenhaInput(e.target.value)}
                placeholder="Mínimo de 6 caracteres"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-red-500 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={carregando}
              className="w-full rounded-xl bg-red-600 px-4 py-2.5 text-xs font-extrabold uppercase tracking-wider text-white shadow-md transition hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer"
            >
              {carregando
                ? 'Autenticando...'
                : modoAuth === 'login'
                ? 'Entrar com E-mail e Senha'
                : 'Criar Conta e Solicitar Autorização'}
            </button>
          </form>

          {onVoltarPortal && (
            <div className="border-t border-slate-800 pt-3 text-center">
              <button
                type="button"
                onClick={onVoltarPortal}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-300 hover:text-white transition cursor-pointer"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Voltar para o Portal Público dos Alunos
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
