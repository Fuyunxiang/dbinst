"""cron 表达式工具：校验、计算下次执行时间。

统一用 croniter（5 段式：分 时 日 月 周），避免调度层与 API 层各自实现一套。
"""

from datetime import datetime

from croniter import croniter
from django.utils import timezone
from rest_framework.exceptions import ValidationError


def validate_cron(expression: str) -> str:
    """校验 5 段式 cron，返回去除首尾空格后的表达式。"""
    expression = (expression or "").strip()
    if len(expression.split()) != 5:
        raise ValidationError("cron 表达式需要 5 段：分 时 日 月 周，例如 0 */12 * * *")
    if not croniter.is_valid(expression):
        raise ValidationError(f"cron 表达式不合法：{expression}")
    return expression


def compute_next_run(expression: str, base: datetime | None = None) -> datetime | None:
    """返回下一次执行时间（带时区）；表达式非法时返回 None，不抛异常。"""
    if not expression or not croniter.is_valid(expression):
        return None
    base = base or timezone.now()
    if timezone.is_naive(base):
        base = timezone.make_aware(base, timezone.get_current_timezone())
    else:
        # 统一换算到项目时区再算，否则 now() 是 UTC，cron 会按 UTC 解释（差 8 小时）
        base = timezone.localtime(base)
    return croniter(expression, base).get_next(datetime)


__all__ = ["validate_cron", "compute_next_run"]
