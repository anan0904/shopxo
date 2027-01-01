const store = require('../../utils/store');
const api = require('../../utils/api');

Page({
  data: {
    brands: [],
    empty: true
  },

  onLoad() {
    this.load();
  },

  /** 后台品牌管理：仅启用品牌透出，按 sort 排序 */
  load() {
    store.brands().then((res) => {
      const brands = res.brands || [];
      this.setData({ brands: brands, empty: brands.length === 0 });
    }).catch(api.toast);
  },

  goProducts(e) {
    const id = e.currentTarget.dataset.id;
    const name = e.currentTarget.dataset.name;
    wx.navigateTo({ url: '/pages/list/list?brand=' + id + '&name=' + encodeURIComponent(name) });
  }
});