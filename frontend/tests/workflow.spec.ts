import { expect, test, type Page } from "@playwright/test";

const ownerKey = "e2e-owner-key-not-for-production-use-1234";

async function signIn(page: Page, key: string) {
  await page.goto("/");
  await page.getByLabel("Access key", { exact: true }).fill(key);
  await page
    .getByRole("button", { name: "Open workspace", exact: true })
    .click();
}

async function beginReview(page: Page) {
  await signIn(page, ownerKey);
  await page
    .getByRole("button", { name: "Start blind review", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Blind review", exact: true }),
  ).toBeVisible();
}

async function rate(page: Page) {
  for (const side of ["A", "B"]) {
    for (const dimension of [
      "Correctness",
      "Instruction following",
      "Clarity",
      "Helpfulness",
      "Tone",
    ]) {
      await page
        .getByLabel(`${side} ${dimension}`, { exact: true })
        .selectOption("3");
    }
  }
  await page.getByRole("radio", { name: "Tie", exact: true }).check();
  await page
    .getByLabel("Overall rationale")
    .fill(
      "Both responses need the same additional verification before deciding.",
    );
}

test.describe.serial("first working slice", () => {
  test("validation keeps the draft and a submitted review survives refresh", async ({
    page,
  }) => {
    await beginReview(page);
    await rate(page);
    await page
      .getByRole("button", { name: "Submit review", exact: true })
      .click();
    await expect(page.getByRole("alert")).toContainText("evidence");
    await expect(page.getByLabel("Overall rationale")).toHaveValue(
      "Both responses need the same additional verification before deciding.",
    );
    await page.getByLabel("Evidence type").selectOption("omission");
    await page
      .getByLabel("Evidence explanation")
      .fill(
        "Response A does not establish the missing purchase date with evidence.",
      );
    await page
      .getByRole("button", { name: "Add evidence", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Submit review", exact: true })
      .click();
    await expect(
      page.getByRole("status").filter({ hasText: "Review submitted" }),
    ).toBeVisible();
    await page.reload();
    await expect(
      page.getByText("Review submitted", { exact: true }),
    ).toBeVisible();
  });

  test("reviewers see anonymous outputs and cannot retrieve owner records", async ({
    page,
  }) => {
    await beginReview(page);
    const response = await page.request.get("/api/workspace");
    expect(response.status()).toBe(403);
    await expect(page.locator("body")).not.toContainText("fixture-precise");
    await expect(page.locator("body")).not.toContainText("fixture-flawed");
    await expect(
      page.getByText("Authored sample data", { exact: true }),
    ).toBeVisible();
  });

  test("owner finalizes with explicit missing reviews and exports actual evidence", async ({
    page,
  }) => {
    await signIn(page, ownerKey);
    await expect(page.getByTestId("submitted-count")).toHaveText("1");
    await page
      .getByRole("button", { name: "Finalize experiment", exact: true })
      .click();
    await page.getByLabel("Abandon the remaining 9 comparisons").check();
    await page
      .getByRole("button", { name: "Finalize and reveal", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "Results with context", exact: true }),
    ).toBeVisible();
    await expect(page.getByTestId("report-submitted")).toHaveText("1");
    await expect(page.getByTestId("report-abandoned")).toHaveText("9");
    const response = await page.request.get("/api/export");
    expect(response.ok()).toBeTruthy();
    const data = await response.json();
    expect(data.provenance).toBe("authored_fixtures");
    expect(
      data.assignments.filter(
        (item: { status: string }) => item.status === "submitted",
      ),
    ).toHaveLength(1);
    expect(JSON.stringify(data)).not.toContain(ownerKey);
  });
});
