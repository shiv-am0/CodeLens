import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import { DESCRIPTION, SITE_URL, TAGLINE } from "@/lib/site";
import "./globals.css";

// Downloaded at build time and served with the site: no request to Google at runtime.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono", display: "swap" });

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: `CodeLens: ${TAGLINE}`, template: "%s · CodeLens" },
  description: DESCRIPTION,
  keywords: ["code analysis", "CLI", "codebase documentation", "LLM", "RAG", "OpenAI", "Ollama", "MCP"],
  alternates: { canonical: "/" },
  openGraph: {
    type: "website",
    url: "/",
    siteName: "CodeLens",
    title: `CodeLens: ${TAGLINE}`,
    description: DESCRIPTION,
  },
  twitter: { card: "summary_large_image", title: `CodeLens: ${TAGLINE}`, description: DESCRIPTION },
};

export const viewport: Viewport = { themeColor: "#0f1117", colorScheme: "dark" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`dark ${inter.variable} ${mono.variable}`}>
      <body className="min-h-screen">{children}</body>
    </html>
  );
}
