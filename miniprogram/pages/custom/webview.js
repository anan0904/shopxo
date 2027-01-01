const { BASE_URL } = require('../../utils/config');
const store = require('../../utils/store');
const api = require('../../utils/api');

Page({
  data: {
    src: '',
    views: [],
    empty: false
  },

  onLoad(options) {
    if (options.id) {
      // 指定 id 直达自定义页
      this.setData({ src: BASE_URL + '/custom/' + encodeURIComponent(options.id) });
      return;
    }
    // 后台自定义页面落地：启用页仅一个时直接打开，多个时列出让用户选择
    store.customViews().then((res) => {
      const views = res.views || [];
      if (views.length === 0) {
        this.setData({ empty: true });
      } else if (views.length === 1) {
        this.setData({ src: BASE_URL + '/custom/' + views[0].id });
      } else {
        this.setData({ views: views });
      }
    }).catch(api.toast);
  },

  openView(e) {
    const id = e.currentTarget.dataset.id;
    this.setData({ src: BASE_URL + '/custom/' + id });
  }
});