"use client";

import { useEffect, useState } from "react";
import { Github, Menu, X } from "lucide-react";
import { REPOSITORY } from "@/lib/site";
import { Logo } from "./Logo";

const LINKS = [
  { href: "#how-it-works", label: "How it works" },
  { href: "#install", label: "Install" },
  { href: "#features", label: "Features" },
  { href: "#mcp", label: "MCP" },
  { href: "#faq", label: "FAQ" },
];

export function Header() {
  const [open, setOpen] = useState(false);

  // Close the mobile menu on Escape, and when the screen widens past the mobile layout.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    const wide = window.matchMedia("(min-width: 768px)");
    const onResize = () => wide.matches && setOpen(false);
    window.addEventListener("keydown", onKey);
    wide.addEventListener("change", onResize);
    return () => {
      window.removeEventListener("keydown", onKey);
      wide.removeEventListener("change", onResize);
    };
  }, []);

  return (
    <header className="sticky top-0 z-50 border-b border-surface-800/80 bg-surface-950/80 backdrop-blur-xl">
      <nav className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5 sm:px-8" aria-label="Main">
        <a href="#top" aria-label="CodeLens home">
          <Logo />
        </a>
        <ul className="hidden items-center gap-7 text-sm text-surface-300 md:flex">
          {LINKS.map((link) => (
            <li key={link.href}>
              <a href={link.href} className="transition-colors hover:text-white">
                {link.label}
              </a>
            </li>
          ))}
        </ul>
        <div className="flex items-center gap-2">
          <a href={REPOSITORY} className="btn-secondary hidden !px-4 !py-2 text-sm sm:inline-flex">
            <Github className="h-4 w-4" aria-hidden="true" />
            GitHub
          </a>
          <button
            type="button"
            className="rounded-lg p-2 text-surface-300 hover:bg-surface-800 md:hidden"
            aria-expanded={open}
            aria-controls="mobile-menu"
            aria-label={open ? "Close menu" : "Open menu"}
            onClick={() => setOpen((value) => !value)}
          >
            {open ? <X className="h-6 w-6" aria-hidden="true" /> : <Menu className="h-6 w-6" aria-hidden="true" />}
          </button>
        </div>
      </nav>
      {open ? (
        <ul id="mobile-menu" className="border-t border-surface-800 px-5 py-3 md:hidden">
          {[...LINKS, { href: REPOSITORY, label: "GitHub" }].map((link) => (
            <li key={link.href}>
              <a
                href={link.href}
                className="block rounded-lg px-3 py-3 text-surface-200 hover:bg-surface-800"
                onClick={() => setOpen(false)}
              >
                {link.label}
              </a>
            </li>
          ))}
        </ul>
      ) : null}
    </header>
  );
}
