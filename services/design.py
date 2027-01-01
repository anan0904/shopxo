"""DIY 装修服务（原 app/design 模块）。

对应四张表：
    sxo_diy         装修页面（每行一套组件配置，config 为 JSON）
    sxo_layout      页面布局绑定（把某个装修页面绑定到首页等入口）
    sxo_theme_data  主题素材块（单图文/多图文/商品/商品组），供装修组件引用
    sxo_custom_view 自定义页面（纯 HTML/CSS/JS 单页）

config 结构（JSON）：
    {"components": [{"type": "banner", "name": "轮播图", "data": {...}}, ...]}

前台渲染时由 blocks() 把配置解析成可直接 include 的块数据；
没有装修配置时 home_blocks() 返回空列表，首页回退到原始模板。
"""
from __future__ import annotations

import hashlib
import json

from apps.core.models import Article, Slider
from apps.design.models import CustomView, Diy, Layout, ThemeData
from services import config as config_service
from services import goods as goods_service
from services import richtext as richtext_service
from services.common import attachment_url, fail, now_ts, ok

# --------------------------------------------------------------------------
# 组件类型定义（后台可视化编辑的字段来源）
# --------------------------------------------------------------------------
COMPONENT_TYPES = [
    {
        "type": "banner", "name": "轮播图", "template": "includes/diy/banner.html",
        "fields": [
            {"key": "items", "name": "轮播项（JSON）", "type": "textarea",
             "help": '[{"image":"/static/upload/x.jpg","url":"/goods/1/","title":"标题"}]，留空则使用系统幻灯'},
        ],
    },
    {
        "type": "notice", "name": "公告条", "template": "includes/diy/notice.html",
        "fields": [{"key": "text", "name": "公告内容", "type": "text", "help": "留空则使用站点公告"}],
    },
    {
        "type": "title", "name": "标题栏", "template": "includes/diy/title.html",
        "fields": [
            {"key": "text", "name": "标题", "type": "text"},
            {"key": "more_text", "name": "更多文字", "type": "text"},
            {"key": "more_url", "name": "更多链接", "type": "text"},
        ],
    },
    {
        "type": "category", "name": "分类导航", "template": "includes/diy/category.html",
        "fields": [{"key": "limit", "name": "显示数量", "type": "number"}],
    },
    {
        "type": "goods", "name": "商品列表", "template": "includes/diy/goods.html",
        "fields": [
            {"key": "source", "name": "数据来源", "type": "select",
             "options": [("hot", "热销商品"), ("new", "新品上架"), ("recommend", "推荐商品")]},
            {"key": "limit", "name": "显示数量", "type": "number"},
            {"key": "title", "name": "区块标题", "type": "text"},
        ],
    },
    {
        "type": "article", "name": "文章列表", "template": "includes/diy/article.html",
        "fields": [
            {"key": "title", "name": "区块标题", "type": "text"},
            {"key": "limit", "name": "显示数量", "type": "number"},
        ],
    },
    {
        "type": "theme", "name": "主题素材块", "template": "includes/diy/theme.html",
        "fields": [{"key": "theme_id", "name": "素材块 ID", "type": "number", "help": "在「主题素材」中维护"}],
    },
    {
        "type": "html", "name": "自定义 HTML", "template": "includes/diy/html.html",
        "fields": [{"key": "content", "name": "HTML 代码", "type": "textarea"}],
    },
]
_TYPE_MAP = {item["type"]: item for item in COMPONENT_TYPES}

PAGES = [
    ("home", "首页"),
    ("category", "商品分类页"),
    ("brand", "品牌页"),
]

THEME_TYPES = {0: "单图文", 1: "多图文", 3: "商品", 5: "商品组"}


# --------------------------------------------------------------------------
# 组件
# --------------------------------------------------------------------------
def component_definitions() -> list:
    return [dict(item) for item in COMPONENT_TYPES]


def component_definition(component_type: str) -> dict:
    return _TYPE_MAP.get(str(component_type), {})


def default_data(component_type: str) -> dict:
    defaults = {
        "banner": {"items": ""},
        "notice": {"text": ""},
        "title": {"text": "", "more_text": "", "more_url": ""},
        "category": {"limit": 8},
        "goods": {"source": "hot", "limit": 8, "title": "热销推荐"},
        "article": {"title": "商城资讯", "limit": 4},
        "theme": {"theme_id": 0},
        "html": {"content": ""},
    }
    return dict(defaults.get(str(component_type), {}))


def _parse_json(text, default):
    if isinstance(text, (list, dict)):
        return text
    try:
        return json.loads(text) if text else default
    except (TypeError, ValueError):
        return default


def load_config(diy: Diy | None) -> dict:
    if not diy:
        return {"components": []}
    data = _parse_json(diy.config, {})
    if isinstance(data, list):
        data = {"components": data}
    if not isinstance(data, dict):
        data = {}
    components = data.get("components") or []
    if not isinstance(components, list):
        components = []
    return {"components": components, "background": data.get("background", "")}


def save_config(diy: Diy, data: dict) -> None:
    diy.config = json.dumps(data, ensure_ascii=False)
    diy.upd_time = now_ts()
    diy.save(update_fields=["config", "upd_time"])


def add_component(diy: Diy, component_type: str) -> dict:
    definition = component_definition(component_type)
    if not definition:
        return fail("组件类型不存在")
    config = load_config(diy)
    config["components"].append({
        "type": definition["type"],
        "name": definition["name"],
        "data": default_data(definition["type"]),
    })
    save_config(diy, config)
    return ok(msg="组件已添加")


def remove_component(diy: Diy, index: int) -> dict:
    config = load_config(diy)
    components = config["components"]
    if index < 0 or index >= len(components):
        return fail("组件不存在")
    components.pop(index)
    save_config(diy, config)
    return ok(msg="组件已删除")


def move_component(diy: Diy, index: int, direction: str) -> dict:
    config = load_config(diy)
    components = config["components"]
    if index < 0 or index >= len(components):
        return fail("组件不存在")
    target = index - 1 if direction == "up" else index + 1
    if target < 0 or target >= len(components):
        return ok(msg="已到边界")
    components[index], components[target] = components[target], components[index]
    save_config(diy, config)
    return ok(msg="排序已更新")


def update_component(diy: Diy, index: int, data: dict) -> dict:
    config = load_config(diy)
    components = config["components"]
    if index < 0 or index >= len(components):
        return fail("组件不存在")
    definition = component_definition(components[index].get("type"))
    payload = dict(components[index].get("data") or {})
    for field in definition.get("fields", []):
        key = field["key"]
        if key not in data:
            continue
        value = data.get(key)
        if field.get("type") == "number":
            try:
                value = int(value or 0)
            except (TypeError, ValueError):
                value = 0
        if key == "items" and isinstance(value, str) and value.strip():
            parsed = _parse_json(value, None)
            if parsed is None:
                return fail("轮播项 JSON 格式不正确")
            value = parsed
        payload[key] = value
    components[index]["data"] = payload
    save_config(diy, config)
    return ok(msg="组件已保存")


# --------------------------------------------------------------------------
# 装修页面 / 布局绑定
# --------------------------------------------------------------------------
def list_pages() -> list:
    return list(Diy.objects.order_by("-id"))


def get_diy(diy_id) -> Diy | None:
    try:
        return Diy.objects.filter(id=int(diy_id)).first()
    except (TypeError, ValueError):
        return None


def create_page(name: str, describe: str = "") -> dict:
    name = (name or "").strip()
    if not name:
        return fail("请填写页面名称")
    now = now_ts()
    md5_key = hashlib.md5(f"{name}{now}{Diy.objects.count()}".encode("utf-8")).hexdigest()
    diy = Diy.objects.create(
        md5_key=md5_key, name=name, describe=describe or "",
        config=json.dumps({"components": []}), is_enable=0, access_count=0,
        add_time=now, upd_time=now,
    )
    return ok({"id": diy.id}, "页面已创建")


def layout_map() -> dict:
    return {row.type: row for row in Layout.objects.all()}


def layout_config(page: str) -> dict:
    row = Layout.objects.filter(type=page).first()
    if not row:
        return {}
    data = _parse_json(row.config, {})
    return data if isinstance(data, dict) else {}


def bind_layout(page: str, diy_id: int) -> dict:
    now = now_ts()
    Layout.objects.update_or_create(
        type=page,
        defaults={
            "name": dict(PAGES).get(page, page),
            "config": json.dumps({"diy_id": int(diy_id or 0)}, ensure_ascii=False),
            "is_enable": 1,
            "upd_time": now,
            "add_time": now,
        },
    )
    return ok(msg="布局已绑定")


def active_diy(page: str) -> Diy | None:
    """页面当前生效的装修页：优先布局绑定，其次第一个启用的装修页（仅首页）。"""
    config = layout_config(page)
    diy_id = config.get("diy_id") or 0
    if diy_id:
        diy = Diy.objects.filter(id=int(diy_id), is_enable=1).first()
        if diy:
            return diy
    if page == "home":
        return Diy.objects.filter(is_enable=1).order_by("id").first()
    return None


def home_blocks() -> list:
    diy = active_diy("home")
    if not diy:
        return []
    return blocks(load_config(diy)["components"])


# --------------------------------------------------------------------------
# 配置 -> 可渲染的块
# --------------------------------------------------------------------------
def blocks(components: list) -> list:
    result = []
    for component in components or []:
        if not isinstance(component, dict):
            continue
        definition = component_definition(component.get("type"))
        if not definition:
            continue
        data = component.get("data") or {}
        block = {
            "type": definition["type"],
            "name": component.get("name") or definition["name"],
            "template": definition["template"],
            "data": data,
        }
        if definition["type"] == "banner":
            items = data.get("items")
            if isinstance(items, str):
                items = _parse_json(items, [])
            block["items"] = items or _default_banners()
        elif definition["type"] == "notice":
            block["text"] = richtext_service.clean(
                data.get("text") or config_service.get("common_shop_notice", "")
            )
        elif definition["type"] == "category":
            limit = _int(data.get("limit"), 8)
            block["items"] = goods_service.category_tree(0)[:limit]
        elif definition["type"] == "goods":
            source = data.get("source") or "hot"
            limit = _int(data.get("limit"), 8)
            if source == "new":
                block["goods"] = goods_service.new_goods(limit)
            elif source == "recommend":
                block["goods"] = goods_service.recommend_goods(limit)
            else:
                block["goods"] = goods_service.hot_goods(limit)
        elif definition["type"] == "article":
            limit = _int(data.get("limit"), 4)
            block["articles"] = [
                {
                    "id": a.id,
                    "title": a.title,
                    "describe": a.describe,
                    "cover": attachment_url(a.cover),
                }
                for a in Article.objects.filter(is_enable=1).order_by("-id")[:limit]
            ]
        elif definition["type"] == "theme":
            block.update(theme_block(_int(data.get("theme_id"), 0)))
        elif definition["type"] == "html":
            # DIY 自定义 HTML 也走白名单清洗，阻断 script/on* 注入
            block["content"] = richtext_service.clean(data.get("content") or "")
        result.append(block)
    return result


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _default_banners() -> list:
    rows = Slider.objects.filter(is_enable=1).order_by("sort", "-id")[:5]
    items = [
        {
            "image": attachment_url(s.images_url),
            "url": s.event_value or "",
            "title": s.name,
        }
        for s in rows
    ]
    if items:
        return items
    return [{
        "image": "/static/images/goods-placeholder.svg",
        "url": "",
        "title": "在后台「DIY 装修」中添加轮播图",
    }]


# --------------------------------------------------------------------------
# 主题素材块
# --------------------------------------------------------------------------
def theme_list() -> list:
    return list(ThemeData.objects.filter(is_enable=1).order_by("view", "-id"))


def theme_block(theme_id: int) -> dict:
    row = ThemeData.objects.filter(id=int(theme_id or 0), is_enable=1).first()
    if not row:
        return {"error": "素材块不存在或已停用", "theme": None, "items": [], "goods": []}
    data = _parse_json(row.data, {})
    if not isinstance(data, dict):
        data = {}
    block = {"theme": row, "theme_name": THEME_TYPES.get(row.type, "素材块"), "items": [], "goods": []}
    if row.type in (0, 1):
        items = data.get("items") or ([data] if data.get("image") else [])
        block["items"] = [
            {"image": attachment_url(i.get("image", "")), "url": i.get("url", ""), "title": i.get("title", "")}
            for i in items if isinstance(i, dict)
        ]
    elif row.type == 3:
        goods_id = _int(data.get("goods_id"), 0)
        block["goods"] = goods_service.goods_cards(goods_service.goods_queryset().filter(id=goods_id))
    elif row.type == 5:
        ids = data.get("goods_ids") or []
        ids = [_int(i) for i in ids if _int(i)]
        if ids:
            block["goods"] = goods_service.goods_cards(
                goods_service.goods_queryset().filter(id__in=ids), len(ids)
            )
    return block


def save_theme(theme_id, name: str, theme_type: int, data_text: str, is_enable: int = 1) -> dict:
    name = (name or "").strip()
    if not name:
        return fail("请填写素材块名称")
    parsed = _parse_json(data_text, {})
    if not isinstance(parsed, dict):
        return fail("数据内容必须是 JSON 对象")
    now = now_ts()
    if theme_id:
        row = ThemeData.objects.filter(id=int(theme_id)).first()
        if not row:
            return fail("素材块不存在")
        row.name = name
        row.type = int(theme_type)
        row.data = json.dumps(parsed, ensure_ascii=False)
        row.is_enable = 1 if is_enable else 0
        row.upd_time = now
        row.save()
    else:
        row = ThemeData.objects.create(
            unique=f"theme_{now}_{ThemeData.objects.count() + 1}", theme="default", view=-1,
            name=name, type=int(theme_type), data=json.dumps(parsed, ensure_ascii=False),
            is_enable=1 if is_enable else 0, add_time=now, upd_time=now,
        )
    return ok({"id": row.id}, "保存成功")


# --------------------------------------------------------------------------
# 自定义页面
# --------------------------------------------------------------------------
def custom_pages() -> list:
    return list(CustomView.objects.order_by("-id"))


def save_custom_view(view_id, name: str, html: str, css: str, js: str, is_enable: int = 1) -> dict:
    name = (name or "").strip()
    if not name:
        return fail("请填写页面名称")
    now = now_ts()
    if view_id:
        row = CustomView.objects.filter(id=int(view_id)).first()
        if not row:
            return fail("页面不存在")
        row.name = name
        row.html_content = html or ""
        row.css_content = css or ""
        row.js_content = js or ""
        row.is_enable = 1 if is_enable else 0
        row.upd_time = now
        row.save()
        return ok({"id": row.id}, "保存成功")
    row = CustomView.objects.create(
        name=name, html_content=html or "", css_content=css or "", js_content=js or "",
        is_enable=1 if is_enable else 0, is_header=0, is_footer=0,
        add_time=now, upd_time=now,
    )
    return ok({"id": row.id}, "创建成功")


# --------------------------------------------------------------------------
# 首页装修渲染为图片（供小程序展示 DIY 效果；小程序原生固定布局无法 1:1 渲染装修 HTML）
# --------------------------------------------------------------------------
def render_home_html() -> str | None:
    """把当前生效的首页装修渲染成独立 HTML 文档（供无头浏览器截图成图片）。

    无装修页时返回 None。内联站点 CSS（含 DIY 组件样式），并把图片/静态素材地址
    改写为 file:// 绝对地址，使无头浏览器离线渲染时能加载素材。
    """
    from django.conf import settings
    from django.template.loader import render_to_string
    from pathlib import Path

    blocks = home_blocks()
    if not blocks:
        return None

    fragments = []
    for block in blocks:
        try:
            fragments.append(render_to_string(block["template"], {"block": block}))
        except Exception:
            fragments.append(f'<div class="panel empty">组件渲染失败：{block["type"]}</div>')
    body = "\n".join(fragments)

    base = Path(settings.BASE_DIR)
    css_file = base / "static" / "css" / "style.css"
    css = css_file.read_text(encoding="utf-8") if css_file.exists() else ""
    assets_uri = (base / "miniprogram" / "assets").as_uri()
    static_uri = (base / "static").as_uri()

    html = (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>首页装修预览</title>"
        f"<style>{css}</style></head><body>"
        f'<div class="diy-page">{body}</div>'
        "</body></html>"
    )
    # 素材地址转 file://，无头浏览器离线可加载
    html = html.replace("/assets/", assets_uri + "/")
    html = html.replace("/static/", static_uri + "/")
    return html


def render_home_image(width: int = 750, height: int = 4200, timeout: int = 40):
    """把首页装修渲染成 PNG 图片（带缓存，键为渲染 HTML 的 md5）。无装修页返回 None。

    缓存未命中时用无头 Chrome 对独立 HTML 截图，裁掉底部空白（站点背景色 #f5f5f5）
    后存入项目 .cache/diy 目录；装修配置或数据变化时 md5 变化会自动重渲。
    """
    import hashlib
    import subprocess
    from pathlib import Path

    from django.conf import settings
    from PIL import Image, ImageChops

    html = render_home_html()
    if not html:
        return None

    digest = hashlib.md5(html.encode("utf-8")).hexdigest()
    cache = Path(settings.BASE_DIR) / ".cache" / "diy"
    cache.mkdir(parents=True, exist_ok=True)
    png_path = cache / f"{digest}.png"
    if png_path.exists():
        return png_path

    html_path = cache / f"{digest}.html"
    html_path.write_text(html, encoding="utf-8")
    raw_path = cache / f"{digest}-raw.png"
    cmd = [
        "google-chrome", "--headless", "--disable-gpu", "--no-sandbox",
        "--disable-dev-shm-usage", "--hide-scrollbars",
        f"--window-size={width},{height}", "--virtual-time-budget=8000",
        f"--screenshot={raw_path}", f"file://{html_path}",
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
    except Exception:
        return None
    if not raw_path.exists():
        return None

    # 裁掉四周空白：背景色取站点 --bg（#f5f5f5），留 12px 边距
    im = Image.open(raw_path).convert("RGB")
    bg = Image.new("RGB", im.size, (245, 245, 245))
    bbox = ImageChops.difference(im, bg).getbbox()
    if bbox:
        margin = 12
        im = im.crop((
            max(0, bbox[0] - margin), max(0, bbox[1] - margin),
            min(im.width, bbox[2] + margin), min(im.height, bbox[3] + margin),
        ))
    im.save(png_path, "PNG")
    raw_path.unlink(missing_ok=True)
    return png_path
