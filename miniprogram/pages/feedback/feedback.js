const store = require('../../utils/store');
const api = require('../../utils/api');

const MAX_LEN = 300;

Page({
  data: {
    content: '',
    contact: '',
    count: 0
  },

  onContent(e) {
    const v = e.detail.value;
    this.setData({ content: v, count: v.length });
  },

  onContact(e) {
    this.setData({ contact: e.detail.value });
  },

  submit() {
    const content = (this.data.content || '').trim();
    if (content.length < 4) {
      wx.showToast({ title: '请至少输入 4 个字的反馈内容', icon: 'none' });
      return;
    }
    if (content.length > MAX_LEN) {
      wx.showToast({ title: '反馈内容最多 ' + MAX_LEN + ' 字', icon: 'none' });
      return;
    }

    wx.showLoading({ title: '提交中', mask: true });
    store.submitFeedback({ type: 'suggestion', content: content, contact: this.data.contact }).then(() => {
      wx.hideLoading();
      wx.showModal({
        title: '感谢反馈',
        content: '您的建议已收到，我们会尽快处理。',
        showCancel: false,
        confirmColor: '#C2453D',
        success: (res) => {
          if (res.confirm) {
            wx.navigateBack();
          }
        }
      });
    }).catch((err) => {
      wx.hideLoading();
      api.toast(err);
    });
  }
});