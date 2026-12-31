# 后台管理域 × 小程序 care 契约 对齐记录

日期：2026-12-31。后台入口 https://ygsx.2miu.org/admin/ （ShopXO Django，`templates/admin/base.html` 菜单）。
小程序契约面：`apps/care/api.py`，路由 `/api/care/*`（公网经 nginx 8081 隧道）。
每行结论：已对齐 / 已改（附提交） / 无需对齐（附理由与证据）。

- 商品：已改，提交 8911586a6（库存上限=规格库存和、起购/限购校验、商品透出 `inventory`、默认排序跟随 `sort_level`）。证据：`catalog/products` 含 inventory=[100,100,100]；git log 8911586a6。
- 分类：已对齐，无需改代码。证据：`catalog/categories` 返回 `{"categories":[{"id":"peizhen",...,"subs":[...]}]}`，后台 GoodsCategory 的 key/name/icon/desc/sort/父子关系均透出。
- 订单：已对齐，无需改代码。证据：游客 `orders` 返回 `{"total":0,"list":[],"page":1,"size":20}`；`cart/items` p6 qty=1 → 200；后台发货/关闭/线下收款作用于订单状态，care 按契约映射状态供小程序消费。
- 售后：无需对齐（后台专属域，客服在后台处理工单；小程序契约无售后面）。证据：`GET /api/care/aftersale` → 404；后台 `/admin/aftersale/` 存在。
- 用户：已对齐，无需改代码。证据：游客 `auth/me` → 200 `{"user":{...,"isGuest":true,...}}`；后台停用用户（status）后 care 认证拒绝（401），启停语义一致。
- 支付：已对齐，无需改代码。证据：后台 `/admin/payment/` → 302（未登录跳登录页，域存在）；care 订单 pay 动作走收银台，真实渠道配置缺失按后台配置报收银台不可用。
- 文章：无需对齐（后台内容域，小程序契约无文章面）。证据：`GET /api/care/articles` → 404；后台 `/admin/article/` → 302。
- 轮播：已对齐，无需改代码。证据：`catalog/banners` 返回 `{"banners":[{"id":1,"img":"/assets/banners/banner-1.png",...}]}`，小程序首页消费后台维护的轮播图。
- 站点设置：无需对齐（服务端配置域，小程序契约不消费设置项；care 在服务端按需读配置）。证据：`GET /api/care/settings` → 404；后台 `/admin/setting/` → 302。

## 回归与状态证据（2026-12-31 实测）

- `catalog/categories` 含 `categories` 字段；`catalog/products` 含 `inventory` 字段；`cart/items` 加购 p6 qty=1 → 200。
- `admin/login/` → 200；`systemctl is-active shopxo.service` → active。
- 后台未登录探测：`/admin/payment/`、`/admin/user/`、`/admin/article/`、`/admin/setting/` → 302（跳登录页）。
## 批次1/2 增补（2026-12-31，提交 b6bc2e735 / 34f74c01e）

目标修正为「后台每个标签的每个设置都在小程序落地且有示例」，按域推进：

- 品牌管理：`product_dict` 透出 `brandName`，详情页品牌标签；示例品牌「阳光孝守」（sxo_brand id=1，含 logo/describe/SEO 字段），p6 绑定该品牌。
- 商品 SEO：透出 `seoTitle`（详情页分享标题优先使用）；示例 p6 seo_title=护理床垫·当日达。
- 分类管理：透出 `viceName`（子分类别名）与 `homeRecommended`（首页推荐），目录仅 `is_enable=1`；示例 peizhen（vice_name=专业团队上门服务、is_home_recommended=1）、demo_disabled（is_enable=0，目录中不出现，实测 grep 计数 0）。
- 订单管理：`order_dict` 透出 `expressName`/`expressNumber`（OrderExpress 最新记录 × Express 启用行），订单列表「物流」行；示例订单 2/3（顺丰速运 SF7733221100888 / 中通快递 ZT7733221100999），sxo_express 另插 德邦快递（is_enable=0）作停用示例。
- 支付管理：新增 `/api/care/payments` 仅透出 `is_enable=1` 渠道；小程序订单页「去支付」按渠道选择（单渠道确认弹窗、多渠道 action 面板、全停用提示）；pay 动作校验渠道可用并写 `order.payment_id`，订单透出 `paymentName`；示例 支付宝 is_enable=0（列表不出现），订单 2 paymentName=模拟支付。

## 批次3/4 增补（2026-12-31，提交 c6c3d8510 / b74ed1077）

- 站点设置：`home_site_name` → 首页导航栏/分享标题兜底/mine 页脚；`home_site_web_state`+`home_site_close_reason` → 平台层中间件已做整站 503 维护页（实测置 0 后 `/api/care/catalog/categories` 返回 503 + 原因文案，恢复后 200），care 另加 `_site_guard` 兜底；`common_shop_notice` → 首页公告栏；`common_shop_tel` → 订单页联系服务/mine 客服弹窗电话；`common_aftersale_time` → 服务端售后时限校验（超限 400）+ 前端提示；`common_order_auto_close_time` → 未支付超时订单懒自动关闭（shell 实测 1→5）。示例：sxo_config 7 行。
- 文章管理：新增 `/api/care/articles`（列表+单篇，仅 `is_enable=1`，content 去标签透出）；小程序新增 `pages/article` 列表/详情页，mine 页「平台文章」入口；示例两篇（启用+首页推荐 / 停用，停用单篇实测 404「文章不存在或已停用」）。

## 剩余域审计结论（2026-12-31）

- 品牌管理：批次1 已落地（`brandName` 详情页标签）；小程序无独立品牌列表面（商品按分类组织），品牌信息经商品详情透出。
- 支付管理：批次2 已落地（payments 门控+渠道选择+paymentName）；插件市场的支付插件与 `sxo_payment` 联动，落地即同一 payments 列表。
- 用户管理/售后管理/通知日志/i18n/DIY装修/布局/主题素材/自定义页面：小程序无用户面设置（后台专属域或服务端渲染域），证据：对应模板为服务端渲染后台 UI，care 契约无对应面；小程序登录/售后申请等已尊重相应后台状态（停用用户 401、售后申请走 refund 动作）。
