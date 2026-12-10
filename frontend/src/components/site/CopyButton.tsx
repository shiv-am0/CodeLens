"use client";

import { useState } from "react";
import { Check, Copy } from "lucide-react";

/** Copies `text` to the clipboard and confirms it for sighted and screen-reader users. */
export function CopyButton({ text, label = "Copy command" }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard access can be denied (e.g. insecure context); the text stays selectable.
    }
  }

  return (
    <button
      type="button"
      onClick={copy}
      aria-label={label}
      className="shrink-0 rounded-lg p-2 text-surface-400 transition-colors hover:bg-surface-800 hover:text-surface-100"
    >
      {copied ? <Check className="h-4 w-4 text-emerald-400" aria-hidden="true" /> : <Copy className="h-4 w-4" aria-hidden="true" />}
      <span className="sr-only" aria-live="polite">
        {copied ? "Copied" : ""}
      </span>
    </button>
  );
}

/** A one-line shell command with a copy button. */
export function Command({ command }: { command: string }) {
  return (
    <div className="flex min-w-0 items-center justify-between gap-3 rounded-xl border border-surface-800 bg-surface-950/80 py-2 pl-4 pr-2 font-mono text-sm">
      <code className="min-w-0 whitespace-pre-wrap [overflow-wrap:anywhere]">
        <span className="select-none text-accent-400">$ </span>
        {command}
      </code>
      <CopyButton text={command} />
    </div>
  );
}
