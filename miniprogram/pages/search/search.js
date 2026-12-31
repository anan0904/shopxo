const store = require('../../utils/store');
const api = require('../../utils/api');

Page({
  data: {
    keyword: '',
    history: [],
    hotKeywords: []
  },

  onLoad() {
    store.searchHistory().then((res) => {
      this.setData({ history: res.keywords || [] });
    }).catch(function () {});
    store.meta().then((res) => {
      this.setData({ hotKeywords: res.hotKeywords || [] });
    }).catch(api.toast);
  },

  onInput(e) {
    this.setData({ keyword: e.detail.value });
  },

  /** 搜索词先记到后端历史，再跳到结果页 */
  submitSearch(kw) {
    const keyword = (kw || '').trim();
    if (!keyword) {
      wx.showToast({ title: '请输入搜索内容', icon: 'none' });
      return;
    }
    store.pushSearchHistory(keyword).then((res) => {
      this.setData({ keyword: keyword, history: res.keywords || [] });
      this.goList(keyword);
    }).catch((err) => {
      // 历史写入失败（比如超长）不应挡住搜索
      api.toast(err);
      this.goList(keyword);
    });
  },

  onSearch() {
    this.submitSearch(this.data.keyword);
  },

  onHot(e) {
    this.submitSearch(e.currentTarget.dataset.keyword);
  },

  onHistory(e) {
    this.submitSearch(e.currentTarget.dataset.keyword);
  },

  clearHistory() {
    wx.showModal({
      title: '清空历史',
      content: '确定要清空搜索历史吗？',
      confirmColor: '#C2453D',
      success: (res) => {
        if (!res.confirm) return;
        store.clearSearchHistory().then(() => {
          this.setData({ history: [] });
        }).catch(api.toast);
      }
    });
  },

  goList(kw) {
    wx.navigateTo({ url: '/pages/list/list?keyword=' + encodeURIComponent(kw) });
  }
});