"""plugins 业务域数据模型

本文件由 tools/generate_models.py 从 legacy/config/shopxo.sql 自动生成，
表结构、字段备注与原系统 MySQL 库保持一一对应（db_table 保留 sxo_ 前缀）。
"""
from django.db import models


class Plugins(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    name = models.CharField(max_length=60, default="", verbose_name="插件名称")
    plugins = models.CharField(max_length=60, default="", unique=True, verbose_name="唯一标记")
    plugins_category_id = models.PositiveIntegerField(default=0, verbose_name="插件分类id{plugins_category}")
    plugins_menu_control = models.CharField(max_length=120, default="", verbose_name="插件所属左侧菜单")
    plugins_is_second_domain = models.SmallIntegerField(default=0, verbose_name="是否二级域名（0否, 1是）")
    data = models.TextField(default="", verbose_name="应用数据")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    sort = models.SmallIntegerField(default=0, verbose_name="排序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_plugins"
        verbose_name_plural = "plugins"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class PluginsCategory(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    name = models.CharField(max_length=30, default="", verbose_name="名称")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_plugins_category"
        verbose_name_plural = "plugins_category"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class PluginsDataConfig(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    plugins = models.CharField(max_length=60, default="", db_index=True, verbose_name="插件标识")
    only_tag = models.CharField(max_length=255, default="", db_index=True, verbose_name="唯一的标记")
    value = models.TextField(default="", verbose_name="数据值")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_plugins_data_config"
        verbose_name_plural = "plugins_data_config"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'value', '')}"
