/**
 * 后端接口封装（ShopXO care 适配层）。
 *
 * - 认证改为 ShopXO 会话 Cookie：响应里捕获 shopxo_sessionid 存本地，
 *   后续请求通过 Cookie 头回传（小程序 wx.request 不自动管理 Cookie）
 * - 所有路径加 /care 前缀（BASE_URL 已含 /api，后端路由为 api/care/...）
 * - 凭证失效（401）时自动重建游客会话并重试一次
 * - 统一把后端 {detail: "..."} 错误转成可读文案，配合 toast() 使用
 */
const { BASE_URL, TIMEOUT } = require('./config');

const CARE_PREFIX = '/care';
const SESSION_KEY = 'xs_session_cookie_v1';
const USER_KEY = 'xs_user_v1';

function readStorage(key) {
  try {
    const value = wx.getStorageSync(key);
    return value === '' || value === undefined || value === null ? null : value;
  } catch (e) {
    return null;
  }
}

function writeStorage(key, value) {
  try {
    wx.setStorageSync(key, value);
  } catch (e) {
    // 存储写入失败不阻断流程
  }
}

function removeStorage(key) {
  try {
    wx.removeStorageSync(key);
  } catch (e) {
    // 忽略
  }
}

function getSession() {
  return readStorage(SESSION_KEY) || '';
}

function getUser() {
  return readStorage(USER_KEY);
}

/** 从响应 cookies 里捕获会话 Cookie 值（server 可能轮换） */
function captureSession(res) {
  const cookies = res && res.cookies;
  if (!cookies || !cookies.length) return;
  for (let i = 0; i < cookies.length; i++) {
    const part = cookies[i];
    const idx = part.indexOf('=');
    if (idx <= 0) continue;
    const name = part.slice(0, idx);
    if (name === 'shopxo_sessionid') {
      const value = part.slice(idx + 1).split(';')[0].trim();
      if (value) {
        writeStorage(SESSION_KEY, value);
        return;
      }
    }
  }
}

function buildError(res) {
  const detail = res && res.data && res.data.detail;
  const code = res ? res.statusCode : 0;
  return {
    statusCode: code,
    message: typeof detail === 'string' ? detail : '请求失败（状态码 ' + code + '）'
  };
}

function rawRequest(path, method, data, allowRetry) {
  return new Promise(function (resolve, reject) {
    const session = getSession();
    wx.request({
      url: BASE_URL + CARE_PREFIX + path,
      method: method,
      data: data || {},
      header: {
        'Content-Type': 'application/json',
        Cookie: session ? 'shopxo_sessionid=' + session : ''
      },
      timeout: TIMEOUT,
      success: function (res) {
        captureSession(res);
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data);
          return;
        }
        if (res.statusCode === 401 && allowRetry) {
          // 凭证失效：清掉旧会话，重新建游客会话后重试一次（不再二次重试）
          removeStorage(SESSION_KEY);
          removeStorage(USER_KEY);
          ensureLogin().then(function () {
            rawRequest(path, method, data, false).then(resolve, reject);
          }, reject);
          return;
        }
        reject(buildError(res));
      },
      fail: function (err) {
        reject({
          statusCode: 0,
          message: '后端连接失败：' + ((err && err.errMsg) || '网络不可用')
        });
      }
    });
  });
}

function get(path) {
  return rawRequest(path, 'GET', null, false);
}

function post(path, data) {
  return rawRequest(path, 'POST', data || {}, false);
}

function patch(path, data) {
  return rawRequest(path, 'PATCH', data || {}, false);
}

function put(path, data) {
  return rawRequest(path, 'PUT', data || {}, false);
}

function del(path) {
  return rawRequest(path, 'DELETE', null, false);
}

/**
 * 确保已有会话。没有会话 Cookie 时自动建立游客会话（响应 Cookie 存本地），
 * 有 Cookie 但没有用户信息时向 /auth/me 补取。
 */
function ensureLogin() {
  const session = getSession();
  const user = getUser();
  if (session && user) {
    return Promise.resolve({ token: '', user: user });
  }
  if (session) {
    return get('/auth/me').then(function (res) {
      writeStorage(USER_KEY, res.user);
      return { token: '', user: res.user };
    });
  }
  return post('/auth/guest', {}).then(function (res) {
    writeStorage(USER_KEY, res.user);
    return res;
  });
}

/** 手机号登录。请求带当前会话 Cookie，后端据此把游客会话升级为实名用户。 */
function login(phone, nickname) {
  return post('/auth/login', { phone: phone, nickname: nickname || '' }).then(function (res) {
    writeStorage(USER_KEY, res.user);
    return res;
  });
}

function logout() {
  return post('/auth/logout', {}).then(function () {
    removeStorage(SESSION_KEY);
    removeStorage(USER_KEY);
  });
}

/** 统一的错误提示 */
function toast(err) {
  wx.showToast({
    title: (err && err.message) || '请求失败',
    icon: 'none'
  });
}

module.exports = {
  get: get,
  post: post,
  patch: patch,
  put: put,
  del: del,
  ensureLogin: ensureLogin,
  login: login,
  logout: logout,
  getToken: getSession,
  getUser: getUser,
  toast: toast
};