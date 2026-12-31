const app = getApp();
const store = require('../../utils/store');
const api = require('../../utils/api');

Page({
  data: {
    statusBarHeight: 20,
    categories: [],
    activeId: '',
    active: { name: '', desc: '', subs: [] }
  },

  onLoad() {
    try {
      const sys = wx.getSystemInfoSync();
      this.setData({ statusBarHeight: sys.statusBarHeight || 20 });
    } catch (e) {
      // 忽略，使用默认值
    }
    this.loadCategories();
  },

  onShow() {
    this.applyCategory(app.globalData.categoryId);
    store.updateCartBadge().catch(function () {});
  },

  loadCategories() {
    store.categories().then((res) => {
      const list = res.categories || [];
      this.setData({ categories: list });
      this.applyCategory(app.globalData.categoryId);
    }).catch(api.toast);
  },

  /** 选中某个分类（首页/轮播跳过来时会带 categoryId） */
  applyCategory(id) {
    const list = this.data.categories;
    if (!list.length) return;
    let active = null;
    for (let i = 0; i < list.length; i++) {
      if (list[i].id === id) {
        active = list[i];
        break;
      }
    }
    active = active || list[0];
    this.setData({ activeId: active.id, active: active });
    app.globalData.categoryId = '';
  },

  selectCat(e) {
    const id = e.currentTarget.dataset.id;
    const active = this.data.categories.filter(function (c) { return c.id === id; })[0];
    if (active) {
      this.setData({ activeId: active.id, active: active });
    }
  },

  goSearch() {
    wx.navigateTo({ url: '/pages/search/search' });
  },

  goList(e) {
    const name = e.currentTarget.dataset.name;
    const cat = e.currentTarget.dataset.cat || this.data.activeId;
    const url = '/pages/list/list?sub=' + encodeURIComponent(name);
    wx.navigateTo({ url: cat ? url + '&category=' + encodeURIComponent(cat) : url });
  }
});