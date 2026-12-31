"""DIY 装修后台视图（原 app/admin/controller/Design.php、Diy.php、CustomView.php）。

功能：装修页面列表/新建、组件增删排序与参数编辑、实时预览、
页面布局绑定、主题素材块与自定义页面维护。
"""
from __future__ import annotations

import json

from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from apps.design.models import Layout, ThemeData
from services import design as design_service
from services.common import admin_login_required, is_ajax, json_response, now_ts, ok, safe_int


# --------------------------------------------------------------------------
# 装修页面
# --------------------------------------------------------------------------
@admin_login_required
def diy_list(request):
    pages = design_service.list_pages()
    rows = []
    for page in pages:
        components = design_service.load_config(page)["components"]
        rows.append({"page": page, "count": len(components), "types": [c.get("type") for c in components]})
    layouts = design_service.layout_map()
    return render(request, "admin/diy_list.html", {
        "rows": rows,
        "pages": pages,
        "pages_options": design_service.PAGES,
        "layouts": layouts,
        "layout_values": {page: design_service.layout_config(page).get("diy_id", 0)
                          for page, _name in design_service.PAGES},
    })


@admin_login_required
@require_POST
def diy_create(request):
    ret = design_service.create_page(request.POST.get("name", ""), request.POST.get("describe", ""))
    if ret["code"] != 0:
        return json_response(ret)
    return HttpResponseRedirect(f"/admin/diy/edit/{ret['data']['id']}/")


@admin_login_required
def diy_edit(request, diy_id):
    diy = design_service.get_diy(diy_id)
    if not diy:
        return render(request, "admin/error.html", {"message": "装修页面不存在"})

    message = ""
    success = False
    if request.method == "POST":
        ret = _diy_action(request, diy)
        message = ret["msg"]
        success = ret["code"] == 0
        diy = design_service.get_diy(diy_id)

    config = design_service.load_config(diy)
    components = []
    for index, component in enumerate(config["components"]):
        definition = design_service.component_definition(component.get("type"))
        data = component.get("data") or {}
        fields = []
        for field in definition.get("fields", []):
            item = dict(field)
            value = data.get(field["key"], "")
            if field["key"] == "items" and isinstance(value, (list, dict)):
                value = json.dumps(value, ensure_ascii=False, indent=2)
            item["value"] = value
            fields.append(item)
        components.append({
            "index": index,
            "type": component.get("type"),
            "name": definition.get("name", component.get("type")),
            "fields": fields,
            "is_first": index == 0,
            "is_last": index == len(config["components"]) - 1,
        })

    return render(request, "admin/diy_edit.html", {
        "diy": diy,
        "components": components,
        "component_types": design_service.component_definitions(),
        "pages_options": design_service.PAGES,
        "layout_values": {page: design_service.layout_config(page).get("diy_id", 0)
                          for page, _name in design_service.PAGES},
        "message": message,
        "success": success,
    })


def _diy_action(request, diy) -> dict:
    action = request.POST.get("action", "")
    if action == "save_basic":
        name = (request.POST.get("name") or "").strip()
        if not name:
            return {"code": -1, "msg": "页面名称不能为空", "data": None}
        diy.name = name
        diy.describe = (request.POST.get("describe") or "").strip()
        diy.is_enable = 1 if str(request.POST.get("is_enable", "")) in ("1", "on") else 0
        diy.upd_time = now_ts()
        diy.save(update_fields=["name", "describe", "is_enable", "upd_time"])
        return ok(msg="基础信息已保存")
    if action == "add":
        return design_service.add_component(diy, request.POST.get("type", ""))
    if action == "move":
        index = safe_int(request.POST.get("index"))
        return design_service.move_component(diy, index, request.POST.get("direction", "up"))
    if action == "remove":
        return design_service.remove_component(diy, safe_int(request.POST.get("index")))
    if action == "save_component":
        index = safe_int(request.POST.get("index"))
        return design_service.update_component(diy, index, request.POST)
    if action == "bind":
        return design_service.bind_layout(request.POST.get("page", "home"),
                                          request.POST.get("diy_id") or diy.id)
    return {"code": -1, "msg": "未知操作", "data": None}


@admin_login_required
@require_POST
def diy_delete(request):
    diy = design_service.get_diy(request.POST.get("id"))
    if diy:
        diy.delete()
    return HttpResponseRedirect("/admin/diy/")


@admin_login_required
@require_POST
def diy_layout(request):
    ret = design_service.bind_layout(request.POST.get("page", "home"), request.POST.get("diy_id") or 0)
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect("/admin/diy/")


@xframe_options_sameorigin
def diy_preview(request, diy_id):
    """装修预览：与前台同一套渲染逻辑，便于后台 iframe 实时查看。"""
    diy = design_service.get_diy(diy_id)
    if not diy:
        return render(request, "error.html", {"message": "装修页面不存在"})
    blocks = design_service.blocks(design_service.load_config(diy)["components"])
    return render(request, "index_diy.html", {"blocks": blocks, "preview": True, "diy": diy})


# --------------------------------------------------------------------------
# 主题素材块
# --------------------------------------------------------------------------
@admin_login_required
def theme_list(request):
    message = ""
    success = False
    if request.method == "POST":
        ret = design_service.save_theme(
            request.POST.get("id") or 0,
            request.POST.get("name", ""),
            safe_int(request.POST.get("type")),
            request.POST.get("data", ""),
            1 if str(request.POST.get("is_enable", "")) in ("1", "on") else 0,
        )
        message, success = ret["msg"], ret["code"] == 0
    edit_id = request.GET.get("id")
    editing = ThemeData.objects.filter(id=int(edit_id)).first() if str(edit_id or "").isdigit() else None
    return render(request, "admin/theme_list.html", {
        "rows": list(ThemeData.objects.order_by("-id")),
        "types": design_service.THEME_TYPES,
        "editing": editing,
        "message": message,
        "success": success,
    })


@admin_login_required
@require_POST
def theme_delete(request):
    ThemeData.objects.filter(id=safe_int(request.POST.get("id"))).delete()
    return HttpResponseRedirect("/admin/theme/")


# --------------------------------------------------------------------------
# 自定义页面
# --------------------------------------------------------------------------
@admin_login_required
def custom_list(request):
    message = ""
    success = False
    if request.method == "POST":
        ret = design_service.save_custom_view(
            request.POST.get("id") or 0,
            request.POST.get("name", ""),
            request.POST.get("html_content", ""),
            request.POST.get("css_content", ""),
            request.POST.get("js_content", ""),
            1 if str(request.POST.get("is_enable", "")) in ("1", "on") else 0,
        )
        message, success = ret["msg"], ret["code"] == 0
    edit_id = request.GET.get("id")
    from apps.design.models import CustomView

    editing = CustomView.objects.filter(id=int(edit_id)).first() if str(edit_id or "").isdigit() else None
    return render(request, "admin/custom_list.html", {
        "rows": design_service.custom_pages(),
        "editing": editing,
        "message": message,
        "success": success,
    })


@admin_login_required
@require_POST
def custom_delete(request):
    from apps.design.models import CustomView

    CustomView.objects.filter(id=safe_int(request.POST.get("id"))).delete()
    return HttpResponseRedirect("/admin/custom/")


def custom_page(request, view_id):
    """前台访问自定义页面（原系统 diy/customview 单页）。"""
    from apps.design.models import CustomView
    from services import richtext as richtext_service

    view = CustomView.objects.filter(id=int(view_id), is_enable=1).first()
    if not view:
        from apps.core.views import page_not_found

        return page_not_found(request, None)
    # 富文本区域白名单清洗；访问量仅登录用户累加（与商品/文章口径一致）
    view.html_content = richtext_service.clean(view.html_content)
    if getattr(request, "shop_user", None):
        CustomView.objects.filter(id=view.id).update(access_count=view.access_count + 1)
    return render(request, "custom_view.html", {"view": view})


# --------------------------------------------------------------------------
# 布局绑定
# --------------------------------------------------------------------------
@admin_login_required
def layout_list(request):
    message = ""
    success = False
    if request.method == "POST":
        ret = design_service.bind_layout(request.POST.get("page", "home"), request.POST.get("diy_id") or 0)
        message, success = ret["msg"], ret["code"] == 0
    rows = []
    for page, name in design_service.PAGES:
        row = Layout.objects.filter(type=page).first()
        rows.append({
            "page": page,
            "name": name,
            "diy_id": design_service.layout_config(page).get("diy_id", 0),
            "is_enable": row.is_enable if row else 0,
            "upd_time": row.upd_time if row else 0,
        })
    return render(request, "admin/layout_list.html", {
        "rows": rows,
        "pages": design_service.list_pages(),
        "message": message,
        "success": success,
    })
