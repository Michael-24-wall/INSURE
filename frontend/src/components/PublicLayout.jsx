import { Link, NavLink, Outlet } from "react-router-dom";
import { ArrowRight, Search } from "lucide-react";
import { Brand } from "./Brand";
import { Button } from "./ui";

const links = [
  ["/marketplace", "Marketplace"],
  ["/marketplace/brokers", "Broker directory"],
  ["/marketplace/learn", "Learn"],
  ["/marketplace/announcements", "Announcements"],
  ["/marketplace/catalog", "All insurance lines"],
  ["/marketplace/insurers", "Verified insurers"],
];

export default function PublicLayout() {
  return (
    <div className="min-h-screen bg-sand-50">
      <header className="sticky top-0 z-50 border-b border-ink-100 bg-sand-50/90 backdrop-blur-xl">
        <div className="mx-auto flex h-[74px] max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <Brand />
          <nav className="hidden items-center gap-6 text-sm font-semibold text-ink-500 md:flex">
            {links.map(([to, label]) => (
              <NavLink key={to} to={to} end={to === "/marketplace"} className={({ isActive }) => (isActive ? "text-ink-950" : "hover:text-ink-950")}>
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-2">
            <Link to="/marketplace" className="grid h-10 w-10 place-items-center rounded-xl border border-ink-200 bg-white text-ink-500 md:hidden" aria-label="Search marketplace">
              <Search className="h-4 w-4" />
            </Link>
            <Link to="/login" className="hidden rounded-xl px-3 py-2 text-sm font-semibold text-ink-700 hover:bg-ink-100 sm:block">Sign in</Link>
            <Link to="/register"><Button size="sm" className="h-10">Get covered <ArrowRight className="h-4 w-4" /></Button></Link>
          </div>
        </div>
      </header>
      <Outlet />
      <footer className="border-t border-ink-200/60 bg-sand-50">
        <div className="mx-auto grid max-w-7xl gap-8 px-4 py-12 sm:px-6 md:grid-cols-3 lg:px-8">
          <div>
            <Brand />
            <p className="mt-4 max-w-xs text-sm leading-relaxed text-ink-500">Explore cover from verified providers. Insurance is issued by licensed insurers; INSURECONNECT is the technology platform.</p>
          </div>
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-ink-950">Marketplace</p>
            <div className="mt-4 space-y-2.5">
              <Link to="/marketplace" className="block text-sm text-ink-500 hover:text-ink-900">Insurance marketplace</Link>
              <Link to="/marketplace/brokers" className="block text-sm text-ink-500 hover:text-ink-900">Broker directory</Link>
              <Link to="/marketplace/learn" className="block text-sm text-ink-500 hover:text-ink-900">Educational content</Link>
              <Link to="/marketplace/announcements" className="block text-sm text-ink-500 hover:text-ink-900">Announcements</Link>
              <Link to="/marketplace/catalog" className="block text-sm text-ink-500 hover:text-ink-900">Multi-line catalogue</Link>
              <Link to="/marketplace/insurers" className="block text-sm text-ink-500 hover:text-ink-900">Verified insurers</Link>
              <Link to="/register?type=provider" className="block text-sm text-ink-500 hover:text-ink-900">List your products</Link>
            </div>
          </div>
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-ink-950">Trust</p>
            <p className="mt-4 text-sm leading-relaxed text-ink-500">Products shown here are published only after provider verification and platform review. All ten lines accept insurer-configured products.</p>
          </div>
        </div>
        <div className="mx-auto flex max-w-7xl flex-col gap-2 border-t border-ink-200/60 px-4 py-5 text-[11px] text-ink-400 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <p>© {new Date().getFullYear()} InsureConnect. All rights reserved.</p>
          <p>Provider verification is not a government endorsement.</p>
        </div>
      </footer>
    </div>
  );
}
