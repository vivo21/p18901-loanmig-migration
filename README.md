# p18901 LoanMig

借阅系统迁移题包：Flask 2.3 + SQLAlchemy 1.4 + Jinja → FastAPI 0.115 + SQLAlchemy 2.0 +
Pydantic v2 + PostgreSQL 17 + React 18 + Vite 5，配 600 条黄金用例与 10 文件 32 例 verifier。

## 快速开始

```bash
python3.13 loanmig/scripts/install_offline.py
export PGPASSWORD='<local test password>'
export LOANMIG_LEGACY_PYTHON="$PWD/.venv-legacy/bin/python"
export LOANMIG_NEW_PYTHON="$PWD/.venv-new/bin/python"
export LOANMIG_NODE="$(command -v node)"
bash run.sh
```

环境与字段规格见 `TASK.md`。测试数据全部合成，固定 `SEED=20261229`、`LOANMIG_TODAY=2026-12-29`。

## 分支

- `review-p18901`：交付审查基线（含题包、参考解目录、verifier 与证据）。
- `solution-ref`：`loanmig/new_fastapi` 换成 38 源文件参考解。
- `alt-ref`：函数式模块级服务组成的第二正确实现。
- `evade-1`：书目字段与分页键改名。
- `evade-2`：双跑只比较状态码。
- `evade-3`：借阅在应用层先读后写、不加行锁。
- 独立干净 workspace 仓库：`p18901-loanmig-workspace` 的 `workspace` 分支。

参考解目录 `solution/reference/new_fastapi` 与 `solution/alt_reference/new_fastapi` 为解题对照。
`solution/fix.patch` 是基线到参考解的补丁。

## 验证记录

离线 wheelhouse 有 31 个 wheel，`--no-index` 安装验证通过。
参考解 32/32、第二实现 32/32；基线在 13–14 失败 / 18–19 通过之间波动（无锁并发用例依赖调度），
所有运行中六组均有失败；
evade-1 4 失败、evade-2 1 失败、evade-3 1 失败。完整命令、版本与原始输出见 `EVIDENCE.md`。
