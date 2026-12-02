"""检查本机 MySQL / RabbitMQ 是否可用（部署前自检用）。

用法：
    python scripts/check_services.py
"""

import os
import socket
import sys

import pymysql


def check_mysql() -> bool:
    host = os.environ.get("DB_HOST", "127.0.0.1")
    port = int(os.environ.get("DB_PORT", "3306"))
    user = os.environ.get("DB_USER", "root")
    password = os.environ.get("DB_PASSWORD", "Root@123456")
    dbname = os.environ.get("DB_NAME", "dbinst")
    try:
        conn = pymysql.connect(
            host=host, port=port, user=user, password=password, connect_timeout=5
        )
        with conn.cursor() as cur:
            cur.execute("select version()")
            version = cur.fetchone()[0]
            cur.execute("show databases like %s", (dbname,))
            exists = cur.fetchone() is not None
        conn.close()
        print(f"[MySQL] OK  {host}:{port} 版本 {version}，库 {dbname} {'已存在' if exists else '不存在'}")
        return exists
    except Exception as exc:  # noqa: BLE001
        print(f"[MySQL] FAIL  {host}:{port} -> {type(exc).__name__}: {exc}")
        return False


def check_tcp(name: str, host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=3):
            print(f"[{name}] OK  {host}:{port} 端口可达")
            return True
    except OSError as exc:
        print(f"[{name}] FAIL  {host}:{port} -> {exc}")
        return False


def main() -> int:
    mysql_ok = check_mysql()
    amqp_ok = check_tcp("RabbitMQ", os.environ.get("CELERY_BROKER_HOST", "127.0.0.1"), 5672)
    return 0 if (mysql_ok and amqp_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
