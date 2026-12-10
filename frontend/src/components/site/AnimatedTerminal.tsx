"use client";

import { useEffect, useRef, useState } from "react";
import { useInView, useReducedMotion } from "framer-motion";
import type { TerminalStep } from "@/content/terminal";
import { cn } from "@/lib/utils";

const TYPE_MS = 32; // per character of a command
const LINE_MS = 90; // per output line
const STEP_PAUSE_MS = 900; // after a step's output
const LOOP_PAUSE_MS = 4000; // before starting over

type Progress = { step: number; typed: number; lines: number };

/** Total characters typed and lines shown so far, for each step. */
function visible(steps: TerminalStep[], progress: Progress) {
  return steps.slice(0, progress.step + 1).map((step, index) => {
    const current = index === progress.step;
    return {
      command: current ? step.command.slice(0, progress.typed) : step.command,
      output: current ? step.output.slice(0, progress.lines) : step.output,
      typing: current && progress.typed < step.command.length,
    };
  });
}

/**
 * Replays real terminal sessions: types each command, then prints its output line by
 * line, and loops. It only runs while on screen. With reduced motion it shows the whole
 * session at once. Screen readers get the full transcript instead of the animation.
 */
export function AnimatedTerminal({
  steps,
  title = "bash",
  className,
}: {
  steps: TerminalStep[];
  title?: string;
  className?: string;
}) {
  const reduceMotion = useReducedMotion();
  const container = useRef<HTMLDivElement>(null);
  const inView = useInView(container, { margin: "-80px" });
  const [progress, setProgress] = useState<Progress>({ step: 0, typed: 0, lines: 0 });

  useEffect(() => {
    if (reduceMotion || !inView) return;
    const step = steps[progress.step];
    let delay: number;
    let next: Progress;
    if (progress.typed < step.command.length) {
      delay = TYPE_MS;
      next = { ...progress, typed: progress.typed + 1 };
    } else if (progress.lines < step.output.length) {
      delay = progress.lines === 0 ? 350 : LINE_MS;
      next = { ...progress, lines: progress.lines + 1 };
    } else if (progress.step < steps.length - 1) {
      delay = STEP_PAUSE_MS;
      next = { step: progress.step + 1, typed: 0, lines: 0 };
    } else {
      delay = LOOP_PAUSE_MS;
      next = { step: 0, typed: 0, lines: 0 };
    }
    const timer = window.setTimeout(() => setProgress(next), delay);
    return () => window.clearTimeout(timer);
  }, [progress, steps, inView, reduceMotion]);

  const shown = reduceMotion
    ? visible(steps, { step: steps.length - 1, typed: Infinity, lines: Infinity })
    : visible(steps, progress);
  const transcript = steps.map((s) => [`$ ${s.command}`, ...s.output].join("\n")).join("\n");

  return (
    <div ref={container} className={cn("glass overflow-hidden rounded-2xl shadow-2xl shadow-accent/10", className)}>
      <div className="flex items-center gap-2 border-b border-surface-700/60 px-4 py-3" aria-hidden="true">
        <span className="h-3 w-3 rounded-full bg-red-400/80" />
        <span className="h-3 w-3 rounded-full bg-amber-400/80" />
        <span className="h-3 w-3 rounded-full bg-emerald-400/80" />
        <span className="ml-2 font-mono text-xs text-surface-400">{title}</span>
      </div>
      <pre className="sr-only">{transcript}</pre>
      <div
        aria-hidden="true"
        className={cn(
          "flex flex-col justify-end p-4 font-mono text-[12.5px] leading-relaxed sm:p-5 sm:text-sm",
          // Animated: a fixed height so the page never jumps, with older lines fading out at
          // the top. Reduced motion: no animation, so grow to show the whole session.
          reduceMotion
            ? "min-h-[22rem]"
            : "h-[22rem] overflow-hidden [mask-image:linear-gradient(to_bottom,transparent,black_3rem)]",
        )}
      >
        {shown.map((step, index) => (
          <div key={index} className="mb-3 last:mb-0">
            <div className="whitespace-pre-wrap [overflow-wrap:anywhere] text-surface-100">
              <span className="select-none text-accent-400">$ </span>
              {step.command}
              {step.typing || (index === shown.length - 1 && step.output.length === 0 && !reduceMotion) ? (
                <span className="ml-0.5 inline-block h-4 w-2 translate-y-0.5 animate-pulse bg-surface-200" />
              ) : null}
            </div>
            {step.output.map((line, i) => (
              <div key={i} className="whitespace-pre-wrap [overflow-wrap:anywhere] text-surface-400">
                {line || " "}
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
