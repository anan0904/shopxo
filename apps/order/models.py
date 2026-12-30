"""order 业务域数据模型

本文件由 tools/generate_models.py 从 legacy/config/shopxo.sql 自动生成，
表结构、字段备注与原系统 MySQL 库保持一一对应（db_table 保留 sxo_ 前缀）。
"""
from django.db import models


class Order(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    order_no = models.CharField(max_length=60, default="", unique=True, verbose_name="订单号")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    warehouse_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="仓库id{warehouse}")
    payment_id = models.PositiveIntegerField(default=0, verbose_name="支付方式id{payment}")
    system_type = models.CharField(max_length=60, default="default", db_index=True, verbose_name="系统类型（默认 default, 其他按照SYSTEM_TYPE常量类型）")
    status = models.SmallIntegerField(default=0, db_index=True, verbose_name="订单状态（0待确认, 1已确认/待支付, 2已支付/待发货, 3已发货/待收货, 4已完成, 5已取消, 6已关闭）")
    pay_status = models.SmallIntegerField(default=0, db_index=True, verbose_name="支付状态（0未支付, 1已支付, 2已退款, 3部分退款）")
    extension_data = models.TextField(default="", verbose_name="扩展展示数据")
    buy_number_count = models.PositiveIntegerField(default=0, verbose_name="购买商品总数量")
    increase_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="增加的金额")
    preferential_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="优惠金额")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="订单单价")
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="订单总价(订单最终价格)")
    pay_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="已支付金额")
    refund_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="退款金额")
    returned_quantity = models.PositiveIntegerField(default=0, verbose_name="退货数量")
    client_type = models.CharField(max_length=30, default="", verbose_name="客户端类型（pc PC网站, h5 H5手机网站, ios 苹果APP, android 安卓APP, alipay 支付宝小程序, weixin 微信小程序, baidu 百度小程序, toutiao 头条小程序, qq QQ小程序, kuaishou 快手小程序）")
    order_model = models.SmallIntegerField(default=0, verbose_name="订单模式（0快递, 1同城, 2自提, 3虚拟）")
    is_under_line = models.SmallIntegerField(default=0, verbose_name="是否线下支付（0否，1是）")
    user_note = models.CharField(max_length=255, default="", verbose_name="用户备注")
    pay_time = models.PositiveIntegerField(default=0, verbose_name="支付时间")
    confirm_time = models.PositiveIntegerField(default=0, verbose_name="确认时间")
    delivery_time = models.PositiveIntegerField(default=0, verbose_name="发货时间")
    cancel_time = models.PositiveIntegerField(default=0, verbose_name="取消时间")
    collect_time = models.PositiveIntegerField(default=0, verbose_name="收货时间")
    close_time = models.PositiveIntegerField(default=0, verbose_name="关闭时间")
    comments_time = models.PositiveIntegerField(default=0, verbose_name="评论时间")
    is_comments = models.PositiveIntegerField(default=0, verbose_name="是否已评论（0否, 大于0评论时间）")
    user_is_comments = models.PositiveIntegerField(default=0, verbose_name="用户是否已评论（0否, 大于0评论时间）")
    is_delete_time = models.PositiveIntegerField(default=0, verbose_name="是否已删除（0否, 大于0删除时间）")
    user_is_delete_time = models.PositiveIntegerField(default=0, verbose_name="用户是否已删除（0否, 大于0删除时间）")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_order"
        verbose_name_plural = "order"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'order_no', '')}"


class OrderAddress(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    address_id = models.PositiveIntegerField(default=0, verbose_name="收件地址id")
    alias = models.CharField(max_length=60, default="", verbose_name="别名")
    name = models.CharField(max_length=60, default="", verbose_name="收件人-姓名")
    tel = models.CharField(max_length=15, default="", verbose_name="收件人-电话")
    province = models.PositiveIntegerField(default=0, verbose_name="收件人-省")
    city = models.PositiveIntegerField(default=0, verbose_name="收件人-市")
    county = models.PositiveIntegerField(default=0, verbose_name="收件人-县/区")
    address = models.CharField(max_length=200, default="", verbose_name="收件人-详细地址")
    province_name = models.CharField(max_length=30, default="", verbose_name="收件人-省-名称")
    city_name = models.CharField(max_length=30, default="", verbose_name="收件人-市-名称")
    county_name = models.CharField(max_length=30, default="", verbose_name="收件人-县/区-名称")
    lng = models.DecimalField(max_digits=13, decimal_places=10, default=0, verbose_name="收货地址-经度")
    lat = models.DecimalField(max_digits=13, decimal_places=10, default=0, verbose_name="收货地址-纬度")
    appoint_time = models.CharField(max_length=60, default="", verbose_name="指定时间")
    extraction_contact_name = models.CharField(max_length=60, default="", verbose_name="自提-联系人")
    extraction_contact_tel = models.CharField(max_length=15, default="", verbose_name="自提-联系电话")
    idcard_name = models.CharField(max_length=60, default="", verbose_name="身份证姓名")
    idcard_number = models.CharField(max_length=30, default="", verbose_name="身份证号码")
    idcard_front = models.CharField(max_length=255, default="", verbose_name="身份证人像面图片")
    idcard_back = models.CharField(max_length=255, default="", verbose_name="身份证国微面图片")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_order_address"
        verbose_name_plural = "order_address"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class OrderAftersale(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    order_no = models.CharField(max_length=60, default="", verbose_name="订单号")
    order_detail_id = models.PositiveIntegerField(default=0, verbose_name="订单详情id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    system_type = models.CharField(max_length=60, default="default", db_index=True, verbose_name="系统类型（默认 default, 其他按照SYSTEM_TYPE常量类型）")
    status = models.SmallIntegerField(default=0, db_index=True, verbose_name="状态（0待确认, 1待退货, 2待审核, 3已完成, 4已拒绝, 5已取消）")
    type = models.SmallIntegerField(default=0, verbose_name="业务类型（0仅退款, 1退货退款）")
    refundment = models.SmallIntegerField(default=0, verbose_name="退款类型（0原路退回, 1退至钱包, 2手动处理）")
    reason = models.CharField(max_length=255, default="", verbose_name="申请原因")
    number = models.PositiveIntegerField(default=0, verbose_name="退货数量")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="退款金额")
    msg = models.TextField(default="", verbose_name="退款说明")
    images = models.TextField(default="", verbose_name="凭证图片（一维数组json存储）")
    refuse_reason = models.CharField(max_length=230, default="", verbose_name="拒绝原因")
    express_name = models.CharField(max_length=60, default="", verbose_name="快递名称")
    express_number = models.CharField(max_length=60, default="", verbose_name="快递单号")
    apply_time = models.PositiveIntegerField(default=0, verbose_name="申请时间")
    confirm_time = models.PositiveIntegerField(default=0, verbose_name="确认时间")
    delivery_time = models.PositiveIntegerField(default=0, verbose_name="退货时间")
    audit_time = models.PositiveIntegerField(default=0, verbose_name="审核时间")
    cancel_time = models.PositiveIntegerField(default=0, verbose_name="取消时间")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_order_aftersale"
        verbose_name_plural = "order_aftersale"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'order_no', '')}"


class OrderAftersaleStatusHistory(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    order_aftersale_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单售后id")
    original_status = models.CharField(max_length=60, default="", db_index=True, verbose_name="原始状态")
    new_status = models.CharField(max_length=60, default="", db_index=True, verbose_name="最新状态")
    msg = models.TextField(default="", verbose_name="操作描述")
    creator = models.PositiveIntegerField(default=0, verbose_name="创建-用户id")
    creator_name = models.CharField(max_length=60, default="", verbose_name="创建人-姓名")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_order_aftersale_status_history"
        verbose_name_plural = "order_aftersale_status_history"

    def __str__(self):
        return f"OrderAftersaleStatusHistory {self.id}"


class OrderCurrency(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    currency_name = models.CharField(max_length=80, default="", db_index=True, verbose_name="货币名称")
    currency_code = models.CharField(max_length=60, default="", db_index=True, verbose_name="货币代码")
    currency_symbol = models.CharField(max_length=60, default="", verbose_name="货币符号")
    currency_rate = models.DecimalField(max_digits=12, decimal_places=6, default=0, db_index=True, verbose_name="货币汇率")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_order_currency"
        verbose_name_plural = "order_currency"

    def __str__(self):
        return f"OrderCurrency {self.id}"


class OrderDeliverySyncWeixin(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    business_id = models.PositiveIntegerField(default=0, verbose_name="业务订单id")
    business_type = models.CharField(max_length=180, default="", verbose_name="业务订单类型")
    order_model = models.SmallIntegerField(default=0, verbose_name="订单模式")
    goods_title = models.TextField(default="", verbose_name="货物名称（数组json存储）")
    express_id = models.PositiveIntegerField(default=0, verbose_name="发货快递id")
    express_number = models.CharField(max_length=60, default="", verbose_name="发货快递单号")
    receiver_tel = models.CharField(max_length=30, default="", verbose_name="收件人电话")
    express_data = models.TextField(default="", verbose_name="发货信息（json）")
    service_data = models.TextField(default="", verbose_name="服务信息（json）")
    status = models.SmallIntegerField(default=0, db_index=True, verbose_name="状态（0待处理，1已处理，2已失败）")
    fail_reason = models.TextField(default="", verbose_name="失败原因")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_order_delivery_sync_weixin"
        verbose_name_plural = "order_delivery_sync_weixin"
        indexes = [
            models.Index(fields=['business_id', 'business_type'], name="order_delivery_syn_0_idx"),
        ]

    def __str__(self):
        return f"OrderDeliverySyncWeixin {self.id}"


class OrderDetail(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    title = models.CharField(max_length=160, default="", verbose_name="标题")
    images = models.CharField(max_length=255, default="", verbose_name="封面图片")
    original_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="原价")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="价格")
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="当前总价(单价*数量)")
    spec = models.TextField(default="", verbose_name="规格")
    buy_number = models.PositiveIntegerField(default=0, verbose_name="购买数量")
    inventory_unit = models.CharField(max_length=80, default="", verbose_name="库存单位")
    brand_id = models.PositiveIntegerField(default=0, verbose_name="品牌id{brand}")
    simple_desc = models.CharField(max_length=230, default="", verbose_name="商品简述")
    spec_desc = models.CharField(max_length=230, default="", verbose_name="规格描述")
    approval_number = models.CharField(max_length=180, default="", verbose_name="批准文号")
    approval_number_expire = models.PositiveIntegerField(default=0, verbose_name="批准文号有效期")
    batch_number = models.CharField(max_length=180, default="", verbose_name="批号")
    batch_number_expire = models.PositiveIntegerField(default=0, verbose_name="批号有效期")
    coding = models.CharField(max_length=180, default="", verbose_name="编码")
    model = models.CharField(max_length=30, default="", verbose_name="型号")
    produce_company = models.CharField(max_length=180, default="", verbose_name="生产企业")
    produce_region = models.PositiveIntegerField(default=0, verbose_name="产地id{region}")
    goods_params = models.TextField(default="", verbose_name="商品参数（json数据存储）")
    goods_content_app = models.TextField(default="", verbose_name="商品手机端详情（json数据存储）")
    goods_content_web = models.TextField(default="", verbose_name="商品web端详情")
    goods_use_guide = models.TextField(default="", verbose_name="商品使用指南")
    spec_weight = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="规格重量（kg）")
    spec_volume = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="规格体积（m³）")
    spec_coding = models.CharField(max_length=80, default="", verbose_name="规格编码")
    spec_barcode = models.CharField(max_length=80, default="", verbose_name="规格条形码")
    refund_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="退款金额")
    returned_quantity = models.PositiveIntegerField(default=0, verbose_name="退货数量")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_order_detail"
        verbose_name_plural = "order_detail"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'title', '')}"


class OrderExpress(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    express_id = models.PositiveIntegerField(default=0, verbose_name="快递id{express}")
    express_number = models.CharField(max_length=60, default="", verbose_name="快递单号")
    note = models.CharField(max_length=255, default="", verbose_name="备注")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_order_express"
        verbose_name_plural = "order_express"

    def __str__(self):
        return f"OrderExpress {self.id}"


class OrderExtractionCode(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    order_detail_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单详情id（商品明细）")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    code = models.CharField(max_length=30, default="", db_index=True, verbose_name="取货码")
    total_number = models.PositiveIntegerField(default=1, verbose_name="可核销次数（=购买数量）")
    verify_number = models.PositiveIntegerField(default=0, verbose_name="已核销次数")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_order_extraction_code"
        verbose_name_plural = "order_extraction_code"

    def __str__(self):
        return f"OrderExtractionCode {self.id}"


class OrderFictitiousValue(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    order_detail_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单详情id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    value = models.TextField(default="", verbose_name="虚拟商品展示数据")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_order_fictitious_value"
        verbose_name_plural = "order_fictitious_value"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'value', '')}"


class OrderGoodsInventoryLog(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    order_detail_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单详情id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    order_status = models.SmallIntegerField(default=0, db_index=True, verbose_name="订单状态（0待确认, 1已确认/待支付, 2已支付/待发货, 3已发货/待收货, 4已完成, 5已取消, 6已关闭）")
    original_inventory = models.PositiveIntegerField(default=0, verbose_name="原库存")
    new_inventory = models.PositiveIntegerField(default=0, verbose_name="最新库存")
    is_rollback = models.SmallIntegerField(default=0, verbose_name="是否回滚（0否, 1是）")
    rollback_time = models.PositiveIntegerField(default=0, verbose_name="回滚时间")
    add_time = models.PositiveIntegerField(default=0, verbose_name="创建时间")

    class Meta:
        db_table = "sxo_order_goods_inventory_log"
        verbose_name_plural = "order_goods_inventory_log"

    def __str__(self):
        return f"OrderGoodsInventoryLog {self.id}"


class OrderService(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    service_name = models.CharField(max_length=80, default="", verbose_name="服务人员姓名")
    service_mobile = models.CharField(max_length=30, default="", verbose_name="服务人员手机")
    service_duration_minute = models.PositiveIntegerField(default=0, verbose_name="服务持续分钟")
    service_start_time = models.PositiveIntegerField(default=0, verbose_name="服务开始时间")
    service_end_time = models.PositiveIntegerField(default=0, verbose_name="服务结束时间")
    note = models.CharField(max_length=255, default="", verbose_name="备注")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_order_service"
        verbose_name_plural = "order_service"

    def __str__(self):
        return f"OrderService {self.id}"


class OrderStatusHistory(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    original_status = models.CharField(max_length=60, default="", db_index=True, verbose_name="原始状态")
    new_status = models.CharField(max_length=60, default="", db_index=True, verbose_name="最新状态")
    msg = models.TextField(default="", verbose_name="操作描述")
    creator = models.PositiveIntegerField(default=0, verbose_name="创建-用户id")
    creator_name = models.CharField(max_length=60, default="", verbose_name="创建人-姓名")
    add_time = models.PositiveIntegerField(default=0, verbose_name="创建时间")

    class Meta:
        db_table = "sxo_order_status_history"
        verbose_name_plural = "order_status_history"

    def __str__(self):
        return f"OrderStatusHistory {self.id}"


class OrderTraceSource(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    user_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="用户id")
    order_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单id")
    order_detail_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="订单详情id")
    goods_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="商品id")
    buy_number_value = models.PositiveIntegerField(default=0, verbose_name="购买数量值")
    code = models.CharField(max_length=80, default="", db_index=True, verbose_name="追溯码")
    batch_number = models.CharField(max_length=180, default="", db_index=True, verbose_name="批号")
    batch_number_expire = models.PositiveIntegerField(default=0, verbose_name="批号有效期")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_order_trace_source"
        verbose_name_plural = "order_trace_source"

    def __str__(self):
        return f"OrderTraceSource {self.id}"


class Payment(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    name = models.CharField(max_length=30, default="", verbose_name="名称")
    payment = models.CharField(max_length=60, default="", unique=True, verbose_name="唯一标记")
    logo = models.CharField(max_length=255, default="", verbose_name="logo")
    version = models.CharField(max_length=255, default="", verbose_name="插件版本")
    apply_version = models.CharField(max_length=255, default="", verbose_name="适用系统版本")
    desc = models.CharField(max_length=255, default="", verbose_name="插件描述")
    author = models.CharField(max_length=255, default="", verbose_name="作者")
    author_url = models.CharField(max_length=255, default="", verbose_name="作者主页")
    element = models.TextField(default="", verbose_name="配置项规则")
    config = models.TextField(default="", verbose_name="配置数据")
    apply_terminal = models.CharField(max_length=255, default="", verbose_name="适用终端 php一维数组json字符串存储（pc, h5, ios, android, alipay, weixin, baidu, toutiao, qq）")
    apply_terminal_old = models.CharField(max_length=255, default="", verbose_name="原始适用终端 php一维数组json字符串存储（pc, h5, ios, android, alipay, weixin, baidu, toutiao, qq）")
    is_enable = models.SmallIntegerField(default=1, db_index=True, verbose_name="是否启用（0否，1是）")
    is_open_user = models.SmallIntegerField(default=0, verbose_name="是否对用户开放")
    sort = models.SmallIntegerField(default=0, verbose_name="顺序")
    add_time = models.PositiveIntegerField(default=0, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_payment"
        verbose_name_plural = "payment"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'name', '')}"


class PayLog(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="支付日志id")
    log_no = models.CharField(max_length=60, default="", verbose_name="支付日志订单号")
    user_id = models.PositiveIntegerField(default=0, verbose_name="用户id")
    system_type = models.CharField(max_length=60, default="default", verbose_name="系统类型（默认 default, 其他按照SYSTEM_TYPE常量类型）")
    client_type = models.CharField(max_length=30, default="", verbose_name="客户端类型（pc, h5, ios, android, alipay, weixin, baidu）取APPLICATION_CLIENT_TYPE常量值")
    business_type = models.CharField(max_length=180, default="", db_index=True, verbose_name="业务类型，字符串（如：订单 order、钱包充值 wallet、会员购买 member、等…）")
    status = models.SmallIntegerField(default=0, db_index=True, verbose_name="状态（0待支付, 1已支付, 2已关闭）正常30分钟内未支付将关闭")
    payment = models.CharField(max_length=60, default="", db_index=True, verbose_name="支付方式标记")
    payment_name = models.CharField(max_length=60, default="", verbose_name="支付方式名称")
    subject = models.CharField(max_length=255, default="", verbose_name="订单名称")
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, db_index=True, verbose_name="业务订单金额")
    pay_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, db_index=True, verbose_name="支付金额")
    trade_no = models.CharField(max_length=100, default="", verbose_name="支付平台交易号")
    buyer_user = models.CharField(max_length=60, default="", verbose_name="支付平台用户帐号")
    request_params = models.TextField(default="", verbose_name="请求参数（数组则json字符串存储）")
    pay_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="支付时间")
    close_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="关闭时间")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_pay_log"
        verbose_name_plural = "pay_log"

    def __str__(self):
        return f"{self.id} - {getattr(self, 'log_no', '')}"


class PayLogValue(models.Model):
    id = models.AutoField(primary_key=True, verbose_name="自增id")
    pay_log_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="支付日志id")
    business_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="业务订单id")
    business_no = models.CharField(max_length=60, default="", verbose_name="业务订单号")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")

    class Meta:
        db_table = "sxo_pay_log_value"
        verbose_name_plural = "pay_log_value"

    def __str__(self):
        return f"PayLogValue {self.id}"


class PayRequestLog(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="自增id")
    business_type = models.CharField(max_length=180, default="", db_index=True, verbose_name="业务类型，字符串（如：订单、钱包充值、会员购买、等...）")
    request_params = models.TextField(default="", verbose_name="请求参数（数组则json字符串存储）")
    response_data = models.TextField(default="", verbose_name="响应参数（数组则json字符串存储）")
    business_handle = models.TextField(default="", verbose_name="业务处理结果（数组则json字符串存储）")
    request_url = models.TextField(default="", verbose_name="请求url地址")
    server_port = models.CharField(max_length=10, default="", verbose_name="端口号")
    server_ip = models.CharField(max_length=60, default="", verbose_name="服务器ip")
    client_ip = models.CharField(max_length=60, default="", verbose_name="客户端ip")
    os = models.CharField(max_length=20, default="", verbose_name="操作系统")
    browser = models.CharField(max_length=20, default="", verbose_name="浏览器")
    method = models.CharField(max_length=4, default="", verbose_name="请求类型")
    scheme = models.CharField(max_length=5, default="", verbose_name="http类型")
    version = models.CharField(max_length=5, default="", verbose_name="http版本")
    client = models.TextField(default="", verbose_name="客户端详情信息")
    add_time = models.PositiveIntegerField(default=0, db_index=True, verbose_name="添加时间")
    upd_time = models.PositiveIntegerField(default=0, verbose_name="更新时间")

    class Meta:
        db_table = "sxo_pay_request_log"
        verbose_name_plural = "pay_request_log"

    def __str__(self):
        return f"PayRequestLog {self.id}"


class RefundLog(models.Model):
    id = models.BigAutoField(primary_key=True, verbose_name="退款日志id")
    pay_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="支付id")
    user_id = models.PositiveIntegerField(default=0, verbose_name="用户id")
    business_id = models.PositiveIntegerField(default=0, db_index=True, verbose_name="业务订单id")
    business_type = models.CharField(max_length=180, default="", db_index=True, verbose_name="业务类型，字符串（如：订单、钱包充值、会员购买、等...）")
    trade_no = models.CharField(max_length=100, default="", verbose_name="支付平台交易号")
    buyer_user = models.CharField(max_length=60, default="", verbose_name="支付平台用户帐号")
    refund_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="退款金额")
    pay_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="订单实际支付金额")
    msg = models.TextField(default="", verbose_name="描述")
    payment = models.CharField(max_length=60, default="", db_index=True, verbose_name="支付方式标记")
    payment_name = models.CharField(max_length=60, default="", verbose_name="支付方式名称")
    refundment = models.SmallIntegerField(default=0, verbose_name="退款类型（0原路退回, 1退至钱包, 2手动处理）")
    request_params = models.TextField(default="", verbose_name="请求参数（数组则json字符串存储）")
    return_params = models.TextField(default="", verbose_name="支付平台返回参数（以json存储）")
    add_time = models.PositiveIntegerField(verbose_name="添加时间")

    class Meta:
        db_table = "sxo_refund_log"
        verbose_name_plural = "refund_log"

    def __str__(self):
        return f"RefundLog {self.id}"
