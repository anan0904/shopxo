const { BASE_URL } = require('../../utils/config');

/**
 * DIY 装修效果预览页。
 *
 * 小程序原生固定布局无法 1:1 渲染后台装修 HTML，故由服务端把当前生效的
 * 首页装修（DIY 块流）渲染为 PNG 图片（无头 Chrome 截图 + 缓存），小程序端
 * 直接用 <image> 展示。装修配置或商品/文章数据变化后，服务端 md5 变化会自动重渲。
 */
Page({
  data: {
    diyUrl: '',
    failed: false
  },

  onLoad() {
    // 图片由 care 端点返回 image/png；<image> 加载网络图不受 request 合法域名限制
    this.setData({ diyUrl: BASE_URL + '/care/diy/image' });
  },

  onImageError() {
    this.setData({ failed: true });
    wx.showToast({ title: '装修图片加载失败', icon: 'none' });
  }
});