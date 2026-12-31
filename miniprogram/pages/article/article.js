const store = require('../../utils/store');
const api = require('../../utils/api');

/** 后台「文章管理」落地：仅透出 is_enable=1 的文章，首页推荐排前 */
Page({
  data: {
    articles: [],
    empty: true
  },

  onLoad() {
    this.load();
  },

  load() {
    store.articles().then((res) => {
      const list = res.articles || [];
      this.setData({ articles: list, empty: list.length === 0 });
    }).catch(api.toast);
  },

  goDetail(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: '/pages/article/detail/detail?id=' + id });
  }
});