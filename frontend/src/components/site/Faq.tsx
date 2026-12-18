import { ChevronDown } from "lucide-react";
import { Reveal } from "./Reveal";

const QUESTIONS = [
  {
    q: "Is my code sent anywhere?",
    a: "Capturing, browsing and searching happen entirely on your machine. When you run analyze or ask with OpenAI, the selected source passages and recent conversation are sent to OpenAI, which may retain data under its own policies. With Ollama, nothing leaves your machine.",
  },
  {
    q: "What does it cost?",
    a: "CodeLens is free and MIT licensed. With OpenAI you pay for the tokens you use; cached sections are reused for free. With Ollama it costs nothing.",
  },
  {
    q: "Which models work?",
    a: "Any OpenAI Chat Completions model that supports streaming, and any model installed in your Ollama. Reasoning models need a larger output budget (--output-tokens).",
  },
  {
    q: "Does it work offline?",
    a: "Yes. With --offline or CODELENS_OFFLINE=1 nothing touches the network, including local Ollama, and every saved snapshot, answer and export stays available.",
  },
  {
    q: "Which systems are supported?",
    a: "Python 3.12, 3.13 and 3.14 on Linux, tested in CI. macOS should work but is not tested yet. Windows is not supported yet.",
  },
  {
    q: "Can my AI assistant use CodeLens?",
    a: "Yes. Install it with the MCP extra (pipx install 'codelens-terminal[mcp]') and register it with your assistant, for example claude mcp add codelens -- codelens mcp serve. The assistant can then search and read your snapshots, get CodeLens's evidence for a question, and save cited answers, using its own model.",
  },
  {
    q: "Is there a full-screen interface?",
    a: "Yes. Install the TUI extra (pipx install 'codelens-terminal[tui]') and run codelens tui. It shows your sessions, a file tree, search and the eight sections, generates and chats with live streaming, and works with the keyboard alone.",
  },
  {
    q: "How is this different from pasting code into a chatbot?",
    a: "CodeLens keeps an exact snapshot, picks the most relevant passages itself, and makes the model cite the files and lines it used, so you can check every claim. Answers are saved, versioned and exportable.",
  },
];

export function Faq() {
  return (
    <section id="faq" className="section">
      <Reveal>
        <p className="eyebrow">FAQ</p>
        <h2 className="heading">Questions</h2>
      </Reveal>
      <div className="mt-10 divide-y divide-surface-800 rounded-2xl border border-surface-800">
        {QUESTIONS.map((item) => (
          <details key={item.q} className="group px-6 py-5">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium [&::-webkit-details-marker]:hidden">
              {item.q}
              <ChevronDown className="h-5 w-5 shrink-0 text-surface-400 transition-transform group-open:rotate-180" aria-hidden="true" />
            </summary>
            <p className="mt-3 text-sm leading-relaxed text-surface-300">{item.a}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
