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

```bash
# 1) 安装依赖（建议虚拟环境）
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2) 建表
python manage.py migrate

# 3) 导入原系统数据（商品/分类/品牌/配置/地区/管理员/导航等）
python manage.py import_shopxo

# 4) 初始化演示数据（支付方式、演示买家、示例文章）
python manage.py seed_demo

# 5) 启动
python manage.py runserver 0.0.0.0:8000
```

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
# 覆盖：浏览 → 加购 → 结算 → 下单 → 支付回调 → 后台发货 → 确认收货 → JSON 接口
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
├── templates/              # 前台 + 后台模板
├── static/                 # css/js/svg + 原系统 upload 图片（34MB）
├── tools/
│   ├── generate_models.py  # 从 SQL 生成 models（可重跑）
│   └── smoke_test.py       # 端到端冒烟测试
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
| 支付插件（plugins/payment/*） | `services/pay.py::BaseGateway` | 内置 MockPay 模拟网关 + 线下支付，真实渠道实现子类即可接入 |

### 核心业务规则（与原系统一致）

- **规格/价格**：多规格商品按规格值组合匹配 `sxo_goods_spec_base`（价格、库存、重量），单规格商品取默认基础值；组合不匹配或库存不足直接拦截。
- **购物车**：同商品同规格累加数量，受库存与限购数量约束；价格以下单时规格基础值重新校验，避免快照过期。
- **下单**：订单号 `年月日时分秒 + 6 位随机数`；默认状态 `1 待付款`（预约模式为 `0 待确认`）；0 元订单直接 `2 待发货` 且视为已支付；写入 `sxo_order_address` 地址快照与 `sxo_order_status_history` 状态日志；下单后清理购物车。
- **库存扣减**：遵循配置 `common_deduction_inventory_rules`（0 下单确认 / 1 支付成功 / 2 发货），本库默认 `1`；扣减写入 `sxo_order_goods_inventory_log`，取消/关闭订单按日志回滚。
- **销量**：遵循 `common_goods_sales_count_inc_rules`（默认 1 = 收货时增加）。
- **支付**：支付日志 `sxo_pay_log` + `sxo_pay_log_value` 关联订单；回调 `POST /pay/notify/<payment>/` 幂等处理（已支付直接返回成功），成功后订单状态 → `2 待发货`、`pay_status=1`，扣库存、加销量、写状态日志与站内消息。
- **订单流转**：待确认 → 待付款 → 待发货 →（后台发货）待收货 →（用户收货）已完成；取消 `5`、关闭 `6` 均回滚库存。
- **站点开关**：`home_site_web_state=0` 时前台展示关闭页，后台仍可访问（中间件实现）。

### 已实现功能

前台：首页（轮播/推荐分类/热销/新品/品牌/资讯）、分类树与筛选排序、搜索、商品详情（相册、规格联动选价、参数、评价、详情）、购物车（增删改、失效标记）、结算确认（地址/支付方式/备注）、下单、模拟支付收银台与回调、支付结果页、登录/注册、用户中心（订单列表/详情/取消/收货/删除、地址管理、收藏、消息、资料、改密）、文章列表与详情。

后台：管理员登录（兼容原密码）、仪表盘统计、商品列表/筛选/新增/编辑/上下架/删除（含多规格价格库存维护）、分类管理、品牌管理、订单列表/详情/确认/发货（记录快递）/取消/关闭/线下收款确认、用户列表与启停、支付方式启停、文章列表、站点设置（`sxo_config`）。

接口：`/api/goods/list|detail|category|search`、`/api/cart/index|save|stock|delete`、`/api/buy/confirm`、`/api/order/create|list|detail|cancel|collect`、`/api/pay/index|notify/<payment>`、`/api/user/login|register|logout|info|address*`、`/api/index`。

### 未迁移部分（原样保留在 legacy/，可继续迭代）

插件市场与支付插件安装机制、多语言（`sxo_i18n_value`）、DIY 页面装修可视化编辑、售后/退款工单完整流程、微信/支付宝等真实支付渠道、短信/邮件验证码、小程序/APP 端、数据导出与 SQL 控制台等运维功能。
这些模块的**数据表已全部建模**，接入时只需补 service + view，无需再改库结构。

---

## 4. 开发提示

- 修改/新增原系统数据表后重新生成模型：先更新 `legacy/config/shopxo.sql`，再执行
  `python tools/generate_models.py`，然后 `python manage.py makemigrations`。
- 重新灌数据：`python manage.py import_shopxo --flush`（清空后重建基础数据）。
- 只导入某几张表：`python manage.py import_shopxo --only goods,goods_category`。
- 静态图片来自原系统 `/static/upload/...`，数据库里存的就是该相对路径，已随仓库提供。

---

## 5. 与远端仓库的关系

本工作副本从 GitHub 公开仓库 `anan0904/shopxo` 的 `todjango` 分支克隆，保留完整 git 历史（本地 fork）。
由于团队未关联云仓库、也没有该 GitHub 仓库的推送权限，重构提交只存在于本地 `django-refactor` 分支；
若需要推送，需先把该仓库 fork 到有写权限的账号，或为团队添加云仓库后 `git push`。
