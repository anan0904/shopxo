"""前台公共页面：首页、文章、语言切换、异常页（原 app/index/controller/Index.php、Article.php）。"""
from __future__ import annotations

from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render

from apps.core.models import Article, ArticleCategory, Slider
from services import config as config_service
from services import design as design_service
from services import goods as goods_service
from services import i18n as i18n_service
from services.common import attachment_url, paginate, page_size_default, safe_int


def home(request):
    # 装修优先：存在已启用/绑定的装修页面时按配置渲染，否则回退到默认首页
    diy_blocks = design_service.home_blocks()
    if diy_blocks:
        return render(request, "index_diy.html", {"blocks": diy_blocks})

    categories = goods_service.category_tree(0)
    recommend_categories = [
        node for node in categories if node["category"].is_home_recommended == 1
    ][:6] or categories[:6]

    sliders = [
        {
            "name": s.name,
            "describe": s.describe,
            "images_url": attachment_url(s.images_url),
            "event_value": s.event_value,
        }
        for s in Slider.objects.filter(is_enable=1).order_by("sort", "-id")[:5]
    ]

    articles = [
        {
            "id": a.id,
            "title": a.title,
            "describe": a.describe,
            "cover": attachment_url(a.cover),
            "add_time": a.add_time,
        }
        for a in Article.objects.filter(is_enable=1, is_home_recommended=1).order_by("-id")[:4]
    ]

    from services import richtext as richtext_service

    return render(request, "index.html", {
        "categories": categories,
        "recommend_categories": recommend_categories,
        "sliders": sliders,
        "hot_goods": goods_service.hot_goods(8),
        "new_goods": goods_service.new_goods(8),
        "recommend_goods": goods_service.recommend_goods(10),
        "brands": goods_service.brands()[:10],
        "articles": articles,
        "notice": richtext_service.clean(config_service.get("common_shop_notice", "")),
    })


def article_list(request):
    category_id = request.GET.get("category_id")
    qs = Article.objects.filter(is_enable=1).order_by("-id")
    if category_id:
        qs = qs.filter(article_category_id=safe_int(category_id))
    page_data = paginate(qs, request.GET.get("page", 1), page_size_default())
    return render(request, "article_list.html", {
        "page_data": page_data,
        "articles": page_data["data"],
        "categories": ArticleCategory.objects.filter(is_enable=1).order_by("sort", "id"),
        "category_id": category_id or "",
    })


def article_detail(request, article_id):
    article = Article.objects.filter(id=int(article_id), is_enable=1).first()
    if not article:
        return page_not_found(request, None)
    # 访问量仅对登录用户累加，避免匿名流量放大数据库写
    if getattr(request, "shop_user", None):
        Article.objects.filter(id=article.id).update(access_count=article.access_count + 1)
    # 富文本输出前白名单清洗，阻断 script / on* 事件注入
    from services import richtext as richtext_service

    article.content = richtext_service.clean(article.content)
    return render(request, "article_detail.html", {
        "article": article,
        "cover": attachment_url(article.cover),
        "recommends": Article.objects.filter(is_enable=1).exclude(id=article.id).order_by("-id")[:5],
    })


def set_lang(request, code):
    """语言切换：写入 session 后回跳来源页面，非法语言回退默认语言。"""
    i18n_service.set_lang(request, code)
    next_url = request.GET.get("next") or "/"
    if not str(next_url).startswith("/") or str(next_url).startswith("//"):
        next_url = "/"
    return HttpResponseRedirect(next_url)


def closed(request):
    from services import richtext as richtext_service

    return render(request, "closed.html", {
        "close_reason": richtext_service.clean_basic(
            config_service.get("home_site_close_reason", "站点升级中...")
        ),
    })


def csrf_failure(request, reason=""):
    if request.path.startswith("/api/"):
        from services.common import fail, json_response

        # 语义上必须是 403，前端据此提示刷新页面，避免被当成成功响应
        return json_response(fail("CSRF 校验失败，请刷新页面后重试", -101), status=403)
    return HttpResponse("CSRF 校验失败，请返回上一页刷新后重试", status=403)


def page_not_found(request, exception=None):
    if request.path.startswith("/api/"):
        from services.common import fail, json_response

        return json_response(fail("接口不存在", -404), status=404)
    return render(request, "404.html", status=404)


def server_error(request):
    if request.path.startswith("/api/"):
        from services.common import fail, json_response

        return json_response(fail("服务器内部错误", -500), status=500)
    return render(request, "500.html", status=500)
