import os

# 本机没有 mysqlclient 的编译头文件，改用 PyMySQL 作为 MySQL 驱动。
# 仅在 SHOPXO_DB_ENGINE=mysql 时生效；SQLite 模式不受影响。
if os.environ.get("SHOPXO_DB_ENGINE", "sqlite") == "mysql":
    import pymysql

    pymysql.install_as_MySQLdb()