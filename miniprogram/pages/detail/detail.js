const store = require('../../utils/store');
const api = require('../../utils/api');

Page({
  data: {
    product: null,
    isFav: false,
    cartCount: 0
  },

  onLoad(options) {
    const id = options.id;
    if (!id) {
      wx.showToast({ title: '内容不存在', icon: 'none' });
      setTimeout(function () { wx.navigateBack(); }, 800);
      return;
    }
    this.productId = id;

    // 站点设置 home_site_name 落地：分享标题兜底使用站点名称
    const app = getApp();
    store.meta().then((res) => {
      if (res.siteName) {
        app.globalData.siteName = res.siteName;
        this.siteName = res.siteName;
      }
    }).catch(function () {});

    store.productDetail(id).then((res) => {
      const product = res.product;
      this.setData({ product: product });
      wx.setNavigationBarTitle({ title: product.type === 'service' ? '服务详情' : '商品详情' });
      // 浏览足迹记录到后端
      return store.pushHistory(id);
    }).then(() => {
      this.refreshFlags();
    }).catch((err) => {
      api.toast(err);
      setTimeout(function () { wx.navigateBack(); }, 800);
    });

    // 收藏列表取一次，之后本地维护，避免每次 onShow 都请求
    store.favorites().then((res) => {
      this.favIds = (res.products || []).map(function (p) { return p.id; });
      this.refreshFlags();
    }).catch(function () {
      this.favIds = [];
    });
  },

  onShow() {
    this.refreshFlags();
  },

  refreshFlags() {
    if (!this.data.product) return;
    const favIds = this.favIds || [];
    this.setData({
      isFav: favIds.indexOf(this.data.product.id) > -1,
      cartCount: this.cartCount || 0
    });
  },

  loadCartCount() {
    store.getCart().then((res) => {
      this.cartCount = res.count || 0;
      this.setData({ cartCount: this.cartCount });
    }).catch(function () {});
  },

  toggleFav() {
    const id = this.data.product.id;
    store.toggleFavorite(id).then((res) => {
      const fav = res.isFavorite;
      const ids = this.favIds || [];
      const at = ids.indexOf(id);
      if (fav && at === -1) ids.unshift(id);
      if (!fav && at > -1) ids.splice(at, 1);
      this.favIds = ids;
      this.setData({ isFav: fav });
      wx.showToast({ title: fav ? '已收藏' : '已取消收藏', icon: 'none' });
    }).catch(api.toast);
  },

  addCart() {
    store.addToCart(this.data.product.id, 1).then((res) => {
      this.cartCount = res.count || 0;
      this.setData({ cartCount: this.cartCount });
      wx.showToast({ title: '已加入购物车', icon: 'success' });
    }).catch(api.toast);
  },

  buyNow() {
    store.addToCart(this.data.product.id, 1).then(() => {
      wx.switchTab({ url: '/pages/cart/cart' });
    }).catch(api.toast);
  },

  goBooking() {
    wx.navigateTo({ url: '/pages/booking/booking?id=' + this.data.product.id });
  },

  goCart() {
    this.loadCartCount();
    wx.switchTab({ url: '/pages/cart/cart' });
  },

  onShareAppMessage() {
    const product = this.data.product;
    return {
      title: product ? (product.seoTitle || product.name || this.siteName || '阳光孝守') : (this.siteName || '阳光孝守'),
      path: '/pages/detail/detail?id=' + (product ? product.id : '')
    };
  }
});