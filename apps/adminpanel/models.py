"""adminpanel 业务域数据模型

本文件由 tools/generate_models.py 从 legacy/config/shopxo.sql 自动生成，
表结构、字段备注与原系统 MySQL 库保持一一对应（db_table 保留 sxo_ 前缀）。
"""
from django.db import models


class Admin(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="管理员id")
    token = models.CharField(max_length=60, default="", db_index=True, verbose_name="token")
    avatar = models.CharField(max_length=255, default="", verbose_name="用户头像地址")
    username = models.CharField(max_length=30, default="", verbose_name="用户名")
    login_pwd = models.CharField(max_length=128, default="", verbose_name="登录密码")
    login_salt = models.CharField(max_length=6, default="", verbose_name="登录密码配合加密字符串")
    mobile = models.CharField(max_length=11, default="", verbose_name="手机号码")
    email = models.CharField(max_length=60, default="", verbose_name="邮箱")
    gender = models.SmallIntegerField(default=0, verbose_name="性别（0保密，1女，2男）")
    status = models.SmallIntegerField(default=0, verbose_name="状态（0正常, 1无效）")
    login_total = models.PositiveIntegerField(default=0, verbose_name="登录次数")
    login_time = models.PositiveIntegerField(default=0, verbose_name="最后登录时间")
    role_id = models.PositiveIntegerField(default=0, verbose_name="所属角色组{role}")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.IntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_admin"
        verbose_name_plural = "admin"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'username', '')}"


class Power(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="权限id")
    pid = models.PositiveIntegerField(default=0, verbose_name="权限父级id")
    name = models.CharField(max_length=30, default="", verbose_name="权限名称")
    control = models.CharField(max_length=30, default="", verbose_name="控制器名称")
    action = models.CharField(max_length=30, default="", verbose_name="方法名称")
    url = models.CharField(max_length=255, default="", verbose_name="自定义url地址")
    sort = models.SmallIntegerField(default=0, verbose_name="排序")
    is_show = models.SmallIntegerField(default=1, verbose_name="是否显示（0否，1是）")
    icon = models.CharField(max_length=60, default="", verbose_name="图标class")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_power"
        verbose_name_plural = "power"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class Role(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="角色组id")
    name = models.CharField(max_length=30, default="", verbose_name="角色名称")
    is_enable = models.SmallIntegerField(default=1, verbose_name="是否启用（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_role"
        verbose_name_plural = "role"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class RolePlugins(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="关联id")
    role_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="角色id{role}")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="插件名称")
    plugins = models.CharField(max_length=60, default="", db_index=True, verbose_name="唯一标记")
    power = models.TextField(default="", verbose_name="权限数据")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_role_plugins"
        verbose_name_plural = "role_plugins"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class RolePower(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="关联id")
    role_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="角色id{role}")
    power_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="权限id{power}")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_role_power"
        verbose_name_plural = "role_power"

    def __str__(self):
        return f"RolePower {self.id}"


class ShortcutMenu(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    icon = models.CharField(max_length=255, default="", verbose_name="icon图标")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="名称")
    menu = models.CharField(max_length=80, default="", db_index=True, verbose_name="权限菜单")
    url = models.CharField(max_length=255, default="", verbose_name="链接地址")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="排序")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_shortcut_menu"
        verbose_name_plural = "shortcut_menu"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"
