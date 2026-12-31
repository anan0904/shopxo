"""cart 业务域数据模型

本文件由 tools/generate_models.py 从 legacy/config/shopxo.sql 自动生成，
表结构、字段备注与原系统 MySQL 库保持一一对应（db_table 保留 sxo_ 前缀）。
"""
from django.db import models


class Cart(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    title = models.CharField(max_length=160, default="", db_index=True, verbose_name="标题")
    images = models.CharField(max_length=255, default="", verbose_name="封面图片")
    original_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="原价")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="销售价格")
    stock = models.PositiveIntegerField(default=0, db_index=True, verbose_name="购买数量")
    spec = models.TextField(default="", verbose_name="规格")
    checked = models.SmallIntegerField(default=1, db_index=True, verbose_name="结算勾选（0否，1是）；养老小程序购物车扩展字段")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_cart"
        verbose_name_plural = "cart"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'title', '')}"
