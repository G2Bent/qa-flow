```ts
import { test, expect } from "@playwright/test";

test.describe("<submodule>", () => {
  test("<case_id> <scenario name>", async ({ page, request }) => {
    let entityId = "";
    let queryKeyword = "";

    try {
      // Arrange: API setup
      // 1. 创建唯一测试数据
      // 2. 提取 noteId / queryKeyword 等关键标识
      // 3. 必要时通过 request + poll 等待数据进入可查询状态

      // Act: 页面操作
      // 1. 打开目标页面
      // 2. 执行搜索 / 筛选 / 点击 / 提交

      // Assert: 页面断言
      await expect(page.locator("<stable-selector>")).toBeVisible();

      // Assert: API 辅助断言
      // 通过 request 再查一次接口，确认页面结果和真实数据一致
    } finally {
      // Cleanup: API 删除测试数据
      // 失败也必须执行 cleanup
      // 删除后可选补一条接口断言，确认数据已不存在
    }
  });
});
```
