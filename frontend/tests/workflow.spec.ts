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

test("reviewer links survive repeated initialization and a delayed login", async ({
  page,
  browser,
}) => {
  await signIn(page, ownerKey);
  await expect(
    page.getByRole("button", { name: "Start blind review", exact: true }),
  ).toBeVisible();
  const workspace = await (await page.request.get("/api/workspace")).json();
  const context = await browser.newContext();
  const linked = await context.newPage();
  await linked.route("**/api/session", async (route) => {
    if (route.request().method() === "POST")
      await new Promise((resolve) => setTimeout(resolve, 300));
    await route.continue();
  });
  await linked.goto(
    `http://127.0.0.1:5174/#review=${encodeURIComponent(workspace.reviewer_key)}`,
  );
  await expect(
    linked.getByRole("heading", { name: "Blind review", exact: true }),
  ).toBeVisible();
  expect(new URL(linked.url()).hash).toBe("");
  expect((await linked.request.get("/api/workspace")).status()).toBe(403);
  await context.close();
});

test("partial and legacy malformed drafts restore without a blank screen", async ({
  page,
}) => {
  await beginReview(page);
  const items = await (await page.request.get("/api/assignments")).json();
  const id = items.items[0].id;
  const response = await page.request.put(`/api/assignments/${id}/draft`, {
    data: { data: { ratings: { A: { correctness: 3 } } } },
  });
  expect(response.status()).toBe(200);
  await page.reload();
  await expect(page.getByLabel("A Correctness", { exact: true })).toHaveValue(
    "3",
  );
  await expect(page.getByLabel("B Correctness", { exact: true })).toHaveValue(
    "",
  );
  await page.route(`**/api/assignments/${id}`, async (route) => {
    const original = await route.fetch();
    const payload = await original.json();
    payload.draft = {
      ratings: { A: { correctness: 3 } },
      evidence: null,
      rationale: 42,
    };
    await route.fulfill({ response: original, json: payload });
  });
  await page.reload();
  await expect(page.getByLabel("A Correctness", { exact: true })).toHaveValue(
    "3",
  );
  await expect(page.getByLabel("B Correctness", { exact: true })).toHaveValue(
    "",
  );
  await expect(page.getByLabel("Overall rationale")).toHaveValue("");
  await expect(
    page.getByRole("button", { name: "Submit review", exact: true }),
  ).toBeVisible();
});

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
    await page.route(
      "**/submit",
      async (route) => {
        const rejected = await route.fetch({
          postData: JSON.stringify({
            ...route.request().postDataJSON(),
            rationale: "",
          }),
        });
        await route.fulfill({ response: rejected });
      },
      { times: 1 },
    );
    await page
      .getByRole("button", { name: "Submit review", exact: true })
      .click();
    await expect(page.getByRole("alert")).toContainText("rationale");
    await expect(page.getByLabel("Overall rationale")).toHaveValue(
      "Both responses need the same additional verification before deciding.",
    );
    await expect(page.getByLabel("A Correctness", { exact: true })).toHaveValue(
      "3",
    );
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
    await page
      .getByRole("button", { name: "Revise review", exact: true })
      .click();
    await page
      .getByLabel("Overall rationale")
      .fill("Updated after checking the evidence again.");
    await page
      .getByLabel("Reason for revision")
      .fill("Corrected the original explanation.");
    await page
      .getByRole("button", { name: "Submit revision", exact: true })
      .click();
    await page.getByText("Review history (1 prior)").click();
    await expect(page.getByText("Revision 1 · tie")).toBeVisible();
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
