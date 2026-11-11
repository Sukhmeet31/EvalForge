import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";

const ownerKey = "e2e-owner-key-not-for-production-use-1234";

test("owner can open model runs on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByLabel("Access key").fill(ownerKey);
  await page
    .getByRole("button", { name: "Open workspace", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Model runs", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Model runs", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Reproducible model runs" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("New experiment creates a distinct run with unchanged settings", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Access key").fill(ownerKey);
  await page
    .getByRole("button", { name: "Open workspace", exact: true })
    .click();
  await page.getByRole("button", { name: "Model runs", exact: true }).click();
  await page
    .getByLabel("Experiment title")
    .fill("Repeated experiment settings");
  await page.getByLabel("Execution source").selectOption("fixture");
  const firstRequest = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/experiments") &&
      response.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: "Create experiment", exact: true })
    .click();
  const first = await (await firstRequest).json();
  await page
    .getByRole("button", { name: "New experiment", exact: true })
    .click();
  const secondRequest = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/experiments") &&
      response.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: "Create experiment", exact: true })
    .click();
  const second = await (await secondRequest).json();
  expect(second.id).not.toBe(first.id);
});

test("create, execute, review and restore an offline experiment", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Access key").fill(ownerKey);
  await page
    .getByRole("button", { name: "Open workspace", exact: true })
    .click();
  await page.getByRole("button", { name: "Model runs", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Reproducible model runs" }),
  ).toBeVisible();
  await page
    .getByLabel("Experiment title")
    .fill("Browser-tested model experiment");
  await page.getByLabel("Execution source").selectOption("fixture");
  await page.getByLabel("Cases to include").fill("2");
  await page
    .getByRole("button", { name: "Create experiment", exact: true })
    .click();
  await expect(page.getByText("4 succeeded", { exact: true })).toBeVisible({
    timeout: 20000,
  });
  await expect(
    page
      .getByText("Authored fixtures · no model measurements", { exact: true })
      .first(),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Open blind collection", exact: true })
    .click();
  await expect(
    page.getByText("2 matched pairs", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Review these responses", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Blind review", exact: true }),
  ).toBeVisible();
  expect((await page.request.get("/api/experiments")).status()).toBe(403);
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
    .fill("Both outputs are reviewed against the same case and rubric.");
  await page.getByLabel("Evidence type").selectOption("omission");
  await page
    .getByLabel("Evidence explanation")
    .fill("This is a test omission record, not a real human measurement.");
  await page.getByRole("button", { name: "Add evidence", exact: true }).click();
  await page
    .getByRole("button", { name: "Submit review", exact: true })
    .click();
  await expect(
    page.getByText("Review submitted", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Owner sign-in", exact: true })
    .click();
  await page.getByLabel("Access key").fill(ownerKey);
  await page
    .getByRole("button", { name: "Open workspace", exact: true })
    .click();
  await page.getByRole("button", { name: "Model runs", exact: true }).click();
  await page
    .getByRole("button", {
      name: /^Browser-tested model experiment open/,
    })
    .click();
  await page
    .getByRole("button", { name: "View review workspace", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Finalize experiment", exact: true })
    .click();
  await page.getByLabel(/Abandon the remaining/).check();
  await page
    .getByRole("button", { name: "Finalize and reveal", exact: true })
    .click();
  await expect(page.getByTestId("report-submitted")).toHaveText("1");
  const downloaded = page.waitForEvent("download");
  await page.getByRole("link", { name: "Export evidence" }).click();
  const download = await downloaded;
  const contents = await readFile((await download.path())!, "utf-8");
  const bundle = JSON.parse(contents);
  expect(bundle.schema_version).toBe("evalforge-conversations-2");
  expect(bundle.trials).toHaveLength(4);
  await page.getByRole("button", { name: "Model runs", exact: true }).click();
  await page.getByLabel("Import evidence bundle").setInputFiles({
    name: "evidence.json",
    mimeType: "application/json",
    buffer: Buffer.from(contents),
  });
  await expect(
    page.getByText("Imported archive · execution disabled", { exact: true }),
  ).toBeVisible();
});

test("experiment validation retains input and local model inventory excludes cloud", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Access key").fill(ownerKey);
  await page
    .getByRole("button", { name: "Open workspace", exact: true })
    .click();
  await page.getByRole("button", { name: "Model runs", exact: true }).click();
  await page.getByLabel("Experiment title").fill("Keep this title");
  await page.getByLabel("Execution source").selectOption("fixture");
  await page.getByLabel("Maximum attempts").fill("1");
  await page
    .getByRole("button", { name: "Create experiment", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("attempt limit");
  await expect(page.getByLabel("Experiment title")).toHaveValue(
    "Keep this title",
  );
  await page.getByLabel("Execution source").selectOption("ollama");
  await expect(
    page.getByText(
      "Only installed local models are eligible. Cloud models are excluded.",
      { exact: true },
    ),
  ).toBeVisible();
});
