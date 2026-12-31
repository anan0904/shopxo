#!/usr/bin/env python
"""端到端冒烟测试：浏览 -> 加入购物车 -> 结算 -> 下单 -> 支付回调 -> 后台发货 -> 确认收货。

运行方式（在项目根目录）：
    python tools/smoke_test.py
依赖已初始化的数据库（migrate + import_shopxo + seed_demo）。
"""
from __future__ import annotations

import os
import sys

import django
from django.test import Client

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
# 冒烟测试以本地调试模式运行（生产默认 DEBUG=0 且强制要求 SECRET_KEY）
os.environ.setdefault("SHOPXO_DEBUG", "1")
os.environ.setdefault("SHOPXO_SECRET_KEY", "smoke-test-only-local-secret-key-not-for-production")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "shopxo.settings")
django.setup()

from django.test.utils import setup_test_environment  # noqa: E402

from apps.goods.models import Goods, GoodsBrowse, GoodsSpecBase  # noqa: E402
from apps.order.models import (  # noqa: E402
    Order,
    OrderAftersale,
    OrderDetail,
    OrderStatusHistory,
    PayLog,
    Payment,
    RefundLog,
)
from apps.user.models import User, UserAddress  # noqa: E402

setup_test_environment()

FAILS = []


def check(name: str, condition: bool, detail: str = "") -> None:
    print(("  [PASS] " if condition else "  [FAIL] ") + name + (f"  {detail}" if detail else ""))
    if not condition:
        FAILS.append(name)


def csrf(client: Client) -> str:
    return client.cookies["shopxo_csrftoken"].value


def create_unpaid_order(user, payment, price: str = "10.00", prefix: str = "T"):
    """构造一笔待支付订单（用于支付回调安全等回归测试）。"""
    import time as _time
    from decimal import Decimal

    now = int(_time.time())
    return Order.objects.create(
        order_no=f"{prefix}{now}{Order.objects.count()}",
        user_id=user.id, payment_id=payment.id, status=1, pay_status=0,
        buy_number_count=1, price=Decimal(price), total_price=Decimal(price),
        pay_price=Decimal("0.00"), refund_price=Decimal("0.00"),
        add_time=now, upd_time=now,
    )


def main() -> int:
    user = User.objects.filter(username="demo").first()
    if not user:
        print("缺少演示用户，请先执行 python manage.py seed_demo")
        return 1
    address = UserAddress.objects.filter(user_id=user.id).first()
    goods = Goods.objects.filter(
        is_shelves=1, is_delete_time=0, is_exist_many_spec=0, inventory__gte=2,
    ).order_by("id").first()
    if not goods:
        goods = Goods.objects.filter(is_shelves=1, is_delete_time=0).order_by("id").first()
    if not goods:
        print("缺少可售商品，请先执行 python manage.py import_shopxo")
        return 1
    # 记录库存快照，测试结束恢复，保证脚本可重复运行
    restore_stock = (
        goods.id,
        goods.inventory,
        [(b.id, b.inventory) for b in GoodsSpecBase.objects.filter(goods_id=goods.id)],
    )
    payment = Payment.objects.filter(payment="MockPay").first()
    if not payment:
        print("缺少支付方式，请先执行 python manage.py seed_demo")
        return 1

    base = GoodsSpecBase.objects.filter(goods_id=goods.id).first()

    print("\n== 1. 前台浏览 ==")
    client = Client()
    check("首页可访问", client.get("/").status_code == 200)
    check("分类页可访问", client.get("/category/").status_code == 200)
    check("搜索页可访问", client.get(f"/search/?keyword={goods.title[:4]}").status_code == 200)
    check("商品详情可访问", client.get(f"/goods/{goods.id}/").status_code == 200)
    anon_browse = Client()
    browse_before = GoodsBrowse.objects.filter(goods_id=goods.id).count()
    anon_browse.get(f"/goods/{goods.id}/")
    check("匿名浏览商品不写浏览记录",
          GoodsBrowse.objects.filter(goods_id=goods.id).count() == browse_before)
    from apps.core.models import Article

    article_row = Article.objects.filter(is_enable=1).first()
    if article_row:
        article_views_before = article_row.access_count
        anon_browse.get(f"/article/{article_row.id}/")
        article_row.refresh_from_db()
        check("匿名浏览文章不累加访问量", article_row.access_count == article_views_before,
              f"{article_views_before} -> {article_row.access_count}")
    from apps.core.models import Region

    check("地区数据完整（导入未丢行）", Region.objects.count() >= 3000, f"{Region.objects.count()} 行")

    print("\n== 1.1 多语言 ==")
    from services import i18n as i18n_service

    check("语言包-英文翻译", i18n_service.t("nav_home", "en-US") == "Home",
          i18n_service.t("nav_home", "en-US"))
    lang_client = Client()
    resp = lang_client.get("/lang/en-US/?next=/")
    check("语言切换跳转", resp.status_code == 302, getattr(resp, "url", ""))
    html = lang_client.get("/").content.decode()
    check("前台展示英文语言包", "Home" in html and "Categories" in html)
    i18n_service.save_value("en-US", "goods", goods.id, "title", "Demo Goods EN")
    check("业务字段翻译生效",
          i18n_service.business("en-US", "goods", goods.id, "title", goods.title) == "Demo Goods EN")
    check("商品详情展示翻译标题", "Demo Goods EN" in lang_client.get(f"/goods/{goods.id}/").content.decode())
    lang_client.get("/lang/zh-CN/?next=/")
    check("切回默认语言", "首页" in lang_client.get("/").content.decode())

    print("\n== 1.2 富文本清洗 ==")
    from services import richtext as richtext_service
    from services.common import now_ts

    xss_content = ('<p>正常内容</p><script>alert("xss")</script>'
                   '<img src="https://example.com/ok.png" onerror="alert(1)">')
    xss_goods = Goods.objects.create(
        title="富文本清洗测试商品", price="1.00", inventory=10, is_shelves=1, is_delete_time=0,
        content_web=xss_content, add_time=now_ts(), upd_time=now_ts(),
    )
    html = client.get(f"/goods/{xss_goods.id}/").content.decode()
    check("商品详情阻断 script/on* 注入",
          'alert("xss")' not in html and 'onerror="alert(1)"' not in html)
    check("商品详情保留图片链接", "https://example.com/ok.png" in html and "<img" in html)
    check("清洗函数保留安全标签",
          richtext_service.clean('<p>ok</p><img src="https://a/b.png">')
          == '<p>ok</p><img src="https://a/b.png">')
    api_resp = client.get(f"/api/goods/detail/?id={xss_goods.id}")
    check("API 商品详情同样清洗富文本", 'alert("xss")' not in api_resp.content.decode())

    from services import design as design_service

    diy_blocks = design_service.blocks([
        {"type": "html", "data": {"content": xss_content}},
        {"type": "notice", "data": {"text": xss_content}},
    ])
    diy_text = "".join((b.get("content") or b.get("text") or "") for b in diy_blocks)
    check("DIY HTML/公告组件清洗", 'alert("xss")' not in diy_text and "onerror" not in diy_text)

    from apps.design.models import CustomView

    custom = CustomView.objects.create(
        name="清洗测试页", html_content=xss_content, css_content="", js_content="", is_enable=1,
        add_time=now_ts(), upd_time=now_ts(),
    )
    page_html = client.get(f"/page/{custom.id}/").content.decode()
    check("自定义页富文本清洗",
          'alert("xss")' not in page_html and "https://example.com/ok.png" in page_html,
          f"status={len(page_html)}")
    custom.refresh_from_db()
    check("匿名访问自定义页不累加访问量", custom.access_count == 0, f"count={custom.access_count}")
    xss_goods.delete()

    xss_article = Article.objects.create(
        title="富文本清洗测试文章",
        content='<p>正文</p><script>alert("xss")</script>'
                '<img src="https://example.com/a.png" onerror="alert(1)">',
        is_enable=1, add_time=now_ts(), upd_time=now_ts(),
    )
    html = client.get(f"/article/{xss_article.id}/").content.decode()
    check("文章详情阻断脚本注入",
          'alert("xss")' not in html and 'onerror="alert(1)"' not in html)
    check("文章详情保留图片", "https://example.com/a.png" in html)
    xss_article.delete()

    print("\n== 2. 用户登录 ==")
    client.get("/user/login/")
    resp = client.post("/user/login/", {
        "accounts": "demo", "pwd": "123456", "referer": "/user/", "csrfmiddlewaretoken": csrf(client),
    })
    check("登录跳转成功", resp.status_code == 302)
    check("用户中心可访问", client.get("/user/").status_code == 200)
    browse_before = GoodsBrowse.objects.filter(goods_id=goods.id).count()
    client.get(f"/goods/{goods.id}/")
    check("登录用户浏览写入浏览记录",
          GoodsBrowse.objects.filter(goods_id=goods.id).count() == browse_before + 1)

    session_client = Client()
    session_client.get("/user/login/")
    probe_session = session_client.session
    probe_session["probe"] = "1"
    probe_session.save()
    key_before = session_client.session.session_key
    session_client.post("/user/login/", {
        "accounts": "demo", "pwd": "123456", "csrfmiddlewaretoken": csrf(session_client),
    })
    key_after = session_client.session.session_key
    check("前台登录后会话 ID 已更换",
          bool(key_before) and bool(key_after) and key_before != key_after)

    from services import user as user_service

    user.refresh_from_db()
    check("旧 md5 口令登录后升级为 PBKDF2", user.pwd.startswith("pbkdf2_sha256$"), user.pwd[:20])
    relogin = Client()
    relogin.get("/user/login/")
    resp = relogin.post("/user/login/", {
        "accounts": "demo", "pwd": "123456", "referer": "/user/", "csrfmiddlewaretoken": csrf(relogin),
    })
    check("升级后口令仍可登录", resp.status_code == 302)
    bad_login = Client()
    bad_login.get("/user/login/")
    resp = bad_login.post("/user/login/", {
        "accounts": "demo", "pwd": "wrong-pwd", "csrfmiddlewaretoken": csrf(bad_login),
    })
    check("升级后错误口令被拒绝", "密码错误" in resp.content.decode(), f"status={resp.status_code}")

    upd = user_service.password_update(user, "123456", "demo654321", "demo654321")
    user.refresh_from_db()
    check("前台改密写入 PBKDF2",
          upd["code"] == 0 and user.pwd.startswith("pbkdf2_sha256$"), upd["msg"])
    check("前台新密码可校验", user_service.pwd_verify(user.pwd, user.salt, "demo654321"))
    upd = user_service.password_update(user, "demo654321", "123456", "123456")
    user.refresh_from_db()
    check("前台改密恢复原密码", upd["code"] == 0, upd["msg"])

    reg_client = Client()
    reg_client.get("/user/register/")
    reg_probe = reg_client.session
    reg_probe["probe"] = "1"
    reg_probe.save()
    reg_key_before = reg_client.session.session_key
    reg_name = f"smoke_reg_{int(__import__('time').time())}"
    reg_client.post("/user/register/", {
        "username": reg_name, "pwd": "abc123456", "pwd_confirm": "abc123456",
        "mobile": "", "email": "", "code": "",
        "csrfmiddlewaretoken": csrf(reg_client),
    })
    reg_key_after = reg_client.session.session_key
    check("注册后自动登录会话 ID 已更换",
          bool(reg_key_before) and bool(reg_key_after) and reg_key_before != reg_key_after,
          f"{reg_key_before} -> {reg_key_after}")
    reg_user = User.objects.filter(username=reg_name).first()
    check("注册用户口令写入 PBKDF2",
          reg_user is not None and reg_user.pwd.startswith("pbkdf2_sha256$"))
    if reg_user:
        reg_user.delete()

    custom.refresh_from_db()
    client.get(f"/page/{custom.id}/")
    custom.refresh_from_db()
    check("登录访问自定义页累加访问量", custom.access_count == 1, f"count={custom.access_count}")
    custom.delete()

    print("\n== 3. 加入购物车 ==")
    from apps.cart.models import Cart

    Cart.objects.filter(user_id=user.id).delete()
    ret = client.post("/cart/add/", {"goods_id": goods.id, "stock": 2, "spec": "[]"},
                      HTTP_X_REQUESTED_WITH="XMLHttpRequest").json()
    check("加入购物车成功", ret["code"] == 0, ret["msg"])
    check("购物车页面可访问", client.get("/cart/").status_code == 200)

    cart = Cart.objects.filter(user_id=user.id, goods_id=goods.id).first()
    check("购物车数据落库", cart is not None and cart.stock == 2, f"stock={getattr(cart, 'stock', None)}")

    print("\n== 4. 结算确认页 ==")
    resp = client.get(f"/buy/confirm/?buy_type=cart&ids={cart.id}")
    check("确认页渲染成功", resp.status_code == 200)

    print("\n== 5. 提交订单 ==")
    inventory_pre_order = base.inventory if base else 0
    resp = client.post("/order/create/", {
        "address_id": address.id if address else 0,
        "payment_id": payment.id,
        "user_note": "冒烟测试订单",
        "csrfmiddlewaretoken": csrf(client),
    })
    check("下单后跳转支付页", resp.status_code == 302 and "/order/pay/" in resp.url, getattr(resp, "url", ""))
    order = Order.objects.filter(user_id=user.id).order_by("-id").first()
    check("订单已创建", order is not None)
    check("订单初始状态为待付款", order.status == 1, f"status={order.status}")
    check("购物车已清空", Cart.objects.filter(user_id=user.id).count() == 0)
    check("订单明细已生成", order is not None and order.buy_number_count == 2)
    check("下单写入状态日志", OrderStatusHistory.objects.filter(order_id=order.id).exists())
    if base:
        base.refresh_from_db()
        check("下单即预占库存（防超卖）", base.inventory == inventory_pre_order - 2,
              f"{inventory_pre_order} -> {base.inventory}")

    print("\n== 6. 支付流程 ==")
    if base:
        base.refresh_from_db()
    inventory_before = base.inventory if base else 0
    pay_page = client.get(f"/order/pay/{order.id}/")
    check("支付页可访问", pay_page.status_code == 200)
    resp = client.post(f"/order/pay/{order.id}/", {"payment_id": payment.id, "csrfmiddlewaretoken": csrf(client)})
    check("发起支付跳转收银台", resp.status_code == 302 and "/pay/gateway/" in resp.url, getattr(resp, "url", ""))
    pay_log = PayLog.objects.filter(user_id=user.id).order_by("-id").first()
    check("支付日志已创建", pay_log is not None and pay_log.status == 0)
    check("收银台页面可访问", client.get(f"/pay/gateway/{pay_log.log_no}/").status_code == 200)
    anon_pay = Client()
    check("匿名不可读取收银台", anon_pay.get(f"/pay/gateway/{pay_log.log_no}/").status_code == 403)
    check("匿名不可读取微信扫码页", anon_pay.get(f"/pay/wechat/{pay_log.log_no}/").status_code == 403)
    check("匿名不可读取支付二维码", anon_pay.get(f"/pay/qrcode/{pay_log.log_no}/").status_code == 403)

    import json as _qr_json

    qr_log = PayLog.objects.create(
        log_no=f"QR{pay_log.log_no}", user_id=user.id, payment="WeChat", payment_name="微信支付",
        status=0, total_price="1.00",
        request_params=_qr_json.dumps({"code_url": "weixin://wxpay/bizpayurl?pr=smoketest"},
                                      ensure_ascii=False),
        add_time=pay_log.add_time,
    )
    qr_resp = client.get(f"/pay/qrcode/{qr_log.log_no}/")
    check("支付二维码接口返回图片",
          qr_resp.status_code == 200 and qr_resp.get("Content-Type", "").startswith("image/"),
          f"{qr_resp.status_code} {qr_resp.get('Content-Type')}")
    check("支付二维码内容非空", len(qr_resp.content) > 100, f"{len(qr_resp.content)} bytes")

    import sys as _sys

    saved_qrcode = _sys.modules.get("qrcode")
    _sys.modules["qrcode"] = None
    try:
        no_pil = client.get(f"/pay/qrcode/{qr_log.log_no}/")
    finally:
        if saved_qrcode is not None:
            _sys.modules["qrcode"] = saved_qrcode
        else:
            _sys.modules.pop("qrcode", None)
    check("缺少二维码组件时返回友好提示（非 500）",
          no_pil.status_code == 503 and "二维码" in no_pil.content.decode(),
          f"status={no_pil.status_code}")
    qr_log.delete()

    resp = client.post(f"/pay/notify/{payment.payment}/", {
        "log_no": pay_log.log_no,
        "trade_no": f"MOCK{pay_log.log_no}",
        "csrfmiddlewaretoken": csrf(client),
    })
    check("支付回调成功", resp.status_code == 302, getattr(resp, "url", ""))
    order.refresh_from_db()
    pay_log.refresh_from_db()
    check("订单状态变为待发货", order.status == 2, f"status={order.status}")
    check("订单支付状态为已支付", order.pay_status == 1)
    check("支付日志状态为已支付", pay_log.status == 1)
    if base:
        base.refresh_from_db()
        check("支付不重复扣减库存", base.inventory == inventory_before,
              f"{inventory_before} -> {base.inventory}")

    print("\n== 6.1 支付回调安全 ==")
    from services import order as order_service

    order_sec = create_unpaid_order(user, payment)
    ret = order_service.order_pay_log_create(user, [order_sec], payment, "pc")
    sec_log_no = ret["data"]["log_no"]
    anon = Client()
    resp = anon.post(f"/pay/notify/{payment.payment}/", {"log_no": sec_log_no, "trade_no": "HACK"})
    order_sec.refresh_from_db()
    check("匿名伪造支付回调被拒绝",
          ("无权" in resp.content.decode()) or resp.status_code in (302, 403),
          f"status={resp.status_code}")
    check("伪造回调未改变订单支付状态", order_sec.pay_status == 0, f"pay_status={order_sec.pay_status}")
    ret = anon.post("/api/pay/notify/MockPay/", {"log_no": sec_log_no}).json()
    check("开放接口伪造回调被拒绝", ret["code"] != 0, ret["msg"])

    other_user = User.objects.exclude(id=user.id).first()
    if other_user:
        other = Client()
        other.get("/user/login/")
        session = other.session
        session["user_id"] = other_user.id
        session.save()
        other.post(f"/pay/notify/{payment.payment}/", {"log_no": sec_log_no}, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        order_sec.refresh_from_db()
        check("他人支付单不可被回调支付", order_sec.pay_status == 0, f"pay_status={order_sec.pay_status}")
        check("他人不可读取收银台", other.get(f"/pay/gateway/{sec_log_no}/").status_code == 403)
        check("他人不可读取微信扫码页", other.get(f"/pay/wechat/{sec_log_no}/").status_code == 403)

    resp = client.post(f"/pay/notify/{payment.payment}/", {"log_no": sec_log_no},
                       HTTP_X_REQUESTED_WITH="XMLHttpRequest")
    order_sec.refresh_from_db()
    check("下单用户回调支付成功", resp.json()["code"] == 0 and order_sec.pay_status == 1,
          f"pay_status={order_sec.pay_status}")
    resp = client.get(f"/pay/gateway/{sec_log_no}/")
    check("已支付支付单不可重复进入收银台",
          resp.status_code == 403 and "已支付" in resp.content.decode(), f"status={resp.status_code}")
    resp = client.post(f"/pay/notify/{payment.payment}/", {"log_no": sec_log_no},
                       HTTP_X_REQUESTED_WITH="XMLHttpRequest")
    order_sec.refresh_from_db()
    check("重复回调幂等且不报错", resp.json()["code"] == 0, resp.content.decode()[:60])

    pay_log_closed = PayLog.objects.filter(log_no=sec_log_no).first()
    pay_log_closed.status = 2
    pay_log_closed.save(update_fields=["status"])
    resp = client.post(f"/pay/notify/{payment.payment}/", {"log_no": sec_log_no},
                       HTTP_X_REQUESTED_WITH="XMLHttpRequest")
    check("已关闭支付单拒绝回调", resp.json()["code"] != 0, resp.content.decode()[:60])
    resp = client.get(f"/pay/gateway/{sec_log_no}/")
    check("已关闭支付单不可再打开收银台",
          resp.status_code == 403 and "已关闭" in resp.content.decode(), f"status={resp.status_code}")
    check("已关闭支付单不可打开扫码页",
          client.get(f"/pay/wechat/{sec_log_no}/").status_code == 403)
    check("已关闭支付单不可生成二维码",
          client.get(f"/pay/qrcode/{sec_log_no}/").status_code == 403)

    print("\n== 6.2 线下支付与关闭订单 ==")
    from services import pay as pay_service

    cash = Payment.objects.filter(payment="CashPayment").first()
    order_cash = create_unpaid_order(user, cash, price="20.00", prefix="CASH")
    ret = pay_service.pay_begin(user, [order_cash.id], cash.id, "pc")
    check("线下支付返回有效数据", ret["code"] == 0 and bool(ret.get("data")), str(ret.get("msg")))
    order_cash.refresh_from_db()
    check("线下支付订单为待发货 + 未支付",
          order_cash.status == 2 and order_cash.pay_status == 0,
          f"status={order_cash.status}, pay_status={order_cash.pay_status}")
    check("线下支付结果页可访问", client.get(ret["data"]["gateway_url"]).status_code == 200)

    ret = order_service.under_line_pay_confirm(order_cash.id)
    order_cash.refresh_from_db()
    check("后台确认线下收款", ret["code"] == 0 and order_cash.pay_status == 1,
          f"pay_status={order_cash.pay_status}")

    ret = order_service.order_close(order_cash.id)
    order_cash.refresh_from_db()
    check("已支付订单禁止直接关闭", ret["code"] != 0, ret["msg"])
    check("关闭被拒后订单状态不变", order_cash.status == 2, f"status={order_cash.status}")

    from services import config as config_service

    order_cash2 = create_unpaid_order(user, cash, price="30.00", prefix="CASH2")
    pay_service.pay_begin(user, [order_cash2.id], cash.id, "pc")
    ret = order_service.order_delivery(order_cash2.id, 0, "", "", "管理员")
    check("默认允许线下未收款发货（货到付款）", ret["code"] == 0, ret["msg"])
    order_cash2.refresh_from_db()
    check("线下订单已发货", order_cash2.status == 3, f"status={order_cash2.status}")

    order_cash3 = create_unpaid_order(user, cash, price="30.00", prefix="CASH3")
    pay_service.pay_begin(user, [order_cash3.id], cash.id, "pc")
    config_service.set_value("common_under_line_delivery_need_pay", "1")
    try:
        ret = order_service.order_delivery(order_cash3.id, 0, "", "", "管理员")
        check("开启收款确认后线下未收款不可发货", ret["code"] != 0 and "确认收款" in ret["msg"], ret["msg"])
        order_cash3.refresh_from_db()
        check("被拦截后订单仍为待发货", order_cash3.status == 2, f"status={order_cash3.status}")
        ret = order_service.under_line_pay_confirm(order_cash3.id)
        order_cash3.refresh_from_db()
        check("确认线下收款成功", ret["code"] == 0 and order_cash3.pay_status == 1,
              f"pay_status={order_cash3.pay_status}")
        ret = order_service.order_delivery(order_cash3.id, 0, "", "", "管理员")
        check("确认收款后允许发货", ret["code"] == 0, ret["msg"])
    finally:
        config_service.set_value("common_under_line_delivery_need_pay", "0")

    print("\n== 7. 后台管理 ==")
    admin = Client()
    admin.get("/admin/login/")
    resp = admin.post("/admin/login/", {"accounts": "admin", "pwd": "shopxo", "csrfmiddlewaretoken": csrf(admin)})
    check("管理员登录成功", resp.status_code == 302)
    check("仪表盘可访问", admin.get("/admin/").status_code == 200)

    session_admin = Client()
    session_admin.get("/admin/login/")
    admin_probe = session_admin.session
    admin_probe["probe"] = "1"
    admin_probe.save()
    admin_key_before = session_admin.session.session_key
    session_admin.post("/admin/login/", {
        "accounts": "admin", "pwd": "shopxo", "csrfmiddlewaretoken": csrf(session_admin),
    })
    admin_key_after = session_admin.session.session_key
    check("后台登录后会话 ID 已更换",
          bool(admin_key_before) and bool(admin_key_after) and admin_key_before != admin_key_after)

    from apps.adminpanel.models import Admin

    admin_row = Admin.objects.filter(username="admin").first()
    check("管理员旧 md5 口令升级为 PBKDF2",
          admin_row is not None and admin_row.login_pwd.startswith("pbkdf2_sha256$"),
          (admin_row.login_pwd or "")[:20])
    check("后台改密页可访问", admin.get("/admin/password/").status_code == 200)
    resp = admin.post("/admin/password/", {
        "old_pwd": "shopxo", "new_pwd": "shopxo2024", "confirm_pwd": "shopxo2024",
        "csrfmiddlewaretoken": csrf(admin),
    })
    admin_row.refresh_from_db()
    check("后台改密写入 PBKDF2 且生效",
          user_service.pwd_verify(admin_row.login_pwd, admin_row.login_salt, "shopxo2024"))
    resp = admin.post("/admin/password/", {
        "old_pwd": "shopxo2024", "new_pwd": "shopxo", "confirm_pwd": "shopxo",
        "csrfmiddlewaretoken": csrf(admin),
    })
    admin_row.refresh_from_db()
    check("后台改密恢复原密码",
          user_service.pwd_verify(admin_row.login_pwd, admin_row.login_salt, "shopxo"))
    resp = admin.post("/admin/password/", {
        "old_pwd": "bad-old", "new_pwd": "abcdef", "confirm_pwd": "abcdef",
        "csrfmiddlewaretoken": csrf(admin),
    })
    check("后台改密原密码错误被拒绝", "原密码错误" in resp.content.decode())
    check("商品管理可访问", admin.get("/admin/goods/").status_code == 200)
    check("分类管理可访问", admin.get("/admin/category/").status_code == 200)
    check("品牌管理可访问", admin.get("/admin/brand/").status_code == 200)
    check("订单管理可访问", admin.get("/admin/order/").status_code == 200)
    check("用户管理可访问", admin.get("/admin/user/").status_code == 200)
    check("支付方式可访问", admin.get("/admin/payment/").status_code == 200)
    pay_html = admin.get("/admin/payment/").content.decode()
    check("后台支付方式页展示渠道可用性",
          "不可用（配置不完整）" in pay_html and "已配置" in pay_html)
    check("站点设置可访问", admin.get("/admin/setting/").status_code == 200)

    print("\n== 7.1 插件市场 / 支付插件机制 ==")
    from apps.plugins.models import Plugins
    from services import pay as pay_service
    from services import plugins as plugin_service

    check("插件市场可访问", admin.get("/admin/plugin/").status_code == 200)
    check("插件配置页可访问", admin.get("/admin/plugin/config/alipay/").status_code == 200)
    check("内置插件已落库", Plugins.objects.filter(plugins="alipay").exists())
    config_service.set_value("common_pay_mock_fallback_allow", "1")
    try:
        codes = [p.payment for p in pay_service.available_payments()]
        check("支付方式来自插件注册表", "MockPay" in codes, ",".join(codes))
        plugin_service.enable("alipay", False)
        codes = [p.payment for p in pay_service.available_payments()]
        check("停用支付宝插件后前台隐藏该渠道", "Alipay" not in codes, ",".join(codes))
        plugin_service.enable("alipay", True)
        codes = [p.payment for p in pay_service.available_payments()]
        check("启用后渠道恢复", "Alipay" in codes, ",".join(codes))
    finally:
        config_service.set_value("common_pay_mock_fallback_allow", "0")

    print("\n== 7.2 多语言维护 ==")
    check("多语言维护页可访问", admin.get("/admin/i18n/").status_code == 200)
    ret = admin.post("/admin/i18n/save/", {
        "lang": "en-US", "table_name": "lang_pack", "business_id": 0,
        "field": "smoke_key", "value": "Smoke Value", "csrfmiddlewaretoken": csrf(admin),
    }, HTTP_X_REQUESTED_WITH="XMLHttpRequest").json()
    check("新增翻译成功", ret["code"] == 0, ret["msg"])
    i18n_service.clear_cache()
    check("新增翻译可读取", i18n_service.t("smoke_key", "en-US") == "Smoke Value")
    from apps.core.models import I18nValue

    row = I18nValue.objects.filter(lang="en-US", table_name="lang_pack", field="smoke_key").first()
    ret = admin.post("/admin/i18n/delete/", {"id": row.id, "csrfmiddlewaretoken": csrf(admin)},
                     HTTP_X_REQUESTED_WITH="XMLHttpRequest").json()
    check("删除翻译成功", ret["code"] == 0, ret["msg"])
    ret = admin.post("/admin/i18n/default/", {"lang": "zh-CN", "csrfmiddlewaretoken": csrf(admin)},
                     HTTP_X_REQUESTED_WITH="XMLHttpRequest").json()
    check("设置默认语言成功", ret["code"] == 0, ret["msg"])

    print("\n== 7.3 DIY 装修 ==")
    from apps.design.models import CustomView, Diy
    from services import design as design_service

    diy = Diy.objects.filter(name="首页装修演示").first()
    check("装修演示页已初始化", diy is not None)
    check("DIY 列表可访问", admin.get("/admin/diy/").status_code == 200)
    check("装修编辑页可访问", admin.get(f"/admin/diy/edit/{diy.id}/").status_code == 200)
    check("装修预览可访问", admin.get(f"/diy/preview/{diy.id}/").status_code == 200)
    check("主题素材页可访问", admin.get("/admin/theme/").status_code == 200)
    check("自定义页面可访问", admin.get("/admin/custom/").status_code == 200)
    check("布局设置可访问", admin.get("/admin/layout/").status_code == 200)

    before = len(design_service.load_config(diy)["components"])
    admin.post(f"/admin/diy/edit/{diy.id}/", {
        "action": "add", "type": "html", "csrfmiddlewaretoken": csrf(admin),
    })
    diy.refresh_from_db()
    after_add = design_service.load_config(diy)["components"]
    check("添加组件成功", len(after_add) == before + 1, f"{before} -> {len(after_add)}")
    last = len(after_add) - 1
    admin.post(f"/admin/diy/edit/{diy.id}/", {
        "action": "move", "index": last, "direction": "up", "csrfmiddlewaretoken": csrf(admin),
    })
    diy.refresh_from_db()
    moved = design_service.load_config(diy)["components"]
    check("组件上移生效", moved[last - 1]["type"] == "html")
    admin.post(f"/admin/diy/edit/{diy.id}/", {
        "action": "remove", "index": last - 1, "csrfmiddlewaretoken": csrf(admin),
    })
    diy.refresh_from_db()
    check("删除组件成功", len(design_service.load_config(diy)["components"]) == before)

    diy.is_enable = 1
    diy.save(update_fields=["is_enable"])
    check("首页按装修配置渲染", 'class="diy-page"' in client.get("/").content.decode())
    diy.is_enable = 0
    diy.save(update_fields=["is_enable"])
    check("无启用装修时回退默认首页", 'class="diy-page"' not in client.get("/").content.decode())

    view = CustomView.objects.filter(name="关于我们").first()
    check("自定义页面可访问（前台）", view is not None and client.get(f"/page/{view.id}/").status_code == 200)

    print("\n== 7.4 商品编辑与下架展示 ==")
    from django.db.models import Count

    multi_ids = [
        row["goods_id"] for row in
        GoodsSpecBase.objects.values("goods_id").annotate(n=Count("id")).filter(n__gt=2)[:1]
    ]
    multi = Goods.objects.filter(id__in=multi_ids).first()
    check("存在多规格商品", multi is not None, f"id={getattr(multi, 'id', None)}")
    if multi:
        bases = list(GoodsSpecBase.objects.filter(goods_id=multi.id).order_by("id")[:2])
        snapshot = (multi.price, multi.min_price, multi.max_price, multi.inventory,
                    multi.min_original_price, multi.max_original_price)
        base_snapshot = [(b.id, b.price) for b in bases]
        resp = admin.post(f"/admin/goods/form/{multi.id}/", {
            "title": multi.title, "brand_id": multi.brand_id,
            "price": "100.00-200.00", "original_price": "120.00-220.00",
            "inventory": multi.inventory, "inventory_unit": "件",
            "buy_min_number": 1, "buy_max_number": 0, "is_shelves": "1",
            "content_web": multi.content_web or "", "seo_title": multi.seo_title or "",
            "seo_keywords": multi.seo_keywords or "", "seo_desc": multi.seo_desc or "",
            "sort_level": multi.sort_level or 0,
            f"spec_price_{bases[0].id}": "100.00",
            f"spec_price_{bases[1].id}": "200.00",
            "csrfmiddlewaretoken": csrf(admin),
        })
        multi.refresh_from_db()
        check("多规格商品区间价格可保存", resp.status_code == 302, f"status={resp.status_code}")
        expected_max = max(float(b.price) for b in GoodsSpecBase.objects.filter(goods_id=multi.id))
        check("价格区间按规格重算",
              float(multi.min_price) == 100.0 and float(multi.max_price) == expected_max,
              f"{multi.min_price} ~ {multi.max_price}")
        check("展示价格为区间文案",
              multi.price == f"100.00-{expected_max:.2f}", multi.price)
        check("价格筛选条件未被破坏",
              Goods.objects.filter(id=multi.id, min_price__gte=100, max_price__gte=200).exists())

        for base_id, price in base_snapshot:
            GoodsSpecBase.objects.filter(id=base_id).update(price=price)
        multi.price, multi.min_price, multi.max_price, multi.inventory, \
            multi.min_original_price, multi.max_original_price = snapshot
        multi.save()

    off = Goods.objects.filter(is_delete_time=0).first()
    original_shelves = off.is_shelves
    off.is_shelves = 0
    off.save(update_fields=["is_shelves"])
    html = client.get(f"/goods/{off.id}/").content.decode()
    check("下架商品隐藏购买入口", "立即购买" not in html and "加入购物车" not in html)
    check("下架商品展示下架提示", "该商品已下架" in html)
    off.is_shelves = original_shelves
    off.save(update_fields=["is_shelves"])
    check("上架商品恢复购买入口", "立即购买" in client.get(f"/goods/{off.id}/").content.decode())

    print("\n== 7.5 非法参数容错 ==")
    bad_urls = [
        "/category/?category_id=abc",
        "/category/?category_id=abc&page=abc",
        "/brand/?brand_id=abc",
        "/brand/?brand_id=abc&page=abc",
        "/api/goods/list/?page=abc&page_size=xyz&category_id=abc&min_price=abc",
        "/api/goods/list/?min_price=abc&max_price=abc&brand_id=abc",
        "/api/order/list/?page=abc",
    ]
    for url in bad_urls:
        resp = client.get(url)
        check(f"非法参数不 500：{url}", resp.status_code < 500, f"status={resp.status_code}")
    ret = client.get("/api/goods/list/?page=abc&page_size=xyz&category_id=abc&min_price=abc").json()
    check("接口非法参数返回正常数据", ret["code"] == 0 and ret["data"]["page"] == 1, str(ret["data"]["page"]))

    print("\n== 7.6 库存预占与超卖防护 ==")
    from services import order as order_service

    single_row = (
        GoodsSpecBase.objects.values("goods_id").annotate(n=Count("id")).filter(n=1).order_by("goods_id").first()
    )
    single_goods = Goods.objects.filter(id=single_row["goods_id"]).first() if single_row else None
    check("存在单规格商品", single_goods is not None, f"id={getattr(single_goods, 'id', None)}")
    if single_goods:
        spec_base = GoodsSpecBase.objects.filter(goods_id=single_goods.id).first()
        inv_snapshot = (spec_base.inventory, single_goods.inventory)
        GoodsSpecBase.objects.filter(id=spec_base.id).update(inventory=1)
        Goods.objects.filter(id=single_goods.id).update(inventory=1)
        item = {
            "goods_id": single_goods.id, "title": single_goods.title, "images": "",
            "original_price": "1.00", "price": "1.00", "total_price": "1.00",
            "spec": [], "spec_text": "", "stock": 1, "inventory_unit": "件",
        }
        first = order_service.create_order(user, [dict(item)], None, payment)
        check("库存 1 时首单可下单", first["code"] == 0, first["msg"])
        second = order_service.create_order(user, [dict(item)], None, payment)
        check("库存不足时第二单被拒绝", second["code"] != 0 and "库存" in second["msg"], second["msg"])
        spec_base.refresh_from_db()
        check("下单即预占库存", spec_base.inventory == 0, f"inventory={spec_base.inventory}")
        if first["code"] == 0:
            order_service.order_cancel(first["data"]["order_id"], user.id)
            spec_base.refresh_from_db()
            check("取消订单回滚预占库存", spec_base.inventory == 1, f"inventory={spec_base.inventory}")
        GoodsSpecBase.objects.filter(id=spec_base.id).update(inventory=inv_snapshot[0])
        Goods.objects.filter(id=single_goods.id).update(inventory=inv_snapshot[1])

    print("\n== 7.7 超时未支付自动关单 ==")
    from io import StringIO

    from django.core.management import call_command

    from services.common import now_ts as _now_ts

    if single_goods:
        # 清理历史遗留的待付款订单，避免其库存回滚污染本段库存断言
        for stale in Order.objects.filter(status=1, pay_status=0, is_under_line=0)[:100]:
            order_service._auto_close_one(stale, 30)
        timeout_base = GoodsSpecBase.objects.filter(goods_id=single_goods.id).first()
        timeout_snapshot = timeout_base.inventory
        GoodsSpecBase.objects.filter(id=timeout_base.id).update(inventory=5)
        Goods.objects.filter(id=single_goods.id).update(inventory=5)
        timeout_item = {
            "goods_id": single_goods.id, "title": single_goods.title, "images": "",
            "original_price": "1.00", "price": "1.00", "total_price": "1.00",
            "spec": [], "spec_text": "", "stock": 1, "inventory_unit": "件",
        }
        created = order_service.create_order(user, [dict(timeout_item)], None, payment)
        check("超时关单-订单已创建", created["code"] == 0, created["msg"])
        timeout_id = created["data"]["order_id"]
        timeout_base.refresh_from_db()
        check("超时关单-下单已预占库存", timeout_base.inventory == 4, f"inventory={timeout_base.inventory}")

        # 未超时的订单不应被关闭
        ret = order_service.order_auto_close(30)
        check("未超时订单不会被关闭", timeout_id not in ret["data"]["order_ids"], str(ret["data"]))

        # 待确认（status=0）订单不参与超时关单
        Order.objects.filter(id=timeout_id).update(status=0, add_time=_now_ts() - 3600)
        ret = order_service.order_auto_close(30)
        pending_order = Order.objects.filter(id=timeout_id).first()
        check("待确认订单不被自动关闭",
              pending_order.status == 0 and timeout_id not in ret["data"]["order_ids"],
              f"status={pending_order.status}")
        buffer = StringIO()
        call_command("order_auto_close", minutes=30, dry_run=True, stdout=buffer)
        check("dry-run 不统计待确认订单", pending_order.order_no not in buffer.getvalue(),
              buffer.getvalue().strip()[:60])
        Order.objects.filter(id=timeout_id).update(status=1)

        # 支付日志应随订单一起关闭
        pay_log_ret = order_service.order_pay_log_create(
            user, [Order.objects.get(id=timeout_id)], payment, "pc")
        pay_log_auto = PayLog.objects.filter(log_no=pay_log_ret["data"]["log_no"]).first()
        check("关单前支付日志为待支付", pay_log_auto.status == 0, f"status={pay_log_auto.status}")

        Order.objects.filter(id=timeout_id).update(add_time=_now_ts() - 3600)
        ret = order_service.order_auto_close(30)
        timeout_order = Order.objects.filter(id=timeout_id).first()
        check("超时未支付订单被自动关闭", timeout_id in ret["data"]["order_ids"], str(ret["data"]))
        pay_log_auto.refresh_from_db()
        check("超时关单同步关闭支付日志", pay_log_auto.status == 2, f"status={pay_log_auto.status}")
        check("超时订单状态为已关闭", timeout_order.status == 6 and timeout_order.pay_status == 0,
              f"status={timeout_order.status}, pay_status={timeout_order.pay_status}")
        timeout_base.refresh_from_db()
        check("超时关单释放预占库存", timeout_base.inventory == 5, f"inventory={timeout_base.inventory}")
        check("超时关单写入状态日志",
              OrderStatusHistory.objects.filter(order_id=timeout_id).exists())

        buffer = StringIO()
        Order.objects.filter(id=timeout_id).update(status=1, add_time=_now_ts() - 3600)
        call_command("order_auto_close", minutes=30, dry_run=True, stdout=buffer)
        check("dry-run 统计待付款超时订单", timeout_order.order_no in buffer.getvalue(),
              buffer.getvalue().strip()[:60])
        buffer = StringIO()
        call_command("order_auto_close", minutes=30, stdout=buffer)
        check("管理命令可执行自动关单", "超时未支付订单" in buffer.getvalue(), buffer.getvalue().strip()[:60])

        ret = order_service.order_auto_close(0)
        check("超时分钟数为 0 时功能关闭", ret["data"]["closed"] == 0, ret["msg"])
        GoodsSpecBase.objects.filter(id=timeout_base.id).update(inventory=timeout_snapshot)
        Goods.objects.filter(id=single_goods.id).update(inventory=timeout_snapshot)

    resp = admin.post("/admin/order/operate/", {
        "action": "delivery", "id": order.id, "express_id": 1, "express_number": "SF1234567890",
        "csrfmiddlewaretoken": csrf(admin),
    })
    order.refresh_from_db()
    check("后台发货成功", resp.status_code == 302 and order.status == 3, f"status={order.status}")

    print("\n== 8. 确认收货 ==")
    resp = client.post("/user/order/collect/", {"id": order.id, "csrfmiddlewaretoken": csrf(client)})
    order.refresh_from_db()
    check("确认收货成功", resp.status_code == 302 and order.status == 4, f"status={order.status}")
    check("订单详情可访问", client.get(f"/user/order/{order.id}/").status_code == 200)

    print("\n== 8.1 售后 / 退款工单 ==")
    detail = OrderDetail.objects.filter(order_id=order.id).order_by("id").first()
    check("售后申请页可访问",
          client.get(f"/user/aftersale/apply/?order_detail_id={detail.id}").status_code == 200)

    resp = client.post("/user/aftersale/apply/", {
        "order_detail_id": detail.id, "type": 1, "number": 99,
        "reason": "商品质量问题", "csrfmiddlewaretoken": csrf(client),
    })
    check("超出可退数量被拦截", resp.status_code == 200 and "最多可退" in resp.content.decode())

    resp = client.post("/user/aftersale/apply/", {
        "order_detail_id": detail.id, "type": 1, "number": 1,
        "reason": "商品质量问题", "msg": "收到商品有破损", "csrfmiddlewaretoken": csrf(client),
    })
    check("提交退货退款申请", resp.status_code == 302, getattr(resp, "url", ""))
    aftersale = OrderAftersale.objects.filter(user_id=user.id).order_by("-id").first()
    check("售后单创建成功", aftersale is not None and aftersale.status == 0,
          f"status={getattr(aftersale, 'status', None)}")
    check("售后列表可访问", client.get("/user/aftersale/").status_code == 200)
    check("售后详情可访问", client.get(f"/user/aftersale/{aftersale.id}/").status_code == 200)

    resp = client.post("/user/aftersale/cancel/", {"id": aftersale.id, "csrfmiddlewaretoken": csrf(client)})
    aftersale.refresh_from_db()
    check("用户取消售后", resp.status_code == 302 and aftersale.status == 5, f"status={aftersale.status}")

    resp = client.post("/user/aftersale/apply/", {
        "order_detail_id": detail.id, "type": 0, "number": 1,
        "reason": "不喜欢/不想要", "csrfmiddlewaretoken": csrf(client),
    })
    check("提交仅退款申请", resp.status_code == 302, getattr(resp, "url", ""))
    aftersale = OrderAftersale.objects.filter(user_id=user.id).order_by("-id").first()

    check("后台售后列表可访问", admin.get("/admin/aftersale/").status_code == 200)
    check("后台售后详情可访问", admin.get(f"/admin/aftersale/{aftersale.id}/").status_code == 200)
    admin.post("/admin/aftersale/operate/", {
        "id": aftersale.id, "action": "agree", "refundment": 0, "csrfmiddlewaretoken": csrf(admin),
    })
    aftersale.refresh_from_db()
    order.refresh_from_db()
    check("后台同意仅退款", aftersale.status == 3, f"status={aftersale.status}")
    check("订单退款金额已回写", float(order.refund_price) > 0, f"refund_price={order.refund_price}")
    check("订单支付状态为部分退款", order.pay_status == 3, f"pay_status={order.pay_status}")
    check("退款日志已生成", RefundLog.objects.filter(business_id=order.id).exists())

    # 剩余数量继续申请，后台拒绝
    client.post("/user/aftersale/apply/", {
        "order_detail_id": detail.id, "type": 0, "number": 1,
        "reason": "其他原因", "csrfmiddlewaretoken": csrf(client),
    })
    aftersale = OrderAftersale.objects.filter(user_id=user.id).order_by("-id").first()
    admin.post("/admin/aftersale/operate/", {
        "id": aftersale.id, "action": "refuse", "refuse_reason": "不符合退款条件",
        "csrfmiddlewaretoken": csrf(admin),
    })
    aftersale.refresh_from_db()
    check("后台拒绝售后", aftersale.status == 4, f"status={aftersale.status}")

    print("\n== 8.2 真实渠道退款防误用 ==")
    from unittest import mock as mock_lib

    from services import aftersale as aftersale_service
    from services import plugins as plugin_service

    plugin_service.sync_builtin()
    alipay = Payment.objects.filter(payment="Alipay").first()
    if alipay:
        order_real = create_unpaid_order(user, alipay, price="10.00", prefix="REAL")
        order_real.status = 2
        order_real.pay_status = 1
        order_real.confirm_time = order_real.add_time
        order_real.save(update_fields=["status", "pay_status", "confirm_time"])
        as_real = OrderAftersale.objects.create(
            order_no=order_real.order_no, order_id=order_real.id, user_id=user.id,
            status=0, type=0, refundment=0, number=1, price="1.00",
            reason="退款渠道测试", add_time=order_real.add_time, upd_time=order_real.add_time,
        )
        with mock_lib.patch.object(aftersale_service.pay_service, "channel_configured", return_value=True):
            ret = aftersale_service.admin_operate(as_real.id, "agree", "管理员")
        check("真实渠道退款默认被阻止", ret["code"] != 0 and "手动处理" in ret["msg"], ret["msg"])
        as_real.refresh_from_db()
        check("被阻止的退款不改售后状态", as_real.status == 0, f"status={as_real.status}")
        as_real.refundment = 2
        as_real.save(update_fields=["refundment"])
        with mock_lib.patch.object(aftersale_service.pay_service, "channel_configured", return_value=True):
            ret = aftersale_service.admin_operate(as_real.id, "agree", "管理员")
        check("手动处理后可记账退款", ret["code"] == 0, ret["msg"])
        real_log = RefundLog.objects.filter(business_id=order_real.id).order_by("-id").first()
        check("退款日志标记真实渠道人工退款",
              real_log is not None and '"mode": "manual"' in (real_log.return_params or ""),
              (real_log.return_params or "")[:80])

        # N-05：按 pay_log 记录的历史渠道判定，插件停用/改配置后仍阻止真实渠道按 mock 记账
        import json as _json

        order_hist = create_unpaid_order(user, alipay, price="10.00", prefix="HIST")
        order_hist.status = 2
        order_hist.pay_status = 1
        order_hist.confirm_time = order_hist.add_time
        order_hist.save(update_fields=["status", "pay_status", "confirm_time"])
        hist_ret = order_service.order_pay_log_create(user, [order_hist], alipay, "pc")
        hist_pay_log = PayLog.objects.filter(log_no=hist_ret["data"]["log_no"]).first()
        hist_pay_log.status = 1
        hist_pay_log.request_params = _json.dumps({"payment": "Alipay", "fallback_mock": False})
        hist_pay_log.save(update_fields=["status", "request_params"])
        as_hist = OrderAftersale.objects.create(
            order_no=order_hist.order_no, order_id=order_hist.id, user_id=user.id,
            status=0, type=0, refundment=0, number=1, price="1.00",
            reason="历史渠道测试", add_time=order_hist.add_time, upd_time=order_hist.add_time,
        )
        with mock_lib.patch.object(aftersale_service.pay_service, "channel_configured", return_value=False):
            ret = aftersale_service.admin_operate(as_hist.id, "agree", "管理员")
            _ch, _nm, hist_real = aftersale_service.refund_channel_state(order_hist)
        check("按历史支付渠道阻止真实渠道退款（插件已停用）",
              ret["code"] != 0 and "手动处理" in ret["msg"], ret["msg"])
        check("后台按历史渠道标记需人工退款", hist_real is True, f"real={hist_real}")

        # O-10：无支付日志的已支付真实渠道订单也按真实渠道判定
        order_nolog = create_unpaid_order(user, alipay, price="10.00", prefix="NOLOG")
        order_nolog.status = 2
        order_nolog.pay_status = 1
        order_nolog.confirm_time = order_nolog.add_time
        order_nolog.save(update_fields=["status", "pay_status", "confirm_time"])
        as_nolog = OrderAftersale.objects.create(
            order_no=order_nolog.order_no, order_id=order_nolog.id, user_id=user.id,
            status=0, type=0, refundment=0, number=1, price="1.00",
            reason="无支付日志测试", add_time=order_nolog.add_time, upd_time=order_nolog.add_time,
        )
        with mock_lib.patch.object(aftersale_service.pay_service, "channel_configured", return_value=False):
            ret = aftersale_service.admin_operate(as_nolog.id, "agree", "管理员")
            _ch, _nm, nolog_real = aftersale_service.refund_channel_state(order_nolog)
        check("无支付日志的已支付真实渠道订单也阻止退款",
              ret["code"] != 0 and "手动处理" in ret["msg"], ret["msg"])
        check("无支付日志时后台仍标记人工退款", nolog_real is True, f"real={nolog_real}")
    else:
        check("真实渠道退款默认被阻止", False, "缺少 Alipay 支付方式")

    print("\n== 9. 接口（JSON） ==")
    api = Client()
    check("接口-商品列表", api.get("/api/goods/list/").json()["code"] == 0)
    check("接口-商品详情", api.get(f"/api/goods/detail/?id={goods.id}").json()["code"] == 0)
    check("接口-未登录拦截", api.get("/api/cart/index/").json()["code"] == -100)
    api.get("/api/user/login/")
    ret = api.post("/api/user/login/", {"accounts": "demo", "pwd": "123456"}).json()
    check("接口-登录", ret["code"] == 0, ret["msg"])
    check("接口-购物车(登录后)", api.get("/api/cart/index/").json()["code"] == 0)
    check("接口-订单列表", api.get("/api/order/list/").json()["code"] == 0)

    print("\n== 9.1 写接口鉴权与 CSRF ==")
    from apps.api import views as api_views

    guard_names = [
        "cart_save", "cart_stock", "cart_delete", "order_create", "order_cancel",
        "order_collect", "pay_index", "user_address_save", "user_address_delete",
    ]
    for name in guard_names:
        func = getattr(api_views, name)
        check(f"写接口已开启 CSRF 校验：{name}", not getattr(func, "csrf_exempt", False))

    anon_api = Client()
    auth_urls = [
        ("/api/cart/save/", {"goods_id": goods.id, "stock": 1}),
        ("/api/cart/stock/", {"id": 1, "stock": 1}),
        ("/api/cart/delete/", {"ids": "1"}),
        ("/api/order/create/", {"buy_type": "goods", "goods_id": goods.id}),
        ("/api/order/cancel/", {"id": 1}),
        ("/api/order/collect/", {"id": 1}),
        ("/api/pay/index/", {"ids": "1"}),
        ("/api/user/address/save/", {"name": "x"}),
        ("/api/user/address/delete/", {"id": 1}),
    ]
    for url, payload in auth_urls:
        ret = anon_api.post(url, payload).json()
        check(f"匿名写接口被拒绝：{url}", ret["code"] == -100, str(ret.get("msg")))

    print("\n== 9.1.1 API CSRF 拦截状态码 ==")
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.get("/api/user/login/")
    resp = csrf_client.post("/api/cart/save/", {"goods_id": goods.id, "stock": 1})
    check("API CSRF 拦截返回 403", resp.status_code == 403, f"status={resp.status_code}")
    check("API CSRF 拦截返回提示", resp.json().get("code") == -101, resp.content.decode()[:60])

    print("\n== 9.2 登录安全与查询性能 ==")
    from django.core.cache import cache
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from services import security

    cache.clear()
    limited = Client()
    last_ret = {}
    for _ in range(security.LOGIN_MAX_FAILS + 1):
        last_ret = limited.post("/api/user/login/", {"accounts": "nosuchuser", "pwd": "wrong"}).json()
    check("连续登录失败触发限速", "次数过多" in last_ret["msg"], last_ret["msg"])
    ret = limited.post("/api/user/login/", {"accounts": "nosuchuser", "pwd": "wrong"}).json()
    check("锁定期间拒绝继续尝试", "次数过多" in ret["msg"], ret["msg"])
    cache.clear()

    spoof = Client()
    spoof_ret = {}
    for i in range(security.LOGIN_MAX_FAILS + 1):
        spoof_ret = spoof.post("/api/user/login/", {"accounts": "nosuchuser", "pwd": "wrong"},
                               HTTP_X_FORWARDED_FOR=f"10.9.9.{i}").json()
    check("伪造 X-Forwarded-For 无法绕过登录限速", "次数过多" in spoof_ret["msg"], spoof_ret["msg"])
    cache.clear()

    from django.test import RequestFactory, override_settings

    req = RequestFactory().get("/", REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="8.8.8.8")
    check("默认只信任 REMOTE_ADDR", security.client_ip(req) == "127.0.0.1", security.client_ip(req))
    with override_settings(SHOPXO_TRUSTED_PROXIES=["127.0.0.1"]):
        check("可信代理下读取 X-Forwarded-For", security.client_ip(req) == "8.8.8.8",
              security.client_ip(req))

    redirect_client = Client()
    redirect_client.get("/user/login/")
    resp = redirect_client.post("/user/login/", {
        "accounts": "demo", "pwd": "123456", "referer": "//evil.com",
        "csrfmiddlewaretoken": csrf(redirect_client),
    })
    check("登录跳转拦截站外地址", resp.status_code == 302 and resp["Location"] == "/user/",
          f"{resp.status_code} {resp.get('Location')}")
    cache.clear()

    detail_html = client.get(f"/goods/{goods.id}/").content.decode()
    check("规格数据不再注入 HTML 属性", "data-spec-bases=" not in detail_html)
    check("规格数据使用 json_script 输出", 'id="goods-spec-bases"' in detail_html)

    with CaptureQueriesContext(connection) as queries:
        admin.get("/admin/category/")
    check("分类列表无 N+1 查询", len(queries) < 60, f"{len(queries)} queries")

    print("\n== 9.3 非数字参数不再 500 ==")
    fuzz_cases = [
        ("/api/goods/detail/?id=abc", None),
        ("/goods/1/comments/?goods_id=abc", None),
        ("/article/?category_id=abc", None),
        ("/user/favor/toggle/", {"goods_id": "abc", "csrfmiddlewaretoken": csrf(client)}),
        ("/api/pay/index/", {"ids": "abc", "payment_id": "abc", "csrfmiddlewaretoken": csrf(client)}),
    ]
    for url, payload in fuzz_cases:
        if payload is None:
            resp = client.get(url)
        else:
            resp = client.post(url, payload)
        check(f"非法参数不 500：{url}", resp.status_code < 500, f"status={resp.status_code}")

    admin_fuzz = [
        ("/admin/goods/form/", {"title": "参数测试商品", "price": "abc", "original_price": "abc",
                                "inventory": "abc", "brand_id": "abc", "buy_min_number": "abc",
                                "buy_max_number": "abc", "sort_level": "abc", "is_shelves": "1"}),
        ("/admin/category/form/", {"name": "参数测试分类", "pid": "abc", "sort": "abc"}),
        ("/admin/goods/status/", {"id": "abc", "is_shelves": "1"}),
        ("/admin/order/operate/", {"action": "delivery", "id": "abc", "express_id": "abc"}),
    ]
    for url, payload in admin_fuzz:
        payload["csrfmiddlewaretoken"] = csrf(admin)
        resp = admin.post(url, payload)
        check(f"后台非法参数不 500：{url}", resp.status_code < 500, f"status={resp.status_code}")
    user_fuzz = [
        ("/region/children/?pid=abc", None),
        ("/user/address/?id=abc", None),
        ("/user/aftersale/?status=abc", None),
        ("/user/aftersale/apply/?order_detail_id=abc", None),
        ("/user/address/save/", {"id": "abc", "name": "参数"}),
        ("/user/address/delete/", {"id": "abc"}),
        ("/user/aftersale/cancel/", {"id": "abc"}),
        ("/api/user/address/save/", {"id": "abc", "name": "参数"}),
        ("/api/user/address/delete/", {"id": "abc"}),
    ]
    for url, payload in user_fuzz:
        if payload is None:
            resp = client.get(url)
        else:
            resp = client.post(url, dict(payload, csrfmiddlewaretoken=csrf(client)))
        check(f"用户入口非法参数不 500：{url}", resp.status_code < 500, f"status={resp.status_code}")

    admin_fuzz2 = [
        ("/admin/aftersale/?status=abc", None),
        ("/admin/notify/?tab=sms&status=abc", None),
        ("/admin/aftersale/operate/", {"id": "abc", "action": "agree"}),
        ("/admin/aftersale/operate/", {"id": "abc", "action": "refuse", "refuse_reason": "x"}),
    ]
    for url, payload in admin_fuzz2:
        if payload is None:
            resp = admin.get(url)
        else:
            resp = admin.post(url, dict(payload, csrfmiddlewaretoken=csrf(admin)))
        check(f"后台入口非法参数不 500：{url}", resp.status_code < 500, f"status={resp.status_code}")

    Goods.objects.filter(title="参数测试商品").delete()
    from apps.goods.models import GoodsCategory

    GoodsCategory.objects.filter(name="参数测试分类").delete()

    print("\n== 9.4 纯 API 客户端获取 CSRF Token ==")
    api_csrf = Client(enforce_csrf_checks=True)
    ret = api_csrf.get("/api/csrf/").json()
    api_token = (ret.get("data") or {}).get("csrf_token", "")
    check("CSRF Token 接口可匿名获取", ret["code"] == 0 and len(api_token) >= 32, api_token[:8])
    check("CSRF Token 同时下发 cookie", "shopxo_csrftoken" in api_csrf.cookies)
    ret = api_csrf.post("/api/user/login/", {"accounts": "demo", "pwd": "123456"}).json()
    check("API 登录成功（登录接口豁免 CSRF）", ret["code"] == 0, ret["msg"])
    resp = api_csrf.post("/api/cart/save/", {"goods_id": goods.id, "stock": 1})
    check("缺少 Token 的 API 写接口返回 403", resp.status_code == 403, f"status={resp.status_code}")
    resp = api_csrf.post("/api/cart/save/", {"goods_id": goods.id, "stock": 1},
                         HTTP_X_CSRFTOKEN=api_token)
    check("携带 X-CSRFToken 的 API 写接口成功", resp.json()["code"] == 0, resp.content.decode()[:60])
    Cart.objects.filter(user_id=user.id, goods_id=goods.id).delete()

    print("\n== 10. 真实支付渠道（本地密钥自测） ==")
    import base64
    import json as _json
    import time as _time
    from decimal import Decimal

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    from services import aftersale  # noqa: F401  确保服务可导入
    from services import order as order_service
    from services import pay as pay_service
    from services import pay_alipay, pay_wechat
    from services import plugins as plugin_service

    def gen_keypair():
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        private_pem = key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode()
        public_pem = key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode()
        return private_pem, public_pem

    def make_order(prefix: str) -> Order:
        now = int(_time.time())
        no = f"{prefix}{now}"
        return Order.objects.create(
            order_no=no, user_id=user.id, payment_id=payment.id, status=1, pay_status=0,
            buy_number_count=1, price=Decimal("100.00"), total_price=Decimal("100.00"),
            pay_price=Decimal("0.00"), refund_price=Decimal("0.00"),
            add_time=now, upd_time=now,
        )

    # 渠道未配置时收银台不可用（默认不允许回退模拟支付）
    check("支付宝未配置时收银台不可用", "暂不可用" in pay_service.channel_hint("Alipay"))

    merchant_private, _merchant_public = gen_keypair()   # 商户/应用私钥
    alipay_private, alipay_public = gen_keypair()        # 模拟支付宝平台密钥
    plugin_service.save_config("alipay", {
        "app_id": "2021000000000000",
        "merchant_private_key": merchant_private,
        "alipay_public_key": alipay_public,
        "gateway": "https://openapi.alipay.com/gateway.do",
        "notify_url": "",
    })
    check("支付宝密钥配置生效", plugin_service.is_configured("alipay"))
    check("支付宝渠道不再回退", pay_service.channel_hint("Alipay") == "")

    alipay_payment = Payment.objects.filter(payment="Alipay").first()
    order_alipay = make_order("ALIPAYTEST")
    ret = pay_service.pay_begin(user, [order_alipay.id], alipay_payment.id, "pc",
                               base_url="http://testserver/")
    url = (ret.get("data") or {}).get("gateway_url", "")
    check("支付宝下单返回网关地址", ret["code"] == 0 and "alipay.trade.page.pay" in url, ret["msg"])
    check("支付宝下单签名已生成", "sign=" in url and "sign_type=RSA2" in url)
    pay_log_alipay = PayLog.objects.filter(user_id=user.id).order_by("-id").first()

    notify_params = {
        "app_id": "2021000000000000",
        "out_trade_no": pay_log_alipay.log_no,
        "trade_no": "2026123122001400000001",
        "trade_status": "TRADE_SUCCESS",
        "total_amount": "100.00",
        "buyer_logon_id": "demo@shopxo.local",
        "notify_time": _time.strftime("%Y-%m-%d %H:%M:%S"),
        "sign_type": "RSA2",
    }
    notify_params["sign"] = pay_alipay.rsa2_sign(
        pay_alipay.sign_content(notify_params), alipay_private
    )
    ret = pay_service.pay_notify("Alipay", notify_params)
    order_alipay.refresh_from_db()
    check("支付宝回调验签通过", ret["code"] == 0, ret["msg"])
    check("支付宝回调推进订单支付", order_alipay.pay_status == 1, f"pay_status={order_alipay.pay_status}")

    bad_params = dict(notify_params)
    bad_params["total_amount"] = "99.00"
    ret = pay_service.pay_notify("Alipay", bad_params)
    check("支付宝篡改参数验签失败", ret["code"] != 0, ret["msg"])

    # 微信支付回调：平台私钥签名 + AES-256-GCM 加密 resource
    platform_private, platform_public = gen_keypair()
    api_v3_key = "s" * 32
    plugin_service.save_config("weixin", {
        "app_id": "wxtest0000000000",
        "mch_id": "1900000001",
        "merchant_serial_no": "5157F09EFDC096DE15EBE81A47057A72",
        "merchant_private_key": merchant_private,
        "api_v3_key": api_v3_key,
        "platform_public_key": platform_public,
        "notify_url": "https://example.com/pay/notify/WeChat/",
    })
    check("微信渠道配置生效", plugin_service.is_configured("weixin"))

    wechat_payment = Payment.objects.filter(payment="WeChat").first()
    order_wechat = make_order("WECHATTEST")
    ret = order_service.order_pay_log_create(user, [order_wechat], wechat_payment, "pc")
    pay_log_wechat = PayLog.objects.filter(log_no=ret["data"]["log_no"]).first()

    plain = _json.dumps({
        "out_trade_no": pay_log_wechat.log_no,
        "transaction_id": "4200000000202612310000000001",
        "trade_state": "SUCCESS",
        "amount": {"total": 10000, "currency": "CNY"},
        "payer": {"openid": "oUpF8uMuAJO_M2pxb1Q9zNjWeS6o"},
    }, ensure_ascii=False)
    resource_nonce = "abcdef123456"
    associated_data = "transaction"
    ciphertext = AESGCM(api_v3_key.encode()).encrypt(
        resource_nonce.encode(), plain.encode(), associated_data.encode()
    )
    notify_body = _json.dumps({
        "id": "EV-2026123100000001",
        "event_type": "TRANSACTION.SUCCESS",
        "resource": {
            "algorithm": "AEAD_AES_256_GCM",
            "ciphertext": base64.b64encode(ciphertext).decode(),
            "nonce": resource_nonce,
            "associated_data": associated_data,
        },
    })
    wx_timestamp = str(int(_time.time()))
    wx_nonce = "NONCE20261231"
    wx_signature = pay_wechat.notify_signature(
        wx_timestamp, wx_nonce, notify_body, platform_private
    )
    resp = client.post("/pay/notify/WeChat/", data=notify_body, content_type="application/json", HTTP_WECHATPAY_TIMESTAMP=wx_timestamp,
                       HTTP_WECHATPAY_NONCE=wx_nonce, HTTP_WECHATPAY_SIGNATURE=wx_signature,
                       HTTP_WECHATPAY_SERIAL="5157F09EFDC096DE15EBE81A47057A72")
    order_wechat.refresh_from_db()
    check("微信回调返回 SUCCESS", '"SUCCESS"' in resp.content.decode(), resp.content[:80])
    check("微信回调推进订单支付", order_wechat.pay_status == 1, f"pay_status={order_wechat.pay_status}")

    resp = client.post("/pay/notify/WeChat/", data=notify_body, content_type="application/json",
                       HTTP_WECHATPAY_TIMESTAMP=wx_timestamp, HTTP_WECHATPAY_NONCE=wx_nonce,
                       HTTP_WECHATPAY_SIGNATURE="bad-signature")
    check("微信错误签名被拒绝", '"FAIL"' in resp.content.decode())

    # 平台公钥缺失必须视为未配置（否则会跳过验签）
    wechat_saved = plugin_service.config("weixin")
    plugin_service.save_config("weixin", {**wechat_saved, "platform_public_key": ""})
    check("微信缺平台公钥视为未配置", not plugin_service.is_configured("weixin"))
    plugin_service.save_config("weixin", wechat_saved)

    # 时间戳过期
    stale_ts = str(int(_time.time()) - 3600)
    stale_sig = pay_wechat.notify_signature(stale_ts, wx_nonce, notify_body, platform_private)
    resp = client.post("/pay/notify/WeChat/", data=notify_body, content_type="application/json",
                       HTTP_WECHATPAY_TIMESTAMP=stale_ts, HTTP_WECHATPAY_NONCE=wx_nonce,
                       HTTP_WECHATPAY_SIGNATURE=stale_sig)
    check("微信过期时间戳被拒绝", "过期" in resp.content.decode(), resp.content[:80])

    # 商户号不匹配
    plain_bad = _json.dumps({
        "out_trade_no": pay_log_wechat.log_no,
        "mchid": "1900000002",
        "trade_state": "SUCCESS",
        "amount": {"total": 10000},
    }, ensure_ascii=False)
    cipher_bad = AESGCM(api_v3_key.encode()).encrypt(
        resource_nonce.encode(), plain_bad.encode(), associated_data.encode()
    )
    body_bad = _json.dumps({
        "id": "EV-2026123100000002",
        "event_type": "TRANSACTION.SUCCESS",
        "resource": {
            "algorithm": "AEAD_AES_256_GCM",
            "ciphertext": base64.b64encode(cipher_bad).decode(),
            "nonce": resource_nonce,
            "associated_data": associated_data,
        },
    })
    sig_bad = pay_wechat.notify_signature(wx_timestamp, wx_nonce, body_bad, platform_private)
    resp = client.post("/pay/notify/WeChat/", data=body_bad, content_type="application/json",
                       HTTP_WECHATPAY_TIMESTAMP=wx_timestamp, HTTP_WECHATPAY_NONCE=wx_nonce,
                       HTTP_WECHATPAY_SIGNATURE=sig_bad)
    check("微信商户号不匹配被拒绝", "商户号" in resp.content.decode(), resp.content[:80])

    # 复位为未配置，保持演示环境走模拟支付
    plugin_service.save_config("alipay", {"app_id": "", "merchant_private_key": "", "alipay_public_key": ""})
    plugin_service.save_config("weixin", {"app_id": "", "mch_id": "", "merchant_serial_no": "",
                                          "merchant_private_key": "", "api_v3_key": "",
                                          "platform_public_key": "", "notify_url": ""})
    check("清空密钥后渠道变为不可用", "暂不可用" in pay_service.channel_hint("WeChat"))

    print("\n== 10.1 未配置渠道回调安全 ==")
    ret = pay_service.pay_notify("Alipay", {"app_id": "1", "out_trade_no": "x", "sign": "x"})
    check("支付宝未配置拒绝回调", ret["code"] != 0 and "未配置" in ret["msg"], ret["msg"])
    ret = pay_service.pay_notify("WeChat", {"_body": "{}", "_headers": {}})
    check("微信未配置拒绝回调", ret["code"] != 0 and "未配置" in ret["msg"], ret["msg"])
    ret = pay_service.pay_notify("Alipay", {"mock": "1", "log_no": "x"})
    check("未开启调试开关时模拟回调被拒绝", ret["code"] != 0 and "未配置" in ret["msg"], ret["msg"])

    config_service.set_value("common_pay_mock_fallback_allow", "1")
    try:
        order_mock = make_order("MOCKBACK")
        ret = pay_service.pay_begin(user, [order_mock.id], alipay_payment.id, "pc")
        check("显式开启调试开关后允许回退模拟支付",
              ret["code"] == 0 and ret["data"].get("fallback") is True, ret.get("msg", ""))
        resp = client.post("/pay/notify/Alipay/", {
            "mock": "1", "log_no": ret["data"]["log_no"],
        }, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        order_mock.refresh_from_db()
        check("调试模式下模拟回调可完成支付",
              resp.json()["code"] == 0 and order_mock.pay_status == 1,
              f"code={resp.json()['code']}, pay_status={order_mock.pay_status}")
        anon_mock = Client()
        order_mock2 = make_order("MOCKBACK2")
        mock_log2 = order_service.order_pay_log_create(user, [order_mock2], alipay_payment, "pc")
        ret = anon_mock.post("/pay/notify/Alipay/", {
            "mock": "1", "log_no": mock_log2["data"]["log_no"],
        }, HTTP_X_REQUESTED_WITH="XMLHttpRequest").json()
        order_mock2.refresh_from_db()
        check("匿名模拟回调被拒绝", ret["code"] != 0 and order_mock2.pay_status == 0, ret["msg"])
    finally:
        config_service.set_value("common_pay_mock_fallback_allow", "0")

    print("\n== 10.2 真实渠道配置不完整时收银台禁用 ==")
    check("未开启调试开关时提示渠道不可用", "暂不可用" in pay_service.channel_hint("Alipay"),
          pay_service.channel_hint("Alipay"))
    codes = [p.payment for p in pay_service.available_payments()]
    check("未配置的真实渠道不出现在收银台", "Alipay" not in codes and "WeChat" not in codes,
          ",".join(codes))
    pay_log_before = PayLog.objects.count()
    order_blocked = make_order("N03BLOCK")
    ret = pay_service.pay_begin(user, [order_blocked.id], alipay_payment.id, "pc")
    check("选择未配置真实渠道下单被拒绝", ret["code"] != 0 and "不可用" in ret["msg"], ret["msg"])
    check("被拒绝时不生成支付日志", PayLog.objects.count() == pay_log_before,
          f"{pay_log_before} -> {PayLog.objects.count()}")
    channels = pay_service.check_channels()
    check("启动自检输出未配置渠道告警", any("Alipay" in item for item in channels),
          "; ".join(channels)[:80])
    hint_front = pay_service.channel_hint("Alipay")
    check("前台渠道提示不回显缺失配置项",
          "缺少" not in hint_front and "APPID" not in hint_front, hint_front)
    hint_admin = pay_service.payment_admin_hint(alipay_payment)
    check("后台渠道提示包含缺失配置项", "缺少" in hint_admin, hint_admin[:60])
    from django.core.checks import run_checks

    check_ids = [r.id for r in run_checks()]
    check("支付渠道系统检查已注册", "shopxo.W001" in check_ids, ",".join(check_ids)[:60])

    # H-2：设置 REDIS_URL 但缺少 redis 包时启动即失败（用假的 redis 模块模拟缺失）
    import subprocess

    fake_redis_dir = "/tmp/shopxo_fake_redis"
    os.makedirs(fake_redis_dir, exist_ok=True)
    with open(os.path.join(fake_redis_dir, "redis.py"), "w", encoding="utf-8") as fh:
        fh.write("raise ImportError('simulated missing redis')\n")
    env = dict(os.environ)
    env["SHOPXO_REDIS_URL"] = "redis://127.0.0.1:6379/15"
    env["PYTHONPATH"] = fake_redis_dir + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run([sys.executable, "-c", "import django; django.setup()"],
                          cwd=BASE_DIR, env=env, capture_output=True, text=True)
    output = (proc.stderr or "") + (proc.stdout or "")
    check("配置 REDIS_URL 但缺 redis 包时启动即失败并提示",
          proc.returncode != 0 and "pip install redis" in output, output[-120:])

    # J-4：redis 包存在但服务不可达时，启动 ping 失败并明确报错
    fake_redis_unreachable = "/tmp/shopxo_fake_redis_unreachable"
    os.makedirs(fake_redis_unreachable, exist_ok=True)
    with open(os.path.join(fake_redis_unreachable, "redis.py"), "w", encoding="utf-8") as fh:
        fh.write(
            "class Redis:\n"
            "    @classmethod\n"
            "    def from_url(cls, *args, **kwargs):\n"
            "        return cls()\n"
            "\n"
            "    def ping(self):\n"
            "        raise RuntimeError('connection refused')\n"
        )
    env2 = dict(os.environ)
    env2["SHOPXO_REDIS_URL"] = "redis://127.0.0.1:6399/0"
    env2["PYTHONPATH"] = fake_redis_unreachable + os.pathsep + env2.get("PYTHONPATH", "")
    proc2 = subprocess.run([sys.executable, "-c", "import django; django.setup()"],
                           cwd=BASE_DIR, env=env2, capture_output=True, text=True)
    output2 = (proc2.stderr or "") + (proc2.stdout or "")
    check("Redis 不可达时启动即失败并提示无法连接",
          proc2.returncode != 0 and "无法连接" in output2, output2[-120:])

    # J-1：首页公告与站点关闭原因富文本清洗
    original_notice = config_service.get("common_shop_notice", "")
    config_service.set_value("common_shop_notice", '<script>alert("notice")</script><p>公告正文</p>')
    home_html = client.get("/").content.decode()
    check("首页公告富文本清洗", 'alert("notice")' not in home_html and "公告正文" in home_html)
    config_service.set_value("common_shop_notice", original_notice)

    original_reason = config_service.get("home_site_close_reason", "")
    config_service.set_value("home_site_close_reason",
                             '<script>alert("closed")</script><b>维护中</b><img src=x onerror=alert(1)>')
    config_service.set_value("home_site_web_state", "0")
    try:
        closed_resp = client.get("/")
        closed_html = closed_resp.content.decode()
        check("站点关闭原因清洗（基础标签）",
              closed_resp.status_code == 503 and 'alert("closed")' not in closed_html
              and "onerror" not in closed_html and "<b>维护中</b>" in closed_html,
              f"status={closed_resp.status_code}")
    finally:
        config_service.set_value("home_site_web_state", "1")
        config_service.set_value("home_site_close_reason", original_reason)

    print("\n== 11. 短信 / 邮件验证码 ==")
    from apps.core.models import EmailLog, SmsLog
    from services import notify as notify_service

    api_client = Client()
    ret = api_client.post("/api/user/code/send/", {
        "account": "13800000000", "channel": "sms", "scene": "login",
    }).json()
    check("短信验证码发送成功", ret["code"] == 0, ret["msg"])
    sms_code = notify_service.peek_code("sms", "13800000000", "login")
    check("验证码为 6 位数字", len(sms_code) == 6 and sms_code.isdigit(), sms_code)
    check("短信日志已写入", SmsLog.objects.filter(mobile="13800000000", status=1).exists())
    sms_row = SmsLog.objects.filter(mobile="13800000000", status=1).order_by("-id").first()
    check("短信日志验证码脱敏",
          sms_row is not None
          and sms_code not in sms_row.template_var
          and sms_code not in sms_row.request_params
          and sms_code not in sms_row.response_data,
          (sms_row.template_var if sms_row else "")[:60])

    from unittest import mock as mock_lib

    from django.test import override_settings

    blocked_mobile = "13700000001"
    with override_settings(DEBUG=False), \
            mock_lib.patch.object(notify_service.config_service, "get", return_value="0"), \
            mock_lib.patch.dict(os.environ, {"SHOPXO_SMS_DEBUG": ""}):
        blocked = notify_service.send_sms(blocked_mobile, "654321", "login")
    check("生产环境拒绝短信调试模式", blocked["code"] != 0 and "调试模式" in blocked["msg"], blocked["msg"])
    blocked_row = SmsLog.objects.filter(mobile=blocked_mobile).order_by("-id").first()
    check("被拒绝的调试短信不落明文验证码",
          blocked_row is not None and blocked_row.status == 2
          and "654321" not in blocked_row.request_params
          and "654321" not in blocked_row.template_var,
          f"status={getattr(blocked_row, 'status', None)}")

    ret = api_client.post("/api/user/code/send/", {
        "account": "13800000000", "channel": "sms", "scene": "login",
    }).json()
    check("60 秒内重复发送被限频", ret["code"] != 0 and "频繁" in ret["msg"], ret["msg"])

    ret = api_client.post("/api/user/login/code/", {
        "account": "13800000000", "code": "000000" if sms_code != "000000" else "111111",
    }).json()
    check("错误验证码被拒绝", ret["code"] != 0, ret["msg"])
    ret = api_client.post("/api/user/login/code/", {
        "account": "13800000000", "code": sms_code,
    }).json()
    check("验证码登录成功", ret["code"] == 0, ret["msg"])
    ret = api_client.post("/api/user/login/code/", {
        "account": "13800000000", "code": sms_code,
    }).json()
    check("验证码使用后失效", ret["code"] != 0, ret["msg"])

    ret = api_client.post("/api/user/code/send/", {
        "account": "demo@shopxo.local", "channel": "email", "scene": "register",
    }).json()
    check("邮件验证码发送成功", ret["code"] == 0, ret["msg"])
    check("邮件日志已写入", EmailLog.objects.filter(email="demo@shopxo.local", status=1).exists())

    mail_ret = notify_service.send_email("mask@shopxo.local", "246810", "login")
    mail_row = EmailLog.objects.filter(email="mask@shopxo.local").order_by("-id").first()
    check("邮件调试模式发送成功", mail_ret["code"] == 0, mail_ret["msg"])
    check("邮件日志验证码脱敏",
          mail_row is not None
          and "246810" not in mail_row.template_var
          and "246810" not in mail_row.template_value,
          (mail_row.template_var if mail_row else "")[:60])

    blocked_email = "blocked@shopxo.local"
    with override_settings(DEBUG=False), \
            mock_lib.patch.object(notify_service.config_service, "get", return_value="0"), \
            mock_lib.patch.dict(os.environ, {"SHOPXO_EMAIL_DEBUG": ""}):
        blocked_mail = notify_service.send_email(blocked_email, "135790", "login")
    check("生产环境拒绝邮件调试模式",
          blocked_mail["code"] != 0 and "调试模式" in blocked_mail["msg"], blocked_mail["msg"])
    blocked_mail_row = EmailLog.objects.filter(email=blocked_email).order_by("-id").first()
    check("被拒绝的调试邮件不落明文验证码",
          blocked_mail_row is not None and blocked_mail_row.status == 2
          and "135790" not in blocked_mail_row.template_value
          and "135790" not in blocked_mail_row.template_var,
          f"status={getattr(blocked_mail_row, 'status', None)}")

    ret = api_client.post("/api/user/code/send/", {
        "account": "13900000009", "channel": "sms", "scene": "register",
    }).json()
    reg_code = notify_service.peek_code("sms", "13900000009", "register")
    ret = api_client.post("/api/user/register/", {
        "username": "codetest", "pwd": "123456", "pwd_confirm": "123456",
        "mobile": "13900000009", "code": reg_code,
    }).json()
    if ret["code"] != 0 and "已存在" in ret["msg"]:
        check("带验证码注册（帐号已存在时提示）", True, ret["msg"])
    else:
        check("带验证码注册成功", ret["code"] == 0, ret["msg"])
    check("通知日志页可访问（短信）", admin.get("/admin/notify/?tab=sms").status_code == 200)
    check("通知日志页可访问（邮件）", admin.get("/admin/notify/?tab=email").status_code == 200)

    if restore_stock:
        Goods.objects.filter(id=restore_stock[0]).update(inventory=restore_stock[1])
        for base_id, inventory in restore_stock[2]:
            GoodsSpecBase.objects.filter(id=base_id).update(inventory=inventory)

    print("\n" + "=" * 60)
    if FAILS:
        print(f"失败 {len(FAILS)} 项：" + "、".join(FAILS))
        return 1
    print("全部检查通过 ✅")
    return 0


if __name__ == "__main__":
    sys.exit(main())
