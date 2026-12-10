"""
Utilitários criptográficos para proteção de segredos locais (.env) com Fernet (AES-128-CBC + HMAC-SHA256).
Chave persistida em backend/data/.secret.key com permissão restrita ao usuário atual.
"""
from __future__ import annotations

import getpass
import os
from pathlib import Path
import subprocess
import sys
import threading

from cryptography.fernet import Fernet, InvalidToken


FERNET_PREFIX = "enc:fernet:"
_KEY_LOCK = threading.RLock()


def obter_caminho_chave_fernet() -> Path:
    """Retorna o caminho padrão da chave Fernet em backend/data/.secret.key."""
    if getattr(sys, "frozen", False):
        raiz = Path(sys.executable).resolve().parent
    else:
        raiz = Path(__file__).resolve().parents[2]
    return raiz / "backend" / "data" / ".secret.key"


def _proteger_permissoes_arquivo(arq: Path) -> None:
    """Restringe leitura e escrita do arquivo de chave ao usuário atual (ACL NTFS no Windows / 0600 no POSIX)."""
    try:
        if os.name == "nt":
            usuario = os.environ.get("USERNAME") or getpass.getuser()
            if usuario:
                subprocess.run(
                    ["icacls", str(arq), "/inheritance:r", "/grant:r", f"{usuario}:(R,W)"],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=5,
                )
        else:
            os.chmod(arq, 0o600)
    except Exception:
        # Em ambientes restritos sem icacls/chmod disponível, não interromper o fluxo principal
        pass


def obter_ou_criar_chave_fernet(caminho_chave: Path | None = None) -> bytes:
    """Carrega a chave Fernet existente ou gera uma nova chave criptograficamente segura."""
    arq = caminho_chave or obter_caminho_chave_fernet()
    with _KEY_LOCK:
        arq.parent.mkdir(parents=True, exist_ok=True)
        if arq.exists():
            conteudo = arq.read_bytes().strip()
            if conteudo:
                try:
                    Fernet(conteudo)
                    return conteudo
                except Exception:
                    pass

        nova_chave = Fernet.generate_key()
        tmp = arq.with_name(f".{arq.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            tmp.write_bytes(nova_chave)
            tmp.replace(arq)
        finally:
            tmp.unlink(missing_ok=True)
        _proteger_permissoes_arquivo(arq)
        return nova_chave


def esta_criptografado(valor: str) -> bool:
    """Indica se o valor já está no formato cifrado 'enc:fernet:...'."""
    return bool(valor and valor.strip().startswith(FERNET_PREFIX))


def criptografar_segredo(valor: str, caminho_chave: Path | None = None) -> str:
    """Criptografa um segredo em texto plano usando Fernet com prefixo 'enc:fernet:'."""
    limpo = (valor or "").strip()
    if not limpo:
        return ""
    if limpo.startswith(FERNET_PREFIX):
        return limpo
    chave = obter_ou_criar_chave_fernet(caminho_chave)
    token = Fernet(chave).encrypt(limpo.encode("utf-8")).decode("ascii")
    return f"{FERNET_PREFIX}{token}"


def descriptografar_segredo(valor: str, caminho_chave: Path | None = None) -> str:
    """Descriptografa valores 'enc:fernet:...'; mantém retrocompatibilidade com texto plano."""
    limpo = (valor or "").strip()
    if not limpo:
        return ""
    if not limpo.startswith(FERNET_PREFIX):
        return limpo
    token_str = limpo[len(FERNET_PREFIX) :].strip()
    if not token_str:
        return ""
    chave = obter_ou_criar_chave_fernet(caminho_chave)
    try:
        return Fernet(chave).decrypt(token_str.encode("ascii")).decode("utf-8")
    except (InvalidToken, Exception):
        return ""
