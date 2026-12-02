"""实例相关的领域服务：TCP 探测、密码生成与轮换。"""

import secrets
import socket
import string
import time
import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.core import crypto

from .models import Instance, PasswordRotation

logger = logging.getLogger(__name__)

# 去掉 0/O、1/l/I 这类易混淆字符，也避开引号和反斜杠，方便贴进各种客户端
_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_LOWER = "abcdefghijkmnopqrstuvwxyz"
_DIGITS = "23456789"
_SYMBOLS = "!@#%^*-_+="


def generate_password(length: int | None = None) -> str:
    """生成随机密码：保证大小写、数字、符号各至少一个。"""
    length = max(int(length or getattr(settings, "INSTANCE_PASSWORD_LENGTH", 20)), 8)
    pools = [_UPPER, _LOWER, _DIGITS, _SYMBOLS]
    chars = [secrets.choice(pool) for pool in pools]
    alphabet = "".join(pools)
    chars += [secrets.choice(alphabet) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def probe_tcp(host: str, port: int, timeout: float | None = None) -> dict:
    """探测 host:port 是否 TCP 可达。

    只做三次握手，不发送任何协议数据，因此对 MySQL / Redis / Mongo 都通用。
    返回 {ok, latency_ms, error}，不抛异常。
    """
    timeout = float(timeout or getattr(settings, "TCP_PROBE_TIMEOUT", 3))
    started = time.perf_counter()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            latency_ms = (time.perf_counter() - started) * 1000
            return {"ok": True, "latency_ms": round(latency_ms, 2), "error": ""}
    except socket.timeout:
        return {"ok": False, "latency_ms": None, "error": f"连接超时（>{timeout}s）"}
    except OSError as exc:
        return {"ok": False, "latency_ms": None, "error": str(exc)}


def probe_instance(instance: Instance, save: bool = True) -> dict:
    """探测实例并把结果写回实例状态（online / offline）。"""
    result = probe_tcp(instance.host, instance.port)
    result.update(
        {
            "instance_id": instance.pk,
            "instance_name": instance.name,
            "host": instance.host,
            "port": instance.port,
        }
    )

    if save:
        instance.status = (
            Instance.Status.ONLINE if result["ok"] else Instance.Status.OFFLINE
        )
        instance.last_probe_at = timezone.now()
        instance.last_probe_ok = result["ok"]
        instance.last_probe_latency_ms = result["latency_ms"]
        instance.save(
            update_fields=[
                "status",
                "last_probe_at",
                "last_probe_ok",
                "last_probe_latency_ms",
                "updated_at",
            ]
        )
    return result


def apply_password_to_database(instance: Instance, raw_password: str) -> tuple[bool, str]:
    """把新密码真正写进目标数据库的钩子。

    笔试范围内只做密码生成 / 加密存储 / 轮换审计，不连接真实数据库执行 ALTER USER
    （那需要为 MySQL / PostgreSQL / Redis 各自引入驱动和方言）。

    接入真实环境时在这里按 instance.cluster.db_type 分支实现即可，实现后
    轮换流程无需改动：成功返回 (True, "..."), 失败返回 (False, "原因")。
    """
    return True, f"已生成新密码（{instance.cluster.get_db_type_display()}，未下发到目标库）"


def rotate_password(
    instance: Instance,
    trigger: str = PasswordRotation.Trigger.SCHEDULED,
    length: int | None = None,
) -> tuple[PasswordRotation, str]:
    """为实例轮换密码：生成 -> 加密 -> 保存实例 -> 写审计记录。

    返回 (审计记录, 明文)。明文只在这条调用链里短暂存在，不落库、不打日志。
    """
    raw = generate_password(length)
    ok, message = apply_password_to_database(instance, raw)
    now = timezone.now()

    with transaction.atomic():
        if ok:
            instance.password_enc = crypto.encrypt(raw)
            instance.password_updated_at = now
            instance.save(update_fields=["password_enc", "password_updated_at", "updated_at"])

        rotation = PasswordRotation.objects.create(
            instance=instance,
            password_enc=crypto.encrypt(raw) if ok else "",
            masked=crypto.mask(raw),
            trigger=trigger,
            success=ok,
            message=message,
        )

    logger.info("实例 %s 密码轮换：%s", instance.name, "成功" if ok else "失败")
    return rotation, raw


def set_password(instance: Instance, raw: str, trigger: str = PasswordRotation.Trigger.INIT):
    """写入指定密码（创建实例时用），同样只存密文。"""
    instance.password_enc = crypto.encrypt(raw)
    instance.password_updated_at = timezone.now()
    instance.save(update_fields=["password_enc", "password_updated_at", "updated_at"])
    PasswordRotation.objects.create(
        instance=instance,
        password_enc=instance.password_enc,
        masked=crypto.mask(raw),
        trigger=trigger,
        success=True,
        message="指定密码写入",
    )


def reveal_password(instance: Instance) -> str:
    """解密出当前密码（仅管理员接口调用）。"""
    return crypto.decrypt(instance.password_enc)
