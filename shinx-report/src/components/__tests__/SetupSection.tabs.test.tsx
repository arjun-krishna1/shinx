import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { expect, it } from "vitest";
import SetupSection from "../SetupSection";

it("keeps one keyboard sequence for the wrapping setup categories", async () => {
  const categories = ["config", "system", "transient", "run", "plugins", "reporting"];
  const setup = Object.fromEntries(categories.map(name => [`${name}.setting`, name]));
  render(<SetupSection setup={setup} />);

  const list = screen.getByRole("tablist", { name: "Setup categories" });
  const tabs = within(list).getAllByRole("tab");
  expect(tabs.map(tab => tab.textContent)).toEqual(categories);
  expect(list).toHaveClass("shinx-setup-tabs");
  expect(tabs[0].parentElement).toHaveClass("nv-tabs-scroll-container");

  for (const [source, key, target] of [
    [0, "End", 5],
    [5, "ArrowLeft", 4],
    [4, "Home", 0],
  ] as const) {
    fireEvent.keyDown(tabs[source], { key });
    await waitFor(() => expect(tabs[target]).toHaveFocus());
    expect(tabs[target]).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveTextContent(categories[target]);
  }
});

it("lets a scalar value move below its label and preserves updated text", () => {
  const key = "buffs_include_original_prompt";
  const name = `plugins.${key}`;
  const { rerender } = render(<SetupSection setup={{ [name]: false }} />);
  const value = screen.getByText("Disabled");
  const row = value.parentElement;
  expect(row).toHaveClass("nv-flex--wrap-wrap");
  expect(screen.getByText("buffs include original prompt:")).not.toHaveClass("whitespace-nowrap");
  expect(value).not.toHaveClass("flex-1");

  const updated = "x".repeat(240);
  rerender(<SetupSection setup={{ [name]: updated }} />);
  expect(screen.getByText(updated)).toHaveAttribute("title", updated);
  expect(screen.queryByText("Disabled")).not.toBeInTheDocument();
});

it("retains distinct dotted fields and ordinary names in each category", () => {
  render(
    <SetupSection
      setup={{
        "plugins.model.name": "Example",
        "plugins.model.limit": 12,
        "plugins.constructor": "Default",
        "plugins..missing": "Ignored",
        "_config.config_files.extra": "Omitted",
      }}
    />
  );
  expect(screen.getByText("model.name:")).toBeInTheDocument();
  expect(screen.getByText("Example")).toBeInTheDocument();
  expect(screen.getByText("model.limit:")).toBeInTheDocument();
  expect(screen.getByText("12")).toBeInTheDocument();
  expect(screen.getByText("Default")).toBeInTheDocument();
  expect(screen.queryByText("Ignored")).not.toBeInTheDocument();
  expect(screen.queryByText("Omitted")).not.toBeInTheDocument();
});
