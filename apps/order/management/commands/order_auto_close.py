"""关闭超时未支付订单，释放下单时预占的库存。

用法：
    python manage.py order_auto_close                 # 按站点配置的分钟数执行
    python manage.py order_auto_close --minutes 30    # 指定超时分钟数
    python manage.py order_auto_close --limit 500     # 单次最多处理笔数
    python manage.py order_auto_close --dry-run       # 只打印将关闭的订单

建议通过 crontab / 计划任务每分钟执行一次：
    * * * * * cd /path/to/shopxo && python manage.py order_auto_close
"""
from __future__ import annotations

from django.core.management.base import BaseCommand

from services import order as order_service


class Command(BaseCommand):
    help = "关闭超时未支付订单并释放预占库存"

    def add_arguments(self, parser):
        parser.add_argument("--minutes", type=int, default=None, help="超时分钟数，默认取站点配置")
        parser.add_argument("--limit", type=int, default=200, help="单次最多处理订单数")
        parser.add_argument("--dry-run", action="store_true", help="只列出将关闭的订单，不执行")

    def handle(self, *args, **options):
        minutes = options["minutes"]
        if options["dry_run"]:
            minutes = order_service.auto_close_minutes() if minutes is None else minutes
            if minutes <= 0:
                self.stdout.write("未启用订单超时自动关闭")
                return
            from apps.order.models import Order
            from services.common import now_ts

            deadline = now_ts() - minutes * 60
            queryset = (
                # 与实际执行保持一致：只统计「待付款」订单
                Order.objects.filter(status=1, pay_status=0, add_time__lte=deadline)
                .exclude(is_under_line=1)
                .order_by("id")[:options["limit"]]
            )
            for order in queryset:
                self.stdout.write(f"待关闭：{order.order_no}（下单于 {order.add_time}，金额 {order.total_price}）")
            return

        ret = order_service.order_auto_close(minutes, options["limit"])
        self.stdout.write(ret["msg"])
        if ret["data"]["order_ids"]:
            self.stdout.write(f"已关闭订单 id：{ret['data']['order_ids']}")
        if ret["data"].get("skipped"):
            self.stdout.write(f"跳过订单 id：{ret['data']['skipped']}")
