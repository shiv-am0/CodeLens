import { existsSync } from "node:fs";
import path from "node:path";
import { demos, type Demo } from "@/content/demos";
import { DemoTabs } from "./DemoTabs";
import { Reveal } from "./Reveal";

/** True when every file of a recording is in public/. Checked once, at build time. */
function recorded(demo: Demo): boolean {
  if (!demo.media) return false;
  const files = [demo.media.webm, demo.media.mp4, demo.media.poster];
  return files.every((file) => existsSync(path.join(process.cwd(), "public", file)));
}

export function Demos() {
  // Recordings appear once `npm run media` has produced them; scripted demos always do.
  const available = demos.filter((demo) => demo.script || recorded(demo));
  return (
    <section id="demo" className="section">
      <Reveal>
        <p className="eyebrow">See it in action</p>
        <h2 className="heading">Real commands, real output</h2>
      </Reveal>
      <Reveal delay={0.1} className="mt-10">
        <DemoTabs demos={available} />
      </Reveal>
    </section>
  );
}
