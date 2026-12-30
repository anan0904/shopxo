"""下单/支付视图（原 app/index/controller/Buy.php、Order.php、Pay.php）。"""
from __future__ import annotations

import json

from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_POST

from apps.order.models import Order, PayLog
from apps.user.models import UserAddress
from services import buy as buy_service
from services import order as order_service
from services import pay as pay_service
from services.common import (
    current_user,
    fail,
    is_ajax,
    json_response,
    login_required,
    ok,
    spec_load,
)


@login_required
def buy_confirm(request):
    user = request.user
    buy_type = request.GET.get("buy_type", "cart")

    if buy_type == "goods":
        spec = spec_load(request.GET.get("spec"))
        ret = buy_service.from_goods(request.GET.get("goods_id", 0), spec, request.GET.get("stock", 1))
    else:
        ret = buy_service.from_cart(user.id, request.GET.get("ids", ""))

    if ret["code"] != 0:
        return render(request, "error.html", {"message": ret["msg"]})

    buy_service.save_buy_data(request, {
        "items": ret["data"]["items"],
        "buy_type": ret["data"].get("buy_type", buy_type),
        "cart_ids": ret["data"].get("cart_ids", []),
    })
    context = buy_service.confirm_context(request, user)
    return render(request, "buy_confirm.html", context)


@login_required
def order_create(request):
    if request.method != "POST":
        return HttpResponseRedirect("/cart/")

    user = request.user
    data = buy_service.read_buy_data(request)
    items = data.get("items") or []
    if not items:
        return render(request, "error.html", {"message": "购买数据已失效，请重新选择商品"})

    # 提交前重新校验价格与库存，避免快照过期
    validated = []
    for item in items:
        ret = buy_service.from_goods(item["goods_id"], item.get("spec") or [], item["stock"])
        if ret["code"] != 0:
            return render(request, "error.html", {"message": ret["msg"]})
        validated.append(ret["data"]["items"][0])

    address = None
    address_id = request.POST.get("address_id")
    if address_id and str(address_id) != "0":
        address = UserAddress.objects.filter(id=int(address_id), user_id=user.id).first()
        if not address:
            return render(request, "error.html", {"message": "收货地址不存在"})
    elif not buy_service.address_list(user.id):
        return render(request, "error.html", {"message": "请先添加收货地址"})

    payment_id = request.POST.get("payment_id")
    payment = pay_service.available_payments()
    payment_obj = next((p for p in payment if str(p.id) == str(payment_id)), None)

    ret = order_service.create_order(
        user,
        validated,
        address,
        payment_obj,
        user_note=request.POST.get("user_note", ""),
        client_type="pc",
        cart_ids=data.get("cart_ids") or None,
    )
    if ret["code"] != 0:
        return render(request, "error.html", {"message": ret["msg"]})

    buy_service.clear_buy_data(request)
    order_id = ret["data"]["order_id"]
    if ret["data"]["status"] == 2 and ret["data"]["total_price"] <= 0:
        return HttpResponseRedirect(f"/order/pay/result/?order_id={order_id}")
    return HttpResponseRedirect(f"/order/pay/{order_id}/")


@login_required
def order_pay(request, order_ids=""):
    user = request.user
    ids = [int(i) for i in (order_ids or request.GET.get("ids", "")).split(",") if i.strip().isdigit()]
    orders = list(Order.objects.filter(id__in=ids, user_id=user.id)) if ids else []
    if not orders:
        return render(request, "error.html", {"message": "订单不存在"})

    total = round(sum(float(o.total_price) for o in orders), 2)
    pending = [o for o in orders if o.pay_status == 0]

    if request.method == "POST":
        payment_id = request.POST.get("payment_id")
        ret = pay_service.pay_begin(user, [o.id for o in pending], payment_id, "pc")
        if ret["code"] != 0:
            return render(request, "error.html", {"message": ret["msg"]})
        url = ret["data"].get("gateway_url")
        if url:
            return HttpResponseRedirect(url)
        return HttpResponseRedirect(f"/order/pay/result/?order_id={orders[0].id}")

    return render(request, "order_pay.html", {
        "orders": orders,
        "order_ids": ",".join(str(o.id) for o in orders),
        "total_price": total,
        "payments": pay_service.available_payments(),
        "pending": pending,
        "all_paid": not pending,
    })


def pay_gateway(request, log_no):
    """收银台页面：模拟支付、线下支付以及真实渠道未配置时的回退收银台。"""
    pay_log = PayLog.objects.filter(log_no=log_no).first()
    if not pay_log:
        return render(request, "error.html", {"message": "支付单不存在"})
    return render(request, "pay_gateway.html", {
        "pay_log": pay_log,
        "hint": pay_service.channel_hint(pay_log.payment),
    })


@require_POST
def pay_notify(request, payment):
    """支付异步回调：模拟网关以 POST 方式通知支付结果。"""
    params = {
        "log_no": request.POST.get("log_no", ""),
        "trade_no": request.POST.get("trade_no", ""),
    }
    ret = pay_service.pay_notify(payment, params)
    pay_log = PayLog.objects.filter(log_no=params["log_no"]).first()
    if is_ajax(request):
        return json_response(ret)
    if ret["code"] != 0:
        return render(request, "error.html", {"message": ret["msg"]})
    order_id = 0
    if pay_log:
        from apps.order.models import PayLogValue

        value = PayLogValue.objects.filter(pay_log_id=pay_log.id).first()
        order_id = value.business_id if value else 0
    return HttpResponseRedirect(f"/order/pay/result/?order_id={order_id}")


@login_required
def order_pay_result(request):
    order_id = request.GET.get("order_id", "")
    order = Order.objects.filter(id=int(order_id), user_id=request.user.id).first() if str(order_id).isdigit() else None
    return render(request, "order_pay_result.html", {"order": order})
