"use client";

import { useRef, useState } from "react";
import { Command } from "./CopyButton";
import { Reveal } from "./Reveal";

const METHODS = [
  { id: "pipx", label: "pipx", command: "pipx install codelens-terminal", note: "Recommended: an isolated install that puts the codelens command on your PATH." },
  { id: "uv", label: "uv", command: "uv tool install codelens-terminal", note: "The same isolated install, using uv." },
  { id: "pip", label: "pip", command: "pip install codelens-terminal", note: "Inside a virtual environment you manage yourself." },
];

/** Accessible tabs: arrow keys move between install methods. */
export function Install() {
  const [active, setActive] = useState(0);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);

  function onKeyDown(event: React.KeyboardEvent) {
    const offset = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!offset) return;
    const next = (active + offset + METHODS.length) % METHODS.length;
    setActive(next);
    tabs.current[next]?.focus();
  }

  const method = METHODS[active];
  return (
    <section id="install" className="section">
      <Reveal>
        <p className="eyebrow">Install</p>
        <h2 className="heading">Up and running in a minute</h2>
        <p className="mt-4 max-w-2xl text-surface-300">
          CodeLens needs Python 3.12 or newer on Linux or macOS. The package is called{" "}
          <code className="font-mono text-accent-300">codelens-terminal</code>; the command it installs is{" "}
          <code className="font-mono text-accent-300">codelens</code>.
        </p>
      </Reveal>
      <div className="mt-10 grid gap-6 lg:grid-cols-2">
        <Reveal className="card-gradient min-w-0 rounded-2xl p-6">
          <h3 className="font-semibold">1. Install</h3>
          <div role="tablist" aria-label="Install method" className="mt-4 flex gap-2" onKeyDown={onKeyDown}>
            {METHODS.map((m, i) => (
              <button
                key={m.id}
                ref={(el) => {
                  tabs.current[i] = el;
                }}
                role="tab"
                id={`tab-${m.id}`}
                aria-selected={i === active}
                aria-controls="install-panel"
                tabIndex={i === active ? 0 : -1}
                onClick={() => setActive(i)}
                className={`rounded-lg px-4 py-1.5 font-mono text-sm transition-colors ${
                  i === active ? "bg-accent-600 text-white" : "bg-surface-800 text-surface-300 hover:text-white"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
          <div role="tabpanel" id="install-panel" aria-labelledby={`tab-${method.id}`} className="mt-4">
            <Command command={method.command} />
            <p className="mt-3 text-sm text-surface-400">{method.note}</p>
          </div>
          <div className="mt-6">
            <Command command="codelens doctor" />
            <p className="mt-3 text-sm text-surface-400">Checks your data folders, SQLite search support and Git.</p>
          </div>
        </Reveal>
        <Reveal delay={0.1} className="card-gradient min-w-0 rounded-2xl p-6">
          <h3 className="font-semibold">2. Choose a model</h3>
          <p className="mt-4 text-sm text-surface-300">OpenAI: your key is read from the environment and never stored.</p>
          <div className="mt-3 space-y-2">
            <Command command="export OPENAI_API_KEY=sk-..." />
            <Command command="codelens setup --provider openai --model gpt-5.5" />
          </div>
          <p className="mt-6 text-sm text-surface-300">Or Ollama, fully on your machine:</p>
          <div className="mt-3">
            <Command command="codelens setup --provider ollama --model llama3.2" />
          </div>
          <p className="mt-3 text-sm text-surface-400">
            Reasoning models think before they answer; give them room with <code className="whitespace-nowrap font-mono">--output-tokens 8192</code>.
          </p>
        </Reveal>
      </div>
    </section>
  );
}
