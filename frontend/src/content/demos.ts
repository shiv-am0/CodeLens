import { browseFiles, type TerminalStep } from "./terminal";

// Demos for the "See it in action" section. A demo with `media` appears only once
// its recording exists in public/media (made by `npm run media`, see media/README.md);
// a demo with `script` is replayed by the animated terminal and always appears.
export type Demo = {
  id: string;
  title: string;
  description: string;
  media?: { webm: string; mp4: string; poster: string };
  script?: TerminalStep[];
};

const recording = (name: string) => ({
  webm: `/media/${name}.webm`,
  mp4: `/media/${name}.mp4`,
  poster: `/media/${name}.png`,
});

export const demos: Demo[] = [
  {
    id: "browse",
    title: "Capture and search",
    description: "Snapshot a repository, list its files and search it, all offline.",
    script: browseFiles,
  },
  {
    id: "analyze",
    title: "Analyze",
    description: "Generate the API section with citations to exact files and lines.",
    media: recording("analyze"),
  },
  {
    id: "ask",
    title: "Ask",
    description: "Ask a question and get a streamed answer grounded in the source.",
    media: recording("ask"),
  },
];
