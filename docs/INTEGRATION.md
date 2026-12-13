# INTEGRATION — 接进你现有的项目

两种姿势，选一个即可。区别只在**用例与被测代码是否同仓**。

## 方式 A：嵌入（推荐，单人/小团队）

把本仓库放进被测项目的一个子目录：

```
your-product/
  src/ ...
  qa/                 ← 本 kit
    qa.env
    scripts/ flows/ tests/ .agents/
```

好处：用例与被测代码同一个 PR、同一个提交历史，回归定位最快。

注意：

- 本 kit 的脚本全部用 `ROOT_DIR="$(dirname $0)/.."` 定位自己，**不会**跑到父目录去找东西，所以放在哪都不会串。
- `qa.env` 里把地址指向本地服务（`http://localhost:3000`）；CI 里改成 `http://qa-your-product:3000`。
- 被测项目根目录的 `.gitignore` 别忘了加 `qa/qa.env`、`qa/tests/**/test-results`、`qa/tests/e2e/.auth-state.json`。

## 方式 B：旁挂（多仓 / 微服务）

kit 独立成一个仓库，`qa.env` 指向已部署的环境：

```bash
APP_BASE_URL=https://staging.example.com
GRAPHQL_URL=https://staging.example.com/graphql
BACKEND_API_URL=https://api-staging.example.com
```

好处：一套用例跨多个服务；QA 同学不必持有业务仓库权限。

代价：改动定位要跨仓（用例在 A 仓、实现代码在 B 仓），报告里要写清「哪个服务的哪个接口」。

## 要填的配置清单

最小可用（能跑 UI 冒烟）：

```bash
APP_BASE_URL / E2E_BASE_URL      被测站点
APP_USERNAME / APP_PASSWORD      登录账号
APP_LOGIN_PATH                   登录页路径
```

加接口自动化：

```bash
GRAPHQL_URL 或 BACKEND_API_URL
API_TOKEN / ORG_ID               （若后端要求）
HTTPRUNNER_DIR                   （产物目录名）
```

加性能监控：

```bash
LH_FEATURE                       与 tests/performance/lighthouse/pages.<feature>.ts 对应
LH_WEB_SERVER_CMD                需要 Playwright 代起生产构建时填（如 `npm run build && npm start`）
```

加报告发布：见 `references/html-report.md` §5，`QA_REPORT_UPLOAD` 三档控制严格程度。

## 认证怎么接

`tests/e2e/scripts/global-setup.ts` 是**通用登录器**，靠环境变量驱动，不假设你的产品长什么样：

| 变量 | 作用 |
|---|---|
| `APP_LOGIN_PATH` | 打开 `${E2E_BASE_URL}${APP_LOGIN_PATH}` |
| `APP_USERNAME_SELECTOR` / `APP_PASSWORD_SELECTOR` / `APP_SUBMIT_SELECTOR` | 表单选择器 |
| `APP_READY_SELECTOR` | 登录成功的信号（默认 `body`，建议换成业务元素如 `[data-testid="nav"]`） |
| `APP_SSO_URL_RE` | 命中即认为到了 SSO 域，触发第二步填表 |
| `AUTH_STATE_MAX_AGE_MIN` | 登录态复用上限，超时重登 |

如果你的登录流程更复杂（图形验证码、短信、MFA），改 `global-setup.ts` 的 `login()` 一处即可，其余流程不动。

接口侧的鉴权在 `tests/e2e/env.ts` 的 `getAccessToken()`：默认走 OAuth2 ROPC password grant 换 JWT。若你用 API Key / mTLS / 自签 token，替换该函数，签名保持 `Promise<string>`。

## 数据准备

三种优先级，按你的条件选：

1. **API 造数**（最稳）：`qa.env` 里的 `E2E_SEED_CMD`，跑测试前执行，例如
   `E2E_SEED_CMD='npm run seed:qa'`。
2. **seed discovery**（最省事）：`tests/e2e/seeds/requirements.ts` 声明「我要什么样的数据」，跑 `npx tsx seeds/discover.ts` 从真实环境里找出来。适合数据量大、造数成本高的系统。
3. **静态 catalog**（兜底）：`tests/qa/test-data/seeds/catalog.json`，live 扫不到时用它，保证用例不因环境不可达而全挂。

三者可叠加：优先 API 造数，其次 live 发现，最后 catalog。

## CI 里怎么跑

```yaml
# 伪代码，按你的 CI 平台改写
steps:
  - checkout
  - run: npm ci --prefix tests/e2e
  - run: cp qa.env.example qa.env   # 或用 secret 注入环境变量，不落地文件
  - run: ./scripts/qa.sh status <feature>
  - run: cd tests/e2e && npx tsx seeds/discover.ts && npx playwright test
  - run: python3 scripts/qa-html-report.py <feature>
  - run: ./scripts/qa.sh can-close <feature>
```

CI 里建议 `QA_REPORT_UPLOAD=optional`（不强制发布，避免因存储不可用而红），但 `can-close` 仍要跑 —— 门禁是流程的一部分，不是本地的可选动作。

## 不适用本 kit 的部分

- 它不启动被测服务（用 `E2E_WEB_SERVER_CMD` 或由 CI/容器自己拉起）；
- 它不替代人工探索测试（框架管的是可重复回归）；
- 它不规定你的业务模型（`requirements.ts` / catalog / 用例内容都是你的）。

## 常见接入问题

**放进子目录后路径全错？** 不会 —— 脚本用自身位置定位根目录。若你改了目录层级（如 `qa/kit/scripts`），需要同步改 `scripts/*.py` 里 `ROOT` 的相对层数。

**想只用其中一层？** 可以。只要 `scripts/qa.sh` + `.agents/skills/qa-skill/` 就能跑状态机；`tests/e2e/` 和 `tests/performance/` 是可选的执行层，删掉后把 `execution` 节点的 profile 降为 `quick` 即可（但 `quick` 不能收口）。

**想改门禁？** 改之前先读 `tests/qa/_FLOW-GATES-GUIDE.md`：每条门禁都对应一个真实踩过的坑，删之前想清楚你打算怎么防同一个坑。