from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Department(models.Model):
    """部门：实例归属的顶层组织单元，统计维度之一。"""

    name = models.CharField("部门名称", max_length=64, unique=True)
    code = models.CharField("部门编码", max_length=32, unique=True)
    manager = models.CharField("负责人", max_length=32, blank=True, default="")
    contact = models.CharField("联系方式", max_length=64, blank=True, default="")
    description = models.CharField("说明", max_length=255, blank=True, default="")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "部门"
        verbose_name_plural = "部门"
        ordering = ["code"]

    def __str__(self):
        return f"{self.name}({self.code})"


class Cluster(models.Model):
    """集群：一组提供同类服务的数据库实例，统计维度之一。"""

    class DBType(models.TextChoices):
        MYSQL = "mysql", "MySQL"
        POSTGRESQL = "postgresql", "PostgreSQL"
        REDIS = "redis", "Redis"
        MONGODB = "mongodb", "MongoDB"
        ORACLE = "oracle", "Oracle"
        SQLSERVER = "sqlserver", "SQL Server"
        OTHER = "other", "其他"

    class Environment(models.TextChoices):
        PROD = "prod", "生产"
        STAGING = "staging", "预发"
        TEST = "test", "测试"
        DEV = "dev", "开发"

    name = models.CharField("集群名称", max_length=64)
    code = models.CharField("集群编码", max_length=32, unique=True)
    department = models.ForeignKey(
        Department,
        verbose_name="所属部门",
        related_name="clusters",
        on_delete=models.PROTECT,
    )
    db_type = models.CharField(
        "数据库类型", max_length=16, choices=DBType.choices, default=DBType.MYSQL
    )
    environment = models.CharField(
        "环境", max_length=16, choices=Environment.choices, default=Environment.PROD
    )
    region = models.CharField("地域/机房", max_length=32, blank=True, default="")
    description = models.CharField("说明", max_length=255, blank=True, default="")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "集群"
        verbose_name_plural = "集群"
        ordering = ["department__code", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["department", "name"], name="uniq_cluster_name_per_dept"
            )
        ]

    def __str__(self):
        return f"{self.name}({self.code})"


class Instance(models.Model):
    """数据库实例：host:port 唯一，密码只存密文。"""

    class Role(models.TextChoices):
        PRIMARY = "primary", "主库"
        REPLICA = "replica", "从库"
        PROXY = "proxy", "代理"
        STANDALONE = "standalone", "单机"

    class Status(models.TextChoices):
        ONLINE = "online", "在线"
        OFFLINE = "offline", "离线"
        UNKNOWN = "unknown", "未知"

    name = models.CharField("实例名称", max_length=64)
    cluster = models.ForeignKey(
        Cluster,
        verbose_name="所属集群",
        related_name="instances",
        on_delete=models.CASCADE,
    )
    role = models.CharField("角色", max_length=16, choices=Role.choices, default=Role.PRIMARY)
    host = models.CharField("主机地址", max_length=128)
    port = models.PositiveIntegerField(
        "端口", validators=[MinValueValidator(1), MaxValueValidator(65535)]
    )
    username = models.CharField("账号", max_length=64, blank=True, default="")

    # 只存密文（fernet: 前缀），明文永远不落库
    password_enc = models.TextField("密码(密文)", blank=True, default="")
    password_updated_at = models.DateTimeField("密码更新时间", null=True, blank=True)

    status = models.CharField(
        "状态", max_length=16, choices=Status.choices, default=Status.UNKNOWN, db_index=True
    )
    version = models.CharField("版本", max_length=32, blank=True, default="")
    last_probe_at = models.DateTimeField("最后探测时间", null=True, blank=True)
    last_probe_ok = models.BooleanField("最后探测结果", null=True, blank=True)
    last_probe_latency_ms = models.FloatField("最后探测耗时(ms)", null=True, blank=True)
    description = models.CharField("说明", max_length=255, blank=True, default="")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "数据库实例"
        verbose_name_plural = "数据库实例"
        ordering = ["cluster__code", "name"]
        constraints = [
            models.UniqueConstraint(fields=["host", "port"], name="uniq_instance_host_port")
        ]
        indexes = [
            models.Index(fields=["cluster", "status"], name="inst_cluster_status_idx"),
        ]

    def __str__(self):
        return f"{self.name}@{self.host}:{self.port}"


class PasswordRotation(models.Model):
    """密码轮换审计：每次轮换的新密码同样以密文保存，可追溯历史。"""

    class Trigger(models.TextChoices):
        INIT = "init", "初始化"
        SCHEDULED = "scheduled", "定时轮换"
        MANUAL = "manual", "手动轮换"

    instance = models.ForeignKey(
        Instance,
        verbose_name="实例",
        related_name="password_rotations",
        on_delete=models.CASCADE,
    )
    password_enc = models.TextField("新密码(密文)")
    masked = models.CharField("脱敏展示", max_length=64, blank=True, default="")
    trigger = models.CharField(
        "触发方式", max_length=16, choices=Trigger.choices, default=Trigger.SCHEDULED
    )
    success = models.BooleanField("是否成功", default=True)
    message = models.CharField("备注", max_length=255, blank=True, default="")
    created_at = models.DateTimeField("轮换时间", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "密码轮换记录"
        verbose_name_plural = "密码轮换记录"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.instance.name} @ {self.created_at:%Y-%m-%d %H:%M}"
