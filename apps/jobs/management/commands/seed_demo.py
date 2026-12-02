"""初始化默认账号与演示数据，可重复执行（幂等）。

    python manage.py seed_demo
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.inventory.models import Cluster, Department, Instance, PasswordRotation
from apps.inventory.services import rotate_password
from apps.jobs import scheduler
from apps.jobs.models import ScheduledJob
from apps.jobs.tasks import DEFAULT_JOBS, TASK_REGISTRY

User = get_user_model()

DEPARTMENTS = [
    {"code": "TECH", "name": "技术中心", "manager": "张伟", "contact": "zhangwei@example.com"},
    {"code": "DATA", "name": "数据中心", "manager": "李娜", "contact": "lina@example.com"},
    {"code": "FIN", "name": "财务部", "manager": "王强", "contact": "wangqiang@example.com"},
]

CLUSTERS = [
    {
        "code": "core-trade",
        "name": "核心交易库",
        "department": "TECH",
        "db_type": "mysql",
        "environment": "prod",
        "region": "北京-A 机房",
    },
    {
        "code": "order-ro",
        "name": "订单只读集群",
        "department": "TECH",
        "db_type": "mysql",
        "environment": "prod",
        "region": "北京-A 机房",
    },
    {
        "code": "session-cache",
        "name": "会话缓存",
        "department": "TECH",
        "db_type": "redis",
        "environment": "prod",
        "region": "北京-B 机房",
    },
    {
        "code": "report-dw",
        "name": "报表数仓",
        "department": "DATA",
        "db_type": "postgresql",
        "environment": "staging",
        "region": "上海机房",
    },
    {
        "code": "finance-db",
        "name": "财务核算库",
        "department": "FIN",
        "db_type": "mysql",
        "environment": "prod",
        "region": "北京-A 机房",
    },
]

INSTANCES = [
    ("core-trade-master", "core-trade", "primary", "127.0.0.1", 3306, "root"),
    ("core-trade-slave-1", "core-trade", "replica", "127.0.0.1", 3307, "repl"),
    ("order-ro-1", "order-ro", "primary", "127.0.0.1", 3308, "readonly"),
    ("order-ro-2", "order-ro", "replica", "127.0.0.1", 3309, "readonly"),
    ("session-cache-1", "session-cache", "primary", "127.0.0.1", 6379, "default"),
    ("report-dw-1", "report-dw", "standalone", "127.0.0.1", 5432, "postgres"),
    ("finance-db-1", "finance-db", "primary", "127.0.0.1", 3310, "finance"),
]


class Command(BaseCommand):
    help = "创建默认管理员 admin/admin123，并写入部门、集群、实例与定时任务演示数据"

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-password",
            action="store_true",
            help="把 admin 密码重置为 admin123（默认只在新建时设置）",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        admin_user, created = User.objects.get_or_create(
            username="admin",
            defaults={"email": "admin@example.com", "is_staff": True, "is_superuser": True},
        )
        if created or options["reset_password"]:
            admin_user.set_password("admin123")
            admin_user.is_staff = True
            admin_user.is_superuser = True
            admin_user.save()
            self.stdout.write(self.style.SUCCESS("默认管理员：admin / admin123"))
        else:
            self.stdout.write("管理员 admin 已存在（密码未改动，需要重置加 --reset-password）")

        # 只读演示账号，方便验证「非管理员看不到明文密码」
        viewer, viewer_created = User.objects.get_or_create(
            username="viewer", defaults={"email": "viewer@example.com", "is_staff": False}
        )
        if viewer_created:
            viewer.set_password("viewer123")
            viewer.save()
            self.stdout.write("只读账号：viewer / viewer123")

        dept_map = {}
        for item in DEPARTMENTS:
            dept, _ = Department.objects.update_or_create(code=item["code"], defaults=item)
            dept_map[item["code"]] = dept
        self.stdout.write(f"部门：{len(dept_map)} 个")

        cluster_map = {}
        for item in CLUSTERS:
            data = dict(item)
            dept = dept_map[data.pop("department")]
            cluster, _ = Cluster.objects.update_or_create(
                code=data.pop("code"), defaults={**data, "department": dept}
            )
            cluster_map[cluster.code] = cluster
        self.stdout.write(f"集群：{len(cluster_map)} 个")

        created_instances = 0
        for name, cluster_code, role, host, port, username in INSTANCES:
            instance, was_created = Instance.objects.get_or_create(
                host=host,
                port=port,
                defaults={
                    "name": name,
                    "cluster": cluster_map[cluster_code],
                    "role": role,
                    "username": username,
                    "description": "演示数据",
                },
            )
            if was_created:
                created_instances += 1
                # 初始密码同样走加密 + 审计，不留明文
                rotate_password(instance, trigger=PasswordRotation.Trigger.INIT)
        self.stdout.write(
            f"实例：新增 {created_instances} 个，共 {Instance.objects.count()} 个"
        )

        created_jobs = 0
        for item in DEFAULT_JOBS:
            _, was_created = ScheduledJob.objects.get_or_create(
                name=item["name"],
                defaults={
                    "task": item["task"],
                    "cron": item["cron"],
                    "description": item.get("description", ""),
                    "enabled": item.get("enabled", True),
                },
            )
            created_jobs += 1 if was_created else 0
        # 已存在的任务也重算一次 next_run_at（save 里会算）
        for job in ScheduledJob.objects.all():
            job.save()
        registered = scheduler.sync_jobs()
        self.stdout.write(
            f"定时任务：新增 {created_jobs} 个，共 {ScheduledJob.objects.count()} 个"
            f"（可注册任务 {len(TASK_REGISTRY)} 种），已同步 {registered} 个到 celery beat"
        )

        self.stdout.write(self.style.SUCCESS("初始化完成"))
