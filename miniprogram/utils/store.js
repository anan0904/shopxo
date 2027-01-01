/**
 * 数据层：把后端接口包装成页面可直接调用的方法。
 *
 * 约定：
 * - 所有方法返回 Promise，resolve 值为后端原始响应体（页面自己取字段）
 * - 不做本地缓存兜底，后端是唯一数据源；失败时 reject 带 {message} 的错误对象
 */
const api = require('./api');

/* ------------------------- 目录 ------------------------- */

function categories() {
  return api.get('/catalog/categories');
}

function banners() {
  return api.get('/catalog/banners');
}

/**
 * 商品/服务列表。params 支持：
 * category, sub, type, keyword, brand, ids（逗号分隔）, sort, page, size
 */
function products(params) {
  const query = [];
  const p = params || {};
  if (p.category) query.push('category=' + encodeURIComponent(p.category));
  if (p.sub) query.push('sub=' + encodeURIComponent(p.sub));
  if (p.type) query.push('type=' + encodeURIComponent(p.type));
  if (p.keyword) query.push('keyword=' + encodeURIComponent(p.keyword));
  if (p.brand) query.push('brand=' + encodeURIComponent(p.brand));
  if (p.ids && p.ids.length) query.push('ids=' + encodeURIComponent(p.ids.join(',')));
  if (p.sort) query.push('sort=' + encodeURIComponent(p.sort));
  if (p.page) query.push('page=' + p.page);
  if (p.size) query.push('size=' + p.size);
  return api.get('/catalog/products' + (query.length ? '?' + query.join('&') : ''));
}

function productDetail(id) {
  return api.get('/catalog/products/' + encodeURIComponent(id));
}

function servicePoints(lat, lng) {
  const query = [];
  if (typeof lat === 'number' && typeof lng === 'number') {
    query.push('lat=' + lat);
    query.push('lng=' + lng);
  }
  return api.get('/catalog/service-points' + (query.length ? '?' + query.join('&') : ''));
}

function meta() {
  return api.get('/catalog/meta');
}

/** 后台品牌管理中启用的品牌列表（按 sort 排序，含在售商品数） */
function brands() {
  return api.get('/brands');
}

/** 后台多语言维护：可用语言列表 + 当前会话语言 */
function languages() {
  return api.get('/languages');
}

/** 切换会话语言（后端写入 ShopXO 会话），返回 {lang, langName} */
function setLang(lang) {
  return api.post('/lang', { lang: lang });
}

/** 后台自定义页面中启用的页面列表（webview 中枢页选择用） */
function customViews() {
  return api.get('/custom');
}

/* ------------------------- 购物车 ------------------------- */

function getCart() {
  return api.get('/cart');
}

/** 加入购物车（后端做累加与上限），返回最新购物车 */
function addToCart(productId, qty) {
  return api.post('/cart/items', { productId: productId, qty: qty || 1 }).then(syncBadge);
}

function updateQty(productId, qty) {
  return api.patch('/cart/items/' + encodeURIComponent(productId), { qty: qty }).then(syncBadge);
}

/** 勾选/取消勾选购物车里的单个商品 */
function setItemChecked(productId, checked) {
  return api.patch('/cart/items/' + encodeURIComponent(productId), { checked: !!checked }).then(syncBadge);
}

function removeCartItem(productId) {
  return api.del('/cart/items/' + encodeURIComponent(productId)).then(syncBadge);
}

function setAllChecked(checked) {
  return api.post('/cart/checked', { checked: !!checked }).then(syncBadge);
}

function removeChecked() {
  return api.del('/cart/checked').then(syncBadge);
}

/** 刷新 tabBar 角标，并把购物车数据透传给调用方 */
function syncBadge(cart) {
  const count = cart && cart.count ? cart.count : 0;
  if (count > 0) {
    wx.setTabBarBadge({ index: 2, text: count > 99 ? '99+' : String(count), fail: function () {} });
  } else {
    wx.removeTabBarBadge({ index: 2, fail: function () {} });
  }
  return cart;
}

/** 单独刷新角标（页面 onShow 或启动时调用） */
function updateCartBadge() {
  return api.get('/cart').then(syncBadge);
}

/* ------------------------- 订单 ------------------------- */

/** 购物车结算下单。payload: {items:[{productId,qty}], address, contactName, contactPhone, remark} */
function createCartOrder(payload) {
  return api.post('/orders', Object.assign({ mode: 'cart' }, payload || {})).then(updateCartBadge);
}

/**
 * 服务预约下单。payload: {productId, serviceDate, timeSlotId, staffId,
 * address, contactName, contactPhone, remark}
 */
function createBookingOrder(payload) {
  return api.post('/orders', Object.assign({ mode: 'booking' }, payload || {}));
}

/** status: all | pending_pay | pending_send | pending_receive | pending_comment | completed | refund | cancelled */
function orders(status) {
  const query = status && status !== 'all' ? '?status=' + encodeURIComponent(status) : '';
  return api.get('/orders' + query);
}

function orderDetail(id) {
  return api.get('/orders/' + encodeURIComponent(id));
}

/** 通用状态流转，action: pay|cancel|ship|receive|finish|refund|comment|reorder */
function orderAction(id, action, data) {
  return api.post('/orders/' + encodeURIComponent(id) + '/' + action, data || {});
}

/** 后台支付管理中启用的支付渠道列表 */
function payments() {
  return api.get('/payments');
}

/** 后台文章管理：启用文章列表；传 id 取单篇详情 */
function articles(id) {
  return api.get(id ? '/articles/' + encodeURIComponent(id) : '/articles');
}

/** payment: 支付渠道代码（来自 payments()），缺省由后端取第一个启用渠道 */
function payOrder(id, payment) {
  return orderAction(id, 'pay', payment ? { payment: payment } : undefined);
}

function cancelOrder(id) {
  return orderAction(id, 'cancel');
}

function shipOrder(id) {
  return orderAction(id, 'ship');
}

function receiveOrder(id) {
  return orderAction(id, 'receive');
}

function finishOrder(id) {
  return orderAction(id, 'finish');
}

function refundOrder(id) {
  return orderAction(id, 'refund');
}

function commentOrder(id, content) {
  return orderAction(id, 'comment', { content: content });
}

function reorder(id) {
  return orderAction(id, 'reorder').then(syncBadge);
}

/* ------------------------- 收藏 / 足迹 / 搜索历史 / 地址 ------------------------- */

function favorites() {
  return api.get('/user/favorites');
}

/** 收藏切换，返回 {isFavorite: bool} */
function toggleFavorite(productId) {
  return api.post('/user/favorites', { productId: productId });
}

function history() {
  return api.get('/user/history');
}

function pushHistory(productId) {
  return api.post('/user/history', { productId: productId });
}

function searchHistory() {
  return api.get('/user/search-history');
}

function pushSearchHistory(keyword) {
  return api.post('/user/search-history', { keyword: keyword });
}

function clearSearchHistory() {
  return api.del('/user/search-history');
}

function address() {
  return api.get('/user/address');
}

/** 保存默认服务地址，字段：name, phone, address */
function saveAddress(payload) {
  return api.put('/user/address', payload || {});
}

/* ------------------------- 反馈 ------------------------- */

function submitFeedback(payload) {
  return api.post('/feedback', payload || {});
}

function feedbackList() {
  return api.get('/feedback');
}

module.exports = {
  categories: categories,
  banners: banners,
  products: products,
  productDetail: productDetail,
  servicePoints: servicePoints,
  meta: meta,
  brands: brands,
  languages: languages,
  setLang: setLang,
  customViews: customViews,
  getCart: getCart,
  addToCart: addToCart,
  updateQty: updateQty,
  setItemChecked: setItemChecked,
  removeCartItem: removeCartItem,
  setAllChecked: setAllChecked,
  removeChecked: removeChecked,
  updateCartBadge: updateCartBadge,
  createCartOrder: createCartOrder,
  createBookingOrder: createBookingOrder,
  orders: orders,
  orderDetail: orderDetail,
  orderAction: orderAction,
  payments: payments,
  articles: articles,
  payOrder: payOrder,
  cancelOrder: cancelOrder,
  shipOrder: shipOrder,
  receiveOrder: receiveOrder,
  finishOrder: finishOrder,
  refundOrder: refundOrder,
  commentOrder: commentOrder,
  reorder: reorder,
  favorites: favorites,
  toggleFavorite: toggleFavorite,
  history: history,
  pushHistory: pushHistory,
  searchHistory: searchHistory,
  pushSearchHistory: pushSearchHistory,
  clearSearchHistory: clearSearchHistory,
  address: address,
  saveAddress: saveAddress,
  submitFeedback: submitFeedback,
  feedbackList: feedbackList
};