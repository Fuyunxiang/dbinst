"""所有业务 ViewSet 的统一基类。

约定（与团队现有项目保持一致）：
- 业务视图一律继承 :class:`BaseView`，不直接继承 ``viewsets.ModelViewSet``；
- 分页统一走 :class:`apps.core.pagination.StandardPagination`（10/20/50/100）；
- 只读资源把 ``read_only = True``，增删改会被拦成 405，但自定义 action 仍可用。
"""

from rest_framework import viewsets
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.response import Response

from .pagination import DEFAULT_PAGE_SIZE, PAGE_SIZE_OPTIONS, StandardPagination

__all__ = ["BaseView", "PAGE_SIZE_OPTIONS", "DEFAULT_PAGE_SIZE"]


class BaseView(viewsets.ModelViewSet):
    """业务视图基类：统一分页 + 只读开关 + 下拉选项辅助方法。"""

    pagination_class = StandardPagination

    #: 置为 True 表示该资源只允许查询（禁用 create/update/partial_update/destroy）
    read_only = False

    # ------------------------------------------------------------------ 只读控制
    def create(self, request, *args, **kwargs):
        self._deny_if_read_only(request)
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        self._deny_if_read_only(request)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        self._deny_if_read_only(request)
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        self._deny_if_read_only(request)
        return super().destroy(request, *args, **kwargs)

    def _deny_if_read_only(self, request):
        if self.read_only:
            raise MethodNotAllowed(request.method, detail="该资源为只读，不允许修改")

    # ------------------------------------------------------------------ 通用辅助
    def options_data(self, queryset=None, fields=("id", "name")):
        """下拉选项通用返回：默认取 id + name。"""
        qs = self.get_queryset() if queryset is None else queryset
        return list(qs.values(*fields))

    def options_response(self, queryset=None, fields=("id", "name")):
        return Response(self.options_data(queryset=queryset, fields=fields))

    @property
    def page_size_options(self):
        return list(PAGE_SIZE_OPTIONS)
