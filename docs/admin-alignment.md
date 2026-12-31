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