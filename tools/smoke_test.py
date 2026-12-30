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
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "shopxo.settings")
django.setup()

from django.test.utils import setup_test_environment  # noqa: E402

from apps.goods.models import Goods, GoodsSpecBase  # noqa: E402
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


def main() -> int:
    user = User.objects.filter(username="demo").first()
    if not user:
        print("缺少演示用户，请先执行 python manage.py seed_demo")
        return 1
    address = UserAddress.objects.filter(user_id=user.id).first()
    goods = Goods.objects.filter(is_shelves=1, is_delete_time=0, is_exist_many_spec=0).order_by("id").first()
    if not goods:
        print("缺少可售商品，请先执行 python manage.py import_shopxo")
        return 1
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

    print("\n== 2. 用户登录 ==")
    client.get("/user/login/")
    resp = client.post("/user/login/", {
        "accounts": "demo", "pwd": "123456", "referer": "/user/", "csrfmiddlewaretoken": csrf(client),
    })
    check("登录跳转成功", resp.status_code == 302)
    check("用户中心可访问", client.get("/user/").status_code == 200)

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
        check("支付后库存已扣减", base.inventory == inventory_before - 2,
              f"{inventory_before} -> {base.inventory}")

    print("\n== 7. 后台管理 ==")
    admin = Client()
    admin.get("/admin/login/")
    resp = admin.post("/admin/login/", {"accounts": "admin", "pwd": "shopxo", "csrfmiddlewaretoken": csrf(admin)})
    check("管理员登录成功", resp.status_code == 302)
    check("仪表盘可访问", admin.get("/admin/").status_code == 200)
    check("商品管理可访问", admin.get("/admin/goods/").status_code == 200)
    check("分类管理可访问", admin.get("/admin/category/").status_code == 200)
    check("品牌管理可访问", admin.get("/admin/brand/").status_code == 200)
    check("订单管理可访问", admin.get("/admin/order/").status_code == 200)
    check("用户管理可访问", admin.get("/admin/user/").status_code == 200)
    check("支付方式可访问", admin.get("/admin/payment/").status_code == 200)
    check("站点设置可访问", admin.get("/admin/setting/").status_code == 200)

    print("\n== 7.1 插件市场 / 支付插件机制 ==")
    from apps.plugins.models import Plugins
    from services import pay as pay_service
    from services import plugins as plugin_service

    check("插件市场可访问", admin.get("/admin/plugin/").status_code == 200)
    check("插件配置页可访问", admin.get("/admin/plugin/config/alipay/").status_code == 200)
    check("内置插件已落库", Plugins.objects.filter(plugins="alipay").exists())
    codes = [p.payment for p in pay_service.available_payments()]
    check("支付方式来自插件注册表", "MockPay" in codes, ",".join(codes))
    plugin_service.enable("alipay", False)
    codes = [p.payment for p in pay_service.available_payments()]
    check("停用支付宝插件后前台隐藏该渠道", "Alipay" not in codes, ",".join(codes))
    plugin_service.enable("alipay", True)
    codes = [p.payment for p in pay_service.available_payments()]
    check("启用后渠道恢复", "Alipay" in codes, ",".join(codes))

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

    print("\n" + "=" * 60)
    if FAILS:
        print(f"失败 {len(FAILS)} 项：" + "、".join(FAILS))
        return 1
    print("全部检查通过 ✅")
    return 0


if __name__ == "__main__":
    sys.exit(main())
