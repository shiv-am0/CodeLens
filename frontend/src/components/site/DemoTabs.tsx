"use client";

import { useState } from "react";
import { useReducedMotion } from "framer-motion";
import type { Demo } from "@/content/demos";
import { AnimatedTerminal } from "./AnimatedTerminal";

export function DemoTabs({ demos }: { demos: Demo[] }) {
  const [active, setActive] = useState(0);
  const reduceMotion = useReducedMotion();
  const demo = demos[active];

  return (
    <div>
      {demos.length > 1 ? (
        <div role="tablist" aria-label="Demos" className="mb-6 flex flex-wrap gap-2">
          {demos.map((d, i) => (
            <button
              key={d.id}
              role="tab"
              id={`demo-tab-${d.id}`}
              aria-selected={i === active}
              aria-controls="demo-panel"
              onClick={() => setActive(i)}
              className={`rounded-lg px-4 py-2 text-sm font-medium transition-colors ${
                i === active ? "bg-accent-600 text-white" : "bg-surface-800 text-surface-300 hover:text-white"
              }`}
            >
              {d.title}
            </button>
          ))}
        </div>
      ) : null}
      <div role={demos.length > 1 ? "tabpanel" : undefined} id="demo-panel" aria-labelledby={demos.length > 1 ? `demo-tab-${demo.id}` : undefined}>
        <p className="mb-4 text-surface-300">{demo.description}</p>
        {demo.media ? (
          // key: a new element per demo, so switching tabs loads the right video.
          <video
            key={demo.id}
            className="w-full rounded-2xl border border-surface-800"
            poster={demo.media.poster}
            controls
            muted
            playsInline
            loop
            autoPlay={!reduceMotion}
            preload="none"
            aria-label={`${demo.title}: terminal recording`}
          >
            <source src={demo.media.webm} type="video/webm" />
            <source src={demo.media.mp4} type="video/mp4" />
          </video>
        ) : demo.script ? (
          <AnimatedTerminal key={demo.id} steps={demo.script} title="~/projects/shop" />
        ) : null}
      </div>
    </div>
  );
}
