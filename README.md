# 数据库实例管理系统（DB Instance Manager）

一个用于管理企业内部数据库实例的 Django 后端服务：维护**部门 / 集群 / 实例**三类资源，支持实例账号密码的**加密存储与 12 小时自动轮换**、**每日按部门 × 集群统计实例数量**、**TCP 端口连通性探测**、**请求耗时统计**，并提供一个可手动调整执行时间的**定时任务管理页面**。

- 纯后端项目，无需前端构建；自带 Swagger 文档与一个原生 HTML 管理页
- 配置集中在 `config.ini`，改完重启即可，无需改代码
- 定时任务使用 **Celery + RabbitMQ + django-celery-beat**，页面改 cron 后即时生效
- 数据库默认 **MySQL 8**，也支持一键切回 SQLite

---

## 一、功能清单

| 需求 | 实现 |
|---|---|
| 实例 / 集群 / 部门模型 | `apps/inventory/models.py`，含实例状态、环境、角色、负责人等字段 |
| 三类资源增删改查 | DRF `ModelViewSet` + 统一 `BaseView`，支持过滤、搜索、排序、分页 |
| 探测实例 TCP 端口 | `GET/POST /api/instances/{id}/probe/`，另有批量探测与任意地址探测 `POST /api/probe/` |
| 维护实例账号密码 | 密码用 **Fernet 对称加密**入库，接口只返回掩码；管理员可查看明文 |
| 每 12 小时随机轮换密码 | Celery Beat 周期任务 `rotate_instance_passwords`，默认 `0 */12 * * *`，每次轮换写审计记录 |
| 每天 00:00 统计实例数量 | 周期任务 `collect_daily_stats`，按 部门 × 集群 维度 upsert 到 `DailyInstanceStat` |
| 请求耗时中间件 | `apps/core/middleware.py`，逐请求落库 `RequestLog`，另提供耗时统计接口 |
| 定时任务管理页面 | `/jobs/`，可改 cron、启停、立即执行、查看执行日志、查看 beat/worker 状态 |

## 二、技术栈

- Python 3.13 / Django 5.2 / Django REST Framework 3.15
- SimpleJWT（接口鉴权）+ Session（管理页面）
- Celery 5.7 + RabbitMQ（broker）+ django-celery-beat（数据库驱动的周期任务）
- MySQL 8（PyMySQL 驱动，Windows 无需编译 mysqlclient）
- drf-spectacular（OpenAPI 3 + Swagger UI）
- cryptography（Fernet 加密）

## 三、目录结构

```
xiangkejin/
├─ config.ini                     # 运行配置（数据库 / Celery / 业务参数）
├─ manage.py
├─ requirements.txt
├─ config/                        # 工程配置
│  ├─ settings.py                 # 读取 config.ini，环境变量优先
│  ├─ celery.py                   # Celery 应用
│  ├─ urls.py                     # 路由总表
│  └─ wsgi.py / asgi.py
├─ apps/
│  ├─ core/                       # 公共能力
│  │  ├─ views.py                 # BaseView（统一分页 + 只读开关）
│  │  ├─ pagination.py            # 10/20/50/100 多档位分页
│  │  ├─ crypto.py                # Fernet 加解密
│  │  ├─ middleware.py            # 请求耗时统计
│  │  ├─ exceptions.py            # 统一异常响应
│  │  └─ api.py                   # 登录、当前用户、探针、耗时统计
│  ├─ inventory/                  # 部门 / 集群 / 实例 / 密码轮换
│  ├─ stats/                      # 每日实例统计
│  └─ jobs/                       # 定时任务、执行日志、管理页面
├─ docs/API.md                    # 接口文档
└─ scripts/                       # 服务自检 + Windows 启动脚本
```

## 四、快速开始

### 1. 环境要求

- Python 3.11+
- MySQL 8（默认）或 SQLite
- RabbitMQ（默认 `127.0.0.1:5672`，guest/guest）

### 2. 建库

```sql
CREATE DATABASE dbinst CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
```

### 3. 安装依赖

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

### 4. 修改 `config.ini`

最少改 `[database]` 的 `password`；如果 RabbitMQ 不在本机或改了账号，改 `[celery] broker_url`。
完整配置项见本文第五节。

### 5. 初始化并启动

```bash
python manage.py migrate
python manage.py seed_demo          # 演示数据 + 默认账号 + 默认定时任务
python manage.py runserver 127.0.0.1:8000
```

另开两个终端（Windows 下 worker 必须用 `-P solo`）：

```bash
celery -A config worker -l info -P solo
celery -A config beat -l info
```

> beat 的调度器类在 `settings.CELERY_BEAT_SCHEDULER` 中指定，**不要**在命令里加 `-S django`，否则会覆盖成默认调度器，页面上的 beat 心跳会显示离线。

Windows 也可以直接双击：

```
scripts\start_celery.bat     # 一次拉起 worker + beat
scripts\start_worker.bat     # 只起 worker
scripts\start_beat.bat       # 只起 beat
```

### 6. 访问

| 地址 | 说明 |
|---|---|
| http://127.0.0.1:8000/api/docs/ | Swagger 接口文档 |
| http://127.0.0.1:8000/jobs/ | 定时任务管理页面 |
| http://127.0.0.1:8000/admin/ | Django Admin |
| http://127.0.0.1:8000/healthz | 存活探针（不查库） |
| http://127.0.0.1:8000/readyz | 就绪探针（查库） |

默认账号：

| 账号 | 密码 | 权限 |
|---|---|---|
| `admin` | `admin123` | 超级管理员，可查看实例明文密码、手动轮换 |
| `viewer` | `viewer123` | 只读账号 |

## 五、配置说明（config.ini）

配置优先级：**环境变量 > config.ini > 代码默认值**。也可以用 `CONFIG_FILE` 指定另一个 ini 文件。

| 段 | 键 | 默认值 | 说明 |
|---|---|---|---|
| django | `secret_key` | dev 值 | Django SECRET_KEY，生产必须改 |
| django | `debug` | `true` | 生产设 false |
| django | `allowed_hosts` | `*` | 逗号分隔 |
| django | `language` / `time_zone` | `zh-hans` / `Asia/Shanghai` | 语言与业务时区 |
| django | `log_level` | `INFO` | 控制台日志级别 |
| database | `engine` | `django.db.backends.mysql` | 改成 `django.db.backends.sqlite3` 即用 SQLite |
| database | `name` / `user` / `password` | `dbinst` / `root` / - | 连接信息 |
| database | `host` / `port` | `127.0.0.1` / `3306` | |
| database | `conn_max_age` | `60` | 连接复用秒数，0 为不复用 |
| celery | `broker_url` | `amqp://guest:guest@127.0.0.1:5672//` | RabbitMQ 地址 |
| celery | `result_backend` | `rpc://` | 结果后端（业务结果在 JobRunLog） |
| celery | `always_eager` | `false` | true 时任务在 Web 进程内同步执行，便于无 worker 演示 |
| celery | `task_time_limit` | `1800` | 单任务硬超时（秒） |
| celery | `worker_ping_timeout` | `0.6` | 状态接口探活 worker 的超时 |
| security | `password_encryption_key` | 空 | Fernet key，留空则由 secret_key 派生 |
| security | `cors_allowed_origins` | 空 | debug=false 时生效 |
| app | `instance_password_length` | `20` | 轮换密码长度 |
| app | `tcp_probe_timeout` | `3` | 端口探测超时（秒） |
| app | `request_log_enabled` | `true` | 是否记录请求耗时 |
| app | `request_log_min_ms` | `0` | 只记录超过该耗时的请求，0 为全部 |
| app | `request_log_slow_ms` | `1000` | 超过该耗时额外打 warning 日志 |

常用环境变量覆盖（不写 config.ini 也能启动）：

```bash
set DB_PASSWORD=xxx
set CELERY_BROKER_URL=amqp://user:pass@10.0.0.9:5672//
set DJANGO_DEBUG=0
python manage.py runserver
```

## 六、接口一览

完整字段、参数与响应示例见 [docs/API.md](docs/API.md)，或直接打开 `/api/docs/`。

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/auth/login/` | 登录，返回 access / refresh |
| GET | `/api/auth/me/` | 当前用户 |
| GET/POST/PUT/PATCH/DELETE | `/api/departments/` | 部门 CRUD |
| GET | `/api/departments/options/` | 部门下拉选项 |
| GET/POST/PUT/PATCH/DELETE | `/api/clusters/` | 集群 CRUD |
| GET | `/api/clusters/options/` | 集群下拉选项 |
| GET/POST/PUT/PATCH/DELETE | `/api/instances/` | 实例 CRUD（密码只写不读） |
| GET | `/api/instances/options/` | 实例下拉选项 |
| GET/POST | `/api/instances/{id}/probe/` | 探测该实例 TCP 端口 |
| POST | `/api/instances/probe_all/` | 批量探测所有实例 |
| POST | `/api/instances/{id}/reveal_password/` | 查看明文密码（仅管理员） |
| POST | `/api/instances/{id}/rotate_password/` | 手动轮换密码 |
| GET | `/api/instances/{id}/rotations/` | 该实例的轮换历史 |
| POST | `/api/probe/` | 探测任意 `host:port` |
| GET | `/api/password-rotations/` | 轮换审计列表 |
| GET | `/api/daily-stats/` | 每日统计查询（按日期 / 部门 / 集群过滤） |
| POST | `/api/daily-stats/recalc/` | 手动重算某天统计 |
| GET/POST/PUT/PATCH/DELETE | `/api/jobs/` | 定时任务 CRUD |
| POST | `/api/jobs/{id}/run/` | 立即执行（`?async=1` 走 RabbitMQ 异步） |
| POST | `/api/jobs/{id}/toggle/` | 启用 / 停用 |
| GET | `/api/jobs/{id}/logs/` | 执行日志 |
| GET | `/api/jobs/task-types/` | 可选任务类型 |
| GET | `/api/jobs/scheduler-status/` | beat / worker 在线状态 |
| POST | `/api/jobs/sync/` | 手动同步任务到 beat |
| GET | `/api/job-logs/` | 全部执行日志 |
| GET | `/api/request-logs/` | 请求耗时明细 |
| GET | `/api/request-logs/stats/?hours=24&top=10` | 耗时统计（平均 / P95 / 最慢接口） |

分页统一为 `?page=1&page_size=20`，`page_size` 支持 **10 / 20 / 50 / 100**，传其他值会就近收敛。

## 七、关键设计

**密码加密与轮换**
密码用 Fernet 加密后存 `Instance.password_encrypted`，任何列表 / 详情接口都不会返回明文，只返回 `password_masked`。轮换时生成随机密码 → 加密入库 → 写 `PasswordRotation` 审计（含触发方式、结果、耗时），并同步更新 `last_rotated_at`。查看明文与手动轮换仅管理员可用。

**每日统计**
`collect_daily_stats` 按「部门 × 集群」聚合实例总数 / 在线数 / 离线数 / 各环境数量，用 `update_or_create` 写入 `DailyInstanceStat`，同一天重复执行是幂等的。默认统计前一天，也可以指定日期手动重算。

**请求耗时中间件**
在中间件链靠前位置记录 `time.perf_counter()`，响应返回后异步写 `RequestLog`（方法、路径、状态码、耗时、用户、IP）。静态资源、健康探针、文档路径被排除，避免噪音。超过 `request_log_slow_ms` 的请求额外打 warning。

**定时任务**
数据库 `ScheduledJob` 是唯一事实来源；保存 / 启停 / 删除时同步到 `django-celery-beat` 的 `PeriodicTask`，并调用 `PeriodicTasks.update_changed()` 通知 beat 立即重载。beat 只负责「到点投递」，worker 消费 RabbitMQ 执行，执行结果写 `JobRunLog`。因此 Web 可以多副本，beat 与 worker 各自按需扩容（beat 必须单实例）。

**TCP 探测**
`socket.create_connection` 带超时，返回 `ok / latency_ms / error`，并顺带刷新实例的 `status`、`last_checked_at`。支持单个、批量、任意地址三种用法。

## 八、自测

```bash
python scripts/check_services.py      # 检查 MySQL / RabbitMQ 连通性
python manage.py check                # Django 配置检查
python manage.py sync_beat            # 查看任务与下次执行时间
```

`seed_demo` 可重复执行（幂等），不会重复插入演示数据。

## 九、常见问题

| 现象 | 处理 |
|---|---|
| `Access denied for user 'root'@'localhost'` | 改 `config.ini` 的 `[database] password`，或用 `DB_PASSWORD` 环境变量覆盖 |
| `Host '127.0.0.1' is not allowed` | MySQL 的 `my.ini` 不要开 `skip-name-resolve`，否则 `127.0.0.1` 不匹配 `root@localhost` |
| worker 启动报 `billiard` / 进程池错误 | Windows 不支持 prefork，必须加 `-P solo` |
| 页面显示「beat 在线，worker 缺失」 | 任务只投递不执行，启动 worker 即可；积压消息在 RabbitMQ 队列 `celery` 中 |
| 页面显示「未检测到 beat / worker」 | 分别启动 beat 与 worker；beat 命令不要加 `-S django` |
| 定时任务到点没执行 | 确认 beat 只有一个实例、系统时区为 `Asia/Shanghai`，并检查 `JobRunLog` 里的失败堆栈 |
| 改了 cron 但没生效 | 页面保存时会自动同步；直接改库后执行 `python manage.py sync_beat` |

## 十、License

MIT
