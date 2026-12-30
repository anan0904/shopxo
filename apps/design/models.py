"""design 业务域数据模型

本文件由 tools/generate_models.py 从 legacy/config/shopxo.sql 自动生成，
表结构、字段备注与原系统 MySQL 库保持一一对应（db_table 保留 sxo_ 前缀）。
"""
from django.db import models


class AppCenterNav(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    platform = models.CharField(max_length=255, default="pc", verbose_name="所属平台（pc PC网站, h5 H5手机网站, ios 苹果APP, android 安卓APP, alipay 支付宝小程序, weixin 微信小程序, baidu 百度小程序, toutiao 头条小程序, qq QQ小程序, kuaishou 快手小程序）")
    event_type = models.SmallIntegerField(default=-1, verbose_name="事件类型（0 WEB页面, 1 内部页面(小程序或APP内部地址), 2 外部小程序(同一个主体下的小程序appid), 3 打开地图, 4 拨打电话）")
    event_value = models.CharField(max_length=255, default="", verbose_name="事件值")
    images_url = models.CharField(max_length=255, default="", verbose_name="图片地址")
    name = models.CharField(max_length=60, default="", verbose_name="名称")
    desc = models.CharField(max_length=18, default="", verbose_name="描述")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    is_need_login = models.SmallIntegerField(default=0, verbose_name="是否需要登录（0否，1是）")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="排序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_app_center_nav"
        verbose_name_plural = "app_center_nav"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class AppHomeNav(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    platform = models.CharField(max_length=255, default="pc", verbose_name="所属平台（pc PC网站, h5 H5手机网站, ios 苹果APP, android 安卓APP, alipay 支付宝小程序, weixin 微信小程序, baidu 百度小程序, toutiao 头条小程序, qq QQ小程序, kuaishou 快手小程序）")
    event_type = models.SmallIntegerField(default=-1, verbose_name="事件类型（0 WEB页面, 1 内部页面(小程序或APP内部地址), 2 外部小程序(同一个主体下的小程序appid), 3 打开地图, 4 拨打电话）")
    event_value = models.CharField(max_length=255, default="", verbose_name="事件值")
    images_url = models.CharField(max_length=255, default="", verbose_name="图片地址")
    name = models.CharField(max_length=60, default="", verbose_name="名称")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    is_need_login = models.SmallIntegerField(default=0, verbose_name="是否需要登录（0否，1是）")
    bg_color = models.CharField(max_length=30, default="", verbose_name="css背景色值")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="排序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_app_home_nav"
        verbose_name_plural = "app_home_nav"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class AppTabbar(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    type = models.CharField(max_length=200, default="", db_index=True, verbose_name="类型")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="名称")
    config = models.TextField(default="", verbose_name="配置信息")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_app_tabbar"
        verbose_name_plural = "app_tabbar"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class CustomView(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    logo = models.CharField(max_length=255, default="", verbose_name="logo")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="名称")
    html_content = models.TextField(default="", verbose_name="html代码")
    css_content = models.TextField(default="", verbose_name="css样式")
    js_content = models.TextField(default="", verbose_name="js代码")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    is_header = models.SmallIntegerField(default=1, verbose_name="是否包含头部（0否, 1是）")
    is_footer = models.SmallIntegerField(default=1, verbose_name="是否包含尾部（0否, 1是）")
    is_full_screen = models.SmallIntegerField(default=0, verbose_name="是否满屏（0否, 1是）")
    access_count = models.PositiveIntegerField(default=0, db_index=True, verbose_name="访问次数")
    seo_title = models.CharField(max_length=100, default="", verbose_name="SEO标题")
    seo_keywords = models.CharField(max_length=130, default="", verbose_name="SEO关键字")
    seo_desc = models.CharField(max_length=230, default="", verbose_name="SEO描述")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_custom_view"
        verbose_name_plural = "custom_view"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class Design(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    logo = models.CharField(max_length=255, default="", verbose_name="logo")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="名称")
    config = models.TextField(default="", verbose_name="页面配置信息")
    access_count = models.PositiveIntegerField(default=0, verbose_name="访问次数")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    is_header = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否含头部（0否，1是）")
    is_footer = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否含尾部（0否，1是）")
    seo_title = models.CharField(max_length=100, default="", verbose_name="SEO标题")
    seo_keywords = models.CharField(max_length=130, default="", verbose_name="SEO关键字")
    seo_desc = models.CharField(max_length=230, default="", verbose_name="SEO描述")
    share_images = models.CharField(max_length=255, default="", verbose_name="分享图片")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_design"
        verbose_name_plural = "design"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class Diy(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    md5_key = models.CharField(max_length=32, default="", db_index=True, verbose_name="唯一标识")
    logo = models.CharField(max_length=255, default="", verbose_name="logo")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="名称")
    describe = models.CharField(max_length=230, default="", verbose_name="描述")
    config = models.TextField(default="", verbose_name="配置数据")
    access_count = models.PositiveIntegerField(default=0, verbose_name="访问次数")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_diy"
        verbose_name_plural = "diy"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class FormInput(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    md5_key = models.CharField(max_length=32, default="", db_index=True, verbose_name="唯一key")
    logo = models.CharField(max_length=255, default="", verbose_name="logo")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="名称")
    describe = models.CharField(max_length=230, default="", verbose_name="描述")
    config = models.TextField(default="", verbose_name="配置数据")
    access_count = models.PositiveIntegerField(default=0, verbose_name="访问次数")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_form_input"
        verbose_name_plural = "form_input"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class FormInputData(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    forminput_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="form表单id{form_input}")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    form_data = models.TextField(default="", verbose_name="表单数据")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_form_input_data"
        verbose_name_plural = "form_input_data"

    def __str__(self):
        return f"FormInputData {self.id}"


class FormTableUserFields(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="管理员id或用户id")
    user_type = models.SmallIntegerField(default=0, db_index=True, verbose_name="用户类型（0后台管理员, 1用户端）")
    md5_key = models.CharField(max_length=32, default="", db_index=True, verbose_name="form表格数据唯一key")
    fields = models.TextField(default="", verbose_name="字段数据（json格式存储）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_form_table_user_fields"
        verbose_name_plural = "form_table_user_fields"

    def __str__(self):
        return f"FormTableUserFields {self.id}"


class Layout(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    type = models.CharField(max_length=60, default="", db_index=True, verbose_name="类型")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="名称")
    config = models.TextField(default="", verbose_name="配置信息")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_layout"
        verbose_name_plural = "layout"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class ThemeData(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    unique = models.CharField(max_length=128, default="", db_index=True, verbose_name="唯一标识")
    theme = models.CharField(max_length=80, default="", db_index=True, verbose_name="主题")
    view = models.SmallIntegerField(default=-1, db_index=True, verbose_name="页面（0首页、1商品搜索、2商品分类、3商品详情、4文章分类、5文章详情、6确认订单、7用户登录、8用户注册、9用户密码找回、10用户中心）")
    name = models.CharField(max_length=80, default="", verbose_name="名称")
    type = models.SmallIntegerField(default=0, db_index=True, verbose_name="数据类型（0单图文、1多图文、2视频、3商品、4文章、5商品组、6文章组）")
    data = models.TextField(default="", verbose_name="数据内容")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_theme_data"
        verbose_name_plural = "theme_data"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"
