"""初始化演示数据：支付方式、演示用户与收货地址、示例文章。

原系统的支付方式由支付插件安装后写入 sxo_payment，SQL 脚本中不含该表数据，
重构版内置模拟支付渠道，因此在此补齐；同时创建一个可登录的演示买家账号。
"""
from __future__ import annotations

from decimal import Decimal

from django.core.management.base import BaseCommand

from apps.core.models import Article, ArticleCategory
from apps.order.models import Payment
from apps.user.models import User, UserAddress
from services import config as config_service
from services.common import now_ts
from services.user import pwd_encrypt, random_salt

PAYMENTS = [
    {"name": "模拟支付", "payment": "MockPay", "desc": "本地模拟支付渠道，用于演示支付流程", "sort": 0},
    {"name": "支付宝", "payment": "Alipay", "desc": "支付宝（演示环境走模拟网关）", "sort": 1},
    {"name": "微信支付", "payment": "WeChat", "desc": "微信支付（演示环境走模拟网关）", "sort": 2},
    {"name": "货到付款", "payment": "CashPayment", "desc": "线下支付方式，下单即视为已收款", "sort": 3},
]


class Command(BaseCommand):
    help = "初始化 ShopXO Django 版演示数据（支付方式、演示账号、文章）"

    def handle(self, *args, **options):
        now = now_ts()

        for item in PAYMENTS:
            Payment.objects.update_or_create(
                payment=item["payment"],
                defaults={
                    "name": item["name"],
                    "desc": item["desc"],
                    "sort": item["sort"],
                    "is_enable": 1,
                    "is_open_user": 1,
                    "logo": "",
                    "author": "ShopXO Django",
                    "version": "1.0.0",
                    "apply_terminal": "pc,h5",
                    "apply_terminal_old": "",
                    "upd_time": now,
                },
            )
        self.stdout.write(f"支付方式已就绪：{len(PAYMENTS)} 个")

        # 同步内置插件（支付/短信/邮件）到 sxo_plugins，形成插件市场数据
        from services.plugins import sync_builtin

        self.stdout.write(f"内置插件已同步：{sync_builtin()} 个")

        # 多语言：补齐内置语言包（已存在的记录不覆盖）
        from services.i18n import seed_all

        self.stdout.write(f"内置语言包已补齐：{seed_all()} 条")

        user, created = User.objects.get_or_create(
            username="demo",
            defaults={
                "nickname": "演示用户",
                "salt": random_salt(),
                "mobile": "13800000000",
                "email": "demo@shopxo.local",
                "gender": 0,
                "status": 0,
                "number_code": "10000001",
                "integral": 100,
                "add_time": now,
                "upd_time": now,
            },
        )
        if created:
            user.pwd = pwd_encrypt("123456", user.salt)
            user.save(update_fields=["pwd"])
            self.stdout.write("演示用户已创建：demo / 123456")

        if not UserAddress.objects.filter(user_id=user.id).exists():
            UserAddress.objects.create(
                user_id=user.id,
                alias="默认地址",
                name="演示用户",
                tel="13800000000",
                province=1,
                city=2,
                county=3,
                address="北京市东城区演示街道 1 号",
                is_default=1,
                add_time=now,
                upd_time=now,
            )
            self.stdout.write("演示收货地址已创建")

        category = ArticleCategory.objects.filter(is_enable=1).order_by("sort", "id").first()
        if not Article.objects.filter(title="ShopXO Django 重构版上线").exists():
            Article.objects.create(
                title="ShopXO Django 重构版上线",
                describe="原 ThinkPHP 电商系统迁移至 Django 框架，保留数据库结构与核心业务规则。",
                article_category_id=category.id if category else 0,
                is_enable=1,
                is_home_recommended=1,
                content="<p>本版本由 ShopXO v6.9.4（ThinkPHP 6）完整重构为 Django 工程，"
                        "覆盖商品、购物车、订单、支付、后台管理等核心链路。</p>",
                add_time=now,
                upd_time=now,
            )
            self.stdout.write("示例文章已创建")

        self._seed_design(now)

        self.stdout.write(self.style.SUCCESS("演示数据初始化完成"))

    def _seed_design(self, now: int) -> None:
        """DIY 装修演示数据：装修页面（默认未启用）、主题素材块、自定义页面。"""
        import json

        from apps.design.models import CustomView, Diy, ThemeData

        if not ThemeData.objects.filter(name="新春活动多图文").exists():
            ThemeData.objects.create(
                unique="theme_demo_banner", theme="default", view=-1, name="新春活动多图文", type=1,
                data=json.dumps({"items": [
                    {"image": "/static/images/goods-placeholder.svg", "url": "/category/", "title": "新春活动主会场"},
                    {"image": "/static/images/goods-placeholder.svg", "url": "/brand/", "title": "品牌联合特惠"},
                ]}, ensure_ascii=False),
                is_enable=1, add_time=now, upd_time=now,
            )
            self.stdout.write("主题素材块已创建")

        if not Diy.objects.filter(name="首页装修演示").exists():
            components = [
                {"type": "notice", "name": "公告条", "data": {"text": ""}},
                {"type": "banner", "name": "轮播图", "data": {"items": ""}},
                {"type": "category", "name": "分类导航", "data": {"limit": 8}},
                {"type": "goods", "name": "商品列表", "data": {"source": "hot", "limit": 8, "title": "热销推荐"}},
                {"type": "article", "name": "文章列表", "data": {"title": "商城资讯", "limit": 4}},
            ]
            Diy.objects.create(
                md5_key="demo_diy_home", name="首页装修演示",
                describe="后台 DIY 装修演示页面（默认未启用，启用后首页按此配置渲染）",
                config=json.dumps({"components": components}, ensure_ascii=False),
                is_enable=0, access_count=0, add_time=now, upd_time=now,
            )
            self.stdout.write("装修演示页面已创建")

        if not CustomView.objects.filter(name="关于我们").exists():
            CustomView.objects.create(
                name="关于我们",
                html_content='<div style="max-width:760px;margin:40px auto;padding:0 16px;font-family:sans-serif">'
                             '<h2>关于 ShopXO 商城</h2>'
                             '<p>本页面由后台「自定义页面」维护，对应原系统 sxo_custom_view 表。</p>'
                             '</div>',
                is_enable=1, is_header=0, is_footer=0, add_time=now, upd_time=now,
            )
            self.stdout.write("自定义页面已创建")

        # 演示环境默认值：未支付订单 30 分钟自动关单；短信/邮件调试模式默认关闭（生产必须显式开启）
        defaults = {
            "common_order_auto_close_time": "30",
            "common_sms_console_allow": "0",
            "common_email_console_allow": "0",
        }
        created = []
        for only_tag, value in defaults.items():
            if not config_service.get(only_tag):
                config_service.set_value(only_tag, value)
                created.append(only_tag)
        if created:
            self.stdout.write(f"站点配置默认值已写入：{', '.join(created)}")
