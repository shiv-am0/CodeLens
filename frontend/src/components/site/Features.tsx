import { BookOpenCheck, Cpu, Languages, Lock, SquareTerminal, WifiOff } from "lucide-react";
import { Reveal } from "./Reveal";

const FEATURES = [
  {
    icon: WifiOff,
    title: "Local and offline-first",
    text: "Snapshots, search and saved answers live in SQLite on your machine. Reading them never needs the network.",
  },
  {
    icon: BookOpenCheck,
    title: "Answers you can check",
    text: "Every section and chat answer cites path:Lstart-Lend evidence. An answer without valid citations is marked failed and never served from the cache.",
  },
  {
    icon: Languages,
    title: "Understands many stacks",
    text: "Finds routes, entry points and models in Python, JavaScript/TypeScript, Java (Spring, JPA), Go (gin, GORM) and Rust (axum, sqlx).",
  },
  {
    icon: Cpu,
    title: "Your choice of model",
    text: "OpenAI in the cloud, or Ollama entirely on your machine. Strict offline mode blocks every network call.",
  },
  {
    icon: Lock,
    title: "Careful with secrets",
    text: "Your API key is read from the environment, never saved. .env files, key files and databases are never captured.",
  },
  {
    icon: SquareTerminal,
    title: "A terminal UI, and export anywhere",
    text: "codelens tui browses files, search results and saved answers, streams new ones and cancels with Esc. Export Markdown, JSON or a raw Mermaid diagram.",
  },
];

export function Features() {
  return (
    <section id="features" className="section">
      <Reveal>
        <p className="eyebrow">Features</p>
        <h2 className="heading">Built to be trusted with your code</h2>
      </Reveal>
      <ul className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map((feature, index) => (
          <li key={feature.title}>
            <Reveal delay={(index % 3) * 0.08} className="card-gradient h-full rounded-2xl p-6 transition-colors hover:border-accent/40">
              <feature.icon className="h-7 w-7 text-accent-400" aria-hidden="true" />
              <h3 className="mt-4 text-lg font-semibold">{feature.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-surface-300">{feature.text}</p>
            </Reveal>
          </li>
        ))}
      </ul>
    </section>
  );
}
