import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from app.core.config import DATA_DIR, get_settings


def _derive_fernet_key(secret: str) -> bytes:
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def _get_fernet() -> Fernet:
    settings = get_settings()
    if settings.jarvis_secret_key:
        return Fernet(_derive_fernet_key(settings.jarvis_secret_key))

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    key_file = DATA_DIR / ".vault.key"
    if key_file.exists():
        raw = key_file.read_bytes().strip()
        if raw:
            return Fernet(raw)
    new_key = Fernet.generate_key()
    key_file.write_bytes(new_key)
    return Fernet(new_key)


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    token = _get_fernet().encrypt(plaintext.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def mask_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    if len(plaintext) <= 8:
        return "*" * len(plaintext)
    return f"{plaintext[:4]}...{plaintext[-4:]}"
