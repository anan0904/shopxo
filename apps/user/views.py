"""用户中心视图（原 app/index/controller/User.php、UserAddress.php、Order.php、GoodsFavor.php）。"""
from __future__ import annotations

from django.http import HttpResponseRedirect
from django.shortcuts import render

from apps.order.models import Order
from apps.user.models import Message, UserAddress, UserIntegralLog
from services import goods as goods_service
from services import order as order_service
from services import user as user_service
from services.common import (
    current_user,
    is_ajax,
    json_response,
    login_required,
    now_ts,
    paginate,
    page_size_default,
    safe_int,
)


def login_view(request):
    from services.security import safe_redirect_url

    referer = safe_redirect_url(
        request.GET.get("referer") or request.POST.get("referer") or "/user/", "/user/"
    )
    login_type = request.POST.get("login_type") or request.GET.get("type") or "pwd"
    if request.method == "POST":
        if login_type == "code":
            ret = user_service.login_by_code(
                request,
                request.POST.get("account", ""),
                request.POST.get("code", ""),
                request.POST.get("channel", ""),
            )
            accounts = request.POST.get("account", "")
        else:
            ret = user_service.login(request, request.POST.get("accounts", ""), request.POST.get("pwd", ""))
            accounts = request.POST.get("accounts", "")
        if ret["code"] != 0:
            return render(request, "login.html", {
                "error": ret["msg"], "accounts": accounts, "referer": referer, "login_type": login_type,
            })
        return HttpResponseRedirect(referer)
    if current_user(request):
        return HttpResponseRedirect("/user/")
    return render(request, "login.html", {"referer": referer, "login_type": login_type})


def code_send(request):
    """发送短信/邮件验证码（AJAX 接口，60 秒限频）。"""
    from services import notify as notify_service

    if request.method != "POST":
        return json_response({"code": -1, "msg": "请使用 POST 请求", "data": None})
    channel = request.POST.get("channel", "")
    account = request.POST.get("account", "")
    scene = request.POST.get("scene", "register")
    if not account:
        account = request.POST.get("mobile", "") or request.POST.get("email", "")
    if not channel:
        channel = notify_service.channel_for(account)
    ret = notify_service.send_code(channel, account, scene)
    return json_response(ret)


def register_view(request):
    from services.security import safe_redirect_url

    referer = safe_redirect_url(
        request.GET.get("referer") or request.POST.get("referer") or "/user/", "/user/"
    )
    if request.method == "POST":
        ret = user_service.register(
            request,
            request.POST.get("username", ""),
            request.POST.get("pwd", ""),
            request.POST.get("pwd_confirm", ""),
            request.POST.get("mobile", ""),
            request.POST.get("email", ""),
            request.POST.get("code", ""),
        )
        if ret["code"] != 0:
            return render(request, "register.html", {"error": ret["msg"], "form": request.POST, "referer": referer})
        return HttpResponseRedirect(referer)
    if current_user(request):
        return HttpResponseRedirect("/user/")
    return render(request, "register.html", {"referer": referer})


def logout_view(request):
    user_service.logout(request)
    return HttpResponseRedirect("/")


@login_required
def center(request):
    user = request.user
    counts = order_service.order_status_counts(user.id)
    recent_orders = [
        order_service.order_summary(o)
        for o in Order.objects.filter(user_id=user.id, user_is_delete_time=0).order_by("-id")[:3]
    ]
    return render(request, "user_center.html", {
        "counts": counts,
        "recent_orders": recent_orders,
        "favor_total": len(user_service.favor_ids(user.id)),
        "address_total": UserAddress.objects.filter(user_id=user.id).count(),
        "message_total": Message.objects.filter(user_id=user.id, is_read=0).count(),
        "integral_total": UserIntegralLog.objects.filter(user_id=user.id).count(),
    })


@login_required
def profile(request):
    user = request.user
    if request.method == "POST":
        ret = user_service.profile_update(user, request.POST)
        return render(request, "user_profile.html", {"user": user, "message": ret["msg"], "success": ret["code"] == 0})
    return render(request, "user_profile.html", {"user": user})


@login_required
def password(request):
    if request.method == "POST":
        ret = user_service.password_update(
            request.user,
            request.POST.get("old_pwd", ""),
            request.POST.get("new_pwd", ""),
            request.POST.get("confirm_pwd", ""),
        )
        return render(request, "user_password.html", {"message": ret["msg"], "success": ret["code"] == 0})
    return render(request, "user_password.html")


@login_required
def orders(request):
    status = request.GET.get("status", "all")
    queryset = order_service.order_queryset(request.user.id, status=status, keyword=request.GET.get("keyword", ""))
    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())
    return render(request, "user_orders.html", {
        "page_data": page_data,
        "orders": [order_service.order_summary(o) for o in page_data["data"]],
        "status": status,
        "counts": order_service.order_status_counts(request.user.id),
        "status_text_map": order_service.STATUS_TEXT,
    })


@login_required
def order_detail(request, order_id):
    order = Order.objects.filter(id=int(order_id), user_id=request.user.id, user_is_delete_time=0).first()
    if not order:
        return render(request, "404.html", status=404)
    return render(request, "user_order_detail.html", order_service.order_detail_data(order))


@login_required
def order_cancel(request):
    ret = order_service.order_cancel(request.POST.get("id", 0), request.user.id, "用户")
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect(request.POST.get("referer") or "/user/orders/")


@login_required
def order_collect(request):
    ret = order_service.order_collect(request.POST.get("id", 0), request.user.id)
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect(request.POST.get("referer") or "/user/orders/")


@login_required
def order_delete(request):
    ret = order_service.order_delete(request.POST.get("id", 0), request.user.id)
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect(request.POST.get("referer") or "/user/orders/")


@login_required
def address_index(request):
    addresses = user_service.address_list(request.user.id)
    edit_id = request.GET.get("id")
    edit_address = UserAddress.objects.filter(id=safe_int(edit_id), user_id=request.user.id).first() if edit_id else None
    return render(request, "user_address.html", {
        "addresses": addresses,
        "edit_address": edit_address,
        "provinces": _regions(0),
    })


@login_required
def address_save(request):
    if request.method != "POST":
        return HttpResponseRedirect("/user/address/")
    address_id = request.POST.get("id")
    ret = user_service.address_save(
        request.user.id,
        request.POST,
        safe_int(address_id) or None,
    )
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect(request.POST.get("referer") or "/user/address/")


@login_required
def address_delete(request):
    ret = user_service.address_delete(request.user.id, request.POST.get("id", 0))
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect(request.POST.get("referer") or "/user/address/")


@login_required
def favor(request):
    favor_ids = user_service.favor_ids(request.user.id)
    queryset = goods_service.goods_queryset().filter(id__in=favor_ids)
    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())
    return render(request, "user_favor.html", {
        "cards": goods_service.goods_cards(page_data["data"]),
        "page_data": page_data,
        "total": len(favor_ids),
    })


@login_required
def favor_toggle(request):
    ret = user_service.favor_toggle(request.user.id, request.POST.get("goods_id", 0))
    return json_response(ret)


@login_required
def message_list(request):
    queryset = Message.objects.filter(user_id=request.user.id, user_is_delete_time=0).order_by("-id")
    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())
    Message.objects.filter(user_id=request.user.id, is_read=0).update(is_read=1)
    return render(request, "user_message.html", {"page_data": page_data, "messages": page_data["data"]})


def _regions(pid: int) -> list:
    from apps.core.models import Region

    return list(Region.objects.filter(pid=pid, is_enable=1).order_by("sort", "id"))


def region_children(request):
    pid = request.GET.get("pid", 0)
    from apps.core.models import Region

    rows = Region.objects.filter(pid=safe_int(pid), is_enable=1).order_by("sort", "id")
    return json_response({"code": 0, "msg": "success", "data": [
        {"id": r.id, "name": r.name} for r in rows
    ]})
