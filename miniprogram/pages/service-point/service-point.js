const app = getApp();
const store = require('../../utils/store');
const api = require('../../utils/api');

Page({
  data: {
    points: [],
    markers: [],
    activeId: '',
    mapLat: 34.6245,
    mapLng: 118.3457,
    locationText: '',
    loading: true
  },

  onLoad() {
    this.locate();
  },

  /** 距离计算交给后端（带定位参数），前端只负责地图与列表展示 */
  locate() {
    const self = this;
    wx.getLocation({
      type: 'gcj02',
      success: function (res) {
        app.globalData.userLocation = { latitude: res.latitude, longitude: res.longitude };
        self.load(res.latitude, res.longitude);
      },
      fail: function () {
        const loc = app.globalData.userLocation || { latitude: 34.6245, longitude: 118.3457 };
        self.load(loc.latitude, loc.longitude);
      }
    });
  },

  load(lat, lng) {
    const self = this;
    store.servicePoints(lat, lng).then((res) => {
      const list = res.servicePoints || [];
      const markers = list.map(function (p, i) {
        return {
          id: i + 1,
          latitude: p.latitude,
          longitude: p.longitude,
          width: 28,
          height: 36,
          iconPath: '/assets/common/marker.png',
          callout: {
            content: p.name,
            color: '#2B2F38',
            fontSize: 12,
            borderRadius: 6,
            bgColor: '#ffffff',
            padding: 6,
            display: 'BYCLICK',
            borderWidth: 1,
            borderColor: '#E6E8EE'
          }
        };
      });
      const current = app.globalData.servicePoint || list[0];
      self.setData({
        points: list,
        markers: markers,
        activeId: current ? current.id : '',
        mapLat: current ? current.latitude : list[0] ? list[0].latitude : 34.6245,
        mapLng: current ? current.longitude : list[0] ? list[0].longitude : 118.3457,
        locationText: current ? current.name : '',
        loading: false
      });
    }).catch((err) => {
      api.toast(err);
      self.setData({ loading: false });
    });
  },

  choosePoint(e) {
    const id = e.currentTarget.dataset.id;
    const point = this.data.points.filter(function (p) { return p.id === id; })[0];
    if (!point) return;
    app.globalData.servicePoint = point;
    wx.showToast({ title: '已设为当前服务点', icon: 'success' });
    setTimeout(function () { wx.navigateBack(); }, 400);
  },

  focusMap(e) {
    const id = e.currentTarget.dataset.id;
    const point = this.data.points.filter(function (p) { return p.id === id; })[0];
    if (!point) return;
    this.setData({ mapLat: point.latitude, mapLng: point.longitude, activeId: point.id });
  },

  callPhone(e) {
    const phone = e.currentTarget.dataset.phone;
    if (!phone) return;
    wx.makePhoneCall({ phoneNumber: phone, fail: function () {} });
  }
});