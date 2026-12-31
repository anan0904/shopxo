"""goods 业务域数据模型

本文件由 tools/generate_models.py 从 legacy/config/shopxo.sql 自动生成，
表结构、字段备注与原系统 MySQL 库保持一一对应（db_table 保留 sxo_ 前缀）。
"""
from django.db import models


class Brand(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    logo = models.CharField(max_length=255, default="", verbose_name="logo图标")
    name = models.CharField(max_length=30, default="", verbose_name="名称")
    describe = models.CharField(max_length=255, default="", verbose_name="描述")
    website_url = models.CharField(max_length=255, default="", verbose_name="官网地址")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    seo_title = models.CharField(max_length=100, default="", verbose_name="SEO标题")
    seo_keywords = models.CharField(max_length=130, default="", verbose_name="SEO关键字")
    seo_desc = models.CharField(max_length=230, default="", verbose_name="SEO描述")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_brand"
        verbose_name_plural = "brand"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class BrandCategory(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="分类id")
    icon = models.CharField(max_length=255, default="", verbose_name="icon图标")
    name = models.CharField(max_length=30, default="", verbose_name="名称")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_brand_category"
        verbose_name_plural = "brand_category"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class BrandCategoryJoin(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    brand_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="品牌id{brand_category}")
    brand_category_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="分类id{brand_category}")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_brand_category_join"
        verbose_name_plural = "brand_category_join"

    def __str__(self):
        return f"BrandCategoryJoin {self.id}"


class Goods(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    brand_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="品牌id{brand}")
    site_type = models.SmallIntegerField(default=-1, verbose_name="商品类型（0快递，1同城，2自提，3虚拟，4展示，5快递+自提，6同城+自提，7快递+同城，8快递+同城+自提）")
    title = models.CharField(max_length=160, default="", db_index=True, verbose_name="标题")
    title_color = models.CharField(max_length=200, default="", verbose_name="标题颜色")
    simple_desc = models.CharField(max_length=230, default="", verbose_name="商品简述")
    spec_desc = models.CharField(max_length=230, default="", verbose_name="规格描述")
    approval_number = models.CharField(max_length=180, default="", verbose_name="批准文号")
    approval_number_expire = models.PositiveIntegerField(default=0, verbose_name="批准文号有效期")
    batch_number = models.CharField(max_length=180, default="", verbose_name="批号")
    batch_number_expire = models.PositiveIntegerField(default=0, verbose_name="批号有效期")
    coding = models.CharField(max_length=180, default="", verbose_name="商品编码")
    model = models.CharField(max_length=180, default="", verbose_name="商品型号")
    produce_company = models.CharField(max_length=180, default="", verbose_name="生产企业")
    produce_region = models.PositiveIntegerField(default=0, verbose_name="产地id{region}")
    inventory = models.PositiveIntegerField(default=0, verbose_name="库存（所有规格库存总和）")
    inventory_unit = models.CharField(max_length=15, default="", verbose_name="库存单位")
    images = models.CharField(max_length=255, default="", verbose_name="封面图片")
    original_price = models.CharField(max_length=60, default="", verbose_name="原价（单值:10, 区间:10.00-20.00）一般用于展示使用")
    min_original_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="最低原价")
    max_original_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="最大原价")
    price = models.CharField(max_length=60, default="", verbose_name="销售价格（单值:10, 区间:10.00-20.00）一般用于展示使用")
    min_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="最低价格")
    max_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="最高价格")
    give_integral = models.PositiveIntegerField(default=0, verbose_name="购买赠送积分比例")
    buy_min_number = models.PositiveIntegerField(default=1, verbose_name="最低起购数量 （默认1）")
    buy_max_number = models.PositiveIntegerField(default=0, verbose_name="最大购买数量（最大数值 100000000, 小于等于0或空则不限）")
    is_deduction_inventory = models.SmallIntegerField(default=1, verbose_name="是否扣减库存（0否, 1是）")
    is_shelves = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否上架（下架后用户不可见, 0否, 1是）")
    content_web = models.TextField(default="", verbose_name="电脑端详情内容")
    photo_count = models.SmallIntegerField(default=0, db_index=True, verbose_name="相册图片数量")
    sales_count = models.PositiveIntegerField(default=0, db_index=True, verbose_name="销量")
    access_count = models.PositiveIntegerField(default=0, db_index=True, verbose_name="访问次数")
    video = models.CharField(max_length=255, default="", verbose_name="短视频")
    video_cover = models.CharField(max_length=255, default="", verbose_name="视频封面")
    is_exist_many_spec = models.SmallIntegerField(default=0, verbose_name="是否存在多个规格（0否, 1是）")
    spec_base = models.TextField(default="", verbose_name="规格基础数据")
    fictitious_goods_value = models.TextField(default="", verbose_name="虚拟商品展示数据")
    use_guide = models.TextField(default="", verbose_name="使用指南")
    sort_level = models.PositiveIntegerField(default=0, db_index=True, verbose_name="排序值（数值越大排在前面）")
    share_images = models.CharField(max_length=255, default="", verbose_name="分享图片")
    seo_title = models.CharField(max_length=100, default="", verbose_name="SEO标题")
    seo_keywords = models.CharField(max_length=130, default="", verbose_name="SEO关键字")
    seo_desc = models.CharField(max_length=230, default="", verbose_name="SEO描述")
    is_delete_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="是否已删除（0 未删除, 大于0则是删除时间）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_goods"
        verbose_name_plural = "goods"
        indexes = [
            models.Index(fields=['access_count', 'sales_count', 'id'], name="goods_0_idx"),
            models.Index(fields=['sort_level', 'id'], name="goods_1_idx"),
        ]

    def __str__(self):
        return f"{self.id} - {getattr(self, 'title', '')}"


class GoodsBrowse(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    goods_id = models.PositiveIntegerField(default=0, verbose_name="商品id")
    user_id = models.PositiveIntegerField(default=0, verbose_name="用户id")
    access_count = models.PositiveIntegerField(default=0, db_index=True, verbose_name="访问次数")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_goods_browse"
        verbose_name_plural = "goods_browse"

    def __str__(self):
        return f"GoodsBrowse {self.id}"


class GoodsCategory(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    pid = models.PositiveIntegerField(default=0, db_index=True, verbose_name="父id")
    key = models.CharField(max_length=32, default="", db_index=True, verbose_name="业务唯一标记；养老小程序分类/子分类迁移扩展字段（如 peizhen、s01）")
    icon = models.CharField(max_length=255, default="", verbose_name="icon图标")
    icon_active = models.CharField(max_length=255, default="", verbose_name="选中图标")
    realistic_images = models.CharField(max_length=255, default="", verbose_name="实景图")
    name = models.CharField(max_length=60, default="", verbose_name="名称")
    vice_name = models.CharField(max_length=80, default="", verbose_name="副标题")
    describe = models.CharField(max_length=255, default="", verbose_name="描述")
    bg_color = models.CharField(max_length=30, default="", verbose_name="css背景色值")
    big_images = models.CharField(max_length=255, default="", verbose_name="大图片")
    is_home_recommended = models.SmallIntegerField(default=0, verbose_name="是否首页推荐（0否, 1是）")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="排序")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    seo_title = models.CharField(max_length=100, default="", verbose_name="SEO标题")
    seo_keywords = models.CharField(max_length=130, default="", verbose_name="SEO关键字")
    seo_desc = models.CharField(max_length=230, default="", verbose_name="SEO描述")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_goods_category"
        verbose_name_plural = "goods_category"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class GoodsCategoryJoin(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    category_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="分类id")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_goods_category_join"
        verbose_name_plural = "goods_category_join"

    def __str__(self):
        return f"GoodsCategoryJoin {self.id}"


class GoodsComments(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="业务订单id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    business_type = models.CharField(max_length=30, default="", verbose_name="业务类型名称（如订单 order）")
    content = models.CharField(max_length=255, default="", verbose_name="评价内容")
    images = models.TextField(default="", verbose_name="图片数据（一维数组json）")
    reply = models.CharField(max_length=255, default="", verbose_name="回复内容")
    rating = models.SmallIntegerField(default=0, verbose_name="评价级别（默认0 1~5）")
    is_show = models.SmallIntegerField(default=0, verbose_name="是否显示（0否, 1是）")
    is_anonymous = models.SmallIntegerField(default=0, verbose_name="是否匿名（0否，1是）")
    is_reply = models.SmallIntegerField(default=0, verbose_name="是否回复（0否，1是）")
    reply_time = models.PositiveIntegerField(default=0, verbose_name="回复时间")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_goods_comments"
        verbose_name_plural = "goods_comments"

    def __str__(self):
        return f"GoodsComments {self.id}"


class GoodsContentApp(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    images = models.CharField(max_length=255, default="", verbose_name="图片")
    content = models.TextField(default="", verbose_name="内容")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_goods_content_app"
        verbose_name_plural = "goods_content_app"

    def __str__(self):
        return f"GoodsContentApp {self.id}"


class GoodsFavor(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    goods_id = models.PositiveIntegerField(default=0, verbose_name="商品id")
    user_id = models.PositiveIntegerField(default=0, verbose_name="用户id")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_goods_favor"
        verbose_name_plural = "goods_favor"

    def __str__(self):
        return f"GoodsFavor {self.id}"


class GoodsGiveIntegralLog(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    order_detail_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单详情id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品详情id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    status = models.SmallIntegerField(default=0, db_index=True, verbose_name="状态（0待发放, 1已发放, 2已关闭）")
    rate = models.PositiveIntegerField(default=0, db_index=True, verbose_name="赠送比例")
    integral = models.IntegerField(default=0, db_index=True, verbose_name="积分")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_goods_give_integral_log"
        verbose_name_plural = "goods_give_integral_log"

    def __str__(self):
        return f"GoodsGiveIntegralLog {self.id}"


class GoodsParams(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    scope = models.SmallIntegerField(default=1, db_index=True, verbose_name="展示范围（0全部, 1详情, 2基础）默认1详情")
    data_type = models.SmallIntegerField(default=0, verbose_name="数据类型（0输入, 1单选, 2多选）")
    name = models.CharField(max_length=180, default="", verbose_name="参数名称")
    value = models.CharField(max_length=230, default="", verbose_name="参数值")
    md5_key = models.CharField(max_length=32, default="", db_index=True, verbose_name="md5key值")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_goods_params"
        verbose_name_plural = "goods_params"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class GoodsParamsTemplate(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    category_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品分类id，含子级{goods_category}")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="名称")
    is_enable = models.SmallIntegerField(default=0, verbose_name="是否启用（0否，1是）")
    config_count = models.PositiveIntegerField(default=0, db_index=True, verbose_name="参数配置数量")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_goods_params_template"
        verbose_name_plural = "goods_params_template"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class GoodsParamsTemplateConfig(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    template_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="模板id{goods_params_template}")
    scope = models.SmallIntegerField(default=1, db_index=True, verbose_name="展示范围（0全部, 1详情, 2基础）默认1详情")
    name = models.CharField(max_length=180, default="", verbose_name="参数名称")
    required = models.SmallIntegerField(default=0, verbose_name="是否必选（0否, 1是）")
    data_type = models.SmallIntegerField(default=0, verbose_name="数据类型（0输入, 1单选, 2多选）")
    value = models.TextField(default="", verbose_name="参数值")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_goods_params_template_config"
        verbose_name_plural = "goods_params_template_config"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class GoodsPhoto(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    images = models.CharField(max_length=255, default="", verbose_name="图片")
    is_show = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否显示（0否, 1是）")
    sort = models.SmallIntegerField(default=0, db_index=True, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_goods_photo"
        verbose_name_plural = "goods_photo"

    def __str__(self):
        return f"GoodsPhoto {self.id}"


class GoodsSpecBase(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="销售价")
    original_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="原价")
    inventory = models.PositiveIntegerField(default=0, verbose_name="库存")
    buy_min_number = models.PositiveIntegerField(default=0, verbose_name="起购数")
    buy_max_number = models.PositiveIntegerField(default=0, verbose_name="限购数")
    weight = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="重量（kg）")
    volume = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="体积（m³）")
    coding = models.CharField(max_length=80, default="", verbose_name="编码")
    barcode = models.CharField(max_length=80, default="", verbose_name="条形码")
    inventory_unit = models.CharField(max_length=80, default="", verbose_name="库存单位")
    extends = models.TextField(default="", verbose_name="扩展数据(json格式存储)")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_goods_spec_base"
        verbose_name_plural = "goods_spec_base"

    def __str__(self):
        return f"GoodsSpecBase {self.id}"


class GoodsSpecTemplate(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    category_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品分类id，含子级{goods_category}")
    name = models.CharField(max_length=30, default="", db_index=True, verbose_name="名称")
    content = models.TextField(default="", verbose_name="内容")
    is_enable = models.SmallIntegerField(default=0, verbose_name="是否启用（0否，1是）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_goods_spec_template"
        verbose_name_plural = "goods_spec_template"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class GoodsSpecType(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    value = models.TextField(default="", verbose_name="类型值（json字符串存储）")
    name = models.CharField(max_length=180, default="", verbose_name="类型名称")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_goods_spec_type"
        verbose_name_plural = "goods_spec_type"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class GoodsSpecValue(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    goods_spec_base_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品规格基础id")
    value = models.CharField(max_length=230, default="", verbose_name="规格值")
    md5_key = models.CharField(max_length=32, default="", db_index=True, verbose_name="md5key值")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_goods_spec_value"
        verbose_name_plural = "goods_spec_value"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'value', '')}"


class Warehouse(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    name = models.CharField(max_length=60, default="", db_index=True, verbose_name="名称")
    alias = models.CharField(max_length=60, default="", verbose_name="别名")
    level = models.PositiveIntegerField(default=0, db_index=True, verbose_name="权重（数字越大权重越高）")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    contacts_name = models.CharField(max_length=60, default="", verbose_name="联系人姓名")
    contacts_tel = models.CharField(max_length=15, default="", verbose_name="联系电话")
    province = models.PositiveIntegerField(default=0, verbose_name="所在省{region}")
    city = models.PositiveIntegerField(default=0, verbose_name="所在市{region}")
    county = models.PositiveIntegerField(default=0, verbose_name="所在县/区{region}")
    address = models.CharField(max_length=80, default="", verbose_name="详细地址")
    lng = models.DecimalField(max_digits=13, decimal_places=10, default=0, verbose_name="经度")
    lat = models.DecimalField(max_digits=13, decimal_places=10, default=0, verbose_name="纬度")
    is_default = models.SmallIntegerField(default=0, db_index=True, verbose_name="是否默认（0否, 1是）")
    is_delete_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="是否删除（0否，大于0删除时间戳）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_warehouse"
        verbose_name_plural = "warehouse"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class WarehouseGoods(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    warehouse_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="仓库id{warehouse}")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    inventory = models.PositiveIntegerField(default=0, db_index=True, verbose_name="总库存")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_warehouse_goods"
        verbose_name_plural = "warehouse_goods"

    def __str__(self):
        return f"WarehouseGoods {self.id}"


class WarehouseGoodsSpec(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    warehouse_goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="仓库商品id")
    warehouse_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="仓库id{warehouse}")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    md5_key = models.CharField(max_length=32, default="", db_index=True, verbose_name="md5key值")
    spec = models.TextField(default="", verbose_name="规格值")
    inventory = models.PositiveIntegerField(default=0, db_index=True, verbose_name="库存")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_warehouse_goods_spec"
        verbose_name_plural = "warehouse_goods_spec"

    def __str__(self):
        return f"WarehouseGoodsSpec {self.id}"
