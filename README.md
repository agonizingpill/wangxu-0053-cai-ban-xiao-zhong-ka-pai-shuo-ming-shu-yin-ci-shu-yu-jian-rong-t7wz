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

## 退回小册掉封面后的辨版补抄

退回的小册掉了封面，版次未知。店员先抄一页：`POST /booklet-returns` 登记退册（体里可带 `code`、`booklet`，也可直接带首抄 `words` 数组或 `text` 抄词文本），再 `POST /booklet-returns/{code}/copies` 交实抄词。抄词按词编码大写、去重、排序后，与同册各版 `rule_paragraphs`/`paragraph_words` 的登记页做词集精确吻配；首抄页吻到多版（内置 FENNEL 两版第 4 页同为 `LOCK/BRIDGE/STONE`）即分不清。

分不清时调用辨版接口 `POST /booklet-returns/{code}/dispatch`（另兼容 `discriminate`、`discrimination`、`identify`、`next-page`、`pick-page`、`assign-page`、`supplement`、`probe` 等动作及对应 `GET`；资源根兼容 `/returns`、`/returned-booklets`、`/booklet-identification-cases`、`/booklet-discriminations`、`/edition-identifications`、`/edition-discriminations`、`/identifications`、`/discriminations`、`/edition-checks` 等；顶层 `POST /discriminate`、`/edition-discrimination` 可在体里带 `code`/`return_code`）。接口从同册各版已登记页里挑一页派给店员补抄，响应给出 `edition`、`printed_page`、`words`、`batch_count` 与完整 `candidates`/`options` 评分排行：

- 候选页先按区分度排序：同一页号下当前仍成立各版的词签名两两不同的比例；区分度相同则按该版登记印批数（`press_runs` 计数）降序，印批多的版先派，以便按各版印批数多认回在途退册。
- 每本小册每第 3 次派页是冷门探查轮（响应 `exploration=true`），改派仍有区分页且印批数为 0 的最冷版，让更多冷门版有机会被认出来。
- 两人同时提交补抄请求只派同一页：先 `SELECT ... FOR UPDATE` 锁退册行，再取 `supplement_dispatches`，`return_code` 唯一约束兜底；重复调用或同一 `request_ref` 重试返回原派页（`replayed=true`），不另派新页。

补抄词交回后，把首抄页与补抄页各自吻到的版取交集：两页证据只共同吻合一版才 `confirmed`（定版，`decided_edition` 与 `decision` 快照保留原判）；交集为空表示两页对不上（`pages_do_not_match`），交集多于一版表示分不开（`edition_not_separated`），一律 `pending_verification`（待核）。`GET /booklet-returns/{code}` 返回案卷状态、全部抄页记录、派页、判定事件与各版印批计数。

定版后若迟到的抄页记录与原判相冲（抄词在派页页号下吻到别的版、吻不到任何版、或仍吻多版），案卷退回 `pending_verification`：`conflict` 留存原判版次与原判快照、相冲抄词及抄页记录 id，该抄页置 `is_conflicting=true`，而 `decided_edition`/`decision`（原判）刻意不覆盖；迟到抄词与原判一致时维持定版并记 `late_consistent`。写操作需 operator 或 admin，只读接口对任意登录角色（含 viewer）开放。表与别名视图见 `backend/migrations/040_returned_booklets.sql`，规则在 `backend/domain/edition_identification.py`，路由别名在 `backend/domain/identification_routes.py`，服务启动时自动迁移。

五服务是 Python 3.11/FastAPI、PostgreSQL、Redis、worker、Nginx。业务在 `backend/domain`，约束在 `backend/migrations`，种子在 `backend/scripts/seed_demo.py`。角色见 `001_core.sql` 及路由依赖，印次处理态见 `020_erratum_comparisons.sql`、`erratum_cases.py`、`printing_release.py`，退回小册辨版见 `040_returned_booklets.sql`、`edition_identification.py`、`identification_routes.py`。本地安装依赖并配置存储和 JWT 后从 `backend` 运行 `uvicorn main:app` 及 `python -m core.queue_worker`。许可见 [LICENSE](LICENSE)。
