# 功能用例：图文社区 rednote-lite

- 需求来源: product/prds/product/rednote-lite.md
- 条款登记: tests/qa/functional/rednote-lite/00-requirement-clauses.md
- 行为模型: tests/qa/functional/rednote-lite/00-behavior-model.yaml（21 条义务）
- 被测站点: examples/rednote-lite（API :4000 / Web :5173，`POST /api/dev/reset` 可回种子态）

## 功能测试用例

### 1. 登录与会话

| 用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-RN-001 | AC-01 | 逆向流程 | 认证 / 登录 | 错误密码被拒绝且停留登录页 | P0 | 数据为种子态 | 输入 alice / wrongpass 并提交 | 展示「用户名或密码错误」，仍在登录页，localStorage 无 token | Web E2E |
| TC-RN-002 | AC-02 | 正向流程 | 认证 / 登录 | 登录成功进入信息流 | P0 | 数据为种子态 | 输入 alice / alice123 并提交 | 进入信息流，导航区展示「Alice」，首屏出现笔记卡片 | Web E2E |

### 2. 信息流与排序

| 用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-RN-003 | AC-03；OBL-sort_mode-state-latest；OBL-CON-02 | 正向流程 | 首页 / 信息流 | 首屏按最新返回 10 条 | P0 | 种子态 24 条笔记 | 打开首页 | 首屏恰好 10 条，第一张卡片是 n024（最新），且列表按 createdAt 倒序 | Web E2E |
| TC-RN-004 | AC-03；OBL-CON-02 | 正向流程 | 首页 / 信息流 | 加载更多在末尾追加下一页 | P1 | 首屏已加载 10 条 | 点击「加载更多」 | 列表变成 20 条且原 10 条顺序不变，新条目追加在末尾 | Web E2E |
| TC-RN-005 | AC-03；OBL-CON-02 | 边界场景 | 首页 / 信息流 | 翻到最后展示没有更多 | P2 | 已加载全部 24 条 | 继续点击「加载更多」直到无更多 | 只加载 24 条后出现「没有更多了」，按钮消失，不出现空页 | Web E2E |
| TC-RN-006 | AC-04；OBL-sort_mode-state-hottest | 正向流程 | 首页 / 排序 | 最热按点赞数倒序 | P0 | 种子态 | 请求 /api/feed?sort=hottest&limit=5 | 前 4 条点赞数同为 88 且按 createdAt 倒序，第 5 条为 42，整体非递增 | API |
| TC-RN-007 | AC-04；OBL-sort_mode-transition-latest__hottest | 正向流程 | 首页 / 排序 | 最新切到最热后列表重排 | P1 | 首屏已加载 | 点「最热」 | 第一张卡片从 n024 变为点赞最高者，列表不再按时间序 | Web E2E |
| TC-RN-008 | AC-04；OBL-sort_mode-transition-hottest__latest | 逆向流程 | 首页 / 排序 | 最热切回最新恢复时间序 | P1 | 当前为最热 | 点「最新」 | 第一张卡片回到 n024，整体恢复时间倒序 | Web E2E |

### 3. 搜索

| 用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-RN-009 | AC-05 | 正向流程 | 首页 / 搜索 | 关键词命中标题 | P1 | 种子态 | 搜索「n001」 | 结果只有 n001，total=1 | API |
| TC-RN-010 | AC-05 | 正向流程 | 首页 / 搜索 | 关键词命中正文 | P2 | 种子态 | 搜索「第 7 条」 | 命中 n007（正文含该串），标题不含也要返回 | API |
| TC-RN-011 | AC-05 | 逆向流程 | 首页 / 搜索 | 空关键词不发起请求 | P1 | 已在首页 | 清空搜索框后点「搜索」 | 提示「请输入搜索关键词」，且没有任何 /api/feed 搜索请求发出 | Web E2E |

### 4. 点赞（含持久化与一致性）

| 用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-RN-012 | AC-06；OBL-like-on；OBL-like-effect-takes-effect | 正向流程 | 详情 / 点赞 | 点赞后计数 +1 | P0 | 打开 n001，初始点赞数已知 | 点击点赞按钮并等待 /api/notes/n001/like 响应 | 按钮变「已赞」，计数 = 原值 + 1，且响应体 liked=true、likeCount 与界面一致 | Web E2E |
| TC-RN-013 | AC-06；OBL-like-off | 逆向流程 | 详情 / 点赞 | 取消点赞后计数 -1 | P1 | n001 已点赞 | 再次点击点赞按钮 | 按钮回「点赞」，计数回到原值，响应 liked=false | Web E2E |
| TC-RN-014 | AC-06；OBL-like-persist；OBL-like-effect-cache-react_state | 正向流程 | 详情 / 点赞 | 刷新后点赞态与计数保持 | P0 | 已点赞 n001 | 刷新页面 | 仍显示「已赞」，计数为点赞后的值；GET /api/notes/n001 返回 liked=true 且计数一致 | Web E2E |
| TC-RN-015 | AC-06；OBL-like-effect-consumer-api_notes_like；OBL-like-effect-consumer-server_memory；OBL-CON-01 | 正向流程 | 接口 / 点赞 | 点赞数等于点赞集合大小 | P1 | 种子态，n001 初始 7 赞 | 点赞 → 查询 → 取消 → 查询 | likeCount 在 7/8/7 之间变化，与 liked 状态严格对应，不出现负数 | API |

### 5. 评论长度

| 用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-RN-016 | AC-07；OBL-comment_length-boundary_min | 边界场景 | 详情 / 评论 | 1 字评论可发布 | P0 | 已登录，打开 n002 | 提交 1 个字符的评论 | 返回 201，评论出现在列表末尾，内容与提交一致 | API |
| TC-RN-017 | AC-07；OBL-comment_length-boundary_max | 边界场景 | 详情 / 评论 | 200 字评论可发布 | P1 | 已登录 | 提交恰好 200 字 | 返回 201，长度 200 未被截断 | API |
| TC-RN-018 | AC-07；OBL-comment_length-invalid_below_min | 逆向流程 | 详情 / 评论 | 空评论被拒 | P1 | 已登录 | 提交纯空白字符串 | 返回 400 `COMMENT_EMPTY`，提示「评论内容不能为空」，列表不新增 | API |
| TC-RN-019 | AC-07；OBL-comment_length-invalid_above_max | 逆向流程 | 详情 / 评论 | 201 字评论被拒 | P1 | 已登录 | 提交 201 字 | 返回 400 `COMMENT_TOO_LONG`，与空评论的错误码不同 | API |

### 6. 发布与标签上限

| 用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-RN-020 | AC-08；OBL-tag_count-at_limit | 边界场景 | 发布 / 标签 | 3 个标签可发布 | P1 | 已登录 | 标题/正文合法，标签填 3 个 | 返回 201，新笔记可在信息流首条查到 | API |
| TC-RN-021 | AC-08；OBL-tag_count-over_limit_backend | 逆向流程 | 发布 / 标签 | 4 个标签被后端拒绝 | P0 | 已登录 | 标签填 4 个 | 返回 400 `TOO_MANY_TAGS`，提示「标签最多 3 个」，不创建笔记 | API |
| TC-RN-022 | AC-08；OBL-tag_count-over_limit_frontend | 逆向流程 | 发布 / 标签 | 前端展示 4 标签的拒绝提示 | P2 | 已登录 | 在发布页填 4 个标签并提交 | 页面展示「标签最多 3 个」，仍停留在发布页 | Web E2E |
| TC-RN-023 | AC-08；OBL-CON-03 | 逆向流程 | 发布 / 标题 | 标题超 30 字被拒且错误可区分 | P1 | 已登录 | 标题 31 字、正文合法 | 返回 400 `TITLE_TOO_LONG`，与 `TOO_MANY_TAGS` 错误码不同 | API |

### 10. 多语言与跨浏览器

| 用例ID | 对应用户故事 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TC-RN-024 | AC-09 | 正向流程 | 全局 / 多语言 | 错误提示按语言输出且错误码不变 | P1 | 种子态 | 分别以 `?lang=zh-CN` 与 `?lang=en-US` 用错密码登录 | 两次都是 401 `INVALID_CREDENTIALS`；文案一条中文一条 `Incorrect username or password`；`localeFallback=false` | API |
| TC-RN-025 | AC-09 | 逆向流程 | 全局 / 多语言 | 未支持语言显式回落而不静默 | P2 | 种子态 | `GET /api/notes/n001?lang=xx-YY` | 200；`Content-Language: zh-CN`；日期为中文格式；错误响应里 `localeFallback=true` | API |
| TC-RN-026 | AC-09 | 正向流程 | 全局 / 多语言 | 同一时刻按语言渲染不同日期 | P1 | 种子态 | 同一笔记分别以 zh-CN / en-US 请求 | `createdAt` 原始 ISO 完全相同；`createdAtLabel` 一条 `2026年1月1日`、一条 `Jan 1, 2026` | API |
| TC-RN-027 | AC-09 | 边界场景 | 全局 / 多语言 | 不带地区的语言标签映射到产品变体 | P2 | 种子态 | 只发 `Accept-Language: en`，不带 `lang` | `Content-Language: en-US`，日期为英文格式（不得原样透传 `en`） | API |
| TC-RN-028 | AC-09 | 正向流程 | 全局 / 多语言 | 详情页按页面语言渲染日期 | P1 | 已登录 | 打开 `/?lang=en-US` 并进入 n001 详情 | `note-created-at` 文本与接口 `createdAtLabel` 完全一致，不含「年」 | Web E2E |
| TC-RN-029 | AC-09 | 逆向流程 | 全局 / 多语言 | 切换语言后日期随语言变化且不掉登录 | P1 | 已登录 | 中文下进详情 → 点语言切换 → 再进详情 | 日期从中文变英文且两者不同；切换后导航仍展示用户名 | Web E2E |
| TC-RN-030 | AC-10 | 边界场景 | 全局 / 跨浏览器 | 每个引擎的日期输出与接口一致 | P2 | 已登录 + 浏览器矩阵 | 分别在 chromium / firefox / webkit 进入 `/?lang=en-US` 详情页 | 三引擎的 `note-created-at` 都等于接口返回值；任一引擎不一致即失败 | Web E2E（矩阵） |

## 风险和不覆盖项

- 翻页期间的写入并发（重复/漏条）不覆盖：当前 offset 语义下无法稳定构造，已登记为 gap Q1。
- 服务重启后的点赞丢失不覆盖：属于部署形态问题，已登记为 gap Q4。
- 多用户隔离（alice 的点赞不影响 bob 的点赞态）只由 TC-RN-015 间接覆盖，没有专门用例。
- 视觉与响应式布局不覆盖：本示例无设计稿，也无像素基线。
- 浏览器矩阵只覆盖 Chromium / Firefox / WebKit 的桌面形态；Safari 真机、Edge 渠道版、移动端浏览器不在本期矩阵内（见报告「未覆盖维度」）。