import Link from "next/link";
import { ThemeToggle } from "@/components/theme";
import { Wordmark } from "@/components/wordmark";

// Phase 1 placeholder landing. The full corporate website is Phase 2 (milestone M3) and needs
// approved copy and brand assets.
export default function HomePage() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center justify-between border-b border-border px-6 py-4">
        <Wordmark />
        <nav className="flex items-center gap-3 text-sm">
          <ThemeToggle />
          <Link href="/login" className="px-3 py-1.5 text-text-muted hover:text-text">
            Log in
          </Link>
          <Link href="/register" className="rounded-md bg-accent px-3 py-1.5 font-medium text-accent-contrast">
            Create account
          </Link>
        </nav>
      </header>
      <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col justify-center gap-6 px-6 py-16">
        <h1 className="text-4xl font-semibold tracking-tight text-navy">
          Human expertise and AI employees, working as one back office.
        </h1>
        <p className="max-w-2xl text-lg text-text-muted">
          Connect2Consult combines professional advisory, an AI workforce platform and business solutions.
        </p>
        <ul className="grid gap-4 sm:grid-cols-3">
          {[
            ["C2C Advisory", "Finance, FP&A, consulting and investment advisory."],
            ["C2C AI", "Specialised AI employees with human approval controls."],
            ["C2C Business Solutions", "Formation, banking and payments, delivered with licensed partners."],
          ].map(([title, body]) => (
            <li key={title} className="rounded-lg border border-border bg-surface p-4">
              <h2 className="font-medium">{title}</h2>
              <p className="mt-1 text-sm text-text-muted">{body}</p>
            </li>
          ))}
        </ul>
      </main>
    </div>
  );
}
