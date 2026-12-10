import { PERFORMANCE_DOC } from "@/lib/site";
import { Reveal } from "./Reveal";

// Measured with tests/load/load_test.py; see docs/performance.md for the method.
const NUMBERS = [
  { value: "1.2 ms", label: "cached analysis", detail: "p50 on a 325,000-line repository" },
  { value: "1.6 ms", label: "full-text search", detail: "p50, one client" },
  { value: "1,182/s", label: "searches", detail: "8 processes at once, 15 ms p95, 0 errors" },
  { value: "1,539/s", label: "files captured", detail: "10.9 MB of source in 0.41 s" },
];

export function Benchmarks() {
  return (
    <section id="performance" className="section">
      <Reveal>
        <p className="eyebrow">Performance</p>
        <h2 className="heading">Fast where it matters</h2>
      </Reveal>
      <dl className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
        {NUMBERS.map((number, index) => (
          <Reveal key={number.label} delay={index * 0.08} className="card-gradient rounded-2xl p-6">
            <dt className="text-sm text-surface-400">{number.label}</dt>
            <dd className="mt-2 text-3xl font-bold text-white">{number.value}</dd>
            <dd className="mt-2 text-xs text-surface-400">{number.detail}</dd>
          </Reveal>
        ))}
      </dl>
      <p className="mt-6 text-sm text-surface-500">
        Local benchmark on a 4-core laptop (Intel i7-1065G7, Python 3.13), with a stand-in model so only CodeLens is
        measured. Your numbers will differ.{" "}
        <a href={PERFORMANCE_DOC} className="text-accent-300 underline underline-offset-4">
          Method and full results
        </a>
      </p>
    </section>
  );
}
