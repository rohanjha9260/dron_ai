"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Activity,
  BookOpen,
  Compass,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Mic,
  Moon,
  Settings,
  Sun,
  Target,
  User,
  X,
} from "lucide-react";
import { useAuthStore } from "@/store/auth";
import { useTheme } from "@/lib/theme";

const NAV_SECTIONS = [
  {
    title: "Core",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { href: "/academics", label: "Academics", icon: GraduationCap },
      { href: "/telemetry", label: "Telemetry", icon: Activity },
    ],
  },
  {
    title: "AI & Career",
    items: [
      { href: "/placement", label: "Placement ML", icon: Target },
      { href: "/career", label: "Career Match", icon: Compass },
      { href: "/roadmap", label: "Roadmap", icon: BookOpen },
    ],
  },
  {
    title: "Interview & Prep",
    badge: "Future",
    items: [
      { href: "/interview", label: "Mock Interview", icon: MessageSquare },
      { href: "/softskills", label: "Soft Skills", icon: Mic },
    ],
  },
  {
    title: "Account",
    items: [
      { href: "/profile", label: "Profile", icon: User },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export function AppShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, refreshSession, logout } = useAuthStore();
  const { dark, toggleTheme } = useTheme();
  const checkedRef = useRef(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    if (!user && !loading && !checkedRef.current) {
      checkedRef.current = true;
      void refreshSession();
    }
  }, [user, loading, refreshSession]);

  return (
    <div className="min-h-screen bg-white text-slate-900 flex flex-col md:flex-row overflow-x-hidden">
      {/* Mobile Top Bar */}
      <div className="md:hidden sticky top-0 z-30 flex items-center justify-between border-b border-emerald-100 bg-emerald-50/95 backdrop-blur px-4 py-3">
        <Link href="/" className="flex items-center gap-2">
          <span className="h-8 w-8 rounded-lg bg-emerald-100 border border-emerald-300 flex items-center justify-center font-bold text-emerald-700">
            D
          </span>
          <span className="font-semibold tracking-tight text-slate-900">Dron-AI</span>
        </Link>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
            className="p-2 rounded-lg border border-emerald-200 bg-white text-slate-700 hover:bg-emerald-100"
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileMenuOpen}
            className="p-2 rounded-lg border border-emerald-200 bg-white text-slate-700 hover:bg-emerald-100"
          >
            {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {/* Sidebar (collapsible on mobile, sticky on PC) */}
      <aside
        className={`${
          mobileMenuOpen ? "flex" : "hidden"
        } md:flex w-full md:w-64 md:sticky md:top-0 md:h-screen shrink-0 border-b md:border-b-0 md:border-r border-emerald-100 bg-emerald-50/70 p-4 flex-col justify-between`}
      >
        <div>
          <Link href="/" className="hidden md:flex items-center gap-2.5 px-2 py-2 mb-4">
            <span className="h-8 w-8 rounded-lg bg-emerald-100 border border-emerald-300 flex items-center justify-center font-bold text-emerald-700">
              D
            </span>
            <div>
              <p className="font-semibold tracking-tight text-slate-900">Dron-AI</p>
              <p className="text-xs text-emerald-700">Career Intelligence</p>
            </div>
          </Link>
          <nav className="space-y-4">
            {NAV_SECTIONS.map((section) => (
              <div key={section.title}>
                <div className="px-3 mb-1.5 flex items-center justify-between gap-2">
                  <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    {section.title}
                  </p>
                  {section.badge && (
                    <span className="text-[9px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200">
                      {section.badge}
                    </span>
                  )}
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-1 gap-1.5 md:gap-1">
                  {section.items.map(({ href, label, icon: Icon }) => {
                    const active = pathname === href;
                    return (
                      <Link
                        key={href}
                        href={href}
                        onClick={() => setMobileMenuOpen(false)}
                        className={`flex items-center gap-2.5 px-3 py-2.5 md:py-2 rounded-lg text-sm transition-colors ${
                          active
                            ? "bg-emerald-100 text-emerald-900 font-medium border border-emerald-300"
                            : "text-slate-600 hover:bg-emerald-100/60 hover:text-emerald-900"
                        }`}
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                        <span className="truncate">{label}</span>
                      </Link>
                    );
                  })}
                </div>
              </div>
            ))}
          </nav>
        </div>

        <div className="mt-4 md:mt-6 pt-4 border-t border-emerald-200/80 flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="text-sm font-medium text-slate-900 truncate">
              {user?.profile?.full_name || (loading ? "Checking session..." : "Guest View")}
            </p>
            <p className="text-xs text-slate-500 truncate">
              {user?.email || "Sign in for live persistence"}
            </p>
          </div>
          {user ? (
            <button
              type="button"
              onClick={async () => {
                setMobileMenuOpen(false);
                await logout();
                router.push("/login");
              }}
              aria-label="Sign out"
              className="p-2 rounded-lg text-slate-500 hover:text-rose-600 hover:bg-emerald-100"
            >
              <LogOut className="h-4 w-4" />
            </button>
          ) : (
            <Link
              href="/login"
              onClick={() => setMobileMenuOpen(false)}
              className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white shrink-0"
            >
              Sign in
            </Link>
          )}
        </div>
      </aside>

      <main className="flex-1 min-w-0 px-4 sm:px-6 py-4 sm:py-6 md:py-8 w-full bg-white">
        <header className="mb-5 sm:mb-6 flex items-start justify-between gap-4">
          <div>
            <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-slate-900">
              {title}
            </h1>
            {subtitle && <p className="text-sm text-slate-500 mt-1">{subtitle}</p>}
          </div>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
            className="hidden md:inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-emerald-200 bg-emerald-50 text-xs font-semibold text-emerald-900 hover:bg-emerald-100 shrink-0 transition-colors"
          >
            {dark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            <span>{dark ? "Light Mode" : "Dark Mode"}</span>
          </button>
        </header>
        {children}
      </main>
    </div>
  );
}
