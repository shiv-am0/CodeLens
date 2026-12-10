import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "CodeLens - Understand any codebase from your terminal",
  description:
    "A command-line tool that snapshots a repository locally, searches it offline and writes citation-backed explanations with OpenAI or Ollama.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen">{children}</body>
    </html>
  );
}
