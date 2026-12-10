import { Bell, Plug } from "lucide-react";
import { RELEASES } from "@/lib/site";
import { Reveal } from "./Reveal";

const TOOLS = ["open_repository", "search_code", "read_source", "get_context", "list_sessions", "read_artifact", "save_artifact"];

export function Mcp() {
  return (
    <section id="mcp" className="section">
      <Reveal className="relative overflow-hidden rounded-3xl border border-accent/30 bg-gradient-to-br from-accent/15 via-surface-900 to-surface-950 p-8 sm:p-12">
        <span className="inline-flex items-center gap-2 rounded-full bg-amber-400/15 px-3 py-1 text-sm font-medium text-amber-300">
          <span className="h-2 w-2 animate-pulse rounded-full bg-amber-300" aria-hidden="true" />
          Coming soon
        </span>
        <div className="mt-6 flex items-start gap-4">
          <Plug className="mt-1 h-8 w-8 shrink-0 text-accent-300" aria-hidden="true" />
          <div>
            <h2 className="text-3xl font-bold tracking-tight">CodeLens for AI assistants (MCP)</h2>
            <p className="mt-4 max-w-2xl text-surface-300">
              An MCP server will let Claude Code, Codex and other MCP clients use your CodeLens snapshots directly:
              search the code, read exact lines, and save their findings back, without re-reading the whole repository
              every time.
            </p>
          </div>
        </div>
        <p className="mt-8 text-sm font-medium text-surface-200">Planned tools</p>
        <ul className="mt-3 flex flex-wrap gap-2">
          {TOOLS.map((tool) => (
            <li key={tool} className="rounded-lg border border-surface-700 bg-surface-900/70 px-3 py-1 font-mono text-xs text-surface-300">
              {tool}
            </li>
          ))}
        </ul>
        <a href={RELEASES} className="btn-secondary mt-8">
          <Bell className="h-4 w-4" aria-hidden="true" /> Follow releases on GitHub
        </a>
      </Reveal>
    </section>
  );
}
