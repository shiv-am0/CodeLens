import type { NextConfig } from "next";

// A fully static site: `next build` writes plain HTML, CSS and JS to out/, which
// Vercel serves from its CDN. There is no server and no backend.
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
};

export default nextConfig;
