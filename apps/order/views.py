"""下单/支付/售后视图（原 app/index/controller/Buy.php、Order.php、Pay.php、OrderAftersale.php）。"""
from __future__ import annotations

import json

from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.order.models import Order, OrderAftersale, OrderDetail, PayLog
from apps.user.models import UserAddress
from services import aftersale as aftersale_service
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
    paginate,
    page_size_default,
    safe_int,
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
        address = UserAddress.objects.filter(id=safe_int(address_id), user_id=user.id).first()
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
        ret = pay_service.pay_begin(user, [o.id for o in pending], payment_id, "pc",
                                    base_url=request.build_absolute_uri("/"))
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


def _pay_log_for_user(request, log_no):
    """按 log_no 取支付单并校验归属。

    返回 (pay_log, error)：error 为 "not_found" 表示支付单不存在，
    "forbidden" 表示未登录或非本人支付单，避免匿名/他人读取支付信息与二维码。
    """
    pay_log = PayLog.objects.filter(log_no=log_no).first()
    if not pay_log:
        return None, "not_found"
    user = current_user(request)
    if user is None or int(user.id) != int(pay_log.user_id):
        return None, "forbidden"
    return pay_log, ""


def _pay_log_state_message(pay_log) -> str:
    """支付单是否仍可发起支付：返回错误文案，空表示待支付可继续。"""
    if int(pay_log.status or 0) == 1:
        return "支付单已支付，请勿重复支付"
    if int(pay_log.status or 0) != 0:
        return "支付单已关闭，请重新下单"
    return ""


def pay_gateway(request, log_no):
    """收银台页面：模拟支付、线下支付以及真实渠道未配置时的回退收银台。"""
    pay_log, error = _pay_log_for_user(request, log_no)
    if error == "not_found":
        return render(request, "error.html", {"message": "支付单不存在"}, status=404)
    if error:
        return render(request, "error.html", {"message": "无权查看该支付单"}, status=403)
    state_message = _pay_log_state_message(pay_log)
    if state_message:
        return render(request, "error.html", {"message": state_message}, status=403)
    return render(request, "pay_gateway.html", {
        "pay_log": pay_log,
        "hint": pay_service.channel_hint(pay_log.payment),
    })


@csrf_exempt
@require_POST
def pay_notify(request, payment):
    """支付异步回调：模拟网关以表单通知，支付宝为表单参数，微信 v3 为 JSON + 签名头。"""
    params = request.POST.dict()
    if "json" in (request.content_type or ""):
        params = {"_body": request.body.decode("utf-8", "ignore")}
    params["_headers"] = dict(request.headers)
    # 模拟支付/回退支付以会话用户校验支付单归属，真实渠道以签名校验
    params["_user_id"] = request.session.get("user_id") or 0

    ret = pay_service.pay_notify(payment, params)
    respond = ret.get("data", {}).get("respond") if isinstance(ret.get("data"), dict) else None
    if respond:
        # 真实渠道要求返回固定应答（支付宝 success / 微信 SUCCESS JSON）
        return HttpResponse(respond, content_type=ret["data"].get("respond_type") or "text/plain")

    pay_log = PayLog.objects.filter(log_no=params.get("log_no", "")).first()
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


def pay_wechat(request, log_no):
    """微信支付扫码页：展示 code_url 二维码，支付结果由异步通知处理。"""
    pay_log, error = _pay_log_for_user(request, log_no)
    if error == "not_found":
        return render(request, "error.html", {"message": "支付单不存在"}, status=404)
    if error:
        return render(request, "error.html", {"message": "无权查看该支付单"}, status=403)
    state_message = _pay_log_state_message(pay_log)
    if state_message:
        return render(request, "error.html", {"message": state_message}, status=403)
    code_url = ""
    try:
        code_url = (json.loads(pay_log.request_params or "{}") or {}).get("code_url", "")
    except (TypeError, ValueError):
        code_url = ""
    return render(request, "pay_wechat.html", {"pay_log": pay_log, "code_url": code_url})


def pay_qrcode(request, log_no):
    """生成支付二维码图片（本地生成，不依赖外部服务）。"""
    pay_log, error = _pay_log_for_user(request, log_no)
    if error == "not_found":
        return HttpResponse(status=404)
    if error:
        return HttpResponse(status=403)
    if _pay_log_state_message(pay_log):
        return HttpResponse(status=403)
    try:
        code_url = (json.loads(pay_log.request_params or "{}") or {}).get("code_url", "")
    except (TypeError, ValueError):
        code_url = ""
    if not code_url:
        return HttpResponse(status=404)
    import io

    try:
        import qrcode
    except ImportError:
        # 未安装 qrcode/Pillow 时给出明确提示，避免 500
        return HttpResponse("二维码生成组件未安装，请联系管理员", status=503,
                            content_type="text/plain; charset=utf-8")
    try:
        image = qrcode.make(code_url)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
    except Exception:  # noqa: BLE001 缺少 PIL 等图像后端时降级提示
        return HttpResponse("二维码生成失败，请联系管理员", status=503,
                            content_type="text/plain; charset=utf-8")
    return HttpResponse(buffer.getvalue(), content_type="image/png")


@login_required
def order_pay_result(request):
    order_id = request.GET.get("order_id", "")
    order = Order.objects.filter(id=int(order_id), user_id=request.user.id).first() if str(order_id).isdigit() else None
    return render(request, "order_pay_result.html", {"order": order})


# --------------------------------------------------------------------------
# 售后 / 退款
# --------------------------------------------------------------------------
@login_required
def aftersale_list(request):
    status = request.GET.get("status", "all")
    queryset = aftersale_service.user_queryset(request.user.id, status=status)
    page_data = paginate(queryset, request.GET.get("page", 1), page_size_default())
    rows = [aftersale_service.detail_data(a) for a in page_data["data"]]
    return render(request, "user_aftersale.html", {
        "page_data": page_data,
        "rows": rows,
        "status": status,
        "status_text_map": aftersale_service.STATUS_TEXT,
    })


@login_required
def aftersale_apply(request):
    detail_id = request.GET.get("order_detail_id") or request.POST.get("order_detail_id")
    detail, order = _aftersale_target(request.user.id, detail_id)
    context = {
        "detail": detail,
        "order": order,
        "error": "",
        "reasons": aftersale_service.REASONS,
        "max_number": _remain_number(detail),
    }

    if request.method == "POST":
        ret = aftersale_service.apply(
            request.user,
            detail_id,
            request.POST.get("type", 0),
            request.POST.get("number", 1),
            request.POST.get("reason", ""),
            request.POST.get("msg", ""),
            request.POST.get("images", ""),
            request.POST.get("refundment", 0),
        )
        if ret["code"] != 0:
            context["error"] = ret["msg"]
            return render(request, "user_aftersale_apply.html", context)
        return HttpResponseRedirect(f"/user/aftersale/{ret['data']['id']}/")

    if not detail:
        return render(request, "error.html", {"message": "订单商品不存在"})
    allowed, reason = aftersale_service.can_apply(order)
    if not allowed:
        context["error"] = reason
    return render(request, "user_aftersale_apply.html", context)


def _aftersale_target(user_id: int, detail_id):
    """返回（订单明细, 所属订单）。"""
    from apps.order.models import OrderDetail

    detail = OrderDetail.objects.filter(id=safe_int(detail_id)).first()
    if not detail:
        return None, None
    order = Order.objects.filter(id=detail.order_id, user_id=user_id).first()
    if not order:
        return None, None
    return detail, order


def _remain_number(detail) -> int:
    if not detail:
        return 0
    return max(0, int(detail.buy_number) - aftersale_service._refunded_number(detail.id))


@login_required
def aftersale_detail(request, aftersale_id):
    aftersale = OrderAftersale.objects.filter(
        id=int(aftersale_id), user_id=request.user.id
    ).first()
    if not aftersale:
        return render(request, "404.html", status=404)
    return render(request, "user_aftersale_detail.html", aftersale_service.detail_data(aftersale))


@login_required
def aftersale_cancel(request):
    ret = aftersale_service.cancel(request.user.id, request.POST.get("id", 0))
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect(request.POST.get("referer") or "/user/aftersale/")


@login_required
def aftersale_delivery(request):
    ret = aftersale_service.delivery(
        request.POST.get("id", 0), request.user.id,
        request.POST.get("express_name", ""), request.POST.get("express_number", ""),
    )
    if is_ajax(request):
        return json_response(ret)
    return HttpResponseRedirect(f"/user/aftersale/{request.POST.get('id', 0)}/")
