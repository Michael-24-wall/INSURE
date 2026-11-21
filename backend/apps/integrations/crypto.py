import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _derive_key(raw):
    return base64.urlsafe_b64encode(hashlib.sha256(raw.encode()).digest())


def _keys():
    keys = []
    current = settings.CREDENTIAL_ENCRYPTION_KEY
    if current and current not in settings.INSECURE_CREDENTIAL_ENCRYPTION_KEYS:
        keys.append(_derive_key(current))
    else:
        keys.append(_derive_key(settings.SECRET_KEY))
    for raw in settings.CREDENTIAL_ENCRYPTION_PREVIOUS_KEYS:
        key = _derive_key(raw)
        if key not in keys:
            keys.append(key)
    return keys


def encrypt(plaintext: str) -> str:
    if not plaintext:
        return ""
    return Fernet(_keys()[0]).encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    for key in _keys():
        try:
            return Fernet(key).decrypt(ciphertext.encode()).decode()
        except (InvalidToken, ValueError):
            continue
    return ""


def is_decryptable(ciphertext: str) -> bool:
    if not ciphertext:
        return True
    for key in _keys():
        try:
            Fernet(key).decrypt(ciphertext.encode())
            return True
        except (InvalidToken, ValueError):
            continue
    return False


def reencrypt(ciphertext: str) -> str:
    return encrypt(decrypt(ciphertext)) if ciphertext else ""
