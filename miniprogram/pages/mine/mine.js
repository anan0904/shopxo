const app = getApp();
const store = require('../../utils/store');
const api = require('../../utils/api');

const ORDER_TABS = [
  { key: 'pending_pay', label: '待付款', icon: '/assets/icons/order-pay.png' },
  { key: 'pending_send', label: '待发货', icon: '/assets/icons/order-send.png' },
  { key: 'pending_receive', label: '待收货', icon: '/assets/icons/order-receive.png' },
  { key: 'pending_comment', label: '待评价', icon: '/assets/icons/order-comment.png' },
  { key: 'refund', label: '退款/售后', icon: '/assets/icons/order-refund.png' }
];

const GRIDS = [
  { key: 'favorite', label: '收藏夹', icon: '/assets/icons/mine-fav.png' },
  { key: 'history', label: '我的足迹', icon: '/assets/icons/mine-history.png' },
  { key: 'articles', label: '平台文章', icon: '/assets/icons/mine-help.png' },
  { key: 'service', label: '联系客服', icon: '/assets/icons/mine-service.png' },
  { key: 'chat', label: '聊天列表', icon: '/assets/icons/mine-chat.png' },
  { key: 'setting', label: '系统设置', icon: '/assets/icons/mine-setting.png' },
  { key: 'complain', label: '我的投诉', icon: '/assets/icons/mine-complain.png' },
  { key: 'help', label: '帮助中心', icon: '/assets/icons/mine-help.png' },
  { key: 'feedback', label: '意见反馈', icon: '/assets/icons/mine-feedback.png' }
];

const FALLBACK_POINT = {
  id: '',
  name: '选择服务点',
  hours: '08:30-20:30',
  latitude: 34.6245,
  longitude: 118.3457
};

Page({
  data: {
    statusBarHeight: 20,
    userInfo: null,
    point: FALLBACK_POINT,
    distanceText: '',
    siteName: '阳光孝守',
    shopTel: '',
    orderTabs: ORDER_TABS,
    grids: GRIDS
  },

  onLoad() {
    try {
      const sys = wx.getSystemInfoSync();
      this.setData({ statusBarHeight: sys.statusBarHeight || 20 });
    } catch (e) {
      // 忽略，使用默认值
    }
    // 站点设置落地：站点名称/客服电话来自后台「站点设置」
    store.meta().then((res) => {
      this.setData({ siteName: res.siteName || this.data.siteName, shopTel: res.shopTel || '' });
    }).catch(function () {});
  },

  onShow() {
    this.refresh();
    store.updateCartBadge().catch(function () {});
  },

  /** 游客身份不展示为「已登录」，引导去登录页 */
  refresh() {
    const user = api.getUser();
    const isReal = !!user && !user.isGuest && !!user.phone;
    this.setData({ userInfo: isReal ? user : null });

    const point = app.globalData.servicePoint || FALLBACK_POINT;
    const loc = app.globalData.userLocation || { latitude: 34.6245, longitude: 118.3457 };
    // 距离文案由后端按同一定位口径计算，与服务点列表保持一致
    store.servicePoints(loc.latitude, loc.longitude).then((res) => {
      const list = res.servicePoints || [];
      const mine = list.filter(function (p) { return p.id === point.id; })[0] || list[0];
      if (mine) {
        this.setData({ point: mine, distanceText: mine.distanceText || '' });
      }
    }).catch(function () {});
  },

  goLogin() {
    if (!this.data.userInfo) {
      wx.navigateTo({ url: '/pages/login/login' });
    } else {
      wx.showToast({ title: '您已登录', icon: 'none' });
    }
  },

  goOrders(e) {
    const status = e.currentTarget.dataset.status || 'all';
    wx.navigateTo({ url: '/pages/orders/orders?status=' + status });
  },

  goServicePoint() {
    wx.navigateTo({ url: '/pages/service-point/service-point' });
  },

  onGrid(e) {
    const key = e.currentTarget.dataset.key;
    if (key === 'favorite') {
      wx.navigateTo({ url: '/pages/list/list?favorite=1' });
    } else if (key === 'history') {
      wx.navigateTo({ url: '/pages/list/list?history=1' });
    } else if (key === 'feedback') {
      wx.navigateTo({ url: '/pages/feedback/feedback' });
    } else if (key === 'articles') {
      wx.navigateTo({ url: '/pages/article/article' });
    } else if (key === 'setting') {
      wx.openSetting({});
    } else if (key === 'service') {
      // 客服电话来自后台「站点设置」common_shop_tel
      const tel = this.data.shopTel || '4008001234';
      wx.showModal({
        title: '联系客服',
        content: '客服热线：' + tel.replace('-', ' ') + '（08:30-20:30）',
        confirmText: '拨打',
        confirmColor: '#C2453D',
        success: function (res) {
          if (res.confirm) {
            wx.makePhoneCall({ phoneNumber: tel.replace(/-/g, ''), fail: function () {} });
          }
        }
      });
    } else if (key === 'chat') {
      wx.showToast({ title: '暂无聊天会话', icon: 'none' });
    } else if (key === 'complain') {
      wx.showModal({
        title: '我的投诉',
        content: '暂无投诉记录。如需帮助可拨打客服热线 ' + (this.data.shopTel || '400-800-1234') + '。',
        showCancel: false
      });
    } else if (key === 'help') {
      wx.showModal({
        title: '帮助中心',
        content: '常见问题：\n1. 如何预约上门服务？在首页选择服务分类即可下单。\n2. 如何取消订单？在「我的订单」待付款订单中可直接取消。\n3. 如何切换服务点？点击首页顶部定位即可切换。',
        showCancel: false
      });
    }
  }
});