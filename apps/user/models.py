"""user 业务域数据模型

本文件由 tools/generate_models.py 从 legacy/config/shopxo.sql 自动生成，
表结构、字段备注与原系统 MySQL 库保持一一对应（db_table 保留 sxo_ 前缀）。
"""
from django.db import models


class Message(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    system_type = models.CharField(max_length=60, default="default", db_index=True, verbose_name="系统类型（默认 default, 其他按照SYSTEM_TYPE常量类型）")
    title = models.CharField(max_length=60, default="", verbose_name="标题")
    detail = models.TextField(default="", verbose_name="详情")
    business_id = models.PositiveIntegerField(default=0, verbose_name="业务id")
    business_type = models.CharField(max_length=180, default="", verbose_name="业务类型，字符串（如：订单、充值、提现、等...）")
    type = models.SmallIntegerField(default=0, verbose_name="消息类型（0普通通知, ...）")
    is_read = models.SmallIntegerField(default=1, verbose_name="是否已读（0否, 1是）")
    is_delete_time = models.PositiveIntegerField(default=0, verbose_name="是否已删除（0否, 大于0删除时间）")
    user_is_delete_time = models.PositiveIntegerField(default=0, verbose_name="用户是否已删除（0否, 大于0删除时间）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_message"
        verbose_name_plural = "message"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'title', '')}"


class SearchHistory(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    user_id = models.PositiveIntegerField(default=0, verbose_name="用户id")
    brand_ids = models.TextField(default="", verbose_name="品牌id（json存储）")
    category_ids = models.TextField(default="", verbose_name="商品分类id（json存储）")
    keywords = models.CharField(max_length=230, default="", verbose_name="搜索关键字")
    screening_price_values = models.TextField(default="", verbose_name="价格区间（json存储）")
    produce_region_ids = models.TextField(default="", verbose_name="生产地id（json存储）")
    goods_params_values = models.TextField(default="", verbose_name="商品参数/属性（json存储）")
    goods_spec_values = models.TextField(default="", verbose_name="商品规格（json存储）")
    order_by_field = models.CharField(max_length=60, default="", verbose_name="排序类型（字段名称）")
    order_by_type = models.CharField(max_length=60, default="", verbose_name="排序方式（asc, desc）")
    search_result = models.TextField(default="", verbose_name="搜索结果（json存储）")
    ip = models.CharField(max_length=60, default="", verbose_name="用户ip")
    ymd = models.PositiveIntegerField(default=0, verbose_name="日期 ymd")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_search_history"
        verbose_name_plural = "search_history"

    def __str__(self):
        return f"SearchHistory {self.id}"


class User(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    number_code = models.CharField(max_length=30, default="", verbose_name="会员码")
    status = models.SmallIntegerField(default=0, db_index=True, verbose_name="状态（0正常, 1禁止发言, 2禁止登录）")
    salt = models.CharField(max_length=32, default="", verbose_name="配合密码加密串")
    pwd = models.CharField(max_length=128, default="", verbose_name="登录密码")
    username = models.CharField(max_length=60, default="", db_index=True, verbose_name="用户名")
    nickname = models.CharField(max_length=60, default="", verbose_name="用户昵称")
    mobile = models.CharField(max_length=30, default="", db_index=True, verbose_name="手机号码")
    email = models.CharField(max_length=60, default="", db_index=True, verbose_name="电子邮箱（最大长度60个字符）")
    gender = models.SmallIntegerField(default=0, verbose_name="性别（0保密，1女，2男）")
    avatar = models.CharField(max_length=255, default="", verbose_name="用户头像地址")
    province = models.CharField(max_length=60, default="", verbose_name="所在省")
    city = models.CharField(max_length=60, default="", verbose_name="所在市")
    county = models.CharField(max_length=60, default="", verbose_name="所在市")
    birthday = models.IntegerField(default=0, verbose_name="生日")
    address = models.CharField(max_length=150, default="", verbose_name="详细地址")
    integral = models.IntegerField(default=0, verbose_name="有效积分")
    locking_integral = models.IntegerField(default=0, verbose_name="锁定积分")
    referrer = models.PositiveIntegerField(default=0, verbose_name="推荐人用户id")
    is_delete_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="是否已删除（0否, 大于0删除时间）")
    is_logout_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="是否已注销（0否, 大于0删除时间）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_user"
        verbose_name_plural = "user"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'username', '')}"


class UserAddress(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="站点id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    alias = models.CharField(max_length=60, default="", verbose_name="别名")
    name = models.CharField(max_length=60, default="", verbose_name="姓名")
    tel = models.CharField(max_length=15, default="", verbose_name="电话")
    province = models.PositiveIntegerField(default=0, verbose_name="所在省{region}")
    city = models.PositiveIntegerField(default=0, verbose_name="所在市{region}")
    county = models.PositiveIntegerField(default=0, verbose_name="所在县/区{region}")
    address = models.CharField(max_length=80, default="", verbose_name="详细地址")
    address_last_code = models.CharField(max_length=30, default="", verbose_name="地址最后一级编码")
    lng = models.DecimalField(max_digits=13, decimal_places=10, default=0, verbose_name="经度")
    lat = models.DecimalField(max_digits=13, decimal_places=10, default=0, verbose_name="纬度")
    idcard_name = models.CharField(max_length=60, default="", verbose_name="身份证姓名")
    idcard_number = models.CharField(max_length=30, default="", verbose_name="身份证号码")
    idcard_front = models.CharField(max_length=255, default="", verbose_name="身份证人像面图片")
    idcard_back = models.CharField(max_length=255, default="", verbose_name="身份证国微面图片")
    is_default = models.SmallIntegerField(default=0, verbose_name="是否默认地址（0否, 1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_user_address"
        verbose_name_plural = "user_address"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class UserIntegralLog(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    integral_type = models.SmallIntegerField(default=0, verbose_name="积分类型（0有效, 1锁定）")
    operation_type = models.SmallIntegerField(default=0, db_index=True, verbose_name="操作类型（0减少, 1增加）")
    original_integral = models.IntegerField(default=0, verbose_name="原始积分")
    new_integral = models.IntegerField(default=0, verbose_name="最新积分")
    operation_integral = models.PositiveIntegerField(default=0, verbose_name="操作积分")
    msg = models.TextField(default="", verbose_name="操作原因")
    operation_id = models.PositiveIntegerField(default=0, verbose_name="操作人员id")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_user_integral_log"
        verbose_name_plural = "user_integral_log"

    def __str__(self):
        return f"UserIntegralLog {self.id}"


class UserPlatform(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    system_type = models.CharField(max_length=60, default="default", db_index=True, verbose_name="系统类型（默认 default, 其他按照SYSTEM_TYPE常量类型）")
    platform = models.CharField(max_length=30, default="pc", db_index=True, verbose_name="所属平台（pc PC网站, h5 H5手机网站, ios 苹果APP, android 安卓APP, alipay 支付宝小程序, weixin 微信小程序, baidu 百度小程序, toutiao 头条小程序, qq QQ小程序, kuaishou 快手小程序）")
    token = models.CharField(max_length=60, default="", db_index=True, verbose_name="token")
    alipay_openid = models.CharField(max_length=60, default="", db_index=True, verbose_name="支付宝openid")
    weixin_openid = models.CharField(max_length=60, default="", db_index=True, verbose_name="微信openid")
    weixin_unionid = models.CharField(max_length=60, default="", db_index=True, verbose_name="微信unionid")
    weixin_web_openid = models.CharField(max_length=60, default="", db_index=True, verbose_name="微信web用户openid")
    baidu_openid = models.CharField(max_length=60, default="", db_index=True, verbose_name="百度openid")
    toutiao_openid = models.CharField(max_length=60, default="", db_index=True, verbose_name="百度openid")
    toutiao_unionid = models.CharField(max_length=60, default="", db_index=True, verbose_name="头条unionid")
    qq_openid = models.CharField(max_length=60, default="", db_index=True, verbose_name="QQopenid")
    qq_unionid = models.CharField(max_length=60, default="", db_index=True, verbose_name="QQunionid")
    kuaishou_openid = models.CharField(max_length=60, default="", db_index=True, verbose_name="快手openid")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_user_platform"
        verbose_name_plural = "user_platform"

    def __str__(self):
        return f"UserPlatform {self.id}"
