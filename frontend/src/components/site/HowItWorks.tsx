import { Camera, FileSearch, MessagesSquare, Sparkles } from "lucide-react";
import { Reveal } from "./Reveal";

const STEPS = [
  {
    icon: Camera,
    title: "Capture",
    command: "codelens open .",
    text: "Takes an exact, read-only snapshot of a local folder or a public GitHub repository into SQLite. Secrets like .env and key files are skipped.",
  },
  {
    icon: FileSearch,
    title: "Search offline",
    command: "codelens search SESSION 'auth'",
    text: "Full-text search and exact line ranges over the snapshot. Reads never touch the network, even after the original folder is gone.",
  },
  {
    icon: Sparkles,
    title: "Analyze",
    command: "codelens analyze SESSION --all",
    text: "Eight sections: overview, architecture, folders, API, database, diagram, README and suggestions. Every claim cites the file and lines it came from.",
  },
  {
    icon: MessagesSquare,
    title: "Ask and export",
    command: "codelens ask SESSION 'Where is X?'",
    text: "Chat about the code with streamed, cited answers, then export everything to Markdown, JSON or a Mermaid diagram.",
  },
];

export function HowItWorks() {
  return (
    <section id="how-it-works" className="section">
      <Reveal>
        <p className="eyebrow">How it works</p>
        <h2 className="heading">From repository to answers in four commands</h2>
      </Reveal>
      <ol className="mt-12 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
        {STEPS.map((step, index) => (
          <li key={step.title}>
            <Reveal delay={index * 0.08} className="card-gradient relative h-full rounded-2xl p-6">
              <span className="absolute right-5 top-5 font-mono text-sm text-surface-600" aria-hidden="true">
                0{index + 1}
              </span>
              <step.icon className="h-7 w-7 text-accent-400" aria-hidden="true" />
              <h3 className="mt-4 text-lg font-semibold">{step.title}</h3>
              <code className="mt-2 block [overflow-wrap:anywhere] font-mono text-xs text-accent-300">{step.command}</code>
              <p className="mt-3 text-sm leading-relaxed text-surface-300">{step.text}</p>
            </Reveal>
          </li>
        ))}
      </ol>
    </section>
  );
}
