"""插件市场后台视图（原 app/admin/controller/Plugins.php）。

插件列表、安装/卸载、启用/停用、配置项维护。支付插件与 sxo_payment 联动：
停用支付插件后，收银台不再展示该支付方式。
"""
from __future__ import annotations

from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_POST

from services import pay as pay_service
from services import plugins as plugin_service
from services.common import admin_login_required, is_ajax, json_response, ok


@admin_login_required
def plugin_list(request):
    plugin_service.installed_map()
    rows = plugin_service.plugin_rows()
    groups = []
    for item in plugin_service.category_options():
        items = [row for row in rows if row["category"] == item["key"]]
        if items:
            groups.append({"key": item["key"], "name": item["name"], "items": items})
    # 支付方式 -> 渠道是否已配置（展示用）
    hints = {}
    from apps.order.models import Payment

    for payment in Payment.objects.all():
        hints[payment.payment] = pay_service.payment_admin_hint(payment)
    return render(request, "admin/plugin_list.html", {"groups": groups, "hints": hints})


@admin_login_required
@require_POST
def plugin_operate(request):
    action = request.POST.get("action", "")
    code = (request.POST.get("plugins") or "").strip()
    if action == "install":
        ret = plugin_service.install(code)
    elif action == "uninstall":
        ret = plugin_service.uninstall(code)
    elif action == "enable":
        ret = plugin_service.enable(code, True)
    elif action == "disable":
        ret = plugin_service.enable(code, False)
    else:
        ret = {"code": -1, "msg": "未知操作", "data": None}
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect("/admin/plugin/")


@admin_login_required
def plugin_config(request, code):
    item = plugin_service.definition(code)
    if not item:
        return render(request, "admin/error.html", {"message": "插件不存在"})
    plugin_service.installed_map()
    message = ""
    success = False
    if request.method == "POST":
        ret = plugin_service.save_config(code, request.POST)
        message = ret["msg"]
        success = ret["code"] == 0
    row = plugin_service.get(code)
    if row is None:
        return render(request, "admin/error.html", {"message": "插件未安装，请先在插件市场安装"})
    values = plugin_service.config(code)
    fields = []
    for field in item.get("config", []):
        filled = dict(field)
        filled["value"] = values.get(field["key"], "")
        fields.append(filled)
    return render(request, "admin/plugin_config.html", {
        "plugins": item,
        "row": row,
        "fields": fields,
        "values": values,
        "configured": plugin_service.is_configured(code) if item.get("config") else True,
        "message": message,
        "success": success,
    })


@admin_login_required
@require_POST
def plugin_sync(request):
    """重新同步内置插件（不覆盖已有配置）。"""
    count = plugin_service.sync_builtin()
    ret = ok({"count": count}, f"已同步 {count} 个内置插件")
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect("/admin/plugin/")
