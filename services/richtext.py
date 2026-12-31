"""富文本白名单清洗。

商品详情（goods.content_web）、文章正文（article.content）等富文本在输出前统一清洗：
保留常用排版标签与安全的图片/链接，去除 script、style、iframe、事件属性（on*）等。
依赖 bleach==6.3.0（见 requirements.txt）。
"""
from __future__ import annotations

import re

import bleach

# 先整体移除脚本/样式等危险块（bleach 默认只去标签、会保留标签内文本）
_DANGEROUS_BLOCKS = re.compile(
    r"(?is)<(script|style|iframe|object|embed|form)\b[^>]*>.*?</\1\s*>"
)

ALLOWED_TAGS = [
    "p", "br", "hr", "div", "span", "strong", "b", "em", "i", "u", "s", "sub", "sup",
    "blockquote", "pre", "code", "h1", "h2", "h3", "h4", "h5", "h6",
    "ul", "ol", "li", "dl", "dt", "dd",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption", "colgroup", "col",
    "a", "img", "figure", "figcaption", "video", "source",
]

ALLOWED_ATTRIBUTES = {
    "*": ["class"],
    "a": ["href", "title", "target", "rel"],
    "img": ["src", "alt", "title", "width", "height", "loading"],
    "video": ["src", "poster", "controls", "width", "height"],
    "source": ["src", "type"],
    "th": ["colspan", "rowspan", "align"],
    "td": ["colspan", "rowspan", "align"],
    "col": ["span", "width"],
    "ol": ["start"],
}

ALLOWED_PROTOCOLS = ["http", "https", "mailto"]

# 纯文本/基础标签场景（如站点关闭原因）：不允许图片、链接、样式等
BASIC_TAGS = ["p", "br", "strong", "b", "em", "i"]


def clean(value: str) -> str:
    """按白名单清洗富文本，返回可安全以 HTML 输出的字符串。"""
    if not value:
        return ""
    text = _DANGEROUS_BLOCKS.sub("", str(value))
    return bleach.clean(
        text,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=ALLOWED_PROTOCOLS,
        strip=True,
        strip_comments=True,
    )


def clean_basic(value: str) -> str:
    """基础标签清洗（关闭原因等只需换行/加粗的场景），不允许任何属性与链接。"""
    if not value:
        return ""
    text = _DANGEROUS_BLOCKS.sub("", str(value))
    return bleach.clean(text, tags=BASIC_TAGS, attributes={}, protocols=[], strip=True,
                        strip_comments=True)
