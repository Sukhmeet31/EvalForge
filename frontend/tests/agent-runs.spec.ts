import { test, expect } from "@playwright/test";
import { createHash, randomUUID } from 'node:crypto';

async function open(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page
    .getByLabel("Access key")
    .fill("e2e-owner-key-not-for-production-use-1234");
  await page
    .getByRole("button", { name: "Open workspace", exact: true })
    .click();
  await page.getByRole("button", { name: "Task runs", exact: true }).click();
}

test("task workbench queues, cancels and restores immutable history", async ({
  page,
}) => {
  await open(page);
  await expect(
    page.getByRole("heading", { name: "Isolated task runs" }),
  ).toBeVisible();
  await expect(
    page.getByText("Runtime setup required", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("Task run title").fill("Recorded task history");
  await page
    .getByRole("button", { name: "Queue task run", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Recorded task history", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("0 / 0 verified attempts passed", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Cancel remaining attempts", exact: true })
    .click();
  await expect(
    page.getByText("cancelled", { exact: true }).first(),
  ).toBeVisible();
  const download = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Export evidence", exact: true })
    .click();
  expect((await download).suggestedFilename()).toMatch(/^evalforge-tasks-/);
  await page.reload();
  await page.getByRole("button", { name: "Task runs", exact: true }).click();
  await page.getByRole("button", { name: /^Recorded task history / }).click();
  await expect(
    page.getByText("cancelled", { exact: true }).first(),
  ).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("task form preserves edits after a rejected request", async ({ page }) => {
  await open(page);
  await page.getByLabel("Task run title").fill("Keep this draft");
  await page.route("**/api/agent-runs", async (route) => {
    if (route.request().method() === "POST")
      await route.fulfill({
        status: 409,
        json: { detail: "Request rejected for test." },
      });
    else await route.continue();
  });
  await page
    .getByRole("button", { name: "Queue task run", exact: true })
    .click();
  await expect(page.getByText("Request rejected for test.")).toBeVisible();
  await expect(page.getByLabel("Task run title")).toHaveValue(
    "Keep this draft",
  );
});

test('imported test evidence shows outcomes and inert observations', async ({ page }) => {
  await open(page);
  const created = await (await page.request.post('/api/agent-runs', { data: {
    title: 'Synthetic UI evidence fixture', task_ids: ['paid-orders'], request_id: randomUUID(),
    configurations: ['reference', 'incorrect'].map(model => ({ id: model, name: model, provider: 'scripted', model }))
  } })).json();
  await page.request.post(`/api/agent-runs/${created.id}/cancel`);
  const bundle = await (await page.request.get(`/api/agent-runs/${created.id}/export`)).json();
  for (const [index, trial] of bundle.trials.entries()) {
    trial.status = 'succeeded'; trial.data.cancel_requested = false;
    trial.data.started_at = trial.data.created_at;
    trial.data.verification = { passed: index === 0, version: 'paid-orders-1', checks: { expected_total: index === 0 } };
    trial.data.trace = [{ step: 1, action: { type: 'terminal', command: 'cat summary.json' }, observation: { text: '<script>window.bad=true</script>', exit_code: 0, truncated: false } }];
    trial.data.artifacts = [{ name: 'outcome.json', size: 20, sha256: 'a'.repeat(64), media_type: 'application/json', available: false }];
  }
  delete bundle.checksum;
  function canonical(value: unknown): string {
    if (Array.isArray(value)) return '[' + value.map(canonical).join(', ') + ']';
    if (value && typeof value === 'object') return '{' + Object.keys(value).sort().map(k => JSON.stringify(k) + ': ' + canonical((value as Record<string, unknown>)[k])).join(', ') + '}';
    return JSON.stringify(value);
  }
  bundle.checksum = createHash('sha256').update(canonical(bundle)).digest('hex');
  await page.locator('input[type=file]').setInputFiles({ name: 'synthetic-evidence.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(bundle)) });
  await expect(page.getByText('IMPORTED ARCHIVE · SOURCE NOT INDEPENDENTLY VERIFIED')).toBeVisible();
  await expect(page.getByText('1 / 2 verified attempts passed', { exact: true })).toBeVisible();
  await page.getByText('Observable actions · 1 steps', { exact: true }).first().click();
  await expect(page.getByText('<script>window.bad=true</script>', { exact: true }).first()).toBeVisible();
  await page.getByText('Runtime and artifact evidence', { exact: true }).first().click();
  await expect(page.getByText('File unavailable · hash retained; bundles omit file contents.').first()).toBeVisible();
  await expect(page.getByRole('button', { name: 'Retry this attempt' })).toHaveCount(0);
  expect(await page.evaluate(() => 'bad' in window)).toBe(false);
});
