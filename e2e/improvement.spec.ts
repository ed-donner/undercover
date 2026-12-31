import { expect, type Page, type Route, test } from "@playwright/test";
import {
  configurationResponse,
  evaluationResponse,
} from "./improvement.fixtures";

interface FixtureRound {
  round_id: string;
  status: string;
  stage: string;
  created_at: string;
  started_by: string;
  configuration_version: number;
  recipe_version: number;
  tried_version?: number;
  cost: number;
  proposal: Record<string, string> | null;
  history: Record<string, string>[];
  verdict_reached?: boolean;
  kept?: boolean;
  reason?: string;
  held_out_before?: Record<string, number>;
  held_out_after?: Record<string, number>;
}

interface FixtureState {
  round: FixtureRound;
  rounds: FixtureRound[];
  recipeVersion: number;
  initialReads: number;
  evaluationReads: number;
  configurationReads: number;
}

async function signIn(page: Page): Promise<void> {
  await page.goto("/");
  await page
    .getByLabel("Email address")
    .fill("dana.whitfield@undercover.example");
  await page.getByLabel("Password").fill("test-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Signed in as Dana Whitfield")).toBeVisible();
}

function fixtureState(): FixtureState {
  return {
    round: {
      round_id: "round-e2e-01",
      status: "starting",
      stage: "baseline",
      created_at: "2026-12-16T10:00:00Z",
      started_by: "Dana Whitfield",
      configuration_version: 1,
      recipe_version: 1,
      cost: 0.12,
      proposal: null,
      history: [],
    },
    rounds: [],
    recipeVersion: 1,
    initialReads: 0,
    evaluationReads: 0,
    configurationReads: 0,
  };
}

function recipeResponse(state: FixtureState) {
  const versions = [
    {
      version: 1,
      recipe: "Read results and improve the claim agent.",
      reason: "Initial recipe",
      approved_by: "System",
      diff: "--- recipe-v0\n+++ recipe-v1\n+Read results and improve the claim agent.",
    },
  ];
  if (state.recipeVersion === 2) {
    versions.push({
      version: 2,
      recipe: "Read results.\nUse read_results.",
      reason: "Make the evaluation step explicit.",
      approved_by: "Dana Whitfield",
      diff: "--- recipe-v1\n+++ recipe-v2\n-Read results and improve the claim agent.\n+Read results.\n+Use read_results.",
    });
  }
  return { current_version: state.recipeVersion, versions };
}

async function mockApi(page: Page, state: FixtureState): Promise<void> {
  await page.route("**/api/**", async (route) => {
    await fulfillApi(route, state);
  });
}

async function fulfillApi(route: Route, state: FixtureState): Promise<void> {
  const { pathname } = new URL(route.request().url());
  const method = route.request().method();
  if (await handleBaseApi(route, state, pathname)) return;
  if (await handleEvaluationAndConfigurationApi(route, state, pathname, method))
    return;
  if (await handleImprovementApi(route, state, pathname, method)) return;
  await route.fulfill({ status: 404, json: { detail: "Not found" } });
}

async function handleBaseApi(
  route: Route,
  state: FixtureState,
  pathname: string,
): Promise<boolean> {
  if (pathname === "/api/auth/me") {
    await route.fulfill({
      json: {
        handler_id: "HND-01",
        name: "Dana Whitfield",
        can_approve_over_limit: true,
      },
    });
    return true;
  }
  if (pathname === "/api/claims") {
    await route.fulfill({ json: [] });
    return true;
  }
  if (pathname === "/api/instructions") {
    await route.fulfill({
      json: {
        claim_instructions: "Read the policy wording and claims manual.",
      },
    });
    return true;
  }
  if (pathname === "/api/runs/current") {
    await route.fulfill({ json: null });
    return true;
  }
  if (pathname === "/api/settings") {
    await route.fulfill({ json: settingsResponse() });
    return true;
  }
  if (pathname === "/api/configuration/current") {
    await route.fulfill({
      json: {
        version: 1,
        instructions: "Read the policy wording and claim evidence.",
        model: "openai/gpt-6-luna",
        reasoning_effort: "low",
      },
    });
    return true;
  }
  if (pathname === "/api/recipes") {
    await route.fulfill({ json: recipeResponse(state) });
    return true;
  }
  return false;
}

async function handleEvaluationAndConfigurationApi(
  route: Route,
  state: FixtureState,
  pathname: string,
  method: string,
): Promise<boolean> {
  if (pathname === "/api/evaluations" && method === "GET") {
    state.evaluationReads += 1;
    if (state.evaluationReads <= 2) {
      await route.fulfill({ status: 503, json: { detail: "Try again" } });
    } else {
      await route.fulfill({ json: [evaluationResponse()] });
    }
    return true;
  }
  if (pathname === "/api/evaluations/run-visual-01" && method === "GET") {
    await route.fulfill({ json: evaluationResponse() });
    return true;
  }
  if (pathname === "/api/configuration") {
    state.configurationReads += 1;
    if (state.configurationReads <= 2) {
      await route.fulfill({ status: 503, json: { detail: "Try again" } });
    } else {
      await route.fulfill({ json: configurationResponse() });
    }
    return true;
  }
  return false;
}

async function handleImprovementApi(
  route: Route,
  state: FixtureState,
  pathname: string,
  method: string,
): Promise<boolean> {
  if (pathname === "/api/improvements" && method === "GET") {
    await roundList(route, state);
    return true;
  }
  if (pathname === "/api/improvements/start" && method === "POST") {
    state.rounds = [state.round];
    await route.fulfill({ json: state.round });
    return true;
  }
  if (pathname.endsWith("/decision") && method === "POST") {
    await handleDecision(route, state);
    return true;
  }
  return false;
}

async function roundList(route: Route, state: FixtureState): Promise<void> {
  if (state.rounds.length > 0 && state.round.status === "starting") {
    state.initialReads += 1;
    if (state.initialReads > 1) setConfigurationProposal(state.round);
  }
  await route.fulfill({ json: state.rounds });
}

async function handleDecision(
  route: Route,
  state: FixtureState,
): Promise<void> {
  const body = route.request().postDataJSON() as {
    decision: string;
    reason: string;
  };
  state.round.history.push({
    type: body.decision,
    reason: body.reason,
    handler: "Dana Whitfield",
    at: new Date().toISOString(),
  });
  if (body.decision === "reject") {
    setRevisedProposal(state.round);
  } else if (state.round.proposal?.type === "propose_recipe") {
    completeRecipe(state);
  } else {
    finishTrial(state.round);
  }
  await route.fulfill({ json: { status: state.round.status } });
}

function setConfigurationProposal(round: FixtureRound): void {
  round.status = "awaiting_approval";
  round.stage = "proposal";
  round.proposal = {
    type: "propose_change",
    model: "openai/gpt-6-luna",
    reasoning_effort: "low",
    instructions: "Review the policy exclusion before deciding.",
    reason: "The evaluation showed a missed exclusion.",
  };
}

function setRevisedProposal(round: FixtureRound): void {
  round.status = "awaiting_approval";
  round.proposal = {
    type: "propose_change",
    model: "openai/gpt-6-luna",
    reasoning_effort: "low",
    instructions: "Review the policy exclusion and compare the receipt.",
    reason: "I have addressed the handler's feedback.",
  };
}

function finishTrial(round: FixtureRound): void {
  round.status = "awaiting_recipe_approval";
  round.verdict_reached = true;
  round.kept = false;
  round.tried_version = 2;
  round.reason =
    "The candidate did not improve beyond noise; version 1 remains current.";
  round.held_out_before = {
    accuracy: 0.8,
    grade: 1.5,
    cost_per_claim: 0.08,
    seconds_per_claim: 12,
  };
  round.held_out_after = {
    accuracy: 0.8,
    grade: 1.5,
    cost_per_claim: 0.08,
    seconds_per_claim: 12,
  };
  round.proposal = {
    type: "propose_recipe",
    recipe: "Read results.\nUse read_results.",
    reason: "Make the evaluation step explicit.",
  };
}

function completeRecipe(state: FixtureState): void {
  state.recipeVersion = 2;
  state.round.status = "complete";
  state.round.stage = "complete";
  state.round.proposal = null;
}

function settingsResponse() {
  return {
    approval_limit: 1000,
    objectives: { accuracy: 0.6, grade: 1 },
    noise: {
      accuracy: 0.1,
      grade: 0.15,
      cost_per_claim: 0.15,
      seconds_per_claim: 0.15,
    },
    tolerance: {
      accuracy: 0.1,
      grade: 0.15,
      cost_per_claim: 1,
      seconds_per_claim: 0.25,
    },
    round_spend_limit: 0.5,
    evaluation_concurrency: 25,
    changed_by: "System",
    changed_at: "2026-12-16T10:00:00Z",
    models_allowed: {
      "openai/gpt-6-luna": {
        reasoning_efforts: ["low"],
        input_price_per_million: 0.1,
        output_price_per_million: 0.5,
      },
    },
  };
}

test("handler rejects and approves improvement proposals through a completed round", async ({
  page,
}) => {
  const state = fixtureState();
  await mockApi(page, state);
  await signIn(page);
  await reviewConfigurationProposal(page);
  await reviewRecipeProposal(page);
  await verifySavedStateAndAppearance(page);
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
});

test("captures every signed-in page in light and dark appearances", async ({
  page,
}, testInfo) => {
  const state = fixtureState();
  state.round.status = "complete";
  state.round.stage = "complete";
  state.round.tried_version = 2;
  state.round.verdict_reached = true;
  state.round.kept = true;
  state.round.reason = "The candidate met objectives and beat noise.";
  state.round.held_out_before = {
    accuracy: 0.8,
    grade: 1.8,
    cost_per_claim: 0.02,
    seconds_per_claim: 12,
  };
  state.round.held_out_after = {
    accuracy: 0.84,
    grade: 2.1,
    cost_per_claim: 0.018,
    seconds_per_claim: 11,
  };
  state.round.history = [
    {
      type: "approve",
      handler: "Dana Whitfield",
      reason: "The measured proposal is ready to test.",
    },
  ];
  state.rounds = [state.round];
  state.recipeVersion = 2;
  await page.setViewportSize({ width: 1440, height: 960 });
  await mockApi(page, state);
  await signIn(page);

  for (const theme of ["light", "dark"]) {
    await page.getByLabel("Appearance").selectOption(theme);
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await capturePage(page, {
      testInfo,
      theme,
      pageName: "claims",
      buttonName: "Claims",
    });
    await capturePage(page, {
      testInfo,
      theme,
      pageName: "scoreboard",
      buttonName: "Scoreboard",
      beforeCapture: async () => {
        await retryIfAvailable(page, "Retry loading evaluations", "Try again");
        await page.getByRole("button", { name: /queue.*whole/ }).click();
        await expect(page.getByText("Average explanation grade")).toBeVisible();
      },
    });
    await capturePage(page, {
      testInfo,
      theme,
      pageName: "configuration",
      buttonName: "Configuration",
      beforeCapture: async () => {
        await retryIfAvailable(
          page,
          "Retry loading configuration",
          "Try again",
        );
        await expect(page.getByText("Current version: 2")).toBeVisible();
      },
    });
    await capturePage(page, {
      testInfo,
      theme,
      pageName: "settings",
      buttonName: "Settings",
    });
    await expect(page.getByText("Allowed claim-agent models")).toBeVisible();
    await capturePage(page, {
      testInfo,
      theme,
      pageName: "improvement",
      buttonName: "Improvement",
    });
    await expect(page.getByText("Version 2 kept")).toBeVisible();
  }
});

interface CapturePageOptions {
  testInfo: { outputPath: (path: string) => string };
  theme: string;
  pageName: string;
  buttonName: string;
  beforeCapture?: () => Promise<void>;
}

async function capturePage(
  page: Page,
  { testInfo, theme, pageName, buttonName, beforeCapture }: CapturePageOptions,
): Promise<void> {
  await page.getByRole("button", { name: buttonName, exact: true }).click();
  await expect(
    page.getByRole("heading", { name: buttonName, exact: true }),
  ).toBeVisible();
  await beforeCapture?.();
  await page.screenshot({
    path: testInfo.outputPath(`${theme}-${pageName}.png`),
    fullPage: true,
    animations: "disabled",
  });
}

async function retryIfAvailable(
  page: Page,
  buttonName: string,
  expectedMessage: string,
): Promise<void> {
  const retry = page.getByRole("button", { name: buttonName });
  if (await retry.isVisible()) {
    await expect(page.getByRole("alert")).toContainText(expectedMessage);
    await retry.click();
  }
}

async function reviewConfigurationProposal(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Improvement" }).click();
  await page.getByRole("button", { name: "Start improvement round" }).click();
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByText("Measuring the current version")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Configuration proposal" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Review rejection" }).click();
  await page
    .getByLabel("Reason for rejection")
    .fill("Please address the policy wording directly.");
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(
    page.getByText("I have addressed the handler's feedback."),
  ).toBeVisible();
  await expect(
    page.getByText("Please address the policy wording directly."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Review approval" }).click();
  await page
    .getByLabel("Approval note")
    .fill("The revised proposal is ready to test.");
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(
    page.getByRole("heading", { name: "Recipe proposal" }),
  ).toBeVisible();
}

async function reviewRecipeProposal(page: Page): Promise<void> {
  await expect(page.getByText("Version 2 rolled back")).toBeVisible();
  await expect(page.getByText("$0.1200")).toBeVisible();
  await page.getByRole("button", { name: "Review approval" }).click();
  await page.getByLabel("Approval note").fill("Save the clearer recipe step.");
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByText("Round complete")).toBeVisible();
  await expect(
    page.getByText("Please address the policy wording directly."),
  ).toBeVisible();
  await expect(
    page.getByText("Make the evaluation step explicit."),
  ).toBeVisible();
  await expect(page.getByText("+Use read_results.")).toBeVisible();
}

async function verifySavedStateAndAppearance(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await page.getByLabel("Appearance").selectOption("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(
    page.getByRole("heading", { name: "Allowed claim-agent models" }),
  ).toBeVisible();
}
