// Terminal sessions replayed by <AnimatedTerminal>. Every line is real output from
// CodeLens and pipx, captured on 2026-12-10 against the Go "shop" fixture in
// tests/eval/fixtures/go (the version lines from a fresh 0.3.1 install; the other
// output is unchanged between 0.3.0 and 0.3.1). Edits: the local path is shown as ~/projects/shop, long
// output is cut where "…" appears, and pipx's PATH notes are omitted.

export type TerminalStep = { command: string; output: string[] };

const SESSION = "5758b88e704c474c8eac8ef5edeef20a";

export const installAndSearch: TerminalStep[] = [
  {
    command: "pipx install codelens-terminal",
    output: [
      "  installed package codelens-terminal 0.3.1, installed using Python 3.14.8",
      "  These apps are now globally available",
      "    - codelens",
      "done! ✨ 🌟 ✨",
    ],
  },
  {
    command: "cd ~/projects/shop && codelens open .",
    output: [`session_id: ${SESSION}`, "source: ~/projects/shop", "kind: local"],
  },
  {
    command: `codelens search ${SESSION} items`,
    output: [
      "internal/api/routes.go  lines 1–71",
      "…",
      "func Register(r *gin.Engine, db *gorm.DB) {",
      '\tr.GET("/items", listItems(db))',
      '\tr.POST("/items", createItem(db))',
      '\tr.GET("/items/:id", getItem(db))',
      "…",
    ],
  },
];

export const browseFiles: TerminalStep[] = [
  { command: "codelens --version", output: ["codelens 0.3.1"] },
  {
    command: `codelens files ${SESSION} --limit 3`,
    output: [
      "path: README.md",
      "size: 190",
      "coverage: full",
      "line_count: 12",
      "",
      "path: docs/DESIGN.md",
      "size: 453",
      "…",
    ],
  },
  installAndSearch[2],
];
