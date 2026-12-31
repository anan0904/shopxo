# ShopXO Django 重构版

原项目：[ShopXO](https://github.com/anan0904/shopxo)（ThinkPHP 6 + MySQL 的 B2C 电商系统，分支 `todjango`，v6.9.4）。
本仓库在保留完整 git 历史的基础上，把原 PHP 实现重构为 **可运行的 Django 工程**：
沿用原系统的数据库结构（84 张 `sxo_*` 表）、业务规则（订单状态机、库存扣减规则、密码算法等），
用 Django 的 models / services / views / templates 重新实现前后台与接口。

- 工作分支：`django-refactor`（从 `todjango` 切出，原始 PHP 代码完整保留在 `legacy/`，用 `git log --follow` 可追溯历史）
- 运行方式：Django 自带开发服务器，默认 SQLite，可切换 MySQL
- 数据：直接从原系统 `legacy/config/shopxo.sql` 导入（5983 行，含 28 个商品、766 个分类、3447 条地区数据）

---

## 1. 快速开始

环境要求：Python ≥ 3.12（当前验证组合：Python 3.13 + Django 6.1.4），无需 Node。

```bash
# 0) 本地开发必须显式打开调试模式（生产默认关闭，且要求显式 SECRET_KEY）
export SHOPXO_DEBUG=1

# 1) 安装依赖（建议虚拟环境）
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2) 建表
python manage.py migrate

# 3) 导入原系统数据（商品/分类/品牌/配置/地区/管理员/导航等）
python manage.py import_shopxo

# 4) 初始化演示数据（支付方式、演示买家、示例文章、内置插件、语言包、装修演示页）
python manage.py seed_demo

# 5) 启动
python manage.py runserver 0.0.0.0:8000
```

依赖说明：`Django` 为必需；`cryptography`（支付宝/微信签名与回调解密）、`qrcode` + `Pillow`（微信扫码支付二维码 PNG 输出）为可选依赖，
未安装时真实渠道在收银台**不可用（不会自动回退模拟支付）**，演示环境请直接使用内置「模拟支付」渠道；缺少 `Pillow` 时 `/pay/qrcode/<log_no>/` 会返回 503 提示（不再是 500），请按 `requirements.txt` 安装。

### 生产环境配置

| 环境变量 | 说明 | 默认值 |
| --- | --- | --- |
| `SHOPXO_DEBUG` | 调试模式，生产必须为 `0` | `0` |
| `SHOPXO_SECRET_KEY` | 密钥，`DEBUG=0` 时未设置会直接启动失败 | 无（本地调试自动使用临时值） |
| `SHOPXO_ALLOWED_HOSTS` | 允许访问的域名，逗号分隔 | `localhost,127.0.0.1,[::1]` |
| `SHOPXO_HTTPS` | 站点走 HTTPS，开启安全 Cookie / HSTS / 跳转 | `0` |
| `SHOPXO_HSTS_SECONDS` | HSTS 有效期 | 开启 HTTPS 时 31536000 |
| `SHOPXO_CSRF_TRUSTED_ORIGINS` | CSRF 可信来源，逗号分隔 | 空 |

```bash
export SHOPXO_DEBUG=0 \
       SHOPXO_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(50))')" \
       SHOPXO_ALLOWED_HOSTS=shop.example.com SHOPXO_HTTPS=1
python manage.py check --deploy      # 应无 ERROR；未配置支付渠道时会有 2 条 shopxo.W001 告警（WARNING，不阻断）
python manage.py collectstatic --noinput
```

> 静态资源：`DEBUG=0` 时 Django 不再直接托管静态文件，请用 Nginx 指向 `staticfiles/`（或 `runserver --insecure` 临时预览）。
> DIY 预览页通过 `X-Frame-Options: SAMEORIGIN` 单独放开同源嵌套，其余页面保持 `DENY`。

### 安全说明

| 项目 | 处理方式 |
| --- | --- |
| 支付回调 | `/pay/notify/<channel>/` 与 `/api/pay/notify/<channel>/` 同一套校验：支付宝 RSA2 验签、微信平台证书验签（时间戳 5 分钟内、商户号/应用号匹配、AES-GCM 解密并校验金额）；模拟支付校验会话用户与支付单归属；重复回调幂等、已关闭支付单拒绝。**真实渠道未配置（含微信平台证书/公钥缺失）时一律拒收回调**，仅本站收银台带 `mock=1` 的模拟回调可用 |
| 口令存储 | 兼容旧 `md5(salt+pwd)` 校验，前台密码登录、验证码登录、后台登录成功后透明升级为 Django PBKDF2；注册、前台改密、后台 `/admin/password/` 改密直接写 PBKDF2 |
| 会话安全 | 前台密码/验证码登录与后台登录成功后 `request.session.cycle_key()`，防会话固定 |
| 富文本 | 商品详情 `content_web`（页面与 `/api/goods/detail/`）、文章正文、DIY 组件（HTML/公告）、自定义页 HTML、站点公告与版权、均经 `services/richtext.clean()` 白名单清洗：移除 `script/style/iframe/form` 与 `on*` 事件，保留排版标签、图片与 http/https/mailto 链接；**`data:`（base64 内联图片）会被剥离**，请使用上传后的图片 URL |
| 匿名浏览 | 商品/文章详情的浏览记录与访问量仅对登录用户写库，避免匿名流量放大数据库写 |
| 接口鉴权 | 业务写接口需登录会话 + CSRF Token（表单 `csrfmiddlewaretoken` 或请求头 `X-CSRFToken`）；仅支付回调、登录/注册/验证码发送保留 CSRF 豁免。纯 API 客户端（APP/小程序）通过 `GET /api/csrf/` 获取 Token，缺少 Token 返回 403 + `code=-101` |
| 支付渠道 | 真实渠道（支付宝/微信）配置不完整时默认**收银台不可用并报错**，不静默回退模拟支付；仅显式调试开关 `common_pay_mock_fallback_allow=1` / `SHOPXO_PAY_MOCK_FALLBACK=1` 可回退；`python manage.py check` 通过 system check `shopxo.W001` 输出渠道告警（前台提示不回显缺失配置项，仅后台展示） |
| 支付页面 | `/pay/gateway`、`/pay/wechat`、`/pay/qrcode/<log_no>/` 均校验支付单归属，未登录或非本人支付单返回 403，匿名无法读取支付信息与 `code_url` 二维码 |
| 登录限速 | 同一「帐号 + IP」连续失败 5 次锁定 10 分钟（前台、后台、验证码登录均生效）；`services/security.py`。客户端 IP 默认只取 `REMOTE_ADDR`，仅当 `REMOTE_ADDR` 命中 `SHOPXO_TRUSTED_PROXIES`（可信反向代理）时才读取 `X-Forwarded-For`，防止伪造 XFF 绕过限速 |
| 短信调试 | console 调试模式仅 `DEBUG=1` 或显式开启（`SHOPXO_SMS_DEBUG=1` / 后台 `common_sms_console_allow=1`）时可用，生产默认拒绝；`sxo_sms_log` 中验证码一律脱敏（如 `1***6`） |
| 跳转安全 | 登录/注册回跳参数只接受站内相对路径，拦截 `//evil.com`、`http://...` 等开放重定向 |
| XSS | 商品规格数据通过 `json_script` 输出，不再拼接进 HTML 属性 |
| 库存一致 | 下单条件更新预占库存，支付/发货不重复扣减，取消/关闭/全额退款按库存日志回滚 |

> 限速与验证码计数默认使用 Django 本地内存缓存（单进程有效）。多进程/多机部署请在 `settings.py` 配置 Redis 或数据库缓存，以获得全局一致的限速效果。

访问地址：

| 入口 | 地址 | 帐号 |
| --- | --- | --- |
| 前台商城 | http://localhost:8000/ | demo / 123456 |
| 管理后台 | http://localhost:8000/admin/ | admin / shopxo |
| 数据接口 | http://localhost:8000/api/goods/list/ | 同前台会话 |

> 密码算法与原系统一致：`md5(salt + 明文)`，因此原库中的管理员/用户可直接登录，无需重置密码。

### 切换 MySQL

```bash
export SHOPXO_DB_ENGINE=mysql SHOPXO_DB_NAME=shopxo \
       SHOPXO_DB_USER=root SHOPXO_DB_PASSWORD=xxxx SHOPXO_DB_HOST=127.0.0.1
pip install mysqlclient
python manage.py migrate && python manage.py import_shopxo && python manage.py seed_demo
```

### 冒烟测试

```bash
python tools/smoke_test.py
# 覆盖：浏览 → 多语言切换 → 加购 → 结算 → 下单 → 支付回调 → 后台发货 → 确认收货
#        → 售后申请/审核/退款 → 插件市场 → DIY 装修 → 支付宝/微信渠道签名与回调 → 验证码
```

---

## 2. 目录结构

```
shopxo/
├── manage.py
├── shopxo/                 # Django 配置（settings / urls / wsgi / asgi）
├── apps/                   # 业务应用，按原系统 service 域拆分
│   ├── core/               # 配置、地区、附件、导航、文章、轮播、快递、日志 + 导入命令
│   ├── goods/              # 商品、分类、品牌、规格、参数、相册、评价、收藏、仓库
│   ├── cart/               # 购物车
│   ├── order/              # 订单、明细、地址、状态历史、售后、支付日志、退款
│   ├── user/               # 用户、地址、积分、消息、平台
│   ├── adminpanel/         # 管理员、角色、权限、快捷菜单
│   ├── design/             # DIY / 页面装修 / 表单 / APP 导航
│   ├── plugins/            # 插件数据表
│   └── api/                # JSON 接口（无模型）
├── services/               # 业务服务层（对应原 app/service/*.php）
│   ├── goods.py cart.py buy.py order.py pay.py user.py config.py common.py
│   ├── plugins.py          # 插件市场 + 支付插件注册表
│   ├── pay_alipay.py       # 支付宝电脑网站支付（RSA2 签名 / 回调验签）
│   ├── pay_wechat.py       # 微信支付 APIv3 Native（签名下单 / 回调解密）
│   ├── aftersale.py        # 售后/退款工单
│   ├── design.py           # DIY 装修、布局绑定、主题素材、自定义页面
│   ├── i18n.py             # 多语言语言包与业务数据翻译
│   └── notify.py           # 短信/邮件验证码与发送日志
├── templates/              # 前台 + 后台模板
├── static/                 # css/js/svg + 原系统 upload 图片（34MB）
├── tools/
│   ├── generate_models.py  # 从 SQL 生成 models（可重跑）
│   └── smoke_test.py       # 端到端冒烟测试
├── miniprogram/            # 微信小程序前端（商城前台，2026-12-31 自 xie/xsapp 迁入）
├── legacy/                 # 原始 ThinkPHP 工程（只读参考，含 config/shopxo.sql）
└── db.sqlite3              # 默认数据库（已 gitignore）
```

---

## 3. 重构说明：PHP → Django 映射

| 原系统 | Django 实现 | 说明 |
| --- | --- | --- |
| `app/index/controller/*` | `apps/*/views.py`（前台）+ `templates/*.html` | 首页/分类/搜索/详情/购物车/结算/支付/用户中心 |
| `app/admin/controller/*` | `apps/adminpanel/views.py` + `templates/admin/*` | 自建后台：登录、仪表盘、商品/分类/品牌/订单/用户/支付/内容/设置 |
| `app/api/controller/*` | `apps/api/views.py` | 统一 `{code,msg,data}` 返回，`-100` 表示未登录 |
| `app/service/*.php`（90+ 个） | `services/*.py` | 保留业务规则，用 Django ORM 重写查询与事务 |
| `config/shopxo.sql`（84 张表） | `apps/*/models.py` | 由 `tools/generate_models.py` 解析 DDL 生成，`db_table` 保留 `sxo_` 前缀 |
| `app/service/*Service.php` 中的状态常量 | `services/order.py::STATUS_TEXT` | 订单 0~6、支付 0~3 与原系统一致 |
| ThinkPHP 模板（Smarty 语法） | Django Template | 重新实现页面，复用原系统图片资源与视觉元素 |
| 支付插件（plugins/payment/*） | `services/plugins.py` + `services/pay.py` | 插件注册表：`register_gateway()` 注册渠道；密钥缺失时该渠道收银台不可用，仅显式调试开关可回退模拟支付 |
| 支付宝/微信官方 SDK | `services/pay_alipay.py` / `services/pay_wechat.py` | RSA2 签名下单、回调验签；微信 APIv3 签名 + AES-256-GCM 解密，均用 `cryptography` 实现 |
| `app/lang/*.php` + `sxo_i18n_value` | `services/i18n.py` + `{% t %}` / `{% tr %}` 模板标签 | 语言包 + 业务字段翻译，前台语言切换写入 session |
| `app/design`（DIY / 布局 / 主题数据 / 自定义页） | `services/design.py` + `apps/design/views.py` | 组件化装修配置（JSON），后台可视化编辑 + iframe 预览 |
| `OrderAftersaleService` | `services/aftersale.py` | 售后工单状态机、退款写 `sxo_refund_log` 并回写订单 |
| 短信/邮件公共库 | `services/notify.py` | 验证码生成/限频/校验，日志落 `sxo_sms_log` / `sxo_email_log` |

### 核心业务规则（与原系统一致）

- **规格/价格**：多规格商品按规格值组合匹配 `sxo_goods_spec_base`（价格、库存、重量），单规格商品取默认基础值；组合不匹配或库存不足直接拦截。
- **购物车**：同商品同规格累加数量，受库存与限购数量约束；价格以下单时规格基础值重新校验，避免快照过期。
- **下单**：订单号 `年月日时分秒 + 6 位随机数`；默认状态 `1 待付款`（预约模式为 `0 待确认`）；0 元订单直接 `2 待发货` 且视为已支付；写入 `sxo_order_address` 地址快照与 `sxo_order_status_history` 状态日志；下单后清理购物车。
- **库存扣减**：遵循配置 `common_deduction_inventory_rules`（0 下单确认 / 1 支付成功 / 2 发货），本库默认 `1`；为避免并发超卖，规则 0/1 在下单时即以「条件更新」预占库存（`inventory >= 购买数量` 才扣减），不足则整单回滚；规则 2 在发货时同样条件扣减校验。扣减写入 `sxo_order_goods_inventory_log`，取消/关闭/全额退款按日志回滚，支付阶段不会重复扣减。
- **销量**：遵循 `common_goods_sales_count_inc_rules`（默认 1 = 收货时增加）。
- **支付**：支付日志 `sxo_pay_log` + `sxo_pay_log_value` 关联订单；`/pay/notify/<payment>/` 与 `/api/pay/notify/<payment>/` 共用一套校验（真实渠道验签+金额校验，模拟支付校验会话用户与支付单归属），已支付回调幂等、已关闭支付单拒绝；成功后订单状态 → `2 待发货`、`pay_status=1`，加销量、写状态日志与站内消息。线下支付订单进入「待发货 + 未支付」，后台确认收款后才置为已支付。
- **线下支付发货**：货到付款/门店付款订单默认允许「未确认收款即发货」；门店付款场景可在后台「站点设置」把 `common_under_line_delivery_need_pay` 设为 `1`，此时线下订单必须先「确认线下收款」才能发货（后台订单详情会给出提示）。
- **订单流转**：待确认 → 待付款 → 待发货 →（后台发货）待收货 →（用户收货）已完成；取消 `5`、关闭 `6` 均回滚库存；已支付订单不允许直接关闭，必须走售后退款（全额退款后自动关闭）。
- **超时关单**：仅「待付款（status=1）且未支付」的订单超过 `common_order_auto_close_time` 分钟（后台「站点设置」可改，默认 30，0 表示关闭；也可用环境变量 `SHOPXO_ORDER_AUTO_CLOSE_MINUTES` 覆盖）自动关闭，释放预占库存并**同步关闭关联的未支付支付日志**（收银台不可再打开），待确认（status=0）与线下支付订单不参与。执行方式：

```bash
python manage.py order_auto_close            # 按站点配置执行
python manage.py order_auto_close --dry-run   # 只查看将被关闭的订单
```

> **部署必做**：超时关单依赖外部调度触发，未配置 cron / systemd timer 时该机制不会自动执行。
> cron 示例（每分钟）：
>
> ```bash
> * * * * * cd /path/to/shopxo && /path/to/venv/bin/python manage.py order_auto_close >> /var/log/shopxo-order-close.log 2>&1
> ```
>
> systemd timer 示例：
>
> ```ini
> # /etc/systemd/system/shopxo-order-close.service
> [Unit]
> Description=ShopXO 超时未支付订单自动关闭
> After=network.target
>
> [Service]
> Type=oneshot
> WorkingDirectory=/path/to/shopxo
> Environment=SHOPXO_DEBUG=0
> Environment=SHOPXO_SECRET_KEY=替换为生产密钥
> ExecStart=/path/to/venv/bin/python manage.py order_auto_close
> ```
>
> ```ini
> # /etc/systemd/system/shopxo-order-close.timer
> [Unit]
> Description=每分钟执行 ShopXO 超时关单
>
> [Timer]
> OnBootSec=2min
> OnUnitActiveSec=1min
> AccuracySec=30s
>
> [Install]
> WantedBy=timers.target
> ```
>
> ```bash
> sudo systemctl daemon-reload
> sudo systemctl enable --now shopxo-order-close.timer
> systemctl list-timers shopxo-order-close.timer
> ```
- **站点开关**：`home_site_web_state=0` 时前台展示关闭页，后台仍可访问（中间件实现）。

### 已实现功能

前台：首页（默认模板或 DIY 装修配置渲染）、分类树与筛选排序、搜索、商品详情（相册、规格联动选价、参数、评价、详情、多语言标题）、购物车（增删改、失效标记）、结算确认（地址/支付方式/备注）、下单、模拟支付收银台/微信扫码页与回调、支付结果页、登录（密码 + 验证码）、注册（可选验证码）、用户中心（订单列表/详情/取消/收货/删除、**退款售后申请/取消/退货物流**、地址管理、收藏、消息、资料、改密）、文章列表与详情、**多语言切换（简体/English/繁體）**、自定义单页 `/page/<id>/`。

后台：管理员登录（兼容原密码）、仪表盘统计、商品列表/筛选/新增/编辑/上下架/删除（含多规格价格库存维护）、分类管理、品牌管理、订单列表/详情/确认/发货（记录快递）/取消/关闭/线下收款确认、**售后工单列表/处理（同意退货、同意退款、拒绝、确认收货退款）**、用户列表与启停、支付方式启停、文章列表、**插件市场（安装/启停/卸载/配置）**、**DIY 装修（组件增删排序 + 实时预览 + 布局绑定）**、**主题素材、自定义页面**、**多语言维护（语言包 + 业务翻译）**、**短信/邮件日志**、站点设置（`sxo_config`）。

接口：`/api/goods/list|detail|category|search`、`/api/cart/index|save|stock|delete`、`/api/buy/confirm`、`/api/order/create|list|detail|cancel|collect`、`/api/pay/index|notify/<payment>`、`/api/user/login|login/code|code/send|register|logout|info|address*`、`/api/csrf/`（获取 CSRF Token）、`/api/index`。

### 未迁移部分（原样保留在 legacy/，可继续迭代）

小程序/APP 端多端适配、优惠券/拼团/秒杀等营销插件、数据导出与 SQL 控制台、配送员与自提点调度、统计报表、短信/邮件模板可视化编辑等运维功能。
这些模块的**数据表已全部建模**，接入时只需补 service + view，无需再改库结构。

---

## 3.1 新增模块使用说明

### 插件市场与支付插件机制

- 入口：后台「插件市场」`/admin/plugin/`；`seed_demo` 会自动注册 6 个内置插件（模拟支付、支付宝、微信支付、货到付款、短信通知、邮件通知）。
- 机制：`services/plugins.py` 声明插件与配置项（`sxo_plugins` / `sxo_plugins_category` / `sxo_plugins_data_config`），
  `services/pay.py` 用 `register_gateway()` 维护渠道注册表；支付方式（`sxo_payment`）随插件启停同步。
- 停用某个支付插件后，前台收银台立即不再展示该渠道。

### 支付宝 / 微信支付

| 渠道 | 配置项（后台插件配置） | 说明 |
| --- | --- | --- |
| 支付宝 | `app_id`、`merchant_private_key`、`alipay_public_key`、可选 `gateway`/`notify_url` | 电脑网站支付 `alipay.trade.page.pay`，RSA2 签名；回调验签 + APPID/金额校验 |
| 微信支付 | `app_id`、`mch_id`、`merchant_serial_no`、`merchant_private_key`、`api_v3_key`、`platform_public_key`、可选 `notify_url` | APIv3 Native 扫码下单；回调平台证书验签 + AES-256-GCM 解密；`/pay/wechat/<log_no>/` 展示二维码。平台证书缺失时渠道视为未配置、回调一律拒收 |

- **未配置密钥时默认不提供该渠道**：已选择支付宝/微信但配置不完整时，收银台不再展示该渠道，
  直接调用会返回「渠道未配置，暂不可用」且不生成支付日志（不会静默回退模拟支付）。
  仅显式开启调试开关（后台 `common_pay_mock_fallback_allow=1` 或 `SHOPXO_PAY_MOCK_FALLBACK=1`）时才回退模拟支付用于联调；
  启动时 `python manage.py check`（system check `shopxo.W001`，见 `apps/core/checks.py`）会对配置不完整的已启用渠道给出告警。
- 回调地址：`/pay/notify/Alipay/`、`/pay/notify/WeChat/`（已 `csrf_exempt`，按渠道要求返回 `success` / `{"code":"SUCCESS"}`）。
- `smoke_test.py` 会用本地生成的 RSA 密钥对 + AES-GCM 数据完整验证签名、验签、篡改拦截与订单推进，无需真实商户号。

### 售后 / 退款工单

- 用户：订单详情页「申请售后」→ 选择仅退款/退货退款、数量、原因 → 售后列表 `/user/aftersale/` 跟踪进度、填写退货快递、取消申请。
- 后台：`/admin/aftersale/` 列表与处理页，可同意退货、确认收货并退款、拒绝（填拒绝原因）。
- 规则：仅已支付（含部分退款）订单可申请；数量不超过可退数量；时限由 `common_aftersale_time`（默认 15 天）控制；
  退款写入 `sxo_refund_log`，并按「部分/全部」回写订单 `refund_price`、`pay_status`、`returned_quantity`，全额退款的未发货订单自动关闭。
- 全过程写入 `sxo_order_aftersale_status_history`，并给用户推送站内消息。
- **真实渠道退款限制**：支付宝/微信等真实渠道**未接入渠道退款 API**，后台同意退款时会被拦截并提示；
  判定依据是 `sxo_pay_log` 记录的**历史支付渠道**（不受插件停用/配置变更影响，`fallback_mock=true` 的模拟回退单除外）；
  需先在渠道后台原路退款，再把退款方式选择「手动处理」确认，此时 `sxo_refund_log.return_params` 记为
  `{"mode": "manual", "real_channel": true}`，仅做记账。后台售后处理页会显著提示该限制。

### DIY 装修

- 入口：后台「DIY 装修」`/admin/diy/`，支持新建页面、组件添加/上下移动/删除、组件参数编辑、右侧 iframe 实时预览。
- 组件类型：轮播图、公告条、标题栏、分类导航、商品列表（热销/新品/推荐）、文章列表、主题素材块、自定义 HTML。
- 首页渲染：`sxo_layout` 绑定的装修页（需已启用）优先 → 否则第一个已启用的装修页 → 都没有则回退系统默认首页（原模板）。
- 另有「主题素材」（`sxo_theme_data`，单图文/多图文/商品/商品组）与「自定义页面」（`sxo_custom_view`，前台 `/page/<id>/`）。

### 多语言

- 语言：`zh-CN`（默认）、`en-US`、`zh-TW`；前台顶栏切换（`/lang/<code>/`，写入 session），默认语言由 `common_default_lang` 控制。
- 语言包：`sxo_i18n_value` 中 `table_name = lang_pack`，`field` 为语言键；模板用 `{% t "nav_home" %}`，服务层用 `i18n.t(key, lang)`。
- 业务翻译：同一张表按 `table_name + business_id + field` 存翻译（如 `goods/12/title`），模板可用 `{% tr "goods" goods.id "title" goods.title %}`，
  商品详情页已按当前语言展示标题与简介。
- 后台：`/admin/i18n/` 支持筛选、行内编辑、删除、设为默认语言、补齐内置语言包。

### 短信 / 邮件验证码

- 发送接口：`POST /user/code/send/` 与 `POST /api/user/code/send/`，参数 `account`、`channel`（sms/email）、`scene`（register/login/reset/bind）。
- 规则：6 位数字、同一帐号同一场景 60 秒内只能发送一次、5 分钟有效、最多校验 5 次，校验成功立即失效。
- 渠道：默认「调试模式」把验证码打印到服务端控制台（日志中验证码脱敏，不落明文）。
  调试模式在生产（`SHOPXO_DEBUG=0`）下**短信与邮件均默认拒绝发送**，必须显式开启
  `SHOPXO_SMS_DEBUG=1` / `SHOPXO_EMAIL_DEBUG=1`，或后台配置 `common_sms_console_allow=1` / `common_email_console_allow=1` 才可用；
  启用「短信通知」插件并选择 `aliyun` 可走阿里云短信（HMAC-SHA1 签名），启用「邮件通知」插件并填写 SMTP 后走真实发信。
- 登录：`/user/login/?type=code` 验证码登录，接口 `POST /api/user/login/code/`；注册页可填验证码，
  强制校验由 `common_register_need_verify` 控制。
- 后台：`/admin/notify/?tab=sms|email` 查看发送状态、失败原因与筛选。

### 纯 API 客户端接入（APP / 小程序）

写接口（`/api/cart/save/`、`/api/order/create/` 等）开启 CSRF 校验，请求需带 `X-CSRFToken` 请求头：

```bash
# 1) 获取 Token（响应同时下发 shopxo_csrftoken cookie）
curl -c cookie.txt https://your-domain/api/csrf/
# {"code":0,"data":{"csrf_token":"...","cookie_name":"shopxo_csrftoken","header_name":"X-CSRFToken"}}

# 2) 登录（下发 session cookie）
curl -b cookie.txt -c cookie.txt -d "accounts=demo&pwd=123456" https://your-domain/api/user/login/

# 3) 写接口带上 Token（body 返回的 csrf_token 或 cookie 中的值）
curl -b cookie.txt -H "X-CSRFToken: <csrf_token>" -d "goods_id=1&stock=1" https://your-domain/api/cart/save/
```

- 缺少 Token 时返回 HTTP 403 + `{"code":-101,"msg":"CSRF 校验失败，请刷新页面后重试"}`。
- 只读接口（`GET /api/goods/*`、`/api/index/` 等）无需 Token；支付回调、登录/注册、验证码发送已豁免 CSRF。
- APP/小程序需保存同一个 Cookie 容器（`shopxo_sessionid` + `shopxo_csrftoken`），否则会话与 Token 不匹配。

---

## 4. 开发提示

- 修改/新增原系统数据表后重新生成模型：先更新 `legacy/config/shopxo.sql`，再执行
  `python tools/generate_models.py`，然后执行 `python manage.py makemigrations`。
- 重新灌数据：`python manage.py import_shopxo --flush`（清空后重建基础数据）。
- 只导入某几张表：`python manage.py import_shopxo --only goods,goods_category`。
- 静态图片来自原系统 `/static/upload/...`，数据库里存的就是该相对路径，已随仓库提供。

---

## 5. 与远端仓库的关系

本工作副本从 GitHub 公开仓库 `anan0904/shopxo` 的 `todjango` 分支克隆，保留完整 git 历史（本地 fork）。
由于团队未关联云仓库、也没有该 GitHub 仓库的推送权限，重构提交只存在于本地 `django-refactor` 分支；
若需要推送，需先把该仓库 fork 到有写权限的账号，或为团队添加云仓库后 `git push`。

---

### 割接提示（口令与旧端）

- 用户/管理员首次成功登录后，口令会从 `md5(salt+pwd)` 透明升级为 Django PBKDF2，**不可逆**；
  若切换期旧 PHP 站点仍连接同一个 `sxo_` 库，已升级账号将无法在旧端登录（旧端只认 md5）。
  建议整站切换后停用旧端，或让 Django 版本使用独立数据库。
- 口令不做 trim：前后空格属于密码的一部分，迁移脚本与登录流程都不要自动裁剪。

---

## 5.5 养老小程序适配层（care）与 djangosite 割接

本工作副本已作为「养老服务商城」主系统运行（gunicorn 127.0.0.1:8000，`shopxo.service`），
原自定义后端 djangosite 已停用并归档到 `/data/project/djangosite_legacy`。
郯城养老小程序（`/data/project/xie/xsapp/miniprogram`）前端保持不变，仅 `utils/api.js`
改为 ShopXO 会话 Cookie 认证；后端适配层在 `apps/care/`：

- **契约**：`apps/care/api.py` 的路由、请求体、响应字段与 djangosite `xsapi/views.py` 完全一致
  （原始 JSON、错误 `{"detail": ...}` + HTTP 状态码），小程序页面与 `store.js` 零改动。
- **路由前缀**：care 接口挂在 `api/care/...`（如 `api/care/catalog/products`），与 ShopXO 原生
  `/api/...` 互不冲突；小程序 `api.js` 统一给路径加 `/care` 前缀。
- **认证**：care 视图全部 `@csrf_exempt`，凭证走 ShopXO 会话 Cookie `shopxo_sessionid`
  （小程序 `wx.request` 不自动管理 Cookie，`api.js` 手动捕获 `res.cookies` 并回传 `Cookie` 头）。
- **扩展模型**（`apps/care/models.py`，ShopXO 原生没有的业务概念）：
  `ServicePoint` 服务点、`TimeSlot` 预约时段名额、`Staff` 服务人员、`Booking` 订单预约单、
  `Feedback` 意见反馈、`HotKeyword` 热词、`Banner` 轮播；另有两个扩展字段：
  `Cart.checked`（小程序勾选态）、`GoodsCategory.key`（业务唯一标记）。
- **身份映射**：商品 key（p1-p11）存 `Goods.coding`，分类/子分类 key（peizhen/s01...）存
  `GoodsCategory.key`；type/unit/duration/tag/specs/flow/guarantees 存 `GoodsParams(scope=1)`；
  价格存 `GoodsSpecBase` + `Goods.price/min_price` 冗余；图片统一归一为小程序本地包资源
  `/assets/goods/goods-<N>.png`（源库里 `p<N>.png` 旧格式自动改写）。
- **订单映射**：旧订单号保留在 `Order.order_no`，`Order.id` 为整数契约 id；状态字符串与
  ShopXO 整数 `status/pay_status` 双向映射（见 `shopxo_status_to_contract`）；服务订单建
  `Booking` 行；已评价订单建 `GoodsComments`；迁移订单 `user_note` 加「【测试数据】」前缀。

### 数据迁移

```bash
# 源库连接走环境变量（默认 xsapp_admin 库）
export LEGACY_DB_HOST=127.0.0.1 LEGACY_DB_USER=xsapp \
       LEGACY_DB_PASSWORD=xsapp_pass_2026 LEGACY_DB_NAME=xsapp_admin
python manage.py migrate_legacy            # 幂等：已迁移会拒绝重跑
python manage.py migrate_legacy --force    # 清空本命令写入的业务表后重跑
```

迁移内容：用户（游客 phone=NULL → mobile=""）、分类+子分类、商品（含规格/参数/相册/分类关联）、
订单+明细+地址快照+预约+评价、时段/人员/服务点/轮播/热词、购物车、收藏、足迹、搜索历史、
地址簿、反馈；时间字符串统一转 Unix 秒时间戳。

### 本机部署现状

- `shopxo.service`：gunicorn 2 worker 绑定 127.0.0.1:8000，`SHOPXO_DEBUG=0` + 生产 `SHOPXO_SECRET_KEY` + MySQL。
- nginx（`/data/nginx`）：`:8443`（真机 HTTPS 调试）与 `:8081`（Cloudflare 隧道 ygsx.2miu.org）
  均反代到 8000；`:8081` 的 `/api/` 透传边缘 `X-Forwarded-Proto`（避免覆盖成 http 触发应用
  https 重定向循环）。已退役的 djangosite `/xie/admin` 块已移除。
- 小程序 `utils/config.js` `BASE_URL=https://ygsx.2miu.org/api` 不变；`utils/api.js` 见上。

---

## 6. 生产部署清单

### 6.1 环境变量

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `SHOPXO_DEBUG` | 是 | 生产必须为 `0`（默认即 0）；为 0 时必须提供 `SHOPXO_SECRET_KEY` |
| `SHOPXO_SECRET_KEY` | 是 | 生产密钥，泄露需立即更换（会话与签名全部失效） |
| `SHOPXO_ALLOWED_HOSTS` | 是 | 逗号分隔域名，如 `shop.example.com` |
| `SHOPXO_CSRF_TRUSTED_ORIGINS` | 建议 | 如 `https://shop.example.com` |
| `SHOPXO_TRUSTED_PROXIES` | 建议 | 反向代理地址（如 `127.0.0.1`）；未配置时不信任 `X-Forwarded-For` |
| `SHOPXO_DB_ENGINE` / `_NAME` / `_USER` / `_PASSWORD` / `_HOST` / `_PORT` | 建议 | MySQL 连接（默认 SQLite） |
| `SHOPXO_REDIS_URL` | 建议 | 如 `redis://127.0.0.1:6379/1`，登录限速与验证码走 Redis |
| `SHOPXO_ORDER_AUTO_CLOSE_MINUTES` | 可选 | 覆盖未支付订单超时关单分钟数（0 关闭） |
| `SHOPXO_PAY_MOCK_FALLBACK` / `SHOPXO_SMS_DEBUG` / `SHOPXO_EMAIL_DEBUG` | 可选 | 调试开关，生产保持 `0` |

### 6.2 初始化步骤

```bash
pip install -r requirements.txt          # 版本已锁定（==）
export SHOPXO_DEBUG=0
export SHOPXO_SECRET_KEY='替换为随机长字符串'
export SHOPXO_ALLOWED_HOSTS='shop.example.com'
python manage.py migrate
python manage.py import_shopxo           # 导入原系统数据；演示环境可再执行 seed_demo
python manage.py collectstatic --noinput # 静态资源收集到 staticfiles/
python manage.py check                   # 应无 shopxo.W001（支付渠道配置完整）
```

### 6.3 gunicorn + systemd

```bash
pip install gunicorn
```

```ini
# /etc/systemd/system/shopxo.service
[Unit]
Description=ShopXO Django
After=network.target mysql.service redis.service

[Service]
User=www-data
WorkingDirectory=/srv/shopxo
EnvironmentFile=/etc/shopxo.env
ExecStart=/srv/shopxo/.venv/bin/gunicorn shopxo.wsgi:application \
    --workers 3 --bind 127.0.0.1:8000 --timeout 60 --access-logfile -
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now shopxo
```

> 使用 `127.0.0.1:8000` 而不是 unix socket，便于 Nginx 传递真实 `REMOTE_ADDR`，
> 配合 `SHOPXO_TRUSTED_PROXIES=127.0.0.1` 正确读取 `X-Forwarded-For`。

### 6.4 Nginx

```nginx
# HTTP -> HTTPS 跳转
server {
    listen 80;
    server_name shop.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    http2 on;
    server_name shop.example.com;
    client_max_body_size 20m;

    ssl_certificate     /etc/letsencrypt/live/shop.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/shop.example.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    location /static/ { alias /srv/shopxo/staticfiles/; expires 7d; }
    location /media/  { alias /srv/shopxo/media/; expires 7d; }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

> 启用 HTTPS 后需同步设置 `SHOPXO_HTTPS=1`、`SHOPXO_CSRF_TRUSTED_ORIGINS=https://shop.example.com`。
> `http2 on;` 需要 **Nginx ≥ 1.25.1**；旧版本请把 `listen 443 ssl;` + `http2 on;` 合并为 `listen 443 ssl http2;`。

### 6.5 MySQL 与 Redis

- MySQL：创建 `utf8mb4` 库并设置 `SHOPXO_DB_*`，`pip install mysqlclient`，重新 `migrate`。
- Redis：`pip install redis` 并设置 `SHOPXO_REDIS_URL`（缓存用于登录限速、验证码）；会话仍存数据库，可平滑切换。
  **未安装 redis 包却设置了 `SHOPXO_REDIS_URL` 时，Django 启动阶段会直接抛出 `ImproperlyConfigured` 并提示 `pip install redis`**（快速失败，不会在登录请求时才 500）；
  安装后若地址/密码错误或 Redis 未启动，启动时 `ping()` 也会立即失败并给出「无法连接」错误。

### 6.6 定时任务

- 超时关单必须由 cron / systemd timer 驱动（示例见「超时关单」章节），建议每分钟执行；
- 建议同时配置数据库与 `media/` 的定期备份。

### 6.7 上线检查

- [ ] `SHOPXO_DEBUG=0` 且 `SHOPXO_SECRET_KEY` 已设置，全站 HTTPS
- [ ] `collectstatic` 已执行，Nginx 可访问 `/static/`、`/media/`
- [ ] `/admin/` 建议限制来源 IP 或加二次认证，管理员默认密码已修改
- [ ] 支付渠道在后台配置完整，`python manage.py check` 无 `shopxo.W001`
- [ ] 超时关单定时任务已启用，`python manage.py order_auto_close --dry-run` 正常
- [ ] 短信/邮件调试开关已关闭，验证码渠道可用
