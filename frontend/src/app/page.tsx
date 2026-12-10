import { Code2, Github, Terminal } from "lucide-react";

const REPOSITORY = "https://github.com/shiv-am0/CodeLens";

// A static placeholder while CodeLens moves from a hosted app to a CLI. The full
// marketing site (install guide, demos, MCP) replaces this page in a later phase.
export default function Home() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-6 py-16 text-center">
      <div className="mb-8 flex items-center gap-3">
        <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent">
          <Code2 className="h-6 w-6 text-white" aria-hidden="true" />
        </span>
        <span className="text-2xl font-semibold tracking-tight">CodeLens</span>
      </div>

      <h1 className="max-w-3xl text-4xl font-bold leading-tight sm:text-5xl">
        Understand any codebase <span className="text-gradient">from your terminal</span>
      </h1>
      <p className="mt-6 max-w-2xl text-lg text-surface-300">
        CodeLens is a command-line tool that snapshots a repository on your machine, searches it offline and
        writes citation-backed explanations of its architecture, API and database with OpenAI or a local
        Ollama model.
      </p>

      <div className="glass mt-10 flex max-w-xl items-start gap-3 rounded-xl px-5 py-4 text-left">
        <Terminal className="mt-0.5 h-5 w-5 shrink-0 text-accent" aria-hidden="true" />
        <p className="text-sm text-surface-300">
          <span className="font-medium text-surface-100">Install guide coming soon.</span> CodeLens is being
          published to PyPI. Until then, follow the README to install it from source.
        </p>
      </div>

      <a href={REPOSITORY} className="btn-primary mt-8 inline-flex items-center gap-2">
        <Github className="h-4 w-4" aria-hidden="true" />
        View on GitHub
      </a>
    </main>
  );
}
