```ts
import { test, expect } from "@playwright/test";

test.describe("<submodule>", () => {
  test("<case_id> <scenario name>", async ({ page, request }) => {
    let entityId = "";
    let queryKeyword = "";

    try {
      // Arrange: API setup
      // 1. Create unique test data
      // 2. Extract the key identifiers (noteId / queryKeyword ...)
      // 3. If needed, poll through request until the data is queryable

      // Act: page interaction
      // 1. Open the target page
      // 2. Search / filter / click / submit

      // Assert: page assertion
      await expect(page.locator("<stable-selector>")).toBeVisible();

      // Assert: supporting API assertion
      // Query the API again and confirm the page result matches real data
    } finally {
      // Cleanup: delete the test data through the API
      // Cleanup runs even on failure
      // Optionally assert through the API that the data is gone
    }
  });
});
```
