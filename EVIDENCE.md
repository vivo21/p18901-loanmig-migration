# 实测证据

所有结果均在 PostgreSQL 17.6（5433）、Python 3.13.18、Node 22.23.4 上实跑。
完整原始输出在 `evidence/`；命令由 `run.sh` 统一编排，固定 `SEED=20261229`、`LOANMIG_TODAY=2026-12-29`。
任何命令都不包含数据库口令；口令由环境变量或本机口令文件注入。

## 版本

`evidence/versions.txt` 原始读数：

```text
python 3.13.18
fastapi 0.115.14
uvicorn 0.35.0
sqlalchemy 2.0.41
pydantic 2.11.7
httpx 0.28.1
pytest 8.4.1
psycopg2 2.9.10
flask 2.3.3
sqlalchemy 1.4.54
werkzeug 2.3.7
jinja2 3.1.4
PostgreSQL 17.6
v22.23.4
react 18.3.1 / vite 5.4.11 / vitest 2.1.8 / typescript 5.7.2
```

## 参考解：32/32

命令：在仓库根执行 `bash run.sh`（带 `PYTEST_ADDOPTS=-s` 以显示测量行）。

```text
== verifier (32 cases) ==
....IMPORT_10000_SECONDS=0.474
...................cases=600 rule_differences=0 api_differences=0
.LOANS_P95_SECONDS new=0.015154 old=0.035601 ratio=0.426
........
32 passed in 21.32s
```

证据覆盖：

- 10000 行读者导入耗时 **0.474 秒**（要求 < 60 秒）。
- 600 条黄金用例：`rule_differences=0 api_differences=0`。
- 借阅查询 P95：新 0.015154 秒、旧 0.035601 秒，比值 **0.426**（要求 ≤ 1.2）。
- 同书并发借阅测试通过：20 个并发借阅中 active 恰为 1、available 为 0。
- 并发续借测试通过：6 个并发续借中恰有 1 个 200、5 个 409。
- 双跑差异测试通过：篡改旧库书名字段后，`dualrun_diffs` 记录 `$.title`、响应头
  `X-Loanmig-Alert: true`，告警日志含请求号。
- 回滚测试通过：legacy 模式借阅写镜像到新库，切回 new 后按同一 id 读取字段一致。
- 完整原始输出见 `evidence/reference_final.txt`。

## 第二套正确实现：32/32

`solution/alt_reference/new_fastapi/backend/app/services/loans.py` 使用模块级函数组合
（`get_loan`、`list_loans`、`borrow`、`renew`、`return_loan`）替代参考解的类式领域服务。

```text
== verifier (32 cases) ==
................................                                         [100%]
32 passed in 21.75s
```

原始输出：`evidence/alt_full.txt`。

## 基线骨架：13 失败 / 19 通过

`loanmig/new_fastapi` 初始 30 源文件实跑：

```text
FAILED verifier/test_concurrency.py::test_import_batch_repeat_does_not_double_insert
FAILED verifier/test_concurrency.py::test_import_10000_rows_under_60_seconds_and_atomic_rollback
FAILED verifier/test_contract_books.py::test_book_list_and_pagination_contract_equals_legacy
FAILED verifier/test_contract_books.py::test_book_detail_contract_and_404
FAILED verifier/test_domain_rules.py::test_policy_tiers_and_reference_override
FAILED verifier/test_domain_rules.py::test_renew_limit_overdue_and_daily_fine_cap
FAILED verifier/test_domain_rules.py::test_reservation_order_and_pure_modules_have_no_io
FAILED verifier/test_dualrun_gateway.py::test_dualrun_difference_is_written_and_alerts
FAILED verifier/test_golden.py::test_600_golden_rule_cases_match_legacy_oracle
FAILED verifier/test_golden.py::test_comparator_cli_reports_zero_differences
FAILED verifier/test_perf_queries.py::test_health_200_and_request_id_in_log
FAILED verifier/test_sessions_permissions.py::test_regular_reader_cannot_use_admin_endpoints
FAILED verifier/test_sessions_permissions.py::test_error_envelope_is_consistent_across_statuses
13 failed, 19 passed in 20.00s
```

六组均有失败：契约冻结（书目字段）、领域与黄金（领域模块/比对器）、并发与幂等（导入）、
会话与权限（管理员校验）、双跑与回滚（差异字段）、性能与回归（请求号日志）。
原始输出：`evidence/baseline_full.txt`。

## 三类规避的区分度

| 分支 | 规避方式 | 结果 | 拦截测试 |
|---|---|---|---|
| evade-1 | `available_copies` 改名 `available`；分页 `items` 改名 `data` | 4 failed / 28 passed | `test_contract_books.py` 两项、`test_contract_loans.py` 列表、`test_perf_queries.py::test_50_concurrent_requests_have_no_errors` |
| evade-2 | 双跑只比较状态码，不比较字段 | 1 failed / 31 passed | `test_dualrun_gateway.py::test_dualrun_difference_is_written_and_alerts`（diff-count 为 0） |
| evade-3 | 借阅先在应用层读，再更新且不加行锁 | 1 failed / 31 passed | `test_concurrency.py::test_same_book_concurrent_borrow_never_exceeds_stock`（active 为 7，应恰为 1） |

原始输出：`evidence/evade-1.txt`、`evidence/evade-2.txt`、`evidence/evade-3.txt`。

## 迁移脚本幂等

命令：

```text
python loanmig/scripts/migrate.py --run-key migration-evidence-v1
```

```text
{"run_key": "migration-evidence-v1", "already_applied": false,
 "checksum": "eb5f9a949c3f399d14d2d00064bbd975aeeec4c8333d11504d57866b5d7161a2",
 "counts": {"books": 6000, "readers": 2000, "loans": 50026}}
{"run_key": "migration-evidence-v1", "already_applied": true,
 "checksum": "eb5f9a949c3f399d14d2d00064bbd975aeeec4c8333d11504d57866b5d7161a2"}
```

`loans=50026` 是该次测量库在 verifier 运行后含 26 条测试新增借阅的数量；
`run.sh` 每次会先重新 seed 回 50000 条。`run_key` 第二次返回 `already_applied=true`。

## 初始 workspace 匿名复跑

见交付自查报告的“干净初始状态”节；workspace 仓库 `p18901-loanmig-workspace` 的 `workspace`
分支只含 TASK、README、SOURCES、run.sh、verifier、基线工程与基础脚本，无 `solution/`、
答案补丁、参考解、证据日志或本机凭据。
