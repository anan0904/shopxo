const { buildDates } = require('../../utils/util');
const store = require('../../utils/store');
const api = require('../../utils/api');

Page({
  data: {
    product: null,
    dates: [],
    activeDate: '',
    slots: [],
    activeSlot: '',
    staff: [],
    activeStaff: 'any',
    address: '',
    contactName: '',
    contactPhone: '',
    remark: ''
  },

  onLoad(options) {
    const id = options.id;
    if (!id) {
      wx.showToast({ title: '服务不存在', icon: 'none' });
      setTimeout(function () { wx.navigateBack(); }, 800);
      return;
    }
    const dates = buildDates(7);
    this.setData({ dates: dates, activeDate: dates[0].key });

    // 服务详情 + 时段/人员 + 默认地址，三者并行拉取
    store.productDetail(id).then((res) => {
      const product = res.product;
      if (product.type !== 'service') {
        wx.showToast({ title: '该商品不是服务，无法预约', icon: 'none' });
        setTimeout(function () { wx.navigateBack(); }, 800);
        return null;
      }
      this.setData({ product: product });
      return store.meta();
    }).then((res) => {
      if (!res) return null;
      this.setData({ slots: res.timeSlots || [], staff: res.staffList || [] });
      return store.address();
    }).then((res) => {
      if (!res) return null;
      const addr = res.address || {};
      this.setData({
        address: addr.address || '',
        contactName: addr.name || '',
        contactPhone: addr.phone || ''
      });
    }).catch(api.toast);
  },

  selectDate(e) {
    this.setData({ activeDate: e.currentTarget.dataset.key });
  },

  selectSlot(e) {
    const id = e.currentTarget.dataset.id;
    const slot = this.data.slots.filter(function (s) { return s.id === id; })[0];
    if (!slot) return;
    if (slot.left <= 0) {
      wx.showToast({ title: '该时段已约满', icon: 'none' });
      return;
    }
    this.setData({ activeSlot: id });
  },

  selectStaff(e) {
    this.setData({ activeStaff: e.currentTarget.dataset.id });
  },

  onAddressInput(e) { this.setData({ address: e.detail.value }); },
  onNameInput(e) { this.setData({ contactName: e.detail.value }); },
  onPhoneInput(e) { this.setData({ contactPhone: e.detail.value }); },
  onRemarkInput(e) { this.setData({ remark: e.detail.value }); },

  submit() {
    if (!this.data.product) return;
    if (!this.data.activeSlot) {
      wx.showToast({ title: '请选择服务时段', icon: 'none' });
      return;
    }
    if (!this.data.address) {
      wx.showToast({ title: '请填写服务地址', icon: 'none' });
      return;
    }
    if (!this.data.contactName) {
      wx.showToast({ title: '请填写联系人', icon: 'none' });
      return;
    }
    if (!/^1\d{10}$/.test(this.data.contactPhone)) {
      wx.showToast({ title: '请填写正确的手机号', icon: 'none' });
      return;
    }

    // 金额、时段文案、服务人员姓名都由后端落库，前端只提交选择
    store.createBookingOrder({
      productId: this.data.product.id,
      serviceDate: this.data.activeDate,
      timeSlotId: this.data.activeSlot,
      staffId: this.data.activeStaff,
      address: this.data.address,
      contactName: this.data.contactName,
      contactPhone: this.data.contactPhone,
      remark: this.data.remark
    }).then(() => {
      wx.showToast({ title: '预约成功', icon: 'success' });
      setTimeout(function () {
        wx.redirectTo({ url: '/pages/orders/orders?status=pending_pay' });
      }, 500);
    }).catch(api.toast);
  }
});