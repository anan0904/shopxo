"""数据接口（原 app/api/controller/*）。

统一返回结构 {"code": 0, "msg": "...", "data": ...}，code=0 表示成功，
-100 未登录，-1 参数/业务错误，与原系统保持一致，便于小程序/APP 调用方复用。
"""
from __future__ import annotations

from django.conf import settings
from django.http import HttpResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.http import require_POST

import math

from apps.care.models import Banner, Booking, Feedback, HotKeyword, ServicePoint, Staff, TimeSlot
from apps.goods.models import Goods, GoodsBrowse, GoodsCategory, GoodsCategoryJoin, GoodsComments, GoodsFavor, GoodsParams
from apps.order.models import Order, OrderAddress, OrderDetail, OrderStatusHistory
from apps.user.models import SearchHistory, User, UserAddress
from services import buy as buy_service
from services import cart as cart_service
from services import goods as goods_service
from services import order as order_service
from services import pay as pay_service
from services import user as user_service
from services.common import (
    attachment_url,
    current_user,
    fail,
    is_ajax,
    json_response,
    now_ts,
    ok,
    page_size_default,
    price_float,
    safe_int,
    spec_load,
)


def _user_or_error(request):
    user = current_user(request)
    if not user:
        return None, json_response(fail("请先登录", -100))
    return user, None


def _params(request) -> dict:
    if request.method == "POST":
        if request.content_type and "application/json" in request.content_type:
            import json

            try:
                return json.loads(request.body or "{}")
            except ValueError:
                return {}
        return request.POST.dict()
    return request.GET.dict()


# --------------------------------------------------------------------------
# CSRF
# --------------------------------------------------------------------------
@ensure_csrf_cookie
def csrf_token(request):
    """获取 CSRF Token（供纯 API 客户端 / APP / 小程序使用）。

    响应会下发 csrftoken cookie，同时在 body 中返回 token；
    后续写接口需带请求头 X-CSRFToken: <token>。
    """
    return json_response(ok({
        "csrf_token": get_token(request),
        "cookie_name": settings.CSRF_COOKIE_NAME,
        "header_name": "X-CSRFToken",
    }, "获取成功"))


# --------------------------------------------------------------------------
# 首页 / 商品
# --------------------------------------------------------------------------
def index(request):
    return json_response(ok({
        "banner": [
            {"id": s.id, "name": s.name, "images_url": s.images_url}
            for s in _sliders()
        ],
        "category": [
            {"id": c.id, "name": c.name, "icon": c.icon}
            for c in goods_service.category_queryset().filter(pid=0)[:10]
        ],
        "hot_goods": goods_service.hot_goods(6),
        "new_goods": goods_service.new_goods(6),
    }))


def _sliders():
    from apps.core.models import Slider

    return list(Slider.objects.filter(is_enable=1).order_by("sort", "-id")[:5])


def goods_list(request):
    params = _params(request)
    order_by = params.get("order_by", "default")
    page = safe_int(params.get("page", 1), 1)
    page_size = safe_int(params.get("page_size", page_size_default()), page_size_default())
    queryset = goods_service.goods_queryset(
        category_id=params.get("category_id") or None,
        brand_id=params.get("brand_id") or None,
        keyword=params.get("keyword", ""),
        min_price=params.get("min_price"),
        max_price=params.get("max_price"),
        order_by=order_by,
    )
    page_data = _paginate(queryset, page, page_size)
    return json_response(ok({
        "data": goods_service.goods_cards(page_data["data"]),
        "total": page_data["total"],
        "page": page_data["page"],
        "page_total": page_data["page_total"],
        "has_next": page_data["has_next"],
    }))


def _paginate(queryset, page: int, page_size: int) -> dict:
    from services.common import paginate

    return paginate(queryset, page, page_size)


def goods_detail(request):
    params = _params(request)
    goods_id = params.get("id") or params.get("goods_id")
    if not goods_id:
        return json_response(fail("请传商品id"))
    data = goods_service.goods_detail(goods_id)
    if not data:
        return json_response(fail("商品不存在", -2))

    user = current_user(request)
    if user:
        from services.user import favor_ids

        data["is_favor"] = 1 if safe_int(goods_id) in favor_ids(user.id) else 0
    else:
        data["is_favor"] = 0

    spec = spec_load(params.get("spec"))
    base, err = goods_service.spec_base_resolve(data["goods"], spec) if spec else (None, "")
    data["spec_base"] = base
    data["spec_error"] = err
    # 响应中不返回模型对象
    goods = data.pop("goods")
    data["goods"] = {
        "id": goods.id,
        "title": goods.title,
        "images": goods.images,
        "price": goods.price,
        "min_price": price_float(goods.min_price),
        "max_price": price_float(goods.max_price),
        "original_price": goods.original_price,
        "inventory": goods.inventory,
        "sales_count": goods.sales_count,
        "is_exist_many_spec": goods.is_exist_many_spec,
        "buy_min_number": goods.buy_min_number,
        "buy_max_number": goods.buy_max_number,
        "simple_desc": goods.simple_desc,
        "spec_desc": goods.spec_desc,
        "content_web": goods.content_web,
    }
    data["brand"] = {"id": data["brand"].id, "name": data["brand"].name} if data.get("brand") else None
    data["categories"] = [{"id": c.id, "name": c.name} for c in data.get("categories") or []]
    return json_response(ok(data))


def goods_category(request):
    return json_response(ok([
        {"id": c.id, "pid": c.pid, "name": c.name, "icon": c.icon, "is_home_recommended": c.is_home_recommended}
        for c in GoodsCategory.objects.filter(is_enable=1).order_by("sort", "id")
    ]))


# --------------------------------------------------------------------------
# 购物车
# --------------------------------------------------------------------------
def cart_index(request):
    user, error = _user_or_error(request)
    if error:
        return error
    items = cart_service.cart_list(user.id)
    valid = [i for i in items if not i["is_invalid"]]
    return json_response(ok({
        "data": items,
        "total_price": round(sum(i["total_price"] for i in valid), 2),
        "total_count": sum(i["stock"] for i in valid),
    }))


@require_POST
def cart_save(request):
    user, error = _user_or_error(request)
    if error:
        return error
    params = _params(request)
    ret = cart_service.save(
        user.id,
        params.get("goods_id", 0),
        params.get("stock", 1),
        spec_load(params.get("spec")),
    )
    return json_response(ret)


@require_POST
def cart_stock(request):
    user, error = _user_or_error(request)
    if error:
        return error
    params = _params(request)
    return json_response(cart_service.update_stock(user.id, params.get("id", 0), params.get("stock", 1)))


@require_POST
def cart_delete(request):
    user, error = _user_or_error(request)
    if error:
        return error
    return json_response(cart_service.delete(user.id, _params(request).get("ids", "")))


# --------------------------------------------------------------------------
# 下单 / 订单
# --------------------------------------------------------------------------
def buy_confirm(request):
    user, error = _user_or_error(request)
    if error:
        return error
    params = _params(request)
    if params.get("buy_type") == "goods":
        ret = buy_service.from_goods(params.get("goods_id", 0), spec_load(params.get("spec")), params.get("stock", 1))
    else:
        ret = buy_service.from_cart(user.id, params.get("ids", ""))
    if ret["code"] != 0:
        return json_response(ret)
    data = ret["data"]
    data["summary"] = buy_service.summary(data["items"])
    data["address"] = [
        {"id": a.id, "name": a.name, "tel": a.tel, "address": a.address, "is_default": a.is_default}
        for a in buy_service.address_list(user.id)
    ]
    data["payment"] = [{"id": p.id, "name": p.name, "payment": p.payment} for p in buy_service.payment_list()]
    return json_response(ok(data))


@require_POST
def order_create(request):
    user, error = _user_or_error(request)
    if error:
        return error
    params = _params(request)

    if params.get("buy_type") == "goods":
        ret = buy_service.from_goods(params.get("goods_id", 0), spec_load(params.get("spec")), params.get("stock", 1))
    else:
        ret = buy_service.from_cart(user.id, params.get("ids", ""))
    if ret["code"] != 0:
        return json_response(ret)

    items = ret["data"]["items"]
    cart_ids = ret["data"].get("cart_ids") or None

    address = None
    if params.get("address_id"):
        from apps.user.models import UserAddress

        address = UserAddress.objects.filter(id=safe_int(params.get("address_id")), user_id=user.id).first()
    if not address:
        address = buy_service.address_list(user.id)
        address = address[0] if address else None
    if not address:
        return json_response(fail("请先添加收货地址"))

    payment = None
    if params.get("payment_id"):
        from apps.order.models import Payment

        payment = Payment.objects.filter(id=safe_int(params.get("payment_id")), is_enable=1).first()

    created = order_service.create_order(
        user, items, address, payment,
        user_note=params.get("user_note", ""),
        client_type=params.get("client_type", "pc"),
        cart_ids=cart_ids,
    )
    return json_response(created)


def order_list(request):
    user, error = _user_or_error(request)
    if error:
        return error
    params = _params(request)
    queryset = order_service.order_queryset(user.id, status=params.get("status", "all"), keyword=params.get("keyword", ""))
    page_data = _paginate(queryset, safe_int(params.get("page", 1), 1), page_size_default())
    return json_response(ok({
        "data": [order_service.order_summary(o) for o in page_data["data"]],
        "total": page_data["total"],
        "page": page_data["page"],
        "page_total": page_data["page_total"],
    }))


def order_detail(request):
    user, error = _user_or_error(request)
    if error:
        return error
    params = _params(request)
    from apps.order.models import Order

    order = Order.objects.filter(id=safe_int(params.get("id")), user_id=user.id, user_is_delete_time=0).first()
    if not order:
        return json_response(fail("订单不存在"))
    data = order_service.order_detail_data(order)
    return json_response(ok({
        "id": data["order"].id,
        "order_no": data["order"].order_no,
        "status": data["order"].status,
        "status_text": data["status_text"],
        "pay_status": data["order"].pay_status,
        "total_price": float(data["order"].total_price),
        "user_note": data["order"].user_note,
        "add_time": data["order"].add_time,
        "items": data["items"],
        "address": {
            "name": data["address"].name, "tel": data["address"].tel, "address": data["address"].address,
        } if data["address"] else None,
        "payment": data["payment"].name if data["payment"] else "",
        "history": [
            {"msg": h.msg, "new_status": h.new_status, "add_time": h.add_time, "creator_name": h.creator_name}
            for h in data["history"]
        ],
        "buttons": {k: data[k] for k in ("can_cancel", "can_pay", "can_collect")},
    }))


@require_POST
def order_cancel(request):
    user, error = _user_or_error(request)
    if error:
        return error
    return json_response(order_service.order_cancel(_params(request).get("id", 0), user.id, "用户"))


@require_POST
def order_collect(request):
    user, error = _user_or_error(request)
    if error:
        return error
    return json_response(order_service.order_collect(_params(request).get("id", 0), user.id))


# --------------------------------------------------------------------------
# 支付
# --------------------------------------------------------------------------
def pay_index(request):
    user, error = _user_or_error(request)
    if error:
        return error
    params = _params(request)
    ids = [int(i) for i in str(params.get("ids", params.get("order_ids", ""))).split(",") if i.strip().isdigit()]
    if request.method == "POST" and params.get("payment_id"):
        ret = pay_service.pay_begin(user, ids, params.get("payment_id"), params.get("client_type", "app"),
                                    base_url=request.build_absolute_uri("/"))
        return json_response(ret)
    from apps.order.models import Order

    orders = Order.objects.filter(id__in=ids, user_id=user.id)
    return json_response(ok({
        "total_price": round(sum(float(o.total_price) for o in orders), 2),
        "payment": [{"id": p.id, "name": p.name, "payment": p.payment, "logo": p.logo}
                    for p in pay_service.available_payments()],
    }))


@csrf_exempt
@require_POST
def pay_notify(request, payment):
    """支付异步回调（与 /pay/notify/ 同一套校验逻辑）。

    真实渠道用签名校验；模拟/回退支付用会话用户 + 支付单归属校验，拒绝匿名伪造。
    """
    params = _params(request)
    if "json" in (request.content_type or ""):
        params = {"_body": request.body.decode("utf-8", "ignore")}
    params["_headers"] = dict(request.headers)
    params["_user_id"] = request.session.get("user_id") or 0
    ret = pay_service.pay_notify(payment, params)
    respond = ret.get("data", {}).get("respond") if isinstance(ret.get("data"), dict) else None
    if respond:
        return HttpResponse(respond, content_type=ret["data"].get("respond_type") or "text/plain")
    return json_response(ret)


# --------------------------------------------------------------------------
# 用户
# --------------------------------------------------------------------------
@csrf_exempt
@require_POST
def user_login(request):
    params = _params(request)
    ret = user_service.login(request, params.get("accounts", "") or params.get("username", ""), params.get("pwd", "") or params.get("password", ""))
    return json_response(ret)


@csrf_exempt
@require_POST
def user_login_code(request):
    """验证码登录接口：account 为手机号或邮箱，code 为验证码。"""
    params = _params(request)
    ret = user_service.login_by_code(
        request,
        params.get("account", "") or params.get("mobile", "") or params.get("email", ""),
        params.get("code", ""),
        params.get("channel", ""),
        params.get("scene", "login") or "login",
    )
    return json_response(ret)


@csrf_exempt
def user_code_send(request):
    """发送验证码接口：channel=sms|email，scene=register|login|reset|bind。"""
    from services import notify as notify_service

    params = _params(request)
    account = params.get("account", "") or params.get("mobile", "") or params.get("email", "")
    channel = params.get("channel", "") or notify_service.channel_for(account)
    ret = notify_service.send_code(channel, account, params.get("scene", "register") or "register")
    return json_response(ret)


@csrf_exempt
@require_POST
def user_register(request):
    params = _params(request)
    ret = user_service.register(
        request,
        params.get("username", ""),
        params.get("pwd", "") or params.get("password", ""),
        params.get("pwd_confirm", "") or params.get("password_confirm", ""),
        params.get("mobile", ""),
        params.get("email", ""),
        params.get("code", ""),
    )
    return json_response(ret)


@require_POST
def user_logout(request):
    user_service.logout(request)
    return json_response(ok(msg="退出成功"))


def user_info(request):
    user, error = _user_or_error(request)
    if error:
        return error
    return json_response(ok({
        "id": user.id,
        "username": user.username,
        "nickname": user.nickname,
        "mobile": user.mobile,
        "email": user.email,
        "gender": user.gender,
        "avatar": user.avatar,
        "integral": user.integral,
        "add_time": user.add_time,
    }))


def user_address(request):
    user, error = _user_or_error(request)
    if error:
        return error
    return json_response(ok([
        {
            "id": a.id, "name": a.name, "tel": a.tel, "alias": a.alias,
            "province": a.province, "city": a.city, "county": a.county,
            "address": a.address, "is_default": a.is_default,
        }
        for a in user_service.address_list(user.id)
    ]))


@require_POST
def user_address_save(request):
    user, error = _user_or_error(request)
    if error:
        return error
    params = _params(request)
    address_id = params.get("id")
    return json_response(user_service.address_save(user.id, params, safe_int(address_id) or None))


@require_POST
def user_address_delete(request):
    user, error = _user_or_error(request)
    if error:
        return error
    return json_response(user_service.address_delete(user.id, _params(request).get("id", 0)))
