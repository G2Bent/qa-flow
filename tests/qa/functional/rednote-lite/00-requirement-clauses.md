# 需求条款登记：图文社区 rednote-lite

- 需求文件: product/prds/product/rednote-lite.md
- 需求类型: 产品需求
- 被测站点: examples/rednote-lite（本地可起，含 /api/dev/reset）

| 条款编号 | 条款描述 | 守护方式 |
| --- | --- | --- |
| AC-01 | 登录失败提示且不写入登录态 | Playwright + API |
| AC-02 | 登录成功进入信息流并展示用户名 | Playwright |
| AC-03 | 默认最新排序、每页 10 条、加载更多追加、到底提示 | Playwright + API |
| AC-04 | 最热排序按点赞倒序、同赞按时间倒序、结果稳定 | Playwright + API |
| AC-05 | 关键词命中标题/正文；空关键词不发请求并提示 | Playwright + API |
| AC-06 | 点赞切换、计数 ±1、刷新后保持（服务端持久化） | Playwright + API |
| AC-07 | 评论 1~200 字，空与超长给不同提示 | Playwright + API |
| AC-08 | 发布：标题 1~30 / 正文 1~1000 / 标签 ≤3，超限给具体提示 | Playwright + API |
| AC-09 | 多语言：zh-CN / en-US，错误与日期按语言输出，`Content-Language` 回显，未支持语言显式回落 | API + Playwright |
| AC-10 | 跨浏览器：同一批 Web 用例在 Chromium / Firefox / WebKit 上行为一致 | Playwright 矩阵 |

## 不在本轮范围

- 注册、找回密码、关注关系、私信、视频笔记、内容审核、推荐排序
- 多用户并发与性能压测（另立专项，不在本需求条款内）
