"""购物车视图（原 app/index/controller/Cart.php）。"""
from __future__ import annotations

from django.shortcuts import render
from django.views.decorators.http import require_POST

from services import cart as cart_service
from services.common import current_user, is_ajax, json_response, login_required, spec_load


def index(request):
    user = current_user(request)
    if not user:
        from django.shortcuts import redirect

        return redirect(f"/user/login/?referer={request.get_full_path()}")
    items = cart_service.cart_list(user.id)
    valid = [i for i in items if not i["is_invalid"]]
    return render(request, "cart.html", {
        "items": items,
        "valid_items": valid,
        "total_price": round(sum(i["total_price"] for i in valid), 2),
        "total_count": sum(i["stock"] for i in valid),
    })


@require_POST
def add(request):
    user = current_user(request)
    if not user:
        return json_response({"code": -100, "msg": "请先登录", "data": None})
    spec = request.POST.get("spec")
    ret = cart_service.save(
        user.id,
        request.POST.get("goods_id", 0),
        request.POST.get("stock", 1),
        spec_load(spec),
    )
    return json_response(ret)


@require_POST
def update_stock(request):
    user = current_user(request)
    if not user:
        return json_response({"code": -100, "msg": "请先登录", "data": None})
    ret = cart_service.update_stock(user.id, request.POST.get("id", 0), request.POST.get("stock", 1))
    return json_response(ret)


@require_POST
def delete(request):
    user = current_user(request)
    if not user:
        return json_response({"code": -100, "msg": "请先登录", "data": None})
    ret = cart_service.delete(user.id, request.POST.get("ids", ""))
    return json_response(ret)


def total(request):
    user = current_user(request)
    if not user:
        return json_response({"code": 0, "msg": "success", "data": {"total": 0}})
    return json_response({"code": 0, "msg": "success", "data": {"total": cart_service.cart_total(user.id)}})
