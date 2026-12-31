const app = getApp();
const api = require('../../utils/api');

Page({
  data: {
    agreed: false,
    phone: ''
  },

  toggleAgree() {
    this.setData({ agreed: !this.data.agreed });
  },

  onPhone(e) {
    this.setData({ phone: e.detail.value });
  },

  openDoc(e) {
    const type = e.currentTarget.dataset.type;
    const title = type === 'privacy' ? '隐私政策' : '用户服务协议';
    const content = type === 'privacy'
      ? '我们仅收集为提供服务所必需的信息（手机号、位置、收货地址等），并采取严格措施保护您的个人信息安全。'
      : '使用本服务即表示您同意遵守平台服务规则，服务过程中请配合服务人员完成必要的确认流程。';
    wx.showModal({ title: title, content: content, showCancel: false, confirmText: '我知道了' });
  },

  /**
   * 手机号登录。演示版直接提交手机号，后端签发 token 并把当前游客会话升级为实名用户；
   * 真实项目应改用 button open-type="getPhoneNumber"，由后端用 appid/secret 换取手机号。
   */
  onAuth() {
    if (!this.data.agreed) {
      wx.showToast({ title: '请先阅读并同意相关协议', icon: 'none' });
      return;
    }
    const phone = (this.data.phone || '').trim();
    if (!/^1\d{10}$/.test(phone)) {
      wx.showToast({ title: '请填写正确的 11 位手机号', icon: 'none' });
      return;
    }

    wx.showLoading({ title: '登录中', mask: true });
    api.login(phone).then((res) => {
      app.globalData.userInfo = res.user;
      wx.hideLoading();
      wx.showToast({ title: '登录成功', icon: 'success' });
      setTimeout(function () {
        const pages = getCurrentPages();
        if (pages.length > 1) {
          wx.navigateBack();
        } else {
          wx.switchTab({ url: '/pages/mine/mine' });
        }
      }, 600);
    }).catch((err) => {
      wx.hideLoading();
      api.toast(err);
    });
  }
});