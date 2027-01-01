const store = require('../../utils/store');
const api = require('../../utils/api');

// 页面排序按钮 -> 后端 sort 取值
const SORT_MAP = {
  default: 'default',
  sales: 'sales',
  price: 'price_asc'
};

Page({
  data: {
    title: '商品列表',
    keyword: '',
    category: '',
    sub: '',
    brandId: '',
    mode: '',
    sortKey: 'default',
    sortOptions: [
      { key: 'default', label: '综合' },
      { key: 'sales', label: '销量' },
      { key: 'price', label: '价格' }
    ],
    items: [],
    empty: false
  },

  onLoad(options) {
    let mode = '';
    let title = '商品列表';
    let keyword = '';
    let brandId = '';
    if (options.favorite === '1') {
      mode = 'favorite';
      title = '我的收藏';
    } else if (options.history === '1') {
      mode = 'history';
      title = '浏览历史';
    } else if (options.keyword) {
      mode = 'keyword';
      keyword = decodeURIComponent(options.keyword);
      title = '搜索 ' + keyword;
    } else if (options.sub) {
      // 从分类页进入：按分类 + 子类目精确筛选
      mode = 'category';
      keyword = decodeURIComponent(options.sub);
      title = keyword;
    } else if (options.brand) {
      // 从品牌专区进入：按品牌筛选在售商品
      mode = 'brand';
      brandId = options.brand;
      title = options.name ? decodeURIComponent(options.name) : '品牌专区';
    }
    const category = options.category ? decodeURIComponent(options.category) : '';
    const sub = options.sub ? decodeURIComponent(options.sub) : '';
    this.setData({ title: title, mode: mode, keyword: keyword, category: category, sub: sub, brandId: brandId });
    wx.setNavigationBarTitle({ title: title });
    this.reload();
  },

  setSort(e) {
    const key = e.currentTarget.dataset.key;
    this.setData({ sortKey: key });
    this.reload();
  },

  reload() {
    const mode = this.data.mode;

    if (mode === 'favorite') {
      store.favorites().then((res) => {
        this.applyList(res.products || [], true);
      }).catch(api.toast);
      return;
    }
    if (mode === 'history') {
      store.history().then((res) => {
        this.applyList(res.products || [], true);
      }).catch(api.toast);
      return;
    }

    const params = { sort: SORT_MAP[this.data.sortKey] || 'default', size: 50 };
    if (mode === 'keyword') params.keyword = this.data.keyword;
    if (this.data.category) params.category = this.data.category;
    if (this.data.sub) params.sub = this.data.sub;
    if (mode === 'brand' && this.data.brandId) params.brand = this.data.brandId;

    store.products(params).then((res) => {
      this.applyList(res.list || [], false);
    }).catch(api.toast);
  },

  /** 收藏/足迹由后端返回，需要在前端按当前排序按钮再排一次 */
  applyList(list, localSort) {
    const key = this.data.sortKey;
    if (localSort && key === 'sales') {
      list.sort(function (a, b) { return b.sales - a.sales; });
    } else if (localSort && key === 'price') {
      list.sort(function (a, b) { return a.price - b.price; });
    }
    this.setData({ items: list, empty: list.length === 0 });
  },

  goDetail(e) {
    wx.navigateTo({ url: '/pages/detail/detail?id=' + e.currentTarget.dataset.id });
  },

  goShopping() {
    wx.switchTab({ url: '/pages/index/index' });
  }
});