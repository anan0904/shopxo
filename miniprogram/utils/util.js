/** 通用工具函数 */

function pad(n) {
  return n < 10 ? '0' + n : '' + n;
}

/** 两点间球面距离（公里） */
function haversine(lat1, lng1, lat2, lng2) {
  const R = 6371;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) *
    Math.sin(dLng / 2) * Math.sin(dLng / 2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return R * c;
}

/** 距离文案：1km 内显示米，否则保留两位小数显示公里 */
function formatDistance(km) {
  if (km < 1) {
    return Math.max(1, Math.round(km * 1000)) + ' m';
  }
  return km.toFixed(2) + ' km';
}

function formatDateTime(date) {
  const d = date instanceof Date ? date : new Date(date);
  return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) +
    ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
}

/** 生成未来 n 天的预约日期 */
function buildDates(days) {
  const week = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  const now = new Date();
  const list = [];
  for (let i = 0; i < (days || 7); i++) {
    const d = new Date(now.getTime() + i * 86400000);
    const m = pad(d.getMonth() + 1);
    const day = pad(d.getDate());
    list.push({
      key: d.getFullYear() + '-' + m + '-' + day,
      label: i === 0 ? '今天' : (i === 1 ? '明天' : week[d.getDay()]),
      date: m + '-' + day
    });
  }
  return list;
}

module.exports = {
  formatDistance,
  haversine,
  formatDateTime,
  buildDates
};
