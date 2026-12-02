"""请求耗时中间件：把每个请求的方法、路径、状态码、耗时落库。

几个有意的设计：
- 计时包住整个下游链路（认证、视图、序列化、模板渲染），不是只算视图；
- 统一在响应头回写 ``X-Response-Time`` / ``Server-Timing``，抓包或网关侧也能看到；
- 落库失败绝不影响业务响应（数据库抖动时不能因为记日志把接口搞挂）；
- 静态资源、健康检查、文档页默认跳过，避免日志表被噪音撑爆。
"""

import logging
import time

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


class RequestTimingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = time.perf_counter()
        response = self.get_response(request)
        duration_ms = (time.perf_counter() - started) * 1000

        # 挂到 request 上，视图里也能读到（例如自定义日志）
        request.request_duration_ms = duration_ms
        response["X-Response-Time"] = f"{duration_ms:.1f}ms"
        response["Server-Timing"] = f"app;dur={duration_ms:.1f}"

        self._record(request, response, duration_ms)
        return response

    # ------------------------------------------------------------------ 内部
    @staticmethod
    def _client_ip(request):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR") or None

    def _record(self, request, response, duration_ms):
        if not getattr(settings, "REQUEST_LOG_ENABLED", True):
            return
        path = request.path or "/"
        excludes = getattr(settings, "REQUEST_LOG_EXCLUDE_PREFIXES", ())
        if path.startswith(tuple(excludes)):
            return
        if duration_ms < getattr(settings, "REQUEST_LOG_MIN_MS", 0):
            return

        user = getattr(request, "user", None)
        is_authed = bool(user and getattr(user, "is_authenticated", False))

        try:
            from .models import RequestLog

            RequestLog.objects.create(
                method=request.method,
                path=path[:255],
                query=(request.META.get("QUERY_STRING") or "")[:500],
                status_code=response.status_code,
                duration_ms=round(duration_ms, 2),
                user=user if is_authed else None,
                username=(user.get_username() if is_authed else ""),
                ip=self._client_ip(request),
            )
        except Exception:  # noqa: BLE001 - 记日志失败不能影响响应
            logger.warning("写入请求日志失败", exc_info=False)

        # 慢请求单独打一条 warning，方便直接从日志里抓
        slow_ms = getattr(settings, "REQUEST_LOG_SLOW_MS", 1000)
        if duration_ms >= slow_ms:
            logger.warning(
                "慢请求 %s %s -> %s 耗时 %.1fms",
                request.method,
                path,
                response.status_code,
                duration_ms,
            )

    def process_exception(self, request, exception):
        # 异常交给 Django 处理成 500，响应仍会经过 __call__ 的后续逻辑
        return None
