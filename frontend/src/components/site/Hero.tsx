import { ArrowRight, Github } from "lucide-react";
import { installAndSearch } from "@/content/terminal";
import { PYPI, REPOSITORY, TAGLINE } from "@/lib/site";
import { AnimatedTerminal } from "./AnimatedTerminal";
import { Command } from "./CopyButton";
import { Reveal } from "./Reveal";

export function Hero() {
  return (
    <section id="top" className="relative overflow-hidden">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-40 left-1/2 h-[36rem] w-[60rem] -translate-x-1/2 rounded-full bg-accent/20 blur-3xl"
      />
      <div className="section relative grid items-center gap-12 !pt-16 lg:grid-cols-2 lg:!pt-24">
        {/* Painted immediately, no entrance animation: this text is the largest content on first load. */}
        <div className="min-w-0">
          <a
            href={PYPI}
            className="inline-flex items-center gap-2 rounded-full border border-accent/30 bg-accent/10 px-3 py-1 text-sm text-accent-200"
          >
            Now on PyPI <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
          <h1 className="mt-6 text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl lg:text-6xl">
            <span className="text-gradient">{TAGLINE}</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg text-surface-300">
            CodeLens snapshots a repository on your machine, searches it offline, and writes explanations of its
            architecture, API and database that cite the exact files and lines they came from. Use OpenAI, or keep
            everything local with Ollama.
          </p>
          <div className="mt-8 max-w-md">
            <Command command="pipx install codelens-terminal" />
          </div>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <a href="#install" className="btn-primary">
              Get started <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </a>
            <a href={REPOSITORY} className="btn-secondary">
              <Github className="h-4 w-4" aria-hidden="true" /> Star on GitHub
            </a>
          </div>
          <div className="mt-6 flex flex-wrap gap-2">
            {/* Live badges from shields.io: always show the current release. */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="https://img.shields.io/pypi/v/codelens-terminal?color=6366f1&label=PyPI" alt="Latest version on PyPI" height={20} />
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="https://img.shields.io/pypi/pyversions/codelens-terminal?color=4f46e5" alt="Supported Python versions" height={20} />
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="https://img.shields.io/badge/license-MIT-4338ca" alt="MIT license" height={20} />
          </div>
        </div>
        <Reveal delay={0.15} className="min-w-0">
          <AnimatedTerminal steps={installAndSearch} title="~/projects/shop" />
        </Reveal>
      </div>
    </section>
  );
}
