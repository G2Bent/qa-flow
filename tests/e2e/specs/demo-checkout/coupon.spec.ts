import { test, expect } from "@playwright/test";

/**
 * 示例 Playwright 用例：结算页优惠码。
 *
 * 这里演示本框架要求的三件事：
 * 1) 交互必须等真实网络响应，再断言界面（waitForResponse + response.json()）
 * 2) 断言打到具体字段（body.data.coupon.*），不是「页面上出现了某个数字」
 * 3) 不允许空 catch / count 门控把核心断言短路
 */
test.describe("结算页优惠码", () => {
  test("TC-DEMO-001 有效券正常抵扣", async ({ page }) => {
    await page.goto("/checkout?subtotal=100");

    const [response] = await Promise.all([
      page.waitForResponse(
        (res) => res.url().includes("/api/coupon/apply") && res.request().method() === "POST",
      ),
      (async () => {
        await page.getByTestId("coupon-input").fill("SAVE20");
        await page.getByTestId("coupon-submit").click();
      })(),
    ]);

    const body = await response.json();
    expect(body.data.coupon.code).toBe("SAVE20");
    expect(body.data.coupon.discount).toBe(20);
    expect(body.data.coupon.applied).toBe(true);

    await expect(page.getByTestId("discount-amount")).toHaveText("已优惠 ¥20.00");
    await expect(page.getByTestId("order-total")).toHaveText("80.00");
  });

  test("TC-DEMO-002 过期券被拒绝且金额不变", async ({ page }) => {
    await page.goto("/checkout?subtotal=100");

    const [response] = await Promise.all([
      page.waitForResponse((res) => res.url().includes("/api/coupon/apply")),
      (async () => {
        await page.getByTestId("coupon-input").fill("EXPIRED01");
        await page.getByTestId("coupon-submit").click();
      })(),
    ]);

    const body = await response.json();
    expect(body.data.coupon.applied).toBe(false);
    expect(body.data.coupon.discount).toBe(0);

    await expect(page.getByTestId("couponError")).toHaveText("优惠码已失效");
    await expect(page.getByTestId("order-total")).toHaveText("100.00");
  });

  test("TC-DEMO-014 空输入不发起请求", async ({ page }) => {
    await page.goto("/checkout?subtotal=100");

    let requested = false;
    page.on("request", (req) => {
      if (req.url().includes("/api/coupon/apply")) requested = true;
    });

    await page.getByTestId("coupon-input").fill("");
    await page.getByTestId("coupon-submit").click();

    await expect(page.getByTestId("couponError")).toHaveText("请输入优惠码");
    expect(requested).toBe(false);
  });
});
