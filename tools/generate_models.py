#!/usr/bin/env python3
"""从原 ShopXO 数据库脚本 (legacy/config/shopxo.sql) 生成 Django models。

原系统基于 ThinkPHP + MySQL，表结构与业务规则是重构的事实来源。
此脚本解析 CREATE TABLE 语句，按业务域输出到 apps/<app>/models.py，
保留表名 (db_table)、字段类型、默认值、索引与中文备注 (verbose_name)。

用法:
    python tools/generate_models.py
"""
from __future__ import annotations

import keyword
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SQL_FILE = BASE_DIR / "legacy" / "config" / "shopxo.sql"

# 数据表 -> Django 应用（按原系统 service/controller 的业务域划分）
TABLE_APP_MAP = {
    # 后台与权限
    "admin": "adminpanel",
    "power": "adminpanel",
    "role": "adminpanel",
    "role_power": "adminpanel",
    "role_plugins": "adminpanel",
    "shortcut_menu": "adminpanel",
    # 公共基础数据
    "config": "core",
    "region": "core",
    "attachment": "core",
    "attachment_category": "core",
    "link": "core",
    "navigation": "core",
    "article": "core",
    "article_category": "core",
    "slider": "core",
    "quick_nav": "core",
    "screening_price": "core",
    "error_log": "core",
    "email_log": "core",
    "sms_log": "core",
    "express": "core",
    "i18n_value": "core",
    # 商品
    "goods": "goods",
    "goods_category": "goods",
    "goods_category_join": "goods",
    "goods_browse": "goods",
    "goods_comments": "goods",
    "goods_content_app": "goods",
    "goods_favor": "goods",
    "goods_give_integral_log": "goods",
    "goods_params": "goods",
    "goods_params_template": "goods",
    "goods_params_template_config": "goods",
    "goods_photo": "goods",
    "goods_spec_base": "goods",
    "goods_spec_template": "goods",
    "goods_spec_type": "goods",
    "goods_spec_value": "goods",
    "brand": "goods",
    "brand_category": "goods",
    "brand_category_join": "goods",
    "warehouse": "goods",
    "warehouse_goods": "goods",
    "warehouse_goods_spec": "goods",
    # 购物车
    "cart": "cart",
    # 订单与支付
    "order": "order",
    "order_address": "order",
    "order_aftersale": "order",
    "order_aftersale_status_history": "order",
    "order_currency": "order",
    "order_delivery_sync_weixin": "order",
    "order_detail": "order",
    "order_express": "order",
    "order_extraction_code": "order",
    "order_fictitious_value": "order",
    "order_goods_inventory_log": "order",
    "order_service": "order",
    "order_status_history": "order",
    "order_trace_source": "order",
    "payment": "order",
    "pay_log": "order",
    "pay_log_value": "order",
    "pay_request_log": "order",
    "refund_log": "order",
    # 用户
    "user": "user",
    "user_address": "user",
    "user_integral_log": "user",
    "user_platform": "user",
    "message": "user",
    "search_history": "user",
    # 页面装修
    "design": "design",
    "diy": "design",
    "layout": "design",
    "theme_data": "design",
    "custom_view": "design",
    "app_center_nav": "design",
    "app_home_nav": "design",
    "app_tabbar": "design",
    "form_input": "design",
    "form_input_data": "design",
    "form_table_user_fields": "design",
    # 插件
    "plugins": "plugins",
    "plugins_category": "plugins",
    "plugins_data_config": "plugins",
}

FIELD_TYPES = {"tinyint", "smallint", "mediumint", "int", "bigint", "char", "varchar", "text",
               "tinytext", "mediumtext", "longtext", "decimal", "double", "float", "date",
               "datetime", "timestamp", "time", "year", "blob", "json"}

HEADER = '''"""%s

本文件由 tools/generate_models.py 从 legacy/config/shopxo.sql 自动生成，
表结构、字段备注与原系统 MySQL 库保持一一对应（db_table 保留 sxo_ 前缀）。
"""
from django.db import models


'''


def camel(name: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in name.split("_") if p)


def parse_tables(sql: str):
    pattern = re.compile(r"CREATE TABLE IF NOT EXISTS `([a-z0-9_]+)` \((.*?)\n\) ENGINE", re.S)
    for table, body in pattern.findall(sql):
        columns, keys, unique_keys, primary = [], [], [], []
        for raw in body.split("\n"):
            line = raw.strip().rstrip(",")
            if not line:
                continue
            if line.startswith("PRIMARY KEY"):
                primary = re.findall(r"`([a-z0-9_]+)`", line)
                continue
            m_unique = re.match(r"UNIQUE KEY `[^`]+` \((.*?)\)", line)
            if m_unique:
                unique_keys.append(re.findall(r"`([a-z0-9_]+)`", m_unique.group(1)))
                continue
            m_key = re.match(r"(?:KEY|INDEX) `[^`]+` \((.*?)\)", line)
            if m_key:
                keys.append(re.findall(r"`([a-z0-9_]+)`", m_key.group(1)))
                continue
            m_col = re.match(r"`([a-z0-9_]+)` ([a-z]+)(?:\(([\d,]+)\))?(.*)$", line)
            if m_col:
                columns.append({
                    "name": m_col.group(1),
                    "type": m_col.group(2).lower(),
                    "size": m_col.group(3),
                    "tail": m_col.group(4),
                })
        m_comment = re.search(r"COMMENT='([^']*)'", body)
        comment = m_comment.group(1) if m_comment else ""
        yield {
            "table": table,
            "columns": columns,
            "keys": keys,
            "unique_keys": unique_keys,
            "primary": primary,
            "comment": comment,
        }


def parse_default(tail: str):
    m = re.search(r"DEFAULT\s+(NULL|'((?:[^'\\]|\\.)*)'|(-?\d+(?:\.\d+)?))", tail)
    if not m:
        return False, None
    if m.group(1) == "NULL":
        return True, None
    if m.group(2) is not None:
        return False, m.group(2).replace("\\'", "'").replace("\\\\", "\\")
    return False, m.group(3)


def field_line(col: dict, single_index: set, unique_single: set) -> str:
    name, ctype, size, tail = col["name"], col["type"], col["size"], col["tail"]
    comment = ""
    m_comment = re.search(r"COMMENT '((?:[^'\\]|\\.)*)'", tail)
    if m_comment:
        comment = m_comment.group(1).replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")
    unsigned = "UNSIGNED" in tail
    auto = "AUTO_INCREMENT" in tail
    is_null, default = parse_default(tail)

    kwargs = []
    if name == "id" and auto:
        field_cls = "BigAutoField" if ctype == "bigint" else "AutoField"
        kwargs.append("primary_key=True")
    else:
        if ctype == "tinyint":
            field_cls = "SmallIntegerField"
        elif ctype == "smallint":
            field_cls = "SmallIntegerField"
        elif ctype == "mediumint":
            field_cls = "IntegerField"
        elif ctype == "int":
            field_cls = "PositiveIntegerField" if unsigned else "IntegerField"
        elif ctype == "bigint":
            field_cls = "PositiveBigIntegerField" if unsigned else "BigIntegerField"
        elif ctype == "decimal":
            p, s = (size or "10,0").split(",")
            field_cls = "DecimalField"
            kwargs += [f"max_digits={p}", f"decimal_places={s}"]
        elif ctype in ("double", "float"):
            field_cls = "FloatField"
        elif ctype in ("char", "varchar"):
            field_cls = "CharField"
            kwargs.append(f"max_length={size or '255'}")
        elif ctype in ("text", "tinytext", "mediumtext", "longtext"):
            field_cls = "TextField"
        elif ctype in ("date", "datetime", "timestamp"):
            field_cls = "DateTimeField"
        elif ctype == "time":
            field_cls = "TimeField"
        elif ctype == "blob":
            field_cls = "BinaryField"
        elif ctype == "json":
            field_cls = "JSONField"
        else:
            field_cls = "TextField"

        if is_null:
            kwargs += ["null=True", "blank=True"]
        elif default is not None:
            if field_cls in ("DecimalField", "FloatField"):
                num = str(default)
                kwargs.append(f"default={'0' if float(num) == 0 else num}")
            elif field_cls in ("PositiveIntegerField", "IntegerField", "SmallIntegerField",
                               "BigIntegerField", "PositiveBigIntegerField"):
                kwargs.append(f"default={int(float(default))}")
            else:
                escaped = str(default).replace("\\", "\\\\").replace('"', '\\"')
                kwargs.append(f'default="{escaped}"')
        elif field_cls in ("CharField", "TextField"):
            kwargs.append('default=""')

        if name in unique_single:
            kwargs.append("unique=True")
        elif name in single_index:
            kwargs.append("db_index=True")

    if comment:
        escaped = comment.replace("\\", "\\\\").replace('"', '\\"')
        kwargs.append(f'verbose_name="{escaped}"')

    if keyword.iskeyword(name):
        kwargs.append(f'db_column="{name}"')
        name = name + "_field"
    return f'    {name} = models.{field_cls}({", ".join(kwargs)})'


def generate():
    sql = SQL_FILE.read_text(encoding="utf-8")
    apps: dict[str, list[str]] = {}
    for table in parse_tables(sql):
        raw_name = table["table"][len("sxo_"):]
        app = TABLE_APP_MAP.get(raw_name)
        if app is None:
            raise SystemExit(f"未配置应用归属的数据表: {table['table']}")
        columns = table["columns"]
        names = {c["name"] for c in columns}

        single_index = {k[0] for k in table["keys"] if len(k) == 1}
        unique_single = {k[0] for k in table["unique_keys"] if len(k) == 1}
        multi_indexes = [k for k in table["keys"] if len(k) > 1 and all(f in names for f in k)]
        multi_unique = [k for k in table["unique_keys"] if len(k) > 1 and all(f in names for f in k)]

        lines = [f"class {camel(raw_name)}(models.Model):"]
        if table["comment"]:
            lines.append(f'    """{table["comment"]}"""')
            lines.append("")
        body = [field_line(c, single_index, unique_single) for c in columns]
        lines.extend(body)
        lines.append("")
        lines.append("    class Meta:")
        lines.append(f'        db_table = "{table["table"]}"')
        if table["comment"]:
            lines.append(f'        verbose_name = "{table["comment"]}"')
        lines.append(f'        verbose_name_plural = "{table["comment"] or raw_name}"')
        index_names = []
        for i, cols in enumerate(multi_indexes):
            idx_name = f'{raw_name[:18]}_{i}_idx'[:28]
            index_names.append(f'            models.Index(fields={cols!r}, name="{idx_name}"),')
        if multi_unique:
            lines.append(f"        unique_together = {[tuple(u) for u in multi_unique]!r}")
        if index_names:
            lines.append("        indexes = [")
            lines.extend(index_names)
            lines.append("        ]")
        lines.append("")
        lines.append("    def __str__(self):")
        label = next((f for f in ("title", "name", "username", "order_no", "log_no", "value") if f in names), None)
        if label:
            lines.append(f'        return f"{{self.id}} - {{getattr(self, \'{label}\', \'\')}}"')
        else:
            lines.append(f'        return f"{camel(raw_name)} {{self.id}}"')
        lines.append("")
        apps.setdefault(app, []).append("\n".join(lines))

    for app, chunks in apps.items():
        target = BASE_DIR / "apps" / app / "models.py"
        target.parent.mkdir(parents=True, exist_ok=True)
        header = HEADER % f"{app} 业务域数据模型"
        target.write_text(header + "\n\n".join(chunks).rstrip() + "\n", encoding="utf-8")
        print(f"写入 {target.relative_to(BASE_DIR)} ({len(chunks)} 个模型)")


if __name__ == "__main__":
    generate()
