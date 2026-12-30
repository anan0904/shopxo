"""从原系统 SQL 脚本导入数据。

用法：
    python manage.py import_shopxo                # 导入 legacy/config/shopxo.sql
    python manage.py import_shopxo --flush        # 先清空业务表再导入
    python manage.py import_shopxo --sql /path/to/shopxo.sql

脚本解析 MySQL dump（quote 感知的分隔，避免商品详情 HTML 中的分号干扰），
把 INSERT 语句转成模型实例批量写入当前配置的数据库（SQLite 或 MySQL）。
"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand

DEFAULT_SQL = Path(settings.BASE_DIR) / "legacy" / "config" / "shopxo.sql"


def split_statements(sql: str) -> list[str]:
    statements, buf = [], []
    i, n = 0, len(sql)
    quote = None
    while i < n:
        char = sql[i]
        if quote:
            buf.append(char)
            if char == "\\" and i + 1 < n:
                buf.append(sql[i + 1])
                i += 2
                continue
            if char == quote:
                quote = None
            i += 1
            continue
        if char in "'\"":
            quote = char
            buf.append(char)
            i += 1
            continue
        if char == "-" and sql[i:i + 2] == "--":
            newline = sql.find("\n", i)
            i = newline if newline >= 0 else n
            continue
        if char == ";":
            statements.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(char)
        i += 1
    if "".join(buf).strip():
        statements.append("".join(buf))
    return statements


def parse_values(raw: str) -> list[list]:
    """解析 (..),(..) 形式的 VALUES 列表。"""
    rows, row, value = [], [], []
    i, n = 0, len(raw)
    in_row = False
    quote = None
    while i < n:
        char = raw[i]
        if quote:
            if char == "\\" and i + 1 < n:
                value.append(_unescape(raw[i + 1]))
                i += 2
                continue
            if char == quote:
                quote = None
                i += 1
                continue
            value.append(char)
            i += 1
            continue
        if char in "'\"":
            quote = char
            i += 1
            continue
        if char == "(":
            in_row = True
            row, value = [], []
            i += 1
            continue
        if char == ")" and in_row:
            row.append("".join(value).strip())
            rows.append(row)
            in_row = False
            row, value = [], []
            i += 1
            continue
        if char == "," and in_row:
            row.append("".join(value).strip())
            value = []
            i += 1
            continue
        if in_row:
            value.append(char)
        i += 1
    return rows


def _unescape(char: str) -> str:
    return {"n": "\n", "r": "\r", "t": "\t", "0": "\0", "Z": "\x1a", "\\": "\\", "'": "'", '"': '"'}.get(char, char)


def convert(value: str, field):
    from django.db.models import (
        BigIntegerField, BooleanField, DateField, DateTimeField, DecimalField,
        FloatField, IntegerField, PositiveIntegerField, SmallIntegerField, TextField,
    )

    if value.upper() == "NULL":
        return None
    if isinstance(field, DecimalField):
        try:
            return Decimal(value)
        except Exception:
            return Decimal("0")
    if isinstance(field, (IntegerField, SmallIntegerField, PositiveIntegerField, BigIntegerField)):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return 0
    if isinstance(field, (FloatField,)):
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0
    if isinstance(field, BooleanField):
        return value in ("1", "true", "True")
    if isinstance(field, TextField):
        return value
    return value


class Command(BaseCommand):
    help = "从原 ShopXO MySQL 脚本导入基础数据（商品、分类、配置、地区、管理员等）"

    def add_arguments(self, parser):
        parser.add_argument("--sql", default=str(DEFAULT_SQL), help="SQL 文件路径")
        parser.add_argument("--flush", action="store_true", help="导入前清空对应表")
        parser.add_argument("--only", default="", help="只导入指定表（逗号分隔，可不带 sxo_ 前缀）")

    def handle(self, *args, **options):
        sql_path = Path(options["sql"])
        if not sql_path.exists():
            self.stderr.write(f"SQL 文件不存在: {sql_path}")
            return

        only = {t.strip() for t in options["only"].split(",") if t.strip()}
        sql = sql_path.read_text(encoding="utf-8")
        statements = split_statements(sql)

        model_map = {m._meta.db_table: m for m in apps.get_models()}
        parsed = []
        for statement in statements:
            statement = statement.strip()
            match = re.match(r"INSERT INTO `([a-z0-9_]+)`\s*\(([^)]*)\)\s*VALUES\s*(.+)$", statement, re.S | re.I)
            if not match:
                continue
            table, columns_raw, values_raw = match.group(1), match.group(2), match.group(3)
            short = table[len("sxo_"):] if table.startswith("sxo_") else table
            if only and short not in only and table not in only:
                continue
            model = model_map.get(table)
            if model is None:
                continue
            parsed.append((table, columns_raw, values_raw, model))

        # 先按表清空，再统一导入：同一张表可能有多条 INSERT（如地区表），
        # 若在循环内逐条 delete 会把前面已导入的数据再次清掉。
        if options["flush"]:
            flushed = set()
            for table, _columns_raw, _values_raw, model in parsed:
                if table in flushed:
                    continue
                model.objects.all().delete()
                flushed.add(table)
            self.stdout.write(f"已清空 {len(flushed)} 张表")

        stats = {}
        for table, columns_raw, values_raw, model in parsed:
            columns = re.findall(r"`([a-z0-9_]+)`", columns_raw)
            rows = parse_values(values_raw)
            field_map = {f.column: f for f in model._meta.fields}

            objects = []
            for row in rows:
                if len(row) != len(columns):
                    continue
                kwargs = {}
                for column, value in zip(columns, row):
                    field = field_map.get(column)
                    if field is None:
                        continue
                    converted = convert(value, field)
                    if converted is None and not field.null:
                        # 原库存在 NULL 而 Django 侧字段非空时，回落到字段默认值
                        converted = field.get_default() if field.has_default() else ""
                    kwargs[field.name] = converted
                objects.append(model(**kwargs))

            if objects:
                model.objects.bulk_create(objects, batch_size=500, ignore_conflicts=True)
            stats[table] = stats.get(table, 0) + len(objects)

        for table, count in sorted(stats.items()):
            self.stdout.write(f"  {table}: {count} 行")
        self.stdout.write(self.style.SUCCESS(f"导入完成，共 {sum(stats.values())} 行数据"))
