const app = getApp();
const store = require('../../utils/store');
const api = require('../../utils/api');

Page({
  data: {
    statusBarHeight: 20,
    navHeight: 44,
    locationName: '选择服务点',
    siteName: '阳光孝守',
    shopNotice: '',
    banners: [],
    categories: [],
    recommend: [],
    showBackTop: false
  },

  onLoad() {
    try {
      const sys = wx.getSystemInfoSync();
      this.setData({ statusBarHeight: sys.statusBarHeight || 20 });
    } catch (e) {
      // 忽略，使用默认值
    }
    this.loadMeta();
    this.loadBanners();
    this.loadCategories();
    this.loadRecommend();
  },

  /** 站点设置落地：站点名称/商城公告来自后台「站点设置」 */
  loadMeta() {
    store.meta().then((res) => {
      this.setData({ siteName: res.siteName || this.data.siteName, shopNotice: res.shopNotice || '' });
    }).catch(function () {});
  },

  onShow() {
    const point = app.globalData.servicePoint;
    this.setData({ locationName: point ? point.name : '选择服务点' });
    store.updateCartBadge().catch(function () {});
  },

  loadBanners() {
    store.banners().then((res) => {
      this.setData({ banners: res.banners || [] });
    }).catch(api.toast);
  },

  loadCategories() {
    store.categories().then((res) => {
      this.setData({ categories: (res.categories || []).slice(0, 8) });
    }).catch(api.toast);
  },

  loadRecommend() {
    store.products({ size: 8 }).then((res) => {
      this.setData({ recommend: res.list || [] });
    }).catch(api.toast);
  },

  onPageScroll(e) {
    const show = e.scrollTop > 320;
    if (show !== this.data.showBackTop) {
      this.setData({ showBackTop: show });
    }
  },

  goSearch() {
    wx.navigateTo({ url: '/pages/search/search' });
  },

  chooseLocation() {
    wx.navigateTo({ url: '/pages/service-point/service-point' });
  },

  goCategory(e) {
    app.globalData.categoryId = e.currentTarget.dataset.id;
    wx.switchTab({ url: '/pages/category/category' });
  },

  goDetail(e) {
    wx.navigateTo({ url: '/pages/detail/detail?id=' + e.currentTarget.dataset.id });
  },

  onBannerTap(e) {
    const id = e.currentTarget.dataset.id;
    const banner = this.data.banners.filter(function (b) { return b.id === id; })[0];
    if (!banner) return;
    if (banner.action === 'coupon') {
      this.claimCoupon();
      return;
    }
    app.globalData.categoryId = banner.target;
    wx.switchTab({ url: '/pages/category/category' });
  },

  claimCoupon() {
    wx.showToast({ title: '领取成功，结算时自动抵扣', icon: 'none' });
  },

  goFeature(e) {
    const target = e.currentTarget.dataset.target;
    if (target === 'video') {
      wx.navigateTo({ url: '/pages/detail/detail?id=p11' });
    } else if (target === 'health') {
      wx.navigateTo({ url: '/pages/list/list?keyword=' + encodeURIComponent('健康管理') });
    } else if (target === 'mall') {
      app.globalData.categoryId = 'kangyang';
      wx.switchTab({ url: '/pages/category/category' });
    }
  },

  backTop() {
    wx.pageScrollTo({ scrollTop: 0, duration: 300 });
  },

  onShareAppMessage() {
    return {
      title: '阳光孝守 · 社区居家养老服务',
      path: '/pages/index/index'
    };
  }
});