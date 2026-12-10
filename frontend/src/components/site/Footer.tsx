import { CHANGELOG, PYPI, REPOSITORY } from "@/lib/site";
import { Logo } from "./Logo";

export function Footer() {
  return (
    <footer className="border-t border-surface-800">
      <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-6 px-5 py-10 sm:flex-row sm:items-center sm:px-8">
        <div>
          <Logo />
          <p className="mt-2 text-sm text-surface-400">Open source under the MIT license.</p>
        </div>
        <nav aria-label="Footer">
          <ul className="flex flex-wrap gap-6 text-sm text-surface-300">
            <li><a href={REPOSITORY} className="hover:text-white">GitHub</a></li>
            <li><a href={PYPI} className="hover:text-white">PyPI</a></li>
            <li><a href={CHANGELOG} className="hover:text-white">Changelog</a></li>
            <li><a href={`${REPOSITORY}/issues`} className="hover:text-white">Report an issue</a></li>
          </ul>
        </nav>
      </div>
    </footer>
  );
}
