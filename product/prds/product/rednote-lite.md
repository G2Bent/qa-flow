# 需求：图文社区 rednote-lite

> 本文件是**示例需求**：为了让 QA 流程能真跑一遍，需求里刻意包含四类最常被漏测的约束 ——
> 互斥档位（排序）、开关（点赞）、数值输入域（评论长度）、容量上限（标签个数）。
> 被测站点在 `examples/rednote-lite/`，可本地起服务，接口与 UI 都是真的。

- 需求编号：PRD-RN-01
- 需求类型：产品需求
- 提出方：产品（示例）
- 验收方：产品 + QA
- 以什么为准：本文件第 3 节功能条款（AC-01 ~ AC-10）
- 设计稿：本示例不涉及视觉设计稿，交互以「data-testid 契约 + 条款」为准

## 1. 背景

做一个极简图文社区：登录 → 首页信息流 → 笔记详情（点赞/收藏/评论）→ 发布 → 我的收藏。
首期只做单图/纯文本笔记，不做视频、不做关注关系。

## 2. 范围

- 在范围内：登录、信息流（分页 / 排序 / 标签过滤 / 关键词搜索）、笔记详情、点赞、收藏、评论、发布、我的收藏、多语言（zh-CN / en-US）、跨浏览器（Chromium / Firefox / WebKit）。
- 不在范围内：注册与找回密码、关注/粉丝、私信、视频笔记、内容审核、推荐算法排序。

## 3. 功能条款

| 条款 | 描述 |
| --- | --- |
| AC-01 | 用户名或密码错误时，提示「用户名或密码错误」，停留在登录页，不写入登录态。 |
| AC-02 | 登录成功后进入首页信息流，右上角展示当前用户名。 |
| AC-03 | 信息流默认按「最新」排序（创建时间倒序），首屏返回 10 条；点「加载更多」在列表末尾追加下一页，直到没有更多时展示「没有更多了」。 |
| AC-04 | 切到「最热」后按点赞数倒序重排；点赞数相同时按创建时间倒序，排序结果必须稳定可复现。 |
| AC-05 | 搜索关键词命中标题或正文时返回结果；关键词为空时不发起请求，展示「请输入搜索关键词」。 |
| AC-06 | 点击点赞按钮切换点赞态，点赞数随之 ±1；刷新页面后点赞态与计数保持不变（服务端持久化，不是本地状态）。 |
| AC-07 | 评论内容长度 1~200 字；空内容与超长内容必须被拒绝并给出**不同**的提示。 |
| AC-08 | 发布笔记：标题 1~30 字、正文 1~1000 字、标签最多 3 个；任一超限则拒绝并提示具体是哪一项。 |
| AC-09 | 多语言：`?lang=` 或 `Accept-Language` 决定语言，支持 zh-CN / en-US；错误提示与日期格式按当前语言输出，响应头 `Content-Language` 回显实际语言；请求了不支持的语言时回落到默认语言并在响应里显式标记（`localeFallback`），不得静默。 |
| AC-10 | 跨浏览器：同一批 Web 用例在 Chromium / Firefox / WebKit 三个引擎上行为一致；引擎差异（日期本地化、布局、滚动）不得改变用例的判定结果。 |

## 4. 接口契约

| 接口 | 方法 | 关键字段 |
| --- | --- | --- |
| `/api/auth/login` | POST | `data.token`、`data.user.name`；失败 `error.code=INVALID_CREDENTIALS` |
| `/api/feed` | GET | `data.items[].likeCount`、`data.nextCursor`、`data.total`、`data.sort` |
| `/api/notes/:id` | GET | `data.likeCount`、`data.liked`、`data.collected`、`data.comments[]` |
| `/api/notes/:id/like` | POST | `data.liked`、`data.likeCount` |
| `/api/notes/:id/comments` | POST | `data.content`；失败 `COMMENT_EMPTY` / `COMMENT_TOO_LONG` |
| `/api/notes` | POST | `data.id`；失败 `TITLE_TOO_LONG` / `CONTENT_TOO_LONG` / `TOO_MANY_TAGS` |
| `/api/me/collections` | GET | `data.items[]` |

## 5. 数据约定

- 示例站点提供 `POST /api/dev/reset` 把数据打回种子态（24 条笔记、2 条评论、会话清空）。
  所有自动化用例跑前调用它，保证结果可复现 —— 这是「可测性」的一部分，不是测试技巧。
- 账号：`alice / alice123`、`bob / bob123`。