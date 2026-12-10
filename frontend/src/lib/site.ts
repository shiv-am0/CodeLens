// Every external link and the site's own address, in one place.

export const REPOSITORY = "https://github.com/shiv-am0/CodeLens";
export const RELEASES = `${REPOSITORY}/releases`;
export const PYPI = "https://pypi.org/project/codelens-terminal/";
export const PERFORMANCE_DOC = `${REPOSITORY}/blob/main/docs/performance.md`;
export const CHANGELOG = `${REPOSITORY}/blob/main/CHANGELOG.md`;

// The public address, used for canonical, Open Graph and sitemap URLs. Set
// NEXT_PUBLIC_SITE_URL to move to a custom domain; otherwise Vercel's production
// domain (VERCEL_PROJECT_PRODUCTION_URL, set on every Vercel build) or, for local
// builds, the current production address.
export const SITE_URL =
  process.env.NEXT_PUBLIC_SITE_URL ??
  (process.env.VERCEL_PROJECT_PRODUCTION_URL
    ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}`
    : "https://code-lens-chi.vercel.app");

export const TAGLINE = "Understand any codebase from your terminal";
export const DESCRIPTION =
  "CodeLens is an open-source CLI that snapshots a repository on your machine, searches it offline and writes " +
  "citation-backed explanations of its architecture, API and database with OpenAI or a local Ollama model.";
