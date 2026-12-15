import { expect, test } from "@playwright/test";

test("WeddingOS lead signs in, updates assigned work and logs results without portfolio access", async ({ page, request }) => {
  const login = await request.post("/api/auth/login", { data: { email: "admin@vireoka.com", password: "admin-pass-123" } });
  expect(login.ok()).toBeTruthy();
  const headers = { Authorization: "Bearer " + (await login.json()).token };
  const seat = { email: "lead@synthetic.example.com", name: "Synthetic Lead", role: "user",
    work_scope: "weddingos_marketing", password: "synthetic-login-password" };
  const created = await request.post("/api/users", { headers, data: seat });
  expect(created.status()).toBe(201);
  const owner = (await created.json()).id;
  const task = await request.post("/api/tasks", { headers, data: { property_id: "weddingos", description: "Review landing page results",
    assignee_id: owner } });
  expect(task.status(), await task.text()).toBe(201);
  const campaign = await request.post("/api/campaigns", { headers, data: { property_id: "weddingos", name: "Launch baseline", owner_id: owner } });
  expect(campaign.status()).toBe(201);
  const other = await request.post("/api/campaigns", { headers, data: { property_id: "oratoplus", name: "Private other product", owner_id: owner } });
  expect(other.status()).toBe(201);

  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(seat.email);
  await page.getByLabel("Password", { exact: true }).fill(seat.password);
  await page.getByRole("button", { name: /Sign in/i }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Synthetic Lead");
  await page.getByRole("combobox", { name: "Status", exact: true }).selectOption("Done");
  await page.getByRole("button", { name: "Save task" }).click();
  await expect(page.getByRole("status")).toContainText("Task updated.");
  await page.getByText("Launch baseline · draft").click();
  await page.getByLabel("Result date").fill("2026-12-15");
  await page.getByLabel("Sign-ups").fill("6");
  await page.getByRole("button", { name: "Log campaign result" }).click();
  await expect(page.getByRole("status")).toContainText("Campaign result logged.");
  await expect(page.getByText(/6 sign-ups/)).toHaveCount(1);
  await page.goto("/admin");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Synthetic Lead");
  await expect(page.getByText("Private other product")).toHaveCount(0);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
});
