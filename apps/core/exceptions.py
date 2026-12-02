from rest_framework import permissions
from rest_framework.exceptions import ValidationError
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """把 DRF 异常统一成 {detail, errors}，调用方只读 detail 也能拿到人话。"""
    response = exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    detail = "请求失败"
    errors = None

    if isinstance(data, dict):
        if "detail" in data and len(data) == 1:
            detail = str(data["detail"])
        else:
            errors = data
            first_field = next(iter(data))
            first_value = data[first_field]
            if isinstance(first_value, (list, tuple)) and first_value:
                detail = f"{first_field}: {first_value[0]}"
            else:
                detail = f"{first_field}: {first_value}"
    elif isinstance(data, (list, tuple)) and data:
        detail = str(data[0])
        errors = {"non_field_errors": data}

    response.data = {"detail": detail, "errors": errors}
    return response


class IsAdminOrReadOnly(permissions.BasePermission):
    """登录用户可读；写操作需要 staff 权限（用于部门/集群这类基础数据）。"""

    message = "仅管理员可执行该操作"

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return bool(
            request.user and request.user.is_authenticated and request.user.is_staff
        )


class IsAdmin(permissions.BasePermission):
    """仅管理员：用于查看实例明文密码、手动轮换等敏感操作。"""

    message = "仅管理员可执行该操作"

    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and request.user.is_staff
        )


def validate_cron(expression: str) -> str:
    """校验 5 段式 cron（分 时 日 月 周）。

    实现放在 apps/core/cron.py，这里保留别名，兼容旧的导入路径。
    """
    from apps.core.cron import validate_cron as _validate

    return _validate(expression)


__all__ = [
    "api_exception_handler",
    "IsAdminOrReadOnly",
    "IsAdmin",
    "validate_cron",
]
