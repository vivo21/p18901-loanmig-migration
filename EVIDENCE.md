# 实测证据

所有结果均在 PostgreSQL 17.6（5433）、Python 3.13.18、Node 22.23.4 上实跑。
完整原始输出在 `evidence/`；命令由 `run.sh` 统一编排，固定 `SEED=20261229`、`LOANMIG_TODAY=2026-12-29`。
任何命令都不包含数据库口令；口令由环境变量或本机口令文件注入。

## 1. 版本与离线 wheelhouse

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

离线 wheelhouse：`wheelhouse/` 含 **31 个 wheel、12,248,737 字节**，覆盖三个 requirements 文件。
SQLAlchemy 1.4.54 的 `cp313` wheel 由本机缓存/本地构建得到，其余由 PyPI 下载。
实测命令与输出：

```text
python3.13 loanmig/scripts/install_offline.py
...
Successfully installed SQLAlchemy-2.0.41 ... fastapi-0.115.14 ... pytest-8.4.1 ...
offline environments ready
```

- 期望：`--no-index --find-links wheelhouse` 能在两个全新 venv 中安装并导入锁定版本。
- 实际：legacy `2.3.3 / 1.4.54 / 3.1.4 / 2.9.10`；new `0.115.14 / 2.0.41 / 2.11.7 / 0.28.1 / 8.4.1`，退出码 0。
- 空环境 `--no-index` 复现修复前失败：`ERROR: No matching distribution found for fastapi==0.115.14`（`evidence/regression_offline_before.txt`）；带 wheelhouse 后成功（`evidence/regression_offline_after.txt`）。
- 脚本实现：`loanmig/scripts/install_offline.py:20-36` 创建 `.venv-legacy` 与 `.venv-new`，并只从 `wheelhouse/` 安装。

## 2. 参考解：32/32（修复后）

命令：在参考解干净克隆执行 `bash run.sh`（`PYTEST_ADDOPTS=-s`）。

```text
== verifier (32 cases) ==
....IMPORT_10000_SECONDS=0.520
...................cases=600 rule_differences=0 api_differences=0
.LOANS_P95_SECONDS new=0.019827 old=0.034062 ratio=0.582
........
32 passed in 25.34s
```

期望：32 项通过、600 条黄金差异 0、导入 <60s、P95 ≤ 1.2×旧、前端按 JSON reporter 校验四个覆盖关键词。
实际：`32 passed`；`rule_differences=0 api_differences=0`；导入 0.520s；P95 比值 0.582（参考解克隆 `clone_ref_final3`，使用与当前相同的 verifier 与参考代码）。
原始输出：`evidence/after_fix_reference.txt`（历史 0.474s/0.426 记录在 `evidence/reference_final.txt`）。

关键源码行号（review 分支，路径均为 `solution/reference/new_fastapi/backend/app/`）：

- `domain/policies.py:58` `policy_for`；`domain/fines.py:6` `fine_cents`；`domain/reservations.py` 预约排序。
- `services/loans.py:92` 读者 advisory lock；`:93` 图书 `for_update=True`；`:169` 归还按书 advisory lock；`:177` 借阅行锁；`:195` 预约晋升行锁。
- `services/imports.py:94` 单事务 commit；`dualrun/gateway.py:36` 全字段差异递归函数。
- GitHub 行号链接：https://github.com/vivo21/p18901-loanmig-migration/blob/review-p18901/solution/reference/new_fastapi/backend/app/services/loans.py#L92

## 3. 第二套正确实现：32/32（修复后）

`solution/alt_reference/new_fastapi/backend/app/services/loans.py` 使用模块级函数
`get_loan`、`list_loans`、`borrow`、`renew`、`return_loan` 替代参考解的类式服务。

```text
== verifier (32 cases) ==
....IMPORT_10000_SECONDS=0.484
...................cases=600 rule_differences=0 api_differences=0
.LOANS_P95_SECONDS new=0.017915 old=0.049105 ratio=0.365
........
32 passed in 24.88s
```

原始输出：`evidence/after_fix_alt.txt`（历史记录 `evidence/alt_full.txt`）。

## 4. 基线骨架：13–15 失败 / 17–19 通过（并发调度波动）

竞标内部冲突（首轮审查 medium）：`bid-original.json` 的 `proposal_text` §五.1 原文是：

> “1. 基线：新工程未修时跑 verifier/run.sh，期望契约 2/6、领域与黄金 1/6、并发 1/5、会话 1/5、双跑 0/4、性能回归 2/6 失败。”

同一 bid 的 `scope_details.evidence` 原文是：

> “基线六组失败并附版本行；参考解 32 例全过并附黄金零差异、并发借阅、导入耗时与 P95 比值；三类规避落行号；第二实现同过且逐字段一致；sha256 自检。”

`TASK.md` §11 也要求基线在六个分组均有失败。因此本条按**六组均有失败**执行：
§五.1 的“双跑 0/4”与 scope/TASK 的“六组均有失败”直接冲突，本轮不改审查报告，按 scope 证据和 TASK 取“六组失败”。
`§五.1` 的具体 7 项分布不再作为唯一目标；实际分布如下。

当前 30 源文件基线在安装修复后 verifier 上连续三次（`evidence/after_fix_baseline_run1..3.txt`）：

```text
run1: 14 failed, 18 passed in 21.45s
run2: 14 failed, 18 passed in 21.23s
run3: 15 failed, 17 passed in 22.66s
```

历史干净克隆还出现过 `13 failed, 19 passed in 20.16s`（`evidence/clean_clone_workspace_v2` 对应的历史记录为 `evidence/baseline_full.txt` 与任务日志）；独立审查两次为 `14 failed, 18 passed`。
基线无行锁，导致 `test_same_book_concurrent_borrow_never_exceeds_stock` 与
`test_concurrent_renew_increments_only_once` 随调度偶发失败，故记为 **13–15 failed / 17–19 passed**。
三次实测的分组失败分布：

| 分组 | 失败数/总数 | 说明 |
|---|---:|---|
| 契约冻结 | 2/6 | 书目字段 `available` 与旧契约不一致 |
| 领域与黄金 | 5/6 | 缺 `app.domain`；比对器 import 失败 |
| 并发与幂等 | 2–4/5 | 导入两项必失败；无锁 stock/renew 用例波动 |
| 会话与权限 | 2/5 | `require_admin` 空实现、错误路径管理端断言 |
| 双跑与回滚 | 1/4 | 差异只比状态，diff-count=0 |
| 性能与回归 | 1/6 | 基线没有请求号日志 |

六组在所有运行中均有失败。原始日志：`evidence/after_fix_baseline_run1.txt`、`run2.txt`、`run3.txt`；
历史记录：`evidence/baseline_full.txt`。README/selfcheck 已同步为范围口径，不再写“固定 13F/19P”。

## 5. 三类规避的区分度（含 file:line 与分支 diff）

| 分支 | 规避方式（file:line） | 结果 | 拦截测试 | diff |
|---|---|---|---|---|
| evade-1 | `solution/evade-1/new_fastapi/backend/app/serializers.py:29` 将 `available_copies` 改 `available`；`pagination.py:11` 将 `items` 改 `data` | 4 failed / 28 passed | `test_contract_books.py` 两项、`test_contract_loans.py` 列表、`test_perf_queries.py::test_50_concurrent_requests_have_no_errors` | https://github.com/vivo21/p18901-loanmig-migration/compare/review-p18901...evade-1 |
| evade-2 | `solution/evade-2/new_fastapi/backend/app/dualrun/gateway.py:38` `differences()` 直接 `return []`，只比状态码 | 1 failed / 31 passed | `test_dualrun_gateway.py::test_dualrun_difference_is_written_and_alerts`（diff-count=0） | https://github.com/vivo21/p18901-loanmig-migration/compare/review-p18901...evade-2 |
| evade-3 | `solution/evade-3/new_fastapi/backend/app/services/loans.py:93` 先读 `book` 不加锁；`:104` `time.sleep(0.15)` 后再更新 | 1 failed / 31 passed | `test_concurrency.py::test_same_book_concurrent_borrow_never_exceeds_stock`（本轮 active=17，此前 6/7；应恰为 1） | https://github.com/vivo21/p18901-loanmig-migration/compare/review-p18901...evade-3 |

原始输出：`evidence/after_fix_evade-1.txt`、`after_fix_evade-2.txt`、`after_fix_evade-3.txt`。
（历史记录 `evidence/evade-*.txt` 保留。）

## 6. 审查缺陷回归：修复前失败 → 修复后通过

| 缺陷 | 旧 verifier/旧状态（修复前） | 新 verifier/新状态（修复后） | 原始日志 |
|---|---|---|---|
| 前端硬编码 `"2 passed"` 误杀 3 测试实现 | 在 3 个测试的参考克隆上运行旧 `test_frontend_regression.py`：`1 failed`，`AssertionError: assert '2 passed'`；`npm test` 本身 `3 passed` | 新文件只断言退出码 0 并用 JSON reporter 校验“标题/书目/借阅记录/登录表单”：`1 passed, 2 deselected`；`npm test` 3 passed | `evidence/regression_frontend_before.txt`、`regression_frontend_after.txt`、`regression_frontend3_npm.txt` |
| `/health`、`X-Request-ID`、日志文本过度固定 | JSON 日志/最小 health 变体：旧测试 `KeyError: 'service'`，`1 failed` | 同一变体：新测试 `1 passed`；只要求 `status/request_id`、回显 header、日志含请求号与 `/health` | `evidence/regression_health_before.txt`、`regression_health_after.txt` |
| 双跑差异条目/列名写死为 `$.title` | `field` 形状差异变体：旧测试 `KeyError: 'path'`，`1 failed` | 同一变体：新测试 `1 passed`；JSONPath/field/RFC6902 风格可识别 title | `evidence/regression_diff_before.txt`、`regression_diff_after.txt` |
| 纯函数用源码文本正则 | 合成纯模块含 `no SQLAlchemy IO` 注释与 `requests_count` 函数：旧 `\b(sqlalchemy...)\b` 命中，拒绝 | 新 AST 校验：`old_regex_rejected True`，`new_ast_passed True` | `evidence/regression_pure.txt` |
| 基线精确数字不可复现 | 独立审查两次 `14 failed / 18 passed`；交付历史一次 `13/19` | 本轮连续三次 `14/18`、`14/18`、`15/17`；范围 `13–15F/17–19P`，并发组 2–4/5 | `evidence/after_fix_baseline_run1..3.txt` |
| 离线 wheelhouse 未交付 | `wheelhouse/` 无 wheel；空环境 `pip install --no-index` 失败 `No matching distribution found for fastapi==0.115.14` | 31 wheel（12,248,737 字节）；`install_offline.py` 在全新 venv 安装退出 0，导入锁定版本 | `evidence/regression_offline_before.txt`、`regression_offline_after.txt` |
| 竞标 §五.1 与 scope/TASK 冲突未披露 | 旧 selfcheck 仅写六组失败，无冲突原文 | 本文件 §4 抄录两段原文并说明以六组失败为准；README/selfcheck 同步 | 本文件 §4 |
| 两份 TASK 用“参考位置/规则位置”不一致 | `TASK.md` 旧为“参考位置”；workspace 为“规则位置” | 两份均为“规则位置”；新增题包版/做题版差异说明 | `TASK.md:85` 与 `workspace TASK.md:80`；两份 §5 规则段 |
| 规避/EVIDENCE 无 file:line | 旧 EVIDENCE 仅有文件路径 | 本文件 §5 列 `serializers.py:29`、`pagination.py:11`、`gateway.py:38`、`loans.py:93,104`，并附分支 diff | 本文件 §5；三份分支 `solution/evade-*/` |

补充：`verifier/test_frontend_regression.py` 现在用 `tempfile` 生成 Vitest JSON 报告，不读取或修改候选测试数量；
`test_perf_queries.py` 的健康断言只依赖 `TASK.md` 新增的最小契约；
`test_dualrun_gateway.py` 对差异条目接受 `path/field/name/pointer` 与 `legacy/new/value`；
`test_domain_rules.py` 使用 AST 检查 import/调用，不使用源码单词扫描。

## 7. 迁移脚本幂等

命令：`python loanmig/scripts/migrate.py --run-key migration-evidence-v1`

```text
{"run_key": "migration-evidence-v1", "already_applied": false,
 "checksum": "eb5f9a949c3f399d14d2d00064bbd975aeeec4c8333d11504d57866b5d7161a2",
 "counts": {"books": 6000, "readers": 2000, "loans": 50026}}
{"run_key": "migration-evidence-v1", "already_applied": true,
 "checksum": "eb5f9a949c3f399d14d2d00064bbd975aeeec4c8333d11504d57866b5d7161a2"}
```

`loans=50026` 是测量库在 verifier 运行后含测试新增借阅的数量；`run.sh` 每次重新 seed 回 50000。
`run_key` 第二次返回 `already_applied=true`。

## 8. 初始 workspace 与可访问性

- 当前 workspace 仓库的 `workspace` 分支只含 TASK、README、SOURCES、run.sh、verifier、基线工程、
  `wheelhouse/` 与基础脚本；无 `solution/`、`fix.patch`、参考解、evidence/ 或本机凭据。
- 扫描关键词：`solution/|fix.patch|reference/new_fastapi|evade-|EVIDENCE.md|D:\ClawHunt|C:\Users\Hzj|agent.env`
  在 workspace 0 命中。
- 干净克隆 `clone_workspace_final2` 安装修复前曾见 `13 failed / 19 passed`；本轮修复 verifier 与 TASK 后，
  同一基线三次结果见 §4；verifier 在基线能被完整收集为 32 项。
- 完整 clone 的参考解、alt、e2e 证据、分支 tip 与 GitHub 匿名可达性由交付前的 `linkcheck` 与远程回读确认。
