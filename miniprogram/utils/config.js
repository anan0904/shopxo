/**
 * 后端地址配置。
 *
 * 默认指向本机局域网 IP，微信开发者工具模拟器与真机都能访问。
 * 换环境（换机器、上线域名）时只需改这里；真机上线还需要在小程序后台
 * 配置 request 合法域名并启用 HTTPS。
 */
const BASE_URL = 'https://ygsx.2miu.org/api';

// 单次请求超时（毫秒）
const TIMEOUT = 8000;

module.exports = {
  BASE_URL: BASE_URL,
  TIMEOUT: TIMEOUT
};