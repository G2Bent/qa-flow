# specs/

Playwright 用例落这里，按 feature 分子目录：

```
specs/
  <feature-slug>/
    <scenario>.spec.ts
```

约定：

- 一个 spec 文件对应一组强相关的用例；文件名说人话（`create-order.spec.ts`，不要 `test1.spec.ts`）。
- **用例 ID 写进 spec 的标题里**：`test('TC-WEM-001 创建订单后列表出现新行', …)`。执行报告、失败截图匹配、门禁对账全靠它。
- 数据从 `../seeds/loader.js` 的 `seed(key)` 取，不写死 ID。
- 断言强度要求见 `tests/qa/_SHARED-ASSERTIONS.md`：不许 `expect(x).toBeTruthy()` 式空断言。
- 失败必须真能红 —— 条件断言（如「若接口返回 A 才检查 B」）要有负控证据（`tests/qa/_LINT-CONVENTIONS.md`）。
