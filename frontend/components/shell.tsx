"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";
import { BarChart3, FileText, Film, LogOut, Moon, Settings, Sun, UserCheck, Users, Mic } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { User } from "@/types";
import { Spinner } from "@/components/ui";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: BarChart3, roles: ["admin", "management"] },
  { href: "/recordings", label: "Recordings", icon: Film, roles: ["admin", "management", "reviewer"] },
  { href: "/interviews", label: "Interviews", icon: Mic, roles: ["admin", "management", "reviewer"] },
  { href: "/reviewers", label: "Reviewers", icon: Users, roles: ["admin", "management"] },
  { href: "/reports", label: "Reports", icon: FileText, roles: ["admin", "management"] },
  { href: "/settings", label: "Settings", icon: Settings, roles: ["admin", "management", "reviewer"] },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const path = usePathname();
  const router = useRouter();
  const { theme, setTheme } = useTheme();

  useEffect(() => {
    api<User>("/api/auth/me").then(setUser).catch(() => router.replace("/login"));
  }, [router]);

  if (!user) return <Spinner label="Checking session..." />;
  const logout = async () => { await api("/api/auth/logout", { method: "POST" }); router.replace("/login"); };

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r bg-card p-4 md:flex">
        <div className="mb-6 flex items-center gap-2 px-2">
          <UserCheck className="h-6 w-6 text-primary" />
          <span className="text-sm font-semibold leading-tight">Interviewer<br />Evaluator</span>
        </div>
        <nav className="flex flex-1 flex-col gap-1">
          {NAV.filter((n) => n.roles.includes(user.role)).map(({ href, label, icon: Icon }) => (
            <Link key={href} href={href}
              className={cn("flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-muted-foreground transition hover:bg-muted",
                path.startsWith(href) && "bg-primary/10 text-primary")}>
              <Icon className="h-4 w-4" />{label}
            </Link>
          ))}
        </nav>
        <div className="border-t pt-3">
          <p className="truncate px-2 text-sm font-medium">{user.full_name}</p>
          <p className="px-2 pb-2 text-xs capitalize text-muted-foreground">{user.role}</p>
          <div className="flex gap-1">
            <button onClick={() => setTheme(theme === "dark" ? "light" : "dark")} className="rounded-lg p-2 hover:bg-muted" aria-label="Toggle theme">
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <button onClick={logout} className="flex items-center gap-2 rounded-lg p-2 text-sm hover:bg-muted"><LogOut className="h-4 w-4" />Sign out</button>
          </div>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-6 lg:p-8">
        <UserContext.Provider value={user}>{children}</UserContext.Provider>
      </main>
    </div>
  );
}

import { createContext, useContext } from "react";
export const UserContext = createContext<User | null>(null);
export const useUser = () => useContext(UserContext)!;
