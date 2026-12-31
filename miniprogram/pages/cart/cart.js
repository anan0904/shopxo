const store = require('../../utils/store');
const api = require('../../utils/api');

const MAX_QTY = 99;

Page({
  data: {
    items: [],
    allChecked: false,
    totalPrice: 0,
    totalQty: 0,
    checkedQty: 0,
    recommend: []
  },

  onShow() {
    this.refresh();
    this.loadRecommend();
  },

  /** 购物车数据全部由后端给出，直接映射到页面字段 */
  refresh() {
    store.getCart().then((res) => {
      this.setData({
        items: res.items || [],
        allChecked: !!res.allChecked,
        totalPrice: res.totalPrice || 0,
        totalQty: res.totalQty || 0,
        checkedQty: res.checkedQty || 0
      });
    }).catch(api.toast);
  },

  loadRecommend() {
    store.products({ size: 6 }).then((res) => {
      this.setData({ recommend: res.list || [] });
    }).catch(api.toast);
  },

  toggleCheck(e) {
    const id = e.currentTarget.dataset.id;
    const item = this.data.items.filter(function (i) { return i.id === id; })[0];
    if (!item) return;
    store.setItemChecked(id, !item.checked).then((res) => this.applyCart(res)).catch(api.toast);
  },

  toggleAll() {
    store.setAllChecked(!this.data.allChecked).then((res) => this.applyCart(res)).catch(api.toast);
  },

  minus(e) {
    const id = e.currentTarget.dataset.id;
    const item = this.data.items.filter(function (i) { return i.id === id; })[0];
    if (!item || item.qty <= 1) return;
    store.updateQty(id, item.qty - 1).then((res) => this.applyCart(res)).catch(api.toast);
  },

  plus(e) {
    const id = e.currentTarget.dataset.id;
    const item = this.data.items.filter(function (i) { return i.id === id; })[0];
    if (!item || item.qty >= MAX_QTY) return;
    store.updateQty(id, item.qty + 1).then((res) => this.applyCart(res)).catch(api.toast);
  },

  applyCart(cart) {
    this.setData({
      items: cart.items || [],
      allChecked: !!cart.allChecked,
      totalPrice: cart.totalPrice || 0,
      totalQty: cart.totalQty || 0,
      checkedQty: cart.checkedQty || 0
    });
  },

  remove(e) {
    const id = e.currentTarget.dataset.id;
    const item = this.data.items.filter(function (i) { return i.id === id; })[0];
    wx.showModal({
      title: '移除商品',
      content: '确定将「' + (item ? item.name : '该商品') + '」移出购物车吗？',
      confirmColor: '#C2453D',
      success: (res) => {
        if (!res.confirm) return;
        store.removeCartItem(id).then((cart) => {
          this.applyCart(cart);
        }).catch(api.toast);
      }
    });
  },

  goDetail(e) {
    wx.navigateTo({ url: '/pages/detail/detail?id=' + e.currentTarget.dataset.id });
  },

  goShopping() {
    wx.switchTab({ url: '/pages/index/index' });
  },

  checkout() {
    const checked = this.data.items.filter(function (i) { return i.checked; });
    if (!checked.length) {
      wx.showToast({ title: '请选择要结算的商品', icon: 'none' });
      return;
    }
    wx.showModal({
      title: '确认订单',
      content: '共 ' + this.data.checkedQty + ' 件商品，合计 ¥' + this.data.totalPrice + '，是否提交订单？',
      confirmText: '提交订单',
      confirmColor: '#C2453D',
      success: (res) => {
        if (res.confirm) this.submitOrder(checked);
      }
    });
  },

  /**
   * 下单：金额与商品行由后端重新计算（前端传的只是商品与数量），
   * 后端下单成功后会自动清掉已结算的购物车行。
   */
  submitOrder(checked) {
    store.address().then((res) => {
      const addr = res.address || {};
      return store.createCartOrder({
        items: checked.map(function (i) {
          return { productId: i.id, qty: i.qty };
        }),
        address: addr.address || '',
        contactName: addr.name || '',
        contactPhone: addr.phone || ''
      });
    }).then(() => {
      this.refresh();
      wx.showToast({ title: '下单成功', icon: 'success' });
      setTimeout(function () {
        wx.navigateTo({ url: '/pages/orders/orders?status=pending_pay' });
      }, 500);
    }).catch(api.toast);
  }
});