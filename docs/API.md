# 接口文档

- Base URL：`http://127.0.0.1:8000`
- 在线调试：`/api/docs/`（Swagger UI），OpenAPI 描述：`/api/schema/`
- 除登录、探针外，所有接口都需要请求头：

```
Authorization: Bearer <access_token>
```

## 0. 通用约定

**分页**（所有列表接口）

| 参数 | 说明 |
|---|---|
| `page` | 页码，从 1 开始 |
| `page_size` | 每页条数，仅支持 `10 / 20 / 50 / 100`；传其他值会就近收敛（`7→10`、`200→100`） |

响应：

```json
{
  "count": 36,
  "next": "http://127.0.0.1:8000/api/instances/?page=2&page_size=20",
  "previous": null,
  "page": 1,
  "page_size": 20,
  "page_size_options": [10, 20, 50, 100],
  "total_pages": 2,
  "results": []
}
```

**错误响应**统一为：

```json
{
  "detail": "host: 该字段是必填项。",
  "errors": {"host": ["该字段是必填项。"]}
}
```

**时间格式**：`YYYY-MM-DD HH:MM:SS`（业务时区 `Asia/Shanghai`）。

---

## 1. 认证

### POST /api/auth/login/

请求：

```json
{"username": "admin", "password": "admin123"}
```

响应 `200`：

```json
{
  "access": "eyJhbGciOi...",
  "refresh": "eyJhbGciOi..."
}
```

access 有效期 12 小时，refresh 7 天。

### GET /api/auth/me/

```json
{
  "id": 1,
  "username": "admin",
  "email": "",
  "is_staff": true,
  "is_superuser": true,
  "last_login": "2026-12-02 13:20:00"
}
```

---

## 2. 部门

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/departments/` | 列表，支持 `search`、`ordering` |
| POST | `/api/departments/` | 新建（需 staff） |
| GET/PUT/PATCH | `/api/departments/{id}/` | 详情 / 修改 |
| DELETE | `/api/departments/{id}/` | 删除（有集群引用时返回 400） |
| GET | `/api/departments/options/` | 下拉选项 `[{id, name, code}]` |

请求体：

```json
{
  "name": "技术中心",
  "code": "TECH",
  "manager": "张伟",
  "contact": "zhangwei@example.com",
  "description": ""
}
```

响应：

```json
{
  "id": 1,
  "name": "技术中心",
  "code": "TECH",
  "manager": "张伟",
  "contact": "zhangwei@example.com",
  "description": "",
  "cluster_count": 2,
  "instance_count": 3,
  "created_at": "2026-12-02 13:13:41",
  "updated_at": "2026-12-02 13:13:41"
}
```

## 3. 集群

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/clusters/` | 支持 `department`、`db_type`、`environment` 过滤 |
| POST | `/api/clusters/` | 新建 |
| GET/PUT/PATCH/DELETE | `/api/clusters/{id}/` | 详情 / 修改 / 删除 |
| GET | `/api/clusters/options/` | 下拉选项，支持 `?department=1` |

请求体：

```json
{
  "name": "核心交易库",
  "code": "core-trade",
  "department": 1,
  "db_type": "mysql",
  "environment": "prod",
  "region": "北京-A 机房",
  "description": ""
}
```

`db_type`：`mysql / postgresql / redis / mongodb / oracle / sqlserver / other`
`environment`：`prod / staging / test / dev`

响应：

```json
{
  "id": 1,
  "name": "核心交易库",
  "code": "core-trade",
  "department": 1,
  "department_name": "技术中心",
  "department_code": "TECH",
  "db_type": "mysql",
  "db_type_display": "MySQL",
  "environment": "prod",
  "environment_display": "生产",
  "region": "北京-A 机房",
  "description": "",
  "instance_count": 2,
  "created_at": "2026-12-02 13:13:41",
  "updated_at": "2026-12-02 13:13:41"
}
```

## 4. 实例

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/instances/` | 支持 `cluster`、`role`、`status` 过滤，`search=name/host` |
| POST | `/api/instances/` | 新建；可传 `password` 设置初始密码 |
| GET/PUT/PATCH/DELETE | `/api/instances/{id}/` | 详情 / 修改 / 删除 |
| GET | `/api/instances/options/` | 下拉选项，支持 `?cluster=1` |
| GET/POST | `/api/instances/{id}/probe/` | 探测该实例端口 |
| POST | `/api/instances/probe_all/` | 批量探测所有实例 |
| POST | `/api/instances/{id}/reveal_password/` | 查看明文密码（仅管理员） |
| POST | `/api/instances/{id}/rotate_password/` | 手动轮换密码 |
| GET | `/api/instances/{id}/rotations/` | 轮换历史（最近 50 条） |

请求体：

```json
{
  "name": "core-trade-master",
  "cluster": 1,
  "role": "primary",
  "host": "10.0.0.11",
  "port": 3306,
  "username": "app_user",
  "password": "Init@123456",
  "version": "8.0.36",
  "description": "核心交易主库"
}
```

- `password` 只写不读；不传时由系统生成随机密码
- 响应里的 `password_masked` 形如 `K8****************Wc`
- 新建时若传了 `password`，会在 `initial_password` 中回显一次，方便初始化脚本取用

响应：

```json
{
  "id": 1,
  "name": "core-trade-master",
  "cluster": 1,
  "cluster_name": "核心交易库",
  "cluster_code": "core-trade",
  "department_name": "技术中心",
  "department_code": "TECH",
  "role": "primary",
  "role_display": "主库",
  "host": "10.0.0.11",
  "port": 3306,
  "username": "app_user",
  "password_masked": "K8****************Wc",
  "initial_password": null,
  "password_updated_at": "2026-12-02 13:13:41",
  "status": "online",
  "status_display": "在线",
  "version": "8.0.36",
  "last_probe_at": "2026-12-02 13:15:02",
  "last_probe_ok": true,
  "last_probe_latency_ms": 3.42,
  "description": "核心交易主库",
  "created_at": "2026-12-02 13:13:41",
  "updated_at": "2026-12-02 13:13:41"
}
```

### 探测实例

`GET/POST /api/instances/{id}/probe/`，可选 `?timeout=3`。

```json
{
  "ok": true,
  "host": "10.0.0.11",
  "port": 3306,
  "latency_ms": 3.42,
  "error": "",
  "checked_at": "2026-12-02 13:15:02",
  "instance_status": "online"
}
```

探测结果会同步刷新实例的 `status`、`last_probe_at`、`last_probe_ok`、`last_probe_latency_ms`。

### 查看 / 轮换密码

`POST /api/instances/{id}/reveal_password/`（仅管理员）：

```json
{"password": "K8x2...Wc", "updated_at": "2026-12-02 13:13:41"}
```

`POST /api/instances/{id}/rotate_password/`：

```json
{
  "id": 12,
  "masked": "Qm****************9a",
  "success": true,
  "message": "密码已轮换",
  "trigger": "manual",
  "trigger_display": "手动触发",
  "duration_ms": 1.8,
  "created_at": "2026-12-02 13:16:16"
}
```

## 5. 任意地址探测

`POST /api/probe/`

```json
{"host": "127.0.0.1", "port": 6379, "timeout": 2}
```

```json
{"ok": true, "host": "127.0.0.1", "port": 6379, "latency_ms": 1.1, "error": ""}
```

`port` 范围 1–65535，`timeout` 省略时取 `config.ini` 的 `tcp_probe_timeout`。

## 6. 密码轮换审计

`GET /api/password-rotations/`

支持 `instance`、`success`、`trigger` 过滤，`trigger` 取值：`scheduled / manual / init`。

```json
{
  "id": 12,
  "instance": 1,
  "instance_name": "core-trade-master",
  "trigger": "scheduled",
  "trigger_display": "定时触发",
  "success": true,
  "message": "密码已轮换",
  "masked": "Qm****************9a",
  "duration_ms": 1.8,
  "created_at": "2026-12-02 00:00:01"
}
```

## 7. 每日统计

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/daily-stats/` | 支持 `stat_date`、`department`、`cluster` 过滤 |
| POST | `/api/daily-stats/recalc/` | 手动重算，body 可传 `{"stat_date": "2026-12-01"}`，不传则统计昨天 |

```json
{
  "id": 3,
  "stat_date": "2026-12-01",
  "department": 1,
  "department_name": "技术中心",
  "department_code": "TECH",
  "cluster": 1,
  "cluster_name": "核心交易库",
  "cluster_code": "core-trade",
  "total": 2,
  "online": 2,
  "offline": 0,
  "unknown": 0,
  "created_at": "2026-12-02 00:00:00",
  "updated_at": "2026-12-02 00:00:00"
}
```

`recalc` 响应：

```json
{
  "stat_date": "2026-12-01",
  "clusters": 5,
  "total_instances": 7,
  "online": 0,
  "offline": 0,
  "unknown": 7
}
```

## 8. 定时任务

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/jobs/` | 列表，支持 `enabled`、`task` 过滤 |
| POST | `/api/jobs/` | 新建；保存即同步到 celery beat |
| PUT/PATCH | `/api/jobs/{id}/` | 修改 cron / 名称 / 启停 |
| DELETE | `/api/jobs/{id}/` | 删除，同时清理 beat 计划 |
| POST | `/api/jobs/{id}/run/` | 立即执行；`?async=1` 投递到 RabbitMQ |
| POST | `/api/jobs/{id}/toggle/` | 启用 / 停用 |
| GET | `/api/jobs/{id}/logs/` | 最近执行日志，`?limit=20` |
| GET | `/api/jobs/task-types/` | 可选任务类型与默认 cron |
| GET | `/api/jobs/scheduler-status/` | beat / worker 在线状态 |
| POST | `/api/jobs/sync/` | 手动把数据库任务同步到 beat |
| GET | `/api/job-logs/` | 全部执行日志，支持 `job/status/trigger/task` 过滤 |

请求体：

```json
{
  "name": "每日实例统计（00:00）",
  "task": "collect_daily_stats",
  "cron": "0 0 * * *",
  "enabled": true,
  "description": "每天 00:00 统计前一天的实例数量"
}
```

`cron` 为 5 段式：分 时 日 月 周；`task` 必须是 `task-types` 返回的类型之一。

响应：

```json
{
  "id": 2,
  "name": "每日实例统计（00:00）",
  "task": "collect_daily_stats",
  "task_label": "每日实例统计",
  "task_description": "按部门和集群维度统计实例数量，写入每日统计表",
  "cron": "0 0 * * *",
  "enabled": true,
  "description": "每天 00:00 统计前一天的实例数量",
  "last_run_at": "2026-12-02 00:00:02",
  "next_run_at": "2026-12-03 00:00:00",
  "created_at": "2026-12-02 13:13:41",
  "updated_at": "2026-12-02 13:13:41"
}
```

立即执行（同步）：

```json
{
  "id": 8,
  "job": 4,
  "job_name": "实例密码轮换（12 小时）",
  "task": "rotate_instance_passwords",
  "status": "success",
  "status_display": "成功",
  "trigger": "manual",
  "trigger_display": "手动触发",
  "started_at": "2026-12-02 13:16:16",
  "finished_at": "2026-12-02 13:16:17",
  "duration_ms": 617.45,
  "output": "轮换实例 7 个：成功 7，失败 0",
  "traceback": ""
}
```

立即执行（异步 `?async=1`，HTTP 202）：

```json
{
  "queued": true,
  "task_id": "2fca208b-0b92-4fd0-a552-f37990ad6450",
  "job": 4,
  "job_name": "实例密码轮换（12 小时）",
  "message": "已投递到 RabbitMQ，稍后可在任务日志中查看结果"
}
```

调度状态：

```json
{
  "running": true,
  "beat_running": true,
  "beat_at": "2026-12-02T05:20:10.123456+00:00",
  "age_seconds": 2.4,
  "workers": ["celery@BF-202606061409"],
  "worker_count": 1,
  "broker": "amqp://***@127.0.0.1:5672//",
  "registered_jobs": 2,
  "hint": "celery beat 与 1 个 worker 均在线"
}
```

`running` 表示「beat 与至少一个 worker 都在线」，即定时任务链路完整。

## 9. 请求耗时监控

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/request-logs/` | 明细，支持 `method`、`status_code`、`path` 过滤 |
| GET | `/api/request-logs/stats/?hours=24&top=10` | 汇总：总量 / 平均 / P95 / 最慢接口 / 状态码分布 |

明细：

```json
{
  "id": 21,
  "method": "GET",
  "path": "/api/instances/",
  "query": "page_size=20",
  "status_code": 200,
  "duration_ms": 132.5,
  "username": "admin",
  "client_ip": "127.0.0.1",
  "created_at": "2026-12-02 13:15:02"
}
```

汇总：

```json
{
  "window_hours": 24,
  "total_requests": 21,
  "avg_ms": 133.54,
  "p95_ms": 320.11,
  "max_ms": 676.42,
  "status_breakdown": [{"status_code": 200, "count": 16}],
  "slowest_paths": [
    {"path": "/api/jobs/scheduler-status/", "count": 3, "avg_ms": 239.54, "max_ms": 676.42}
  ]
}
```

## 10. 探针与文档

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/healthz` | 存活探针，不查库，返回 `{"status": "ok"}` |
| GET | `/readyz` | 就绪探针，执行 `SELECT 1`；数据库不可用返回 503 |
| GET | `/api/schema/` | OpenAPI 3 描述 |
| GET | `/api/docs/` | Swagger UI |

探针不鉴权，也不计入请求耗时统计。
