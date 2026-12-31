const store = require('../../utils/store');
const api = require('../../utils/api');

Page({
  data: {
    article: null
  },

  onLoad(options) {
    const id = options.id;
    if (!id) {
      wx.showToast({ title: '文章不存在', icon: 'none' });
      setTimeout(function () { wx.navigateBack(); }, 800);
      return;
    }
    store.articles(id).then((res) => {
      const a = res.article;
      this.setData({ article: a });
      wx.setNavigationBarTitle({ title: a.title || '文章' });
    }).catch(api.toast);
  }
});