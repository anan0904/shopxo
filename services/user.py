"""用户服务（原 UserService / UserAddressService / GoodsFavorService 的子集）。

密码存储：兼容原系统 md5(salt + 明文)，登录成功后透明升级为 Django PBKDF2（make_password）；
校验时同时支持两种格式（Django 哈希优先，非法/旧格式回退 md5）。
"""
from __future__ import annotations

import hashlib
import hmac
import random
import string

from django.contrib.auth.hashers import check_password, make_password

from apps.goods.models import GoodsFavor
from apps.user.models import User, UserAddress, UserIntegralLog
from services import config as config_service
from services.common import fail, now_ts, ok, safe_int


def random_salt(length: int = 6) -> str:
    return "".join(random.choice(string.digits) for _ in range(length))


def pwd_encrypt(pwd: str, salt: str) -> str:
    """原系统 LoginPwdEncryption：md5(salt + pwd)。"""
    return hashlib.md5(f"{salt}{pwd}".encode("utf-8")).hexdigest()


DJANGO_HASH_PREFIXES = ("pbkdf2_sha256$", "pbkdf2_sha1$", "argon2$", "bcrypt$", "scrypt$")


def is_django_hash(value: str) -> bool:
    return str(value or "").startswith(DJANGO_HASH_PREFIXES)


def pwd_make(pwd: str) -> str:
    """生成 Django PBKDF2 口令哈希。"""
    return make_password(pwd or "")


def pwd_verify(encoded: str, salt: str, pwd: str) -> bool:
    """口令校验：Django 哈希优先，回退原系统 md5(salt + pwd)。"""
    encoded = str(encoded or "")
    if is_django_hash(encoded):
        try:
            return check_password(pwd or "", encoded)
        except Exception:  # noqa: BLE001 无效哈希视为校验失败
            return False
    return hmac.compare_digest(encoded, pwd_encrypt(pwd or "", salt or ""))


def pwd_upgrade_if_needed(user: User, pwd: str) -> bool:
    """登录成功后把旧 md5 口令透明升级为 Django PBKDF2。"""
    if is_django_hash(getattr(user, "pwd", "")):
        return False
    user.pwd = pwd_make(pwd)
    user.upd_time = now_ts()
    user.save(update_fields=["pwd", "upd_time"])
    return True


def user_status_check(user: User) -> dict:
    if not user:
        return fail("用户信息有误")
    if user.status != 0:
        return fail("帐号已被禁用")
    if user.is_delete_time:
        return fail("帐号已删除")
    return ok()


def find_user(accounts: str) -> User | None:
    return User.objects.filter(username=accounts, is_delete_time=0).first() or \
        User.objects.filter(mobile=accounts, is_delete_time=0).first() or \
        User.objects.filter(email=accounts, is_delete_time=0).first()


def login(request, accounts: str, pwd: str) -> dict:
    from services import security

    accounts = (accounts or "").strip()
    if not accounts or not pwd:
        return fail("请填写帐号和密码")
    ip = security.client_ip(request)
    left = security.locked_seconds("pwd", accounts, ip)
    if left > 0:
        return fail(f"登录失败次数过多，请 {left} 秒后再试")

    user = find_user(accounts)
    if not user:
        security.record_failure("pwd", accounts, ip)
        return fail("帐号不存在")
    check = user_status_check(user)
    if check["code"] != 0:
        return check
    if not pwd_verify(user.pwd, user.salt, pwd):
        left = security.record_failure("pwd", accounts, ip)
        if left > 0:
            return fail(f"密码错误次数过多，请 {left} 秒后再试")
        return fail("密码错误")

    security.clear_failures("pwd", accounts, ip)
    pwd_upgrade_if_needed(user, pwd)
    user.upd_time = now_ts()
    user.save(update_fields=["upd_time"])
    # 防会话固定：登录成功后更换 session key
    request.session.cycle_key()
    request.session["user_id"] = user.id
    request.session.modified = True
    return ok({"user_id": user.id, "username": user.username or user.nickname}, "登录成功")


def register(request, username: str, pwd: str, pwd_confirm: str, mobile: str = "", email: str = "",
             code: str = "") -> dict:
    username = (username or "").strip()
    mobile = (mobile or "").strip()
    email = (email or "").strip()
    if not username:
        return fail("请填写帐号")
    if len(username) < 3 or len(username) > 30:
        return fail("帐号长度需 3~30 个字符")
    if not pwd or len(pwd) < 6:
        return fail("密码长度不能小于6位")
    if pwd != pwd_confirm:
        return fail("两次密码输入不一致")
    if User.objects.filter(username=username).exists():
        return fail("帐号已存在")
    if mobile and User.objects.filter(mobile=mobile).exists():
        return fail("手机号码已存在")
    if email and User.objects.filter(email=email).exists():
        return fail("邮箱已存在")

    # 验证码：后台开启强制校验，或用户主动填写时校验
    from services import notify as notify_service

    need_code = notify_service.register_need_code()
    if code:
        channel = notify_service.CHANNEL_SMS if mobile else notify_service.CHANNEL_EMAIL
        account = mobile or email
        if not account:
            return fail("请先填写手机号或邮箱再获取验证码")
        ret = notify_service.check_code(channel, account, "register", code)
        if ret["code"] != 0:
            return ret
    elif need_code:
        return fail("请填写短信/邮箱验证码")

    salt = random_salt()
    user = User.objects.create(
        username=username,
        nickname=username,
        pwd=pwd_make(pwd),
        salt=salt,
        mobile=mobile,
        email=email,
        status=0,
        number_code=str(int(now_ts()))[-8:],
        add_time=now_ts(),
        upd_time=now_ts(),
    )
    # 防会话固定：注册即登录同样更换 session key
    request.session.cycle_key()
    request.session["user_id"] = user.id
    request.session.modified = True
    return ok({"user_id": user.id}, "注册成功")


def logout(request) -> None:
    request.session.pop("user_id", None)
    request.session.modified = True


def login_by_code(request, account: str, code: str, channel: str = "", scene: str = "login") -> dict:
    """验证码登录：支持手机号（短信）与邮箱（邮件）两种渠道。"""
    from services import notify as notify_service
    from services import security

    account = (account or "").strip()
    if not account:
        return fail("请填写手机号或邮箱")
    ip = security.client_ip(request)
    left = security.locked_seconds("code", account, ip)
    if left > 0:
        return fail(f"登录失败次数过多，请 {left} 秒后再试")

    channel = channel or notify_service.channel_for(account)
    ret = notify_service.check_code(channel, account, scene, code)
    if ret["code"] != 0:
        security.record_failure("code", account, ip)
        return ret

    user = User.objects.filter(mobile=account, is_delete_time=0).first() or \
        User.objects.filter(email=account, is_delete_time=0).first()
    if not user:
        return fail("帐号不存在，请先注册")
    check = user_status_check(user)
    if check["code"] != 0:
        return check

    security.clear_failures("code", account, ip)

    user.upd_time = now_ts()
    user.save(update_fields=["upd_time"])
    # 防会话固定：验证码登录成功后同样更换 session key
    request.session.cycle_key()
    request.session["user_id"] = user.id
    request.session.modified = True
    return ok({"user_id": user.id, "username": user.username or user.nickname}, "登录成功")


def profile_update(user: User, data: dict) -> dict:
    nickname = (data.get("nickname") or "").strip()
    gender = data.get("gender")
    fields = []
    if nickname:
        user.nickname = nickname
        fields.append("nickname")
    if gender not in (None, ""):
        user.gender = int(gender)
        fields.append("gender")
    for field in ("mobile", "email"):
        value = (data.get(field) or "").strip()
        if value:
            setattr(user, field, value)
            fields.append(field)
    if fields:
        user.upd_time = now_ts()
        fields.append("upd_time")
        user.save(update_fields=fields)
    return ok(msg="保存成功")


def password_update(user: User, old_pwd: str, new_pwd: str, confirm_pwd: str) -> dict:
    if not pwd_verify(user.pwd, user.salt, old_pwd or ""):
        return fail("原密码错误")
    if not new_pwd or len(new_pwd) < 6:
        return fail("新密码长度不能小于6位")
    if new_pwd != confirm_pwd:
        return fail("两次新密码输入不一致")
    user.pwd = pwd_make(new_pwd)
    user.upd_time = now_ts()
    user.save(update_fields=["pwd", "upd_time"])
    return ok(msg="密码修改成功")


# --------------------------------------------------------------------------
# 收货地址
# --------------------------------------------------------------------------
def address_list(user_id: int) -> list:
    return list(UserAddress.objects.filter(user_id=user_id).order_by("-is_default", "-id"))


def address_save(user_id: int, data: dict, address_id: int | None = None) -> dict:
    name = (data.get("name") or "").strip()
    tel = (data.get("tel") or "").strip()
    address = (data.get("address") or "").strip()
    if not name:
        return fail("请填写收件人")
    if not tel:
        return fail("请填写联系电话")
    if not address:
        return fail("请填写详细地址")

    payload = {
        "alias": (data.get("alias") or "").strip(),
        "name": name,
        "tel": tel,
        "province": safe_int(data.get("province")),
        "city": safe_int(data.get("city")),
        "county": safe_int(data.get("county")),
        "address": address,
        "is_default": 1 if str(data.get("is_default")) in ("1", "on", "true") else 0,
        "upd_time": now_ts(),
    }
    if address_id:
        row = UserAddress.objects.filter(id=safe_int(address_id), user_id=user_id).first()
        if not row:
            return fail("地址不存在")
        for key, value in payload.items():
            setattr(row, key, value)
        row.save()
    else:
        payload.update({"user_id": user_id, "add_time": now_ts()})
        row = UserAddress.objects.create(**payload)

    if row.is_default == 1:
        UserAddress.objects.filter(user_id=user_id).exclude(id=row.id).update(is_default=0)
    elif not UserAddress.objects.filter(user_id=user_id, is_default=1).exists():
        UserAddress.objects.filter(id=row.id).update(is_default=1)
    return ok({"id": row.id}, "保存成功")


def address_delete(user_id: int, address_id: int) -> dict:
    row = UserAddress.objects.filter(id=safe_int(address_id), user_id=user_id).first()
    if not row:
        return fail("地址不存在")
    row.delete()
    return ok(msg="删除成功")


# --------------------------------------------------------------------------
# 商品收藏 / 积分
# --------------------------------------------------------------------------
def favor_toggle(user_id: int, goods_id: int) -> dict:
    row = GoodsFavor.objects.filter(user_id=user_id, goods_id=safe_int(goods_id)).first()
    if row:
        row.delete()
        return ok({"is_favor": 0}, "已取消收藏")
    GoodsFavor.objects.create(user_id=user_id, goods_id=safe_int(goods_id), add_time=now_ts())
    return ok({"is_favor": 1}, "收藏成功")


def favor_ids(user_id: int) -> set:
    return set(GoodsFavor.objects.filter(user_id=user_id).values_list("goods_id", flat=True))


def integral_logs(user_id: int, limit: int = 20) -> list:
    return list(UserIntegralLog.objects.filter(user_id=user_id).order_by("-id")[:limit])
