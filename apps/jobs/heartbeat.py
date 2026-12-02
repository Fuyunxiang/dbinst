"""调度器心跳：用文件记录 run_scheduler 进程的最后存活时间。

Web 进程和调度器是分开的，Web 侧无法直接知道调度器是否活着，
所以让调度器每轮写一次心跳文件，页面读文件判断即可（十几行代码，够用）。
"""

import json
from datetime import datetime, timezone as dt_timezone

from django.conf import settings

HEARTBEAT_FILE = settings.BASE_DIR / "var" / "scheduler.heartbeat"
#: 超过这个秒数没心跳就认为调度器没在跑
STALE_AFTER_SECONDS = 90


def touch(extra: dict | None = None) -> None:
    """调度器每轮调用一次。"""
    HEARTBEAT_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {"beat_at": datetime.now(dt_timezone.utc).isoformat()}
    if extra:
        payload.update(extra)
    HEARTBEAT_FILE.write_text(json.dumps(payload), encoding="utf-8")


def read() -> dict:
    """返回 {running, beat_at, age_seconds}，文件不存在或过期时 running=False。"""
    if not HEARTBEAT_FILE.exists():
        return {"running": False, "beat_at": None, "age_seconds": None}

    try:
        payload = json.loads(HEARTBEAT_FILE.read_text(encoding="utf-8"))
        beat_at = datetime.fromisoformat(payload["beat_at"])
    except (ValueError, KeyError, OSError):
        return {"running": False, "beat_at": None, "age_seconds": None}

    if beat_at.tzinfo is None:
        beat_at = beat_at.replace(tzinfo=dt_timezone.utc)
    age = (datetime.now(dt_timezone.utc) - beat_at).total_seconds()
    return {
        "running": age <= STALE_AFTER_SECONDS,
        "beat_at": beat_at.isoformat(),
        "age_seconds": round(age, 1),
    }
