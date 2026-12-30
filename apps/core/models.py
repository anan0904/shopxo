"""core 业务域数据模型

本文件由 tools/generate_models.py 从 legacy/config/shopxo.sql 自动生成，
表结构、字段备注与原系统 MySQL 库保持一一对应（db_table 保留 sxo_ 前缀）。
"""
from django.db import models


class Article(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    title = models.CharField(max_length=60, default="", db_index=True, verbose_name="标题")
    describe = models.CharField(max_length=255, default="", verbose_name="描述")
    article_category_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="文章分类{article_category}")
    title_color = models.CharField(max_length=200, default="", verbose_name="标题颜色")
    jump_url = models.CharField(max_length=255, default="", verbose_name="跳转url地址")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    content = models.TextField(default="", verbose_name="内容")
    cover = models.CharField(max_length=255, default="", verbose_name="封面图片")
    images = models.TextField(default="", verbose_name="图片数据（一维数组json）")
    images_count = models.SmallIntegerField(default=0, db_index=True, verbose_name="图片数量")
    access_count = models.PositiveIntegerField(default=0, db_index=True, verbose_name="访问次数")
    is_home_recommended = models.SmallIntegerField(default=0, verbose_name="是否首页推荐（0否, 1是）")
    share_images = models.CharField(max_length=255, default="", verbose_name="分享图片")
    seo_title = models.CharField(max_length=100, default="", verbose_name="SEO标题")
    seo_keywords = models.CharField(max_length=130, default="", verbose_name="SEO关键字")
    seo_desc = models.CharField(max_length=230, default="", verbose_name="SEO描述")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_article"
        verbose_name_plural = "article"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'title', '')}"


class ArticleCategory(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="分类id")
    pid = models.PositiveIntegerField(default=0, db_index=True, verbose_name="父id")
    name = models.CharField(max_length=30, default="", verbose_name="名称")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_article_category"
        verbose_name_plural = "article_category"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class Attachment(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    category_id = models.PositiveIntegerField(default=0, verbose_name="附件分类id{attachment_category}")
    title = models.CharField(max_length=160, default="", verbose_name="名称")
    original = models.CharField(max_length=160, default="", verbose_name="原始名称")
    size = models.PositiveBigIntegerField(default=0, verbose_name="大小（单位b）")
    ext = models.CharField(max_length=30, default="", verbose_name="类型（后缀名）")
    type = models.CharField(max_length=30, default="", db_index=True, verbose_name="类型（file文件, image图片, scrawl涂鸦, video视频, remote远程抓取文件）")
    url = models.CharField(max_length=255, default="", verbose_name="url路径")
    hash = models.TextField(default="", verbose_name="hash值")
    upload_user_id = models.PositiveIntegerField(default=0, verbose_name="上传人id（0后台管理员id，1前台用户id）")
    upload_source = models.SmallIntegerField(default=0, verbose_name="上传来源（0后台，1前台）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_attachment"
        verbose_name_plural = "attachment"
        indexes = [
            models.Index(fields=['upload_source', 'upload_user_id'], name="attachment_0_idx"),
        ]

    def __str__(self):
        return f"{self.id} - {getattr(self, 'title', '')}"


class AttachmentCategory(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    pid = models.PositiveBigIntegerField(default=0, db_index=True, verbose_name="父id")
    icon = models.CharField(max_length=255, default="", verbose_name="icon图标")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="名称")
    path = models.CharField(max_length=230, default="", db_index=True, verbose_name="路径值")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="排序")
    is_enable = models.SmallIntegerField(default=0, db_index=True, verbose_name="是否启用（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_attachment_category"
        verbose_name_plural = "attachment_category"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class Config(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="基本设置id")
    value = models.TextField(default="", verbose_name="数据值")
    name = models.CharField(max_length=60, default="", verbose_name="名称")
    describe = models.CharField(max_length=255, default="", verbose_name="描述")
    error_tips = models.CharField(max_length=150, default="", verbose_name="错误提示")
    type = models.CharField(max_length=30, default="", verbose_name="类型（admin后台, home前台）")
    only_tag = models.CharField(max_length=60, default="", unique=True, verbose_name="唯一的标记")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_config"
        verbose_name_plural = "config"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class EmailLog(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    smtp_host = models.CharField(max_length=180, default="", db_index=True, verbose_name="SMTP服务器")
    smtp_port = models.CharField(max_length=10, default="", verbose_name="SMTP端口")
    smtp_name = models.CharField(max_length=160, default="", db_index=True, verbose_name="邮箱用户名")
    smtp_account = models.CharField(max_length=160, default="", db_index=True, verbose_name="发信人邮件")
    smtp_send_name = models.CharField(max_length=160, default="", verbose_name="发件人姓名")
    status = models.SmallIntegerField(default=0, db_index=True, verbose_name="状态（0未发送，1已发送，2已失败）")
    email = models.TextField(default="", verbose_name="收件邮箱")
    title = models.CharField(max_length=160, default="", verbose_name="邮件标题")
    template_value = models.TextField(default="", verbose_name="邮件内容")
    template_var = models.TextField(default="", verbose_name="邮件变量（数组则json字符串存储）")
    reason = models.TextField(default="", verbose_name="失败原因")
    tsc = models.PositiveIntegerField(default=0, db_index=True, verbose_name="耗时时间（单位秒）")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_email_log"
        verbose_name_plural = "email_log"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'title', '')}"


class ErrorLog(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    message = models.TextField(default="", verbose_name="错误信息")
    file = models.TextField(default="", verbose_name="错误文件路径")
    line = models.PositiveIntegerField(default=0, verbose_name="错误文件行号")
    code = models.CharField(max_length=30, default="", db_index=True, verbose_name="错误编码")
    ip = models.CharField(max_length=160, default="", db_index=True, verbose_name="请求ip")
    uri = models.CharField(max_length=255, default="", verbose_name="uri地址段")
    request_params = models.TextField(default="", verbose_name="请求参数（数组则json字符串存储）")
    memory_use = models.CharField(max_length=30, default="", verbose_name="使用内存")
    tsc = models.DecimalField(max_digits=10, decimal_places=6, default=0, db_index=True, verbose_name="耗时时间（单位秒）")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_error_log"
        verbose_name_plural = "error_log"

    def __str__(self):
        return f"ErrorLog {self.id}"


class Express(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    pid = models.PositiveIntegerField(default=0, verbose_name="父id")
    icon = models.CharField(max_length=255, default="", verbose_name="icon图标")
    name = models.CharField(max_length=30, default="", verbose_name="名称")
    website_url = models.CharField(max_length=255, default="", verbose_name="官网地址")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_express"
        verbose_name_plural = "express"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class I18nValue(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    lang = models.CharField(max_length=10, default="", verbose_name="语言code")
    table_name = models.CharField(max_length=60, default="", verbose_name="业务表名")
    business_id = models.PositiveIntegerField(default=0, verbose_name="业务数据id")
    plugins = models.CharField(max_length=60, default="", verbose_name="插件标识（非插件为空；plugins_config/插件业务表按插件隔离）")
    field = models.CharField(max_length=100, default="", verbose_name="字段名（含动态键：字段_序号_内容md5）")
    value = models.TextField(default="", verbose_name="翻译内容")
    add_time = models.PositiveIntegerField(default=0)
    upd_time = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "sxo_i18n_value"
        verbose_name_plural = "i18n_value"
        unique_together = [('lang', 'table_name', 'business_id', 'plugins', 'field')]
        indexes = [
            models.Index(fields=['table_name', 'business_id'], name="i18n_value_0_idx"),
            models.Index(fields=['table_name', 'business_id', 'plugins'], name="i18n_value_1_idx"),
        ]

    def __str__(self):
        return f"{self.id} - {getattr(self, 'value', '')}"


class Link(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    name = models.CharField(max_length=30, default="", verbose_name="导航名称")
    url = models.CharField(max_length=255, default="", verbose_name="url地址")
    describe = models.CharField(max_length=60, default="", verbose_name="描述")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="排序")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    is_new_window_open = models.SmallIntegerField(default=0, verbose_name="是否新窗口打开（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_link"
        verbose_name_plural = "link"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class Navigation(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    pid = models.PositiveIntegerField(default=0, db_index=True, verbose_name="父id")
    name = models.CharField(max_length=30, default="", verbose_name="导航名称")
    url = models.CharField(max_length=255, default="", verbose_name="自定义url地址")
    value = models.CharField(max_length=60, default="", verbose_name="数据值")
    data_type = models.CharField(max_length=30, default="", verbose_name="数据类型（custom:自定义导航, article_class:文章分类, customview:自定义页面）")
    nav_type = models.CharField(max_length=30, default="", db_index=True, verbose_name="导航类型（header:顶部导航, footer:底部导航）")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="排序")
    is_show = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否显示（0否，1是）")
    is_new_window_open = models.SmallIntegerField(default=0, verbose_name="是否新窗口打开（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_navigation"
        verbose_name_plural = "navigation"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class QuickNav(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    platform = models.CharField(max_length=255, default="pc", verbose_name="所属平台（pc PC网站, h5 H5手机网站, ios 苹果APP, android 安卓APP, alipay 支付宝小程序, weixin 微信小程序, baidu 百度小程序, toutiao 头条小程序, qq QQ小程序, kuaishou 快手小程序）")
    event_type = models.SmallIntegerField(default=-1, verbose_name="事件类型（0 WEB页面, 1 内部页面(小程序或APP内部地址), 2 外部小程序(同一个主体下的小程序appid), 3 打开地图, 4 拨打电话）")
    event_value = models.CharField(max_length=255, default="", verbose_name="事件值")
    images_url = models.CharField(max_length=255, default="", verbose_name="图片地址")
    name = models.CharField(max_length=60, default="", verbose_name="名称")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    bg_color = models.CharField(max_length=30, default="", verbose_name="css背景色值")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="排序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_quick_nav"
        verbose_name_plural = "quick_nav"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class Region(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    pid = models.PositiveIntegerField(default=0, db_index=True, verbose_name="父id")
    name = models.CharField(max_length=255, default="", verbose_name="名称")
    level = models.SmallIntegerField(default=0, db_index=True, verbose_name="级别类型（1:一级[所有省], 2：二级[所有市], 3:三级[所有区县], 4:街道[所有街道]）")
    letters = models.CharField(max_length=3, default="", db_index=True, verbose_name="城市首字母")
    code = models.CharField(max_length=30, default="", db_index=True, verbose_name="编码")
    lng = models.DecimalField(max_digits=13, decimal_places=10, default=0, verbose_name="经度")
    lat = models.DecimalField(max_digits=13, decimal_places=10, default=0, verbose_name="纬度")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="排序")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_region"
        verbose_name_plural = "region"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class ScreeningPrice(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="分类id")
    pid = models.PositiveIntegerField(default=0, db_index=True, verbose_name="父id")
    name = models.CharField(max_length=30, default="", verbose_name="名称")
    min_price = models.PositiveIntegerField(default=0, verbose_name="最小价格")
    max_price = models.PositiveIntegerField(default=0, verbose_name="最大价格")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_screening_price"
        verbose_name_plural = "screening_price"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class Slider(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    platform = models.CharField(max_length=255, default="pc", verbose_name="所属平台（pc PC网站, h5 H5手机网站, ios 苹果APP, android 安卓APP, alipay 支付宝小程序, weixin 微信小程序, baidu 百度小程序, toutiao 头条小程序, qq QQ小程序, kuaishou 快手小程序）")
    event_type = models.SmallIntegerField(default=-1, verbose_name="事件类型（0 WEB页面, 1 内部页面(小程序或APP内部地址), 2 外部小程序(同一个主体下的小程序appid), 3 打开地图, 4 拨打电话）")
    event_value = models.CharField(max_length=255, default="", verbose_name="事件值")
    images_url = models.CharField(max_length=255, default="", verbose_name="图片地址")
    name = models.CharField(max_length=60, default="", verbose_name="名称")
    describe = models.CharField(max_length=255, default="", verbose_name="描述")
    bg_color = models.CharField(max_length=30, default="", verbose_name="css背景色值")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="排序")
    start_time = models.PositiveIntegerField(default=0, verbose_name="开始时间")
    end_time = models.PositiveIntegerField(default=0, verbose_name="结束时间")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_slider"
        verbose_name_plural = "slider"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class SmsLog(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    platform = models.CharField(max_length=60, default="", db_index=True, verbose_name="短信平台（aliyun 阿里云、等等...）")
    status = models.SmallIntegerField(default=0, db_index=True, verbose_name="状态（0未发送，1已发送，2已失败）")
    mobile = models.TextField(default="", verbose_name="手机号码")
    sign_name = models.CharField(max_length=60, default="", verbose_name="短信签名")
    template_value = models.CharField(max_length=255, default="", verbose_name="短信模板")
    template_var = models.TextField(default="", verbose_name="短信模板变量（数组则json字符串存储）")
    request_url = models.CharField(max_length=255, default="", verbose_name="请求接口地址")
    request_params = models.TextField(default="", verbose_name="请求参数（数组则json字符串存储）")
    response_data = models.TextField(default="", verbose_name="响应参数（数组则json字符串存储）")
    reason = models.TextField(default="", verbose_name="失败原因")
    tsc = models.PositiveIntegerField(default=0, db_index=True, verbose_name="耗时时间（单位秒）")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_sms_log"
        verbose_name_plural = "sms_log"

    def __str__(self):
        return f"SmsLog {self.id}"
