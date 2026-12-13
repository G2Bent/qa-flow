# examples/ · 可直接跑起来被 QA 的示例站点

这个目录放的是**被测对象**，不是框架代码。框架的价值只有在「真的对一个站点跑完一轮」时才能看清，
所以这里给了一个自带种子数据、自带重置接口的小站点，clone 下来就能把 10 个节点从 gap-analysis 走到 done。

## rednote-lite

一个类小红书的图文社区最小实现，刻意把四类最容易漏测的约束塞进需求里，好让行为模型有东西可建模：

| 约束类型 | 站点里的样子 | 容易怎么漏 |
| --- | --- | --- |
| 互斥档位 | 排序：最新 / 最热 | 只测首屏不测切换，「条数对、顺序错」 |
| 开关 | 点赞（toggle） | 前端 state 对了，但服务端没记住 |
| 数值输入域 | 评论 1~200 字 | 只测正常值，空值和超长共用错误码 |
| 容量上限 | 标签 ≤ 3 个 | 前端置灰就当拦住了，后端其实没校验 |

技术栈：Express 4（API）+ React 18 + Vite 5（Web）+ tsx 直跑 TS，数据在内存里，`POST /api/dev/reset` 回种子态。

### 起站

```bash
cd examples/rednote-lite
npm install
npm run dev        # API :4000 + Web :5173 一起起
```

单独起：`npm run dev:api`（:4000）/ `npm run dev:web`（:5173，`/api` 反代到 4000）。
账号：`alice / alice123`、`bob / bob123`。种子数据：24 条笔记、2 条评论。

### 接口一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auth/login` | 登录，返回 `{data:{token,user}}` |
| GET | `/api/auth/me` | 当前用户（登录态探针） |
| GET | `/api/feed?sort=&q=&tag=&limit=&cursor=` | 信息流，`limit` 上限 20 |
| GET | `/api/notes/:id` | 详情（含 comments、liked、collected） |
| POST | `/api/notes/:id/like` | 点赞 toggle |
| POST | `/api/notes/:id/collect` | 收藏 toggle |
| POST | `/api/notes/:id/comments` | 发评论，1~200 字 |
| POST | `/api/notes` | 发笔记，标题 ≤30 字、标签 ≤3 个 |
| GET | `/api/me/collections` | 我的收藏 |
| POST | `/api/dev/reset[?keepSessions=1]` | 回种子态；带参数时保留登录态（给 E2E 用） |

错误统一 `{error:{code,message}}`，错误码可区分：`INVALID_CREDENTIALS`、`COMMENT_EMPTY`、
`COMMENT_TOO_LONG`、`TITLE_TOO_LONG`、`CONTENT_TOO_LONG`、`TOO_MANY_TAGS`。

### 对着它跑一轮 QA

这个站点已经在仓库里被完整跑过一遍，产物都在 `tests/qa/functional/rednote-lite/`：

```bash
# 1) 起站
cd examples/rednote-lite && npm install && npm run dev

# 2) 看状态机走到哪、门禁怎么说
cd ../.. && ./scripts/qa.sh status rednote-lite
./scripts/qa.sh can-close rednote-lite

# 3) 看用例与报告
#    用例：tests/qa/functional/rednote-lite/02-functional-cases.md（23 条）
#    报告：tests/qa/reports/rednote-lite/result.md

# 4) 自己重跑两层自动化
pytest tests/integration/api/test_rednote_lite.py -v        # 11 条接口
cd tests/e2e && npx playwright test specs/rednote-lite/community.spec.ts   # 12 条 Web E2E
```

Web E2E 需要的环境变量（站点已起时）：

```bash
APP_USERNAME=alice APP_PASSWORD=alice123 \
APP_USERNAME_SELECTOR='[data-testid=login-username]' \
APP_PASSWORD_SELECTOR='[data-testid=login-password]' \
APP_SUBMIT_SELECTOR='[data-testid=login-submit]' \
APP_READY_SELECTOR='[data-testid=nav-feed]' \
APP_SSO_URL_RE='__never__' \
APP_AUTH_PROBE=/api/auth/me APP_AUTH_TOKEN_STORAGE_KEY=rednote.token \
E2E_BASE_URL=http://localhost:5173 E2E_SKIP_WEBSERVER=true \
npx playwright test specs/rednote-lite/community.spec.ts
```

`APP_AUTH_PROBE` 那一行不能省：这个站点的外壳在令牌校验之前就渲染了，只等 `nav-feed` 会把
「令牌已失效」误判成「登录态有效」—— 这正好是这套框架要替你逮住的那类假绿。

## 换成你自己的站点

`examples/` 只是演示。真实项目里把 `examples/rednote-lite` 换成你的站点、把 `qa.env` 指过去，
其余流程（节点、门禁、产物契约）完全不变 —— 框架里没有任何一行代码假设被测对象长什么样。