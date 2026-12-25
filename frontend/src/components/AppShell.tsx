import { NavLink, Link } from "react-router-dom";
import { UserButton } from "@clerk/react";
import { Newspaper, Archive, Settings, Cpu } from "lucide-react";
import { useMe } from "@/lib/hooks";
import { cn } from "@/lib/utils";

const navCls = ({ isActive }: { isActive: boolean }) =>
  cn(
    "flex items-center gap-1.5 rounded-sm px-2.5 py-1.5 text-sm transition-colors duration-200",
    isActive ? "bg-ink text-paper" : "text-muted-foreground hover:bg-bone hover:text-ink",
  );

export default function AppShell({ children }: { children: React.ReactNode }) {
  const { data: me } = useMe();
  return (
    <div className="min-h-svh bg-paper">
      <header className="sticky top-0 z-30 border-b border-border bg-paper/85 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6">
          <Link to="/" className="flex items-baseline gap-2" data-testid="brand-home-link">
            <span className="font-heading text-xl font-semibold tracking-tight text-ink">BriefStream</span>
            <span className="hidden font-mono text-[10px] uppercase tracking-[0.12em] text-terracotta sm:inline">daily edition</span>
          </Link>
          <nav className="flex items-center gap-1 overflow-x-auto" data-testid="main-nav">
            <NavLink to="/today" className={navCls} data-testid="nav-today">
              <Newspaper className="size-4" /> <span className="hidden sm:inline">Today</span>
            </NavLink>
            <NavLink to="/archive" className={navCls} data-testid="nav-archive">
              <Archive className="size-4" /> <span className="hidden sm:inline">Archive</span>
            </NavLink>
            <NavLink to="/settings" className={navCls} data-testid="nav-settings">
              <Settings className="size-4" /> <span className="hidden sm:inline">Interests</span>
            </NavLink>
            {me?.role === "admin" && (
              <NavLink to="/admin" className={navCls} data-testid="nav-admin">
                <Cpu className="size-4" /> <span className="hidden sm:inline">Ops console</span>
              </NavLink>
            )}
            <div className="ml-2" data-testid="user-menu">
              <UserButton />
            </div>
          </nav>
        </div>
      </header>
      <main>{children}</main>
    </div>
  );
}
