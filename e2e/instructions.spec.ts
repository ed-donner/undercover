import { expect, test } from "@playwright/test";

test("the instructions page shows the agent's instructions, read only", async ({
  page,
  request,
}) => {
  const { instructions } = (await (
    await request.get("/api/instructions")
  ).json()) as { instructions: string };

  await page.goto("/");
  await page.getByRole("link", { name: "Agent instructions" }).click();
  await expect(page).toHaveURL("/instructions");
  await expect(page.locator("pre.instructions")).toHaveText(instructions);
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("button")).toHaveCount(0);
});
