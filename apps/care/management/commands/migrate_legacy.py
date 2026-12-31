"""把 djangosite（xsapp_admin 库）的养老小程序全量数据迁移进 ShopXO。

迁移口径（与 apps/care/api.py 适配层配套）：
- 商品 key -> Goods.coding；分类/子分类 key -> GoodsCategory.key
- type/unit/duration/tag/specs/flow/guarantees -> GoodsParams(scope=1)
- 价格 -> GoodsSpecBase.price/original_price + Goods.price/min_price 冗余
- 图片 p<N> -> /assets/goods/goods-<N>.png（小程序本地包资源）
- 订单状态字符串 -> ShopXO 整数 status/pay_status；旧订单号保留在 order_no
- 服务订单额外建 Booking（日期/时段/人员）；已评价订单建 GoodsComments
- 时间字符串 "YYYY-MM-DD HH:MM:SS" -> Unix 秒时间戳
- 订单 user_note 加「【测试数据】」前缀（owner 要求标记为测试）

源库连接走环境变量 LEGACY_DB_*（默认 xsapp/xsapp_admin@127.0.0.1）。
重复执行会拒绝；--force 先清空本命令写入的业务表再迁移。
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from decimal import Decimal

import pymysql
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.care.models import Banner, Booking, Feedback, HotKeyword, ServicePoint, Staff, TimeSlot
from apps.cart.models import Cart
from apps.goods.models import (
    Goods,
    GoodsBrowse,
    GoodsCategory,
    GoodsCategoryJoin,
    GoodsComments,
    GoodsFavor,
    GoodsParams,
    GoodsPhoto,
    GoodsSpecBase,
)
from apps.order.models import Order, OrderAddress, OrderDetail
from apps.user.models import SearchHistory, User, UserAddress

STATUS_MAP = {
    "pending_pay": {"status": 1, "pay_status": 0},
    "pending_send": {"status": 2, "pay_status": 1},
    "pending_service": {"status": 2, "pay_status": 1},
    "pending_receive": {"status": 3, "pay_status": 1},
    "pending_comment": {"status": 4, "pay_status": 1, "user_is_comments": 0},
    "completed": {"status": 4, "pay_status": 1},
    "refund": {"status": 4, "pay_status": 2},
    "cancelled": {"status": 5, "pay_status": 0},
}

WIPE_MODELS = [
    Order, OrderDetail, OrderAddress, GoodsComments, Booking, Cart, GoodsFavor, GoodsBrowse,
    Goods, GoodsSpecBase, GoodsParams, GoodsPhoto, GoodsCategory, GoodsCategoryJoin,
    SearchHistory, UserAddress, Feedback, Banner, HotKeyword, ServicePoint, TimeSlot, Staff,
]


def ts(text, fallback=0):
    if not text:
        return fallback
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M:%S").timestamp())


def goods_image(key: str) -> str:
    num = key.lstrip("p").strip("0") or "0"
    return f"/assets/goods/goods-{num}.png"


def normalize_image(path: str) -> str:
    m = re.search(r"/assets/goods/p(\d+)\.png$", path or "")
    return f"/assets/goods/goods-{m.group(1)}.png" if m else path or ""


def num_of(product_id) -> int:
    text = str(product_id)
    return int(text.lstrip("p")) if text.startswith("p") else int(text)


def dec(value) -> Decimal:
    return Decimal(str(value))


class Command(BaseCommand):
    help = "把 xsapp_admin（djangosite 养老小程序库）全量数据迁移进 ShopXO"

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="清空本命令写入的业务表后重新迁移")

    def handle(self, *args, **options):
        conn = pymysql.connect(
            host=os.environ.get("LEGACY_DB_HOST", "127.0.0.1"),
            port=int(os.environ.get("LEGACY_DB_PORT", "3306")),
            user=os.environ.get("LEGACY_DB_USER", "xsapp"),
            password=os.environ.get("LEGACY_DB_PASSWORD", "xsapp_pass_2026"),
            database=os.environ.get("LEGACY_DB_NAME", "xsapp_admin"),
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
        )
        with conn:
            with transaction.atomic():
                self.run(conn, force=options["force"])

    # ----------------------------------------------------------------
    def run(self, conn, force):
        cur = conn.cursor()

        if force:
            self.wipe()
        elif Goods.objects.filter(coding__regex=r"^p\d+$").exists():
            self.stdout.write(self.style.ERROR(
                "已检测到迁移过的商品数据（coding p1...）。如需重跑请加 --force。"
            ))
            return

        cur.execute("SELECT id, phone, nickname, created_at, updated_at FROM xsapi_user ORDER BY id")
        users = cur.fetchall()

        # 分类（顶层 + 子分类），沿用源库 id 便于关联
        cur.execute("SELECT id, `key`, name, icon, `desc`, sort FROM catalog_category ORDER BY id")
        cats = cur.fetchall()
        cur.execute("SELECT id, `key`, name, icon, category_id FROM catalog_subcategory ORDER BY id")
        subs = cur.fetchall()

        cur.execute(
            "SELECT id, `key`, name, type, price, original_price, sales, tag, unit, duration,"
            " sub, short, detail, specs, extra, category_id FROM catalog_product ORDER BY id"
        )
        products = {row["id"]: row for row in cur.fetchall()}

        # 时段 / 人员 / 服务点 / 轮播 / 热词
        cur.execute("SELECT id, `key`, label, remaining, sort FROM xsapi_timeslot ORDER BY sort, id")
        slots = cur.fetchall()
        cur.execute("SELECT id, `key`, name, description, short, sort FROM xsapi_staff ORDER BY sort, id")
        staffs = cur.fetchall()
        cur.execute("SELECT id, `key`, name, address, hours, phone, latitude, longitude, tags FROM catalog_servicepoint ORDER BY id")
        points = cur.fetchall()
        cur.execute("SELECT id, `key`, img, title, sub, action, target, sort FROM xsapi_banner ORDER BY sort, id")
        banners = cur.fetchall()
        cur.execute("SELECT id, word, sort FROM xsapi_hotkeyword ORDER BY sort, id")
        keywords = cur.fetchall()

        cur.execute("SELECT * FROM xsapi_order ORDER BY id")
        orders = cur.fetchall()

        # ---- 用户（沿用源 id；游客 phone=NULL -> mobile=""）----
        for row in users:
            User.objects.create(
                id=row["id"],
                username=f"xsapp{row['id']}",
                nickname=row["nickname"],
                mobile=row["phone"] or "",
                status=0,
                add_time=ts(row["created_at"]),
                upd_time=ts(row["updated_at"]),
            )

        # ---- 分类（顶层沿用源 id；子分类源 id 与顶层重叠，改用新序号）----
        now_ts = int(datetime.now().timestamp())
        for row in cats:
            GoodsCategory.objects.create(
                id=row["id"], pid=0, key=row["key"], name=row["name"],
                icon=row["icon"], describe=row["desc"], sort=row["sort"],
                is_enable=1, add_time=now_ts,
            )
        sub_by_name: dict[tuple[str, int], dict] = {}
        sub_new_id: dict[int, int] = {}
        next_id = len(cats) + 1
        for row in subs:
            GoodsCategory.objects.create(
                id=next_id, pid=row["category_id"], key=row["key"], name=row["name"],
                icon=row["icon"], sort=0, is_enable=1, add_time=now_ts,
            )
            sub_new_id[row["id"]] = next_id
            sub_by_name[(row["name"], row["category_id"])] = row
            next_id += 1

        # ---- 商品 ----
        for row in products.values():
            extra = json.loads(row["extra"] or "{}")
            goods = Goods.objects.create(
                id=row["id"],
                coding=row["key"],
                title=row["name"],
                simple_desc=row["short"][:230],
                content_web=row["detail"],
                images=goods_image(row["key"]),
                sales_count=row["sales"],
                price=f"单值:{row['price']}",
                original_price=f"单值:{row['original_price']}",
                min_price=dec(row["price"]),
                max_price=dec(row["price"]),
                min_original_price=dec(row["original_price"]),
                max_original_price=dec(row["original_price"]),
                inventory=100 if row["type"] == "goods" else 0,
                is_deduction_inventory=0,
                is_shelves=1,
                is_delete_time=0,
                inventory_unit=row["unit"],
                add_time=int(datetime.now().timestamp()),
            )
            GoodsSpecBase.objects.create(
                goods_id=row["id"], price=dec(row["price"]),
                original_price=dec(row["original_price"]),
                inventory=100, coding=row["key"],
            )
            params = {
                "type": row["type"],
                "unit": row["unit"],
                "duration": row["duration"],
                "tag": row["tag"],
                "specs": row["specs"],
                "flow": json.dumps(extra.get("flow", []), ensure_ascii=False),
                "guarantees": json.dumps(extra.get("guarantees", []), ensure_ascii=False),
            }
            for name, value in params.items():
                GoodsParams.objects.create(
                    goods_id=row["id"], scope=1, data_type=0,
                    name=name, value=str(value)[:230],
                )
            GoodsPhoto.objects.create(goods_id=row["id"], images=goods_image(row["key"]), is_show=1)
            sub = sub_by_name.get((row["sub"], row["category_id"]))
            if sub:
                GoodsCategoryJoin.objects.create(goods_id=row["id"], category_id=sub_new_id[sub["id"]])

        # ---- 时段 / 人员 / 服务点 / 轮播 / 热词 ----
        slot_by_label = {row["label"]: row for row in slots}
        staff_by_name = {row["name"]: row for row in staffs}
        for row in slots:
            TimeSlot.objects.create(
                id=row["id"], key=row["key"], label=row["label"],
                capacity=row["remaining"], remaining=row["remaining"],
                is_enable=1, sort=row["sort"],
            )
        for row in staffs:
            Staff.objects.create(
                id=row["id"], key=row["key"], name=row["name"],
                description=row["description"], short=row["short"], sort=row["sort"],
            )
        for row in points:
            ServicePoint.objects.create(
                id=row["id"], key=row["key"], name=row["name"], address=row["address"],
                hours=row["hours"], phone=row["phone"],
                latitude=Decimal(str(row["latitude"])), longitude=Decimal(str(row["longitude"])),
                tags=row["tags"], is_enable=1, sort=row["id"],
            )
        for row in banners:
            Banner.objects.create(
                id=row["id"], title=row["title"], sub=row["sub"], image=row["img"],
                action=row["action"], target=row["target"], sort=row["sort"], is_enable=1,
            )
        for row in keywords:
            HotKeyword.objects.create(id=row["id"], word=row["word"], sort=row["sort"])

        # ---- 订单 + 明细 + 地址 + 预约 + 评价 ----
        cur.execute("SELECT * FROM xsapi_orderitem ORDER BY order_id, id")
        items_by_order: dict[str, list[dict]] = {}
        for row in cur.fetchall():
            items_by_order.setdefault(row["order_id"], []).append(row)

        cur.execute("SELECT * FROM xsapi_cartitem")
        carts = cur.fetchall()
        cur.execute("SELECT * FROM xsapi_favorite")
        favors = cur.fetchall()
        cur.execute("SELECT * FROM xsapi_viewhistory ORDER BY id")
        views = cur.fetchall()
        cur.execute("SELECT * FROM xsapi_searchhistory ORDER BY id")
        searches = cur.fetchall()
        cur.execute("SELECT * FROM xsapi_address ORDER BY id")
        addresses = cur.fetchall()
        cur.execute("SELECT * FROM xsapi_feedback ORDER BY id")
        feedbacks = cur.fetchall()

        for new_id, row in enumerate(orders, start=1):
            kind = row["kind"]
            mapping = STATUS_MAP.get(row["status"], {"status": 0, "pay_status": 0})
            created = ts(row["created_at"])
            updated = ts(row["updated_at"])
            order = Order.objects.create(
                id=new_id,
                order_no=row["id"],
                user_id=row["user_id"],
                buy_number_count=row["total_qty"],
                price=dec(row["total"]),
                total_price=dec(row["total"]),
                pay_price=dec(row["total"]) if mapping["pay_status"] == 1 else 0,
                refund_price=dec(row["total"]) if mapping["pay_status"] == 2 else 0,
                status=mapping["status"],
                pay_status=mapping["pay_status"],
                user_is_comments=mapping.get("user_is_comments", 0) or (updated if row["status"] == "completed" else 0),
                pay_time=created if mapping["pay_status"] == 1 else 0,
                confirm_time=created if mapping["pay_status"] == 1 else 0,
                cancel_time=updated if row["status"] == "cancelled" else 0,
                user_note=f"【测试数据】{row['remark']}",
                client_type="weixin",
                system_type="default",
                order_model=1 if kind == "service" else 0,
                add_time=created,
                upd_time=updated,
            )
            OrderAddress.objects.create(
                order_id=new_id, user_id=row["user_id"],
                name=row["contact_name"], tel=row["contact_phone"],
                address=row["address"][:200],
            )
            for item in items_by_order.get(row["id"], []):
                OrderDetail.objects.create(
                    order_id=new_id, user_id=row["user_id"], goods_id=num_of(item["product_id"]),
                    title=item["name"], images=normalize_image(item["image"]),
                    price=dec(item["price"]), buy_number=item["qty"],
                    total_price=dec(item["line_total"]),
                )
            if row["comment"]:
                GoodsComments.objects.create(
                    user_id=row["user_id"], order_id=new_id,
                    goods_id=num_of(items_by_order[row["id"]][0]["product_id"]) if items_by_order.get(row["id"]) else 0,
                    business_type="order", content=row["comment"][:255], rating=5,
                    is_show=1, add_time=updated,
                )
            if kind == "service" and row["service_date"]:
                slot = slot_by_label.get(row["time_slot"])
                staff = staff_by_name.get(row["staff_name"])
                Booking.objects.create(
                    order_id=new_id, user_id=row["user_id"],
                    service_date=row["service_date"],
                    time_slot_id=slot["id"] if slot else 0,
                    staff_id=staff["id"] if staff else 0,
                    note=row["staff_name"][:60],
                    add_time=created,
                )

        # ---- 购物车 / 收藏 / 浏览 / 搜索 / 地址簿 / 反馈 ----
        for row in carts:
            goods = products.get(row["product_id"])
            Cart.objects.create(
                user_id=row["user_id"], goods_id=row["product_id"],
                title=goods["name"] if goods else "",
                images=goods_image(goods["key"]) if goods else "",
                price=dec(goods["price"]) if goods else 0,
                stock=row["qty"], checked=1 if row["checked"] else 0,
                add_time=ts(row["updated_at"]),
            )
        for row in favors:
            GoodsFavor.objects.create(goods_id=row["product_id"], user_id=row["user_id"], add_time=ts(row["created_at"]))
        for row in views:
            GoodsBrowse.objects.create(goods_id=num_of(row["product_id"]), user_id=row["user_id"], access_count=1, add_time=ts(row["seen_at"]))
        for row in searches:
            SearchHistory.objects.create(user_id=row["user_id"], keywords=row["keyword"], add_time=ts(row["seen_at"]))
        for row in addresses:
            UserAddress.objects.create(
                user_id=row["user_id"], name=row["name"], tel=row["phone"],
                address=row["address"][:80], is_default=1, add_time=ts(row["updated_at"]),
            )
        for row in feedbacks:
            Feedback.objects.create(
                user_id=row["user_id"], type=row["type"], content=row["content"],
                contact=row["contact"], add_time=ts(row["created_at"]),
            )

        self.stdout.write(self.style.SUCCESS(
            f"迁移完成：用户 {len(users)}、分类 {len(cats)}+子分类 {len(subs)}、商品 {len(products)}、"
            f"订单 {len(orders)}（明细 {sum(len(v) for v in items_by_order.values())}）、"
            f"时段 {len(slots)}、人员 {len(staffs)}、服务点 {len(points)}、轮播 {len(banners)}、"
            f"购物车 {len(carts)}、收藏 {len(favors)}、浏览 {len(views)}、搜索 {len(searches)}、"
            f"地址 {len(addresses)}、反馈 {len(feedbacks)}、热词 {len(keywords)}。"
        ))

    def wipe(self):
        with transaction.atomic():
            for model in WIPE_MODELS:
                model.objects.all().delete()
            User.objects.filter(username__startswith="xsapp").delete()
        self.stdout.write(self.style.WARNING("--force：已清空既有迁移数据。"))