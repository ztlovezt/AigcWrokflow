from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    # 工作台入口（静态托管）：阶段 4 起是 Vite + Vue 3 生产产物
    # （platform/core/static/workbench/），SPA 源码在 platform/frontend/。
    path("", RedirectView.as_view(url="/static/workbench/index.html", permanent=False)),
    # 阶段 5（P4-L1 清理）：并存入口 /workbench-vue/ 与 core/views_spa.py 已退役——
    # 正式入口唯一，避免两个可访问入口各自漂移。
    path("api/", include("core.urls")),
]
