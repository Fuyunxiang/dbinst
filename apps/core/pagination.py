"""统一分页：默认每页 20 条，支持 10 / 20 / 50 / 100 四档。

响应里带 page_size_options，前端（或 Swagger 调试）能直接知道可选档位，
避免前后端各写一份选项导致不一致。
"""

from math import ceil

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

#: 允许的分页档位
PAGE_SIZE_OPTIONS = (10, 20, 50, 100)
DEFAULT_PAGE_SIZE = 20


class StandardPagination(PageNumberPagination):
    """统一分页：默认 20 条/页，page_size 只接受白名单档位。

    - 传非白名单值（200、7、abc）时自动就近收敛，不会返回 500
    - 响应结构：{count, page, page_size, total_pages, page_size_options, results}
    """

    page_size = DEFAULT_PAGE_SIZE
    page_size_query_param = "page_size"
    max_page_size = max(PAGE_SIZE_OPTIONS)

    def get_page_size(self, request):
        raw = request.query_params.get(self.page_size_query_param)
        if raw in (None, ""):
            return DEFAULT_PAGE_SIZE
        try:
            wanted = int(raw)
        except (TypeError, ValueError):
            return DEFAULT_PAGE_SIZE

        if wanted in PAGE_SIZE_OPTIONS:
            return wanted

        candidates = [size for size in PAGE_SIZE_OPTIONS if size <= wanted]
        return max(candidates) if candidates else DEFAULT_PAGE_SIZE

    def get_paginated_response(self, data):
        page_size = self.get_page_size(self.request) or self.page_size
        total = self.page.paginator.count
        return Response(
            {
                "count": total,
                "page": self.page.number,
                "page_size": page_size,
                "total_pages": ceil(total / page_size) if page_size else 0,
                "page_size_options": list(PAGE_SIZE_OPTIONS),
                "results": data,
            }
        )
