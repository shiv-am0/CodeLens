import { Plug, ShieldCheck } from "lucide-react";
import { Command } from "./CopyButton";
import { Reveal } from "./Reveal";

const TOOLS = [
  { name: "open_repository", text: "Snapshot a local folder or public GitHub repo" },
  { name: "search_code", text: "Full-text search across the snapshot" },
  { name: "read_source", text: "Exact, line-numbered reads" },
  { name: "get_context", text: "CodeLens's selected evidence, labelled E1, E2…" },
  { name: "save_artifact", text: "Save a cited answer to read later in the terminal" },
  { name: "read_artifact", text: "Read saved answers back" },
];

export function Mcp() {
  return (
    <section id="mcp" className="section">
      <Reveal className="relative overflow-hidden rounded-3xl border border-accent/30 bg-gradient-to-br from-accent/15 via-surface-900 to-surface-950 p-8 sm:p-12">
        <span className="inline-flex items-center gap-2 rounded-full bg-emerald-400/15 px-3 py-1 text-sm font-medium text-emerald-300">
          <span className="h-2 w-2 rounded-full bg-emerald-300" aria-hidden="true" />
          New
        </span>
        <div className="mt-6 flex items-start gap-4">
          <Plug className="mt-1 h-8 w-8 shrink-0 text-accent-300" aria-hidden="true" />
          <div>
            <h2 className="text-3xl font-bold tracking-tight">Use CodeLens from your AI assistant (MCP)</h2>
            <p className="mt-4 max-w-2xl text-surface-300">
              Claude Code, Codex and other MCP clients can search your snapshots, read exact lines, get CodeLens&apos;s
              evidence for a question, and save cited answers you can read later in the terminal. Your assistant writes
              with its own model, so no OpenAI key is needed.
            </p>
          </div>
        </div>

        <div className="mt-10 grid gap-8 lg:grid-cols-2">
          <div className="min-w-0 space-y-6">
            <div>
              <p className="text-sm font-medium text-surface-200">1. Install with the MCP extra</p>
              <div className="mt-3">
                <Command command="pipx install 'codelens-terminal[mcp]'" />
              </div>
            </div>
            <div>
              <p className="text-sm font-medium text-surface-200">2. Register it, from your project folder</p>
              <div className="mt-3 space-y-2">
                <Command command="claude mcp add codelens -- codelens mcp serve" />
                <Command command="codex mcp add codelens -- codelens mcp serve" />
              </div>
            </div>
            <p className="flex gap-3 text-sm text-surface-400">
              <ShieldCheck className="h-5 w-5 shrink-0 text-emerald-300" aria-hidden="true" />
              <span>
                Local capture is limited to your project folder (allow more with{" "}
                <code className="font-mono text-surface-300">--allow</code>). Every citation in a saved answer is checked
                against the snapshot.
              </span>
            </p>
          </div>
          <div className="min-w-0">
            <p className="text-sm font-medium text-surface-200">Tools your assistant gets</p>
            <ul className="mt-3 grid gap-2 sm:grid-cols-2">
              {TOOLS.map((tool) => (
                <li key={tool.name} className="rounded-xl border border-surface-700 bg-surface-900/70 px-4 py-3">
                  <code className="font-mono text-xs text-accent-300">{tool.name}</code>
                  <p className="mt-1 text-sm text-surface-300">{tool.text}</p>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </Reveal>
    </section>
  );
}
