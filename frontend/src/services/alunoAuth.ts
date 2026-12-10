import {
  auth,
  cadastrarComEmailSenha,
  db,
  doc,
  getDoc,
  loginComEmailSenha,
  loginComGoogle,
  onSnapshot,
  setDoc,
  signOut,
  type User,
} from './firebase';
import type {
  AvaliacaoGrupo,
  NotaIndividualIntegrante,
  RegistroTermosAluno,
  SessaoBancaAoVivo,
} from '../types';

export const COLECAO_ALUNOS_TERMOS = 'psof3_alunos_termos';
export const VERSAO_TERMOS_ALUNO = '1.0';

export type { RegistroTermosAluno };

/**
 * Normaliza a matrícula do aluno removendo espaços, pontos, traços e barras.
 */
export function normalizarMatricula(matricula?: string | null): string {
  return (matricula || '')
    .trim()
    .replace(/[\s.\-/]+/g, '')
    .toUpperCase();
}

/**
 * Valida se a matrícula normalizada possui tamanho e formato alfanumérico mínimos.
 */
export function validarMatriculaAluno(matricula?: string | null): boolean {
  const norm = normalizarMatricula(matricula);
  return /^[A-Z0-9]{3,32}$/.test(norm);
}

/**
 * Lê o registro de aceite de termos do aluno em psof3_alunos_termos/{uid}.
 */
export async function obterTermosAlunoFirestore(
  uid: string,
): Promise<RegistroTermosAluno | null> {
  const uidLimpo = (uid || '').trim();
  if (!uidLimpo) return null;
  try {
    const snap = await getDoc(doc(db, COLECAO_ALUNOS_TERMOS, uidLimpo));
    if (!snap.exists()) return null;
    return snap.data() as RegistroTermosAluno;
  } catch {
    return null;
  }
}

/**
 * Escuta em tempo real o documento psof3_alunos_termos/{uid} do aluno autenticado.
 */
export function escutarTermosAlunoFirestore(
  uid: string | null | undefined,
  onUpdate: (registro: RegistroTermosAluno | null) => void,
  onError?: (err: Error) => void,
): () => void {
  const uidLimpo = (uid || '').trim();
  if (!uidLimpo) {
    onUpdate(null);
    return () => {};
  }

  try {
    const docRef = doc(db, COLECAO_ALUNOS_TERMOS, uidLimpo);
    return onSnapshot(
      docRef,
      (snapshot) => {
        if (!snapshot.exists()) {
          onUpdate(null);
          return;
        }
        onUpdate(snapshot.data() as RegistroTermosAluno);
      },
      (err) => {
        if (onError) onError(err);
      },
    );
  } catch (err: unknown) {
    if (onError && err instanceof Error) onError(err);
    return () => {};
  }
}

/**
 * Persiste o aceite expresso da Política de Acesso, LGPD e Termos e Condições do aluno no Firestore.
 */
export async function salvarTermosAlunoFirestore(
  user: User,
  dados: { nome: string; matricula: string; provedor?: string },
): Promise<RegistroTermosAluno> {
  const nomeLimpo = dados.nome.trim() || user.displayName?.trim() || '';
  const matriculaNorm = normalizarMatricula(dados.matricula);

  if (nomeLimpo.length < 2) {
    throw new Error('Informe seu nome completo (mínimo de 2 caracteres).');
  }
  if (!validarMatriculaAluno(matriculaNorm)) {
    throw new Error('Informe um número de matrícula válido (mínimo de 3 caracteres alfanuméricos).');
  }

  const agora = new Date().toISOString();
  const docRef = doc(db, COLECAO_ALUNOS_TERMOS, user.uid);
  const existente = await obterTermosAlunoFirestore(user.uid);
  const provedorDetectado =
    dados.provedor ||
    user.providerData?.[0]?.providerId ||
    'password';

  const registro: RegistroTermosAluno = {
    uid: user.uid,
    email: (user.email || '').trim().toLowerCase(),
    nome: nomeLimpo.slice(0, 150),
    matricula: matriculaNorm,
    termos_aceitos: true,
    versao_termos: VERSAO_TERMOS_ALUNO,
    aceito_em: existente?.aceito_em || agora,
    atualizado_em: agora,
    provedor: provedorDetectado.slice(0, 64),
  };

  await setDoc(docRef, registro);
  return registro;
}

/**
 * Verifica se o aluno (por matrícula) pertence ao grupo avaliado.
 */
export function alunoPertenceAoGrupo(
  banca: AvaliacaoGrupo,
  matricula?: string | null,
  sessao?: SessaoBancaAoVivo | null,
): boolean {
  const matNorm = normalizarMatricula(matricula);
  if (!matNorm) return false;

  const nosIntegrantesBackend = (banca.integrantes_notas || []).some(
    (item) => normalizarMatricula(item.matricula) === matNorm,
  );
  if (nosIntegrantesBackend) return true;

  const nosIntegrantesSessao = (sessao?.banca_consolidada?.integrantes_medias || []).some(
    (item) => normalizarMatricula(item.matricula) === matNorm,
  );
  return nosIntegrantesSessao;
}

/**
 * Localiza os dados individuais (MSEP) do integrante correspondente à matrícula informada.
 */
export function obterIntegrantePorMatricula(
  integrantes: NotaIndividualIntegrante[],
  matricula?: string | null,
): NotaIndividualIntegrante | null {
  const matNorm = normalizarMatricula(matricula);
  if (!matNorm) return null;
  return (
    integrantes.find((item) => normalizarMatricula(item.matricula) === matNorm) || null
  );
}

export {
  auth,
  cadastrarComEmailSenha,
  loginComEmailSenha,
  loginComGoogle,
  signOut,
};
