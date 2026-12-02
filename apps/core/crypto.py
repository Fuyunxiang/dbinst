"""实例密码的对称加密工具。

设计取舍：
- 用 Fernet（AES-128-CBC + HMAC-SHA256），由 ``cryptography`` 提供，避免自己造轮子；
- 密钥优先取 ``settings.PASSWORD_ENCRYPTION_KEY``（base64 的 32 字节），
  没配置时由 ``SECRET_KEY`` 经 PBKDF2 派生，保证项目开箱即用；
- 密文统一带 ``fernet:`` 前缀，便于以后换算法时平滑迁移。
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

CIPHER_PREFIX = "fernet:"
_KDF_SALT = b"dbinst-instance-password-v1"
_KDF_ITERATIONS = 200_000


class DecryptError(Exception):
    """密文无法解密（密钥变更或数据损坏）。"""


def _derive_key() -> bytes:
    configured = (getattr(settings, "PASSWORD_ENCRYPTION_KEY", "") or "").strip()
    if configured:
        return configured.encode()
    digest = hashlib.pbkdf2_hmac(
        "sha256", settings.SECRET_KEY.encode(), _KDF_SALT, _KDF_ITERATIONS
    )
    return base64.urlsafe_b64encode(digest)


def _fernet() -> Fernet:
    return Fernet(_derive_key())


def encrypt(raw: str) -> str:
    """明文 -> ``fernet:xxxx`` 形式的密文。"""
    if raw is None:
        raw = ""
    token = _fernet().encrypt(str(raw).encode()).decode()
    return f"{CIPHER_PREFIX}{token}"


def decrypt(value: str) -> str:
    """密文 -> 明文；非本系统密文或密钥不匹配时抛 :class:`DecryptError`。"""
    if not value:
        return ""
    if not value.startswith(CIPHER_PREFIX):
        raise DecryptError("密文格式不正确")
    try:
        return _fernet().decrypt(value[len(CIPHER_PREFIX):].encode()).decode()
    except InvalidToken as exc:
        raise DecryptError("密文无法解密，可能是加密密钥已变更") from exc


def is_encrypted(value: str) -> bool:
    return bool(value) and str(value).startswith(CIPHER_PREFIX)


def mask(raw: str, keep: int = 2) -> str:
    """脱敏展示：保留首尾各 2 位，中间用 * 填充。"""
    if not raw:
        return ""
    if len(raw) <= keep * 2:
        return "*" * len(raw)
    return f"{raw[:keep]}{'*' * (len(raw) - keep * 2)}{raw[-keep:]}"
