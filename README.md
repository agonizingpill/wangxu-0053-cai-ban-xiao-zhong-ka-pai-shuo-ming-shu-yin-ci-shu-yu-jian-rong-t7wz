# 裁版 · 小众卡牌说明书印次术语兼容

椒茴纸品实验小组为一份虚构原创卡牌小册保留两次印稿。返厂说明曾把不同印次里相同字样当同义词，也会把旧印次页码抄到新版插页。裁版把术语关联建议、实际版次释义、印次页码和可签印刷插页联在同一案件里。

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl http://127.0.0.1:18632/health
```

网关 18632，API 19632，数据库 18132。参数见 `GET /openapi.json`，向 `POST /auth/login` 登录获取 Bearer token。管理员 `admin/admin-wangxu-demo` 登母版术语与印批、签插页。编辑 `operator/operator-wangxu-demo` 登差异案、核意义和实际印页。只读 `viewer/viewer-wangxu-demo` 核版次证据。

1. 10:20 确认返厂印批 `RUN-F02` 属 `FENNEL-R2`，参考旧版 `FENNEL-R1`。
2. 启动替词案 `LOCK` 换 `LATCH`。Apriori 从旧版六个合成段落中学习共现，辨出 `BRIDGE` 与 `STONE` 等复核线索。
3. worker 查新版真正受影响的第 4、5 页，给出同名变化：旧版 LOCK 为整轮认领，新版 LOCK 是本回合锁定。
4. 编辑逐一确认两种意思及新插页写法。如果把两版填写成同义，系统拒绝签发。
5. 11:10 扫描实际印页编号 `PRINT-A`、`PRINT-B`。填互换页码或缺一页都会阻断。
6. 主管签发 `INSERT-F02`，指明目标旧词、替换词、两版差异和当前印批可核对的印页证据。此后插页清单冻结。

Apriori 采用支持度至少 25% 且出现不少于两次、置信度至少 .50 的旧版关联规则，候选最多三项组合。关联项提供影响线索，实际页码和同名异义以两版已登记术语和实印凭证核对。内置稿件仅含合成词语及编号。

五服务是 Python 3.11/FastAPI、PostgreSQL、Redis、worker、Nginx。业务在 `backend/domain`，约束在 `backend/migrations`，种子在 `backend/scripts/seed_demo.py`。角色见 `001_core.sql` 及路由依赖，印次处理态见 `020_erratum_comparisons.sql`、`erratum_cases.py`、`printing_release.py`。本地安装依赖并配置存储和 JWT 后从 `backend` 运行 `uvicorn main:app` 及 `python -m core.queue_worker`。许可见 [LICENSE](LICENSE)。
