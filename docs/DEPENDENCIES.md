# 依赖与自检

一套流程最容易死在「跑到一半才发现缺东西」。所以 qa-flow 把依赖分成三档，并且给了入口
`scripts/qa.sh doctor` —— 它按**你当前要做的节点**判断需要什么，缺什么直接给命令。

## 三档依赖

| 档 | 包含 | 什么时候必须 | 缺了会怎样 |
|---|---|---|---|
| **必需** | bash、python3.9+、PyYAML、git | 任何节点 | `qa.sh` 直接起不来 |
| **进阶** | Node 20+、npm、tsx（`npm ci` 装）、pytest | `automation` 起 | 能设计、能评审，但写不了/校验不了脚本 |
| **执行** | Playwright 包 + 浏览器（UI）、HTTPRunner 或 pytest（接口） | `execution` | 能推到 execution 前，真跑不了 |

第三档还有分支：仓库里有 `tests/e2e/specs/**.spec.ts` 才要求 Playwright 浏览器；接口用例用
pytest 写就不需要 `hrp`（`.py` 与 `.yaml` 在门禁里同等对待）。

## 用 doctor 查与装

```bash
./scripts/qa.sh doctor                  # 查全部，必需项缺失才返回非零
./scripts/qa.sh doctor --for automation # 只查写到 automation 需要的那几样
./scripts/qa.sh doctor --for execution  # 只查真跑需要的那几样
./scripts/qa.sh doctor --install        # 缺什么装什么（按最新版本），装完自动复查
```

输出是三列表：检查项 / 级别（必需·进阶·暂不需要）/ 状态。`--install` 会做这些：

| 缺失项 | doctor 的动作 |
|---|---|
| PyYAML | 没有 `.venv` 就先建，再 `.venv/bin/pip install -U pyyaml` |
| pytest | `.venv/bin/pip install -U pytest`（无 venv 时装到当前解释器） |
| tsx / Playwright 包 | `npm install`（按 `package.json` 的版本区间取最新） |
| Playwright 浏览器 | `npx playwright install --with-deps chromium` |
| HTTPRunner | 有 `go` 用 `go install github.com/httprunner/hrp@latest`，macOS 有 brew 用 `brew install hrp` |
| Node / npm / git / python | 只给命令不代装——这几样涉及系统级改动，交给用户或包管理器 |

## 时机

- `init` 结尾会提示先跑 `doctor`；
- `enter` / `complete` 在 `automation`、`execution` 两个节点边界自动查一次，缺项当场打印，并给出补齐命令；
- 默认只警告，不阻断——因为有一种正当用法是「在本地写产物、在 CI 或另一台机器跑执行、再把报告回填」；
- 想强制阻断（比如 CI 里确保环境完整），导出 `QA_STRICT_ENV=1`，缺项时 `enter/complete` 直接失败。

## 离线与代理环境

- Playwright 浏览器可以预置：在有网的机器上跑一次 `npx playwright install chromium`，把缓存目录
  （macOS `~/Library/Caches/ms-playwright`、Linux `~/.cache/ms-playwright`）整目录拷过去即可；
- Python 依赖可 `pip download -r scripts/requirements.txt -d wheels` 后离线 `pip install --no-index --find-links wheels`；
- npm 依赖可先 `npm ci` 再打包 `node_modules`，或配置内网 registry；
- `doctor` 不联网：它只检查本地是否存在，不会尝试下载。

## 环境之外还要检查什么

`doctor` 只管工具链。业务侧的配置（被测站点地址、账号、造数命令、报告发布方式）在 `qa.env`，
`doctor` 会提示 `qa.env` 是否存在，但不会校验里面的值对不对——那件事最快的验证方式是
`cd tests/e2e && npx playwright test --list`（只解析配置、不起浏览器）。
