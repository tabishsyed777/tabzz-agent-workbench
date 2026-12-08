// @vitest-environment jsdom
import { afterEach, expect, test, vi } from "vitest";
import { cleanup, render, screen, fireEvent } from "@testing-library/react";
import { App } from "./main";
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
test("displays login feedback on unauthorized access", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      json: async () => ({ detail: "Invalid access token" }),
    })),
  );
  render(<App />);
  fireEvent.change(screen.getByLabelText("Access token"), {
    target: { value: "wrong" },
  });
  fireEvent.click(screen.getByText("Unlock workbench"));
  expect(await screen.findByRole("alert")).toHaveProperty(
    "textContent",
    "Invalid access token",
  );
});
test("defaults to free simulation and requires explicit live consent", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({ ok: true, json: async () => [] })),
  );
  render(<App />);
  const mode = await screen.findByLabelText("Execution mode");
  expect((mode as HTMLSelectElement).value).toBe("simulation");
  fireEvent.change(mode, { target: { value: "live" } });
  expect((screen.getByRole("checkbox") as HTMLInputElement).required).toBe(
    true,
  );
});

test("inspects final evidence and approves project delivery", async () => {
  const sample = {
    id: "project-1",
    name: "Scheduler",
    mode: "simulation",
    prompt: "Check settings",
    state: "AWAITING_APPROVAL",
    step: 6,
    repairs: 1,
    control: "",
    error: "",
    attempts: [],
    tests: [{ id: 1, report: '{"passed":true}' }],
    events: [
      {
        seq: 8,
        kind: "REVIEW_COMPLETED",
        stage: 5,
        time: "now",
        message: "Final ready",
      },
    ],
    artifacts: [
      { id: 6, stage: 5, sha: "cafe", created: "now", manifest: "{}" },
    ],
  };
  vi.stubGlobal(
    "EventSource",
    class {
      close() {}
    },
  );
  vi.stubGlobal("confirm", () => true);
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      let value: unknown = {};
      if (path === "/api/projects") value = [sample];
      if (path === "/api/settings") value = { templates: [], workers: [] };
      if (path.endsWith("/approve")) sample.state = "COMPLETED";
      if (path.endsWith("/project-1")) value = { ...sample };
      return { ok: true, json: async () => value };
    }),
  );
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Projects" }));
  fireEvent.click(await screen.findByRole("button", { name: /Scheduler/ }));
  expect(await screen.findByText("AWAITING APPROVAL")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Artifacts" }));
  expect(screen.queryByText("Download ZIP")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Test reports" }));
  expect(screen.getByText(/"passed": true/)).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Execution logs" }));
  fireEvent.change(screen.getByLabelText("Search events"), {
    target: { value: "unmatched" },
  });
  expect(screen.queryByText("REVIEW_COMPLETED")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Project" }));
  fireEvent.click(screen.getByText("Approve delivery"));
  expect(await screen.findByText("COMPLETED")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Artifacts" }));
  expect(screen.getByText("Download ZIP").getAttribute("href")).toBe(
    "/api/projects/project-1/artifacts/6",
  );
});

test("edits saved worker configuration and role templates", async () => {
  const fetcher = vi.fn(async (path: string, options?: RequestInit) => ({
    ok: true,
    json: async () =>
      path === "/api/settings"
        ? {
            workers: [
              {
                id: 1,
                model: "example",
                tokens: 500,
                timeout: 40,
                enabled: true,
              },
            ],
            templates: [{ stage: 0, body: "Review" }],
          }
        : path === "/api/projects"
          ? []
          : options
            ? { model: "example" }
            : {},
  }));
  vi.stubGlobal("fetch", fetcher);
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Workers" }));
  fireEvent.change(await screen.findByLabelText("Model ID"), {
    target: { value: "example-2" },
  });
  fireEvent.click(screen.getByText("Save connection"));
  expect(await screen.findByText("Configuration saved")).toBeDefined();
  fireEvent.click(screen.getByText("Test saved connection"));
  expect(
    await screen.findByText("Model lookup verified for example"),
  ).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Prompt templates" }));
  fireEvent.change(screen.getByLabelText("Independent reviewer"), {
    target: { value: "Updated review" },
  });
  fireEvent.click(screen.getByText("Save template"));
  expect(await screen.findByText("Template saved")).toBeDefined();
});
