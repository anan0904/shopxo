const api = require('./utils/api');
const store = require('./utils/store');

App({
  globalData: {
    statusBarHeight: 20,
    navHeight: 44,
    categoryId: '',
    // 当前服务点（首页与「我的」展示，可在服务点列表切换）
    servicePoint: null,
    // 当前定位，默认郯城县城（与后端 DEFAULT_LAT/LNG 一致），进入服务点页会尝试获取真实定位
    userLocation: { latitude: 34.6245, longitude: 118.3457 }
  },

  onLaunch() {
    try {
      const info = wx.getSystemInfoSync();
      this.globalData.statusBarHeight = info.statusBarHeight || 20;
    } catch (e) {
      // 忽略，使用默认值
    }

    // 建立会话（游客即可浏览），随后刷新购物车角标
    api.ensureLogin().then((res) => {
      this.globalData.userInfo = res.user;
      return store.updateCartBadge();
    }).catch((err) => {
      api.toast(err);
    });

    // 预取服务点，按距离排序后取最近的一个作为默认服务点
    store.servicePoints(this.globalData.userLocation.latitude, this.globalData.userLocation.longitude)
      .then((res) => {
        const list = res.servicePoints || [];
        if (list.length) this.globalData.servicePoint = list[0];
      })
      .catch(() => {
        // 预取失败不阻断启动，页面会自行重试
      });
  }
});