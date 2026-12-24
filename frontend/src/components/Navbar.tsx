"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Compass,
  LogOut,
  Sparkles,
  User as UserIcon,
  UtensilsCrossed,
} from "lucide-react";
import { getMe, logout, type DietType, type User } from "@/lib/api";

const DIET_BADGE_STYLES: Record<DietType, { label: string; className: string }> =
  {
    jain: {
      label: "Jain",
      className: "bg-emerald-50 text-emerald-700 border-emerald-200",
    },
    veg: {
      label: "Veg",
      className: "bg-green-50 text-green-700 border-green-200",
    },
    eggetarian: {
      label: "Egg",
      className: "bg-amber-50 text-amber-700 border-amber-200",
    },
    nonveg: {
      label: "Non-Veg",
      className: "bg-rose-50 text-rose-700 border-rose-200",
    },
  };

export function Navbar({ user: initialUser }: { user?: User | null }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null | undefined>(initialUser);
  const [loggingOut, setLoggingOut] = useState(false);

  useEffect(() => {
    if (initialUser !== undefined) {
      setUser(initialUser);
      return;
    }

    let cancelled = false;
    getMe()
      .then((u) => {
        if (!cancelled) setUser(u);
      })
      .catch(() => {
        if (!cancelled) setUser(null);
      });
    return () => {
      cancelled = true;
    };
  }, [initialUser, pathname]);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
      setUser(null);
      router.push("/login");
      router.refresh();
    } finally {
      setLoggingOut(false);
    }
  }

  const navLinks = [
    { href: "/", label: "Genie", icon: Sparkles },
    { href: "/explore", label: "Explore", icon: Compass },
    { href: "/profile", label: "Profile", icon: UserIcon },
  ];

  const dietMeta = user ? DIET_BADGE_STYLES[user.diet] : null;

  return (
    <header className="sticky top-0 z-40 border-b border-[var(--border)] bg-white/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-6">
          <Link
            href="/"
            className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-[var(--ink)]"
          >
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[var(--brand)] text-white shadow-sm">
              <UtensilsCrossed className="h-5 w-5" />
            </span>
            <span>
              Twiggy <span className="text-[var(--brand)]">Genie</span>
            </span>
          </Link>

          <nav className="hidden items-center gap-1 sm:flex">
            {navLinks.map(({ href, label, icon: Icon }) => {
              const active =
                href === "/" ? pathname === "/" : pathname?.startsWith(href);
              return (
                <Link
                  key={href}
                  href={href}
                  className={`flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                    active
                      ? "bg-[var(--brand-soft)] text-[var(--brand)]"
                      : "text-[var(--ink-muted)] hover:bg-stone-100 hover:text-[var(--ink)]"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-3">
          {user ? (
            <>
              <div className="hidden items-center gap-2 md:flex">
                <span className="max-w-[140px] truncate text-sm font-medium text-[var(--ink)]">
                  {user.full_name}
                </span>
                {dietMeta && (
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${dietMeta.className}`}
                  >
                    {dietMeta.label}
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={handleLogout}
                disabled={loggingOut}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-white px-3 py-1.5 text-sm font-medium text-[var(--ink-muted)] transition-colors hover:bg-stone-50 hover:text-[var(--ink)] disabled:opacity-60"
              >
                <LogOut className="h-4 w-4" />
                <span className="hidden sm:inline">
                  {loggingOut ? "Signing out..." : "Logout"}
                </span>
              </button>
            </>
          ) : user === null ? (
            <div className="flex items-center gap-2">
              <Link
                href="/login"
                className="rounded-lg px-3 py-1.5 text-sm font-medium text-[var(--ink-muted)] hover:bg-stone-100 hover:text-[var(--ink)]"
              >
                Log in
              </Link>
              <Link
                href="/signup"
                className="btn-primary px-3.5 py-1.5 text-sm"
              >
                Sign up
              </Link>
            </div>
          ) : null}
        </div>
      </div>

      {/* Mobile bottom-row nav */}
      <div className="flex items-center justify-around border-t border-[var(--border)] bg-white px-2 py-1.5 sm:hidden">
        {navLinks.map(({ href, label, icon: Icon }) => {
          const active =
            href === "/" ? pathname === "/" : pathname?.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                active
                  ? "bg-[var(--brand-soft)] text-[var(--brand)]"
                  : "text-[var(--ink-muted)]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </Link>
          );
        })}
      </div>
    </header>
  );
}
