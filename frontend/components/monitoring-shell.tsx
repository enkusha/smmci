"use client";

import { ThemeToggle } from "@/components/theme-toggle";
import { VerifyEmailRequired } from "@/components/verify-email-required";
import { useState, useRef, useEffect, useCallback } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  CircleGauge,
  Database,
  Globe2,
  ShieldAlert,
  LogOut,
  MessageSquareText,
  Search,
  Settings,
  User,
  Sparkles,
  X,
  Menu,
  Bell,
  ShieldCheck,
} from "@/components/ui/icons";

import { useAuth } from "@/contexts/AuthContext";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { WorkspaceSelector } from "@/components/workspace-selector";
import { CreateFirstWorkspace } from "@/components/create-first-workspace";
import { ConnectSocialFirst } from "@/components/connect-social-first";
import { LogoutConfirmationModal } from "@/components/logout-confirmation-modal";
import { api, SocialAccount, Alert } from "@/lib/api-client";
import { useLanguage } from "@/contexts/LanguageContext";
import { useSourcesProgress } from "@/components/source-progress";

const navigation = [
  { name: "Dashboard", href: "/dashboard", icon: CircleGauge },
  { name: "Sources", href: "/sources", icon: Database },
  { name: "Comment Intelligence", href: "/comments", icon: MessageSquareText },
  { name: "Analytics", href: "/analytics", icon: BarChart3 },
  { name: "Alerts", href: "/alerts", icon: ShieldAlert },
  { name: "Settings", href: "/settings", icon: Settings },
];

// Shown only to platform administrators (user.is_admin).
const adminNavigation = { name: "Admin", href: "/admin", icon: ShieldCheck };

function getActiveLabel(pathname: string) {
  const active = [...navigation, adminNavigation].find(
    (item) => pathname === item.href || pathname.startsWith(`${item.href}/`),
  );
  return active?.name ?? "Dashboard";
}

function NavList({
  pathname,
  onNavigate,
  collapsed = false,
}: {
  pathname: string;
  onNavigate?: () => void;
  collapsed?: boolean;
}) {
  const { t } = useLanguage();
  const { user } = useAuth();
  const items = user?.is_admin ? [...navigation, adminNavigation] : navigation;
  return (
    <nav className="space-y-1">
      {items.map((item) => {
        const Icon = item.icon;
        const active =
          pathname === item.href || pathname.startsWith(`${item.href}/`);

        const nameKey = item.name === "Comment Intelligence" ? "comments" : item.name.toLowerCase();
        const translatedName = t(nameKey, "nav");

        return (
          <Link
            key={item.name}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            title={collapsed ? translatedName : undefined}
            className={`group flex items-center rounded-2xl border py-2 transition-all duration-200 ${
              collapsed ? "justify-center px-0" : "gap-2 px-3"
            } ${
              active
                ? "border-cyan-400/40 bg-cyan-400/12 text-foreground shadow-[0_0_0_1px_rgba(249,115,22,0.18)]"
                : "border-transparent text-slate-300 hover:border-white/10 hover:bg-white/6 hover:text-white"
            }`}
          >
            <Icon
              size={16}
              className={
                active
                  ? "text-cyan-700"
                  : "text-slate-400 group-hover:text-cyan-700"
              }
            />
            {!collapsed && (
              <>
                <span className="flex-1 text-xs font-medium">{translatedName}</span>
                <ChevronRight
                  size={12}
                  className={active ? "text-cyan-700" : "text-slate-500"}
                />
              </>
            )}
          </Link>
        );
      })}
    </nav>
  );
}

export function MonitoringShell({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const router = useRouter();
  const pathname = usePathname();
  const { language, setLanguage, t } = useLanguage();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [socialAccounts, setSocialAccounts] = useState<SocialAccount[]>([]);
  const [alertNotifications, setAlertNotifications] = useState<Alert[]>([]);
  const [seenNotificationIds, setSeenNotificationIds] = useState<Set<string>>(
    () => new Set(),
  );
  const [notificationMenuOpen, setNotificationMenuOpen] = useState(false);
  const [isLoadingAlerts, setIsLoadingAlerts] = useState(false);
  const [alertError, setAlertError] = useState<string | null>(null);
  const [isLoadingSocialAccounts, setIsLoadingSocialAccounts] = useState(true);
  const [socialAccountError, setSocialAccountError] = useState<string | null>(
    null,
  );
  const userMenuRef = useRef<HTMLDivElement>(null);
  const notificationMenuRef = useRef<HTMLDivElement>(null);

  const { user, logout } = useAuth();
  const { activeWorkspace, workspaces, isLoading } = useWorkspace();
  const { progress: sourceProgress } = useSourcesProgress(activeWorkspace?.id, 5000, 30000);
  const progressRows = Object.values(sourceProgress);
  const isCollecting = progressRows.some((p) => p.stage === "queued" || p.stage === "collecting");
  const analysingRows = progressRows.filter((p) => p.stage === "analysing");
  const analysingPct = (() => {
    const total = analysingRows.reduce((n, p) => n + p.comments_total, 0);
    const done = analysingRows.reduce((n, p) => n + p.comments_analysed, 0);
    return total ? Math.round((100 * done) / total) : 0;
  })();
  const pipelineBusy = isCollecting || analysingRows.length > 0;
  const isWaiting = !pipelineBusy && progressRows.some((p) => p.stage === "waiting" || p.stage === "failed");

  const rawTitle = getActiveLabel(pathname);
  const titleKey = rawTitle === "Comment Intelligence" ? "comments" : rawTitle.toLowerCase();
  const title = t(titleKey, "nav");

  useEffect(() => {
    if (typeof window === "undefined") return;
    setSidebarCollapsed(window.localStorage.getItem("sidebar-collapsed") === "true");
  }, []);

  const toggleSidebar = () => {
    setSidebarCollapsed((current) => {
      const next = !current;
      if (typeof window !== "undefined") {
        window.localStorage.setItem("sidebar-collapsed", String(next));
      }
      return next;
    });
  };

  // Derive user initials and display name from auth context
  const userDisplayName =
    user?.display_name || user?.email?.split("@")[0] || "User";
  const userInitials = userDisplayName
    .split(" ")
    .map((n: string) => n[0])
    .join("")
    .toUpperCase()
    .slice(0, 2);
  const userRole = "Workspace member";
  const notificationStorageKey = activeWorkspace?.id
    ? `seen-alert-notifications:${activeWorkspace.id}`
    : null;
  const newAlertCount = alertNotifications.filter(
    (alert) => alert.status === "new" && !seenNotificationIds.has(alert.id),
  ).length;
  const recentAlerts = alertNotifications.slice(0, 5);

  const markNotificationsSeen = useCallback(
    (alerts: Alert[] = alertNotifications) => {
      const newIds = alerts
        .filter((alert) => alert.status === "new")
        .map((alert) => alert.id);
      if (newIds.length === 0) return;

      setSeenNotificationIds((current) => {
        const next = new Set(current);
        newIds.forEach((id) => next.add(id));
        if (notificationStorageKey && typeof window !== "undefined") {
          window.localStorage.setItem(
            notificationStorageKey,
            JSON.stringify([...next]),
          );
        }
        return next;
      });
    },
    [alertNotifications, notificationStorageKey],
  );

  const fetchAlertNotifications = useCallback(async () => {
    if (!activeWorkspace?.id) {
      setAlertNotifications([]);
      setAlertError(null);
      return;
    }

    setIsLoadingAlerts(true);
    try {
      const alerts = await api.alerts.list(activeWorkspace.id);
      setAlertNotifications(alerts);
      if (notificationMenuOpen) {
        markNotificationsSeen(alerts);
      }
      setAlertError(null);
    } catch (error) {
      setAlertNotifications([]);
      setAlertError(
        error instanceof Error ? error.message : "Could not load alerts.",
      );
    } finally {
      setIsLoadingAlerts(false);
    }
  }, [activeWorkspace?.id, markNotificationsSeen, notificationMenuOpen]);

  useEffect(() => {
    if (!notificationStorageKey || typeof window === "undefined") {
      setSeenNotificationIds(new Set());
      return;
    }

    try {
      const raw = window.localStorage.getItem(notificationStorageKey);
      const ids = raw ? (JSON.parse(raw) as string[]) : [];
      setSeenNotificationIds(new Set(ids));
    } catch {
      setSeenNotificationIds(new Set());
    }
  }, [notificationStorageKey]);

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        userMenuRef.current &&
        !userMenuRef.current.contains(event.target as Node)
      ) {
        setUserMenuOpen(false);
      }
    };

    if (userMenuOpen) {
      document.addEventListener("mousedown", handleClickOutside);
      return () =>
        document.removeEventListener("mousedown", handleClickOutside);
    }
  }, [userMenuOpen]);

  useEffect(() => {
    let isMounted = true;

    if (!user) {
      setSocialAccounts([]);
      setSocialAccountError(null);
      setIsLoadingSocialAccounts(false);
      return;
    }

    setIsLoadingSocialAccounts(true);
    setSocialAccountError(null);

    api.socialAccounts
      .list()
      .then((accounts) => {
        if (!isMounted) return;
        setSocialAccounts(accounts.filter((account) => account.is_active));
      })
      .catch((error) => {
        if (!isMounted) return;
        setSocialAccounts([]);
        setSocialAccountError(
          error instanceof Error
            ? error.message
            : "Could not check connected social accounts.",
        );
      })
      .finally(() => {
        if (isMounted) {
          setIsLoadingSocialAccounts(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, [user]);

  const handleConfirmLogout = async () => {
    setIsLoggingOut(true);
    try {
      await logout();
      window.location.href = "/login";
    } catch (error) {
      console.error("Logout failed:", error);
      setIsLoggingOut(false);
    }
  };

  // Admins can open the admin dashboard without a workspace or YouTube account.
  const adminRoute = Boolean(user?.is_admin) && pathname.startsWith("/admin");

  const adminShortcut = user?.is_admin ? (
    <Link
      href="/admin"
      className="fixed bottom-6 right-6 z-50 inline-flex items-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 text-sm font-semibold text-[#fff] shadow-lg shadow-cyan-500/20 hover:bg-cyan-300"
    >
      <ShieldCheck size={16} />
      {t("admin", "nav")}
    </Link>
  ) : null;

  // Step 1: the e-mail must be verified before anything else (the server enforces it too).
  if (user?.email_verification_required) {
    return <VerifyEmailRequired />;
  }

  if (!adminRoute && isLoadingSocialAccounts && !user?.youtube_prompt_skipped_at) {
    return <ConnectSocialFirst isLoading />;
  }

  // Connecting YouTube is optional: users who chose "Skip for now" continue to the app.
  const skippedYoutube = Boolean(user?.youtube_prompt_skipped_at);

  if (!adminRoute && !isLoadingSocialAccounts && socialAccounts.length === 0 && !skippedYoutube) {
    return (
      <>
        <ConnectSocialFirst error={socialAccountError} />
        {adminShortcut}
      </>
    );
  }

  if (!adminRoute && !isLoading && workspaces.length === 0) {
    return (
      <>
        <CreateFirstWorkspace />
        {adminShortcut}
      </>
    );
  }

  return (
    <div className="min-h-screen overflow-x-clip bg-[radial-gradient(circle_at_top_left,_rgba(249,115,22,0.06),_transparent_40%),radial-gradient(circle_at_top_right,_rgba(128,140,68,0.07),_transparent_36%),linear-gradient(180deg,_var(--color-background),_var(--color-muted))] text-foreground">
      <header className="sticky top-0 z-50 border-b border-white/10 bg-slate-950/70 backdrop-blur-xl h-12">
        <div className="flex items-center gap-2 px-3 py-2 sm:gap-4 sm:px-6 lg:px-8 w-full max-w-7xl mx-auto h-12 flex-nowrap overflow-visible">
          <button
            type="button"
            onClick={() => setMobileMenuOpen(true)}
            className="inline-flex items-center justify-center rounded-2xl border border-white/10 bg-white/5 p-3 text-slate-200 lg:hidden"
            aria-label="Open menu"
          >
            <Menu size={18} />
          </button>

          <div className="min-w-0 flex-1">
            <h1 className="truncate text-lg font-semibold text-foreground sm:text-2xl">
              SOCIAL MEDIA MONITORING
            </h1>
          </div>

          {/* Live pipeline indicator: real collection/analysis state (links to Sources) */}
          <Link
            href="/sources"
            className="hidden items-center gap-3 rounded-full px-3 py-1 text-emerald-700 shadow-sm border border-emerald-100 sm:inline-flex"
            style={{ backgroundColor: "var(--color-card)", boxShadow: "0 1px 2px rgba(0,0,0,0.06)" }}
            title={pipelineBusy || isWaiting ? undefined : t("upToDate", "nav")}
          >
            <div className="relative h-2.5 w-2.5">
              {pipelineBusy && <span className="absolute inset-0 rounded-full bg-cyan-400 opacity-70 animate-ping" />}
              <span className={`absolute inset-0 rounded-full ${pipelineBusy ? "bg-cyan-600" : "bg-emerald-600"}`} />
            </div>
            <span className="text-sm font-semibold uppercase tracking-[0.08em] text-emerald-700">
              {t("liveIngest", "nav")}
            </span>
            <span
              className={`ml-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                pipelineBusy
                  ? "bg-cyan-100 text-cyan-700"
                  : isWaiting
                    ? "bg-amber-100 text-amber-700"
                    : "bg-emerald-100 text-emerald-700"
              }`}
            >
              {isCollecting
                ? `${t("headerCollecting", "progress")}…`
                : analysingRows.length > 0
                  ? `${t("headerAnalysing", "progress")} ${analysingPct}%`
                  : isWaiting
                    ? t("needsAttention", "nav")
                    : t("idle", "nav")}
            </span>
          </Link>

          <form
            className="hidden md:flex flex-1 min-w-0 items-center rounded-xl border border-white/10 bg-white/5 px-3 py-1 h-8 text-slate-200 shadow-inner shadow-black/10"
            onSubmit={(event) => event.preventDefault()}
          >
            <Search size={14} className="mr-2 shrink-0 text-slate-400" />
            <input
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder={t("searchPlaceholder", "nav")}
              className="w-full min-w-0 bg-transparent text-xs text-slate-100 outline-none placeholder:text-slate-500 h-6"
            />
          </form>

          {/* Language Switcher */}
          <ThemeToggle compact />
          <button
            type="button"
            onClick={() => setLanguage(language === "en" ? "am" : "en")}
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-2.5 py-1.5 text-xs font-semibold text-slate-200 transition-all hover:bg-white/10 hover:text-foreground"
            title={language === "en" ? "Switch to Amharic" : "ወደ እንግሊዝኛ ቀይር"}
          >
            <Globe2 size={14} className="text-cyan-700" />
            <span>{language === "en" ? "EN" : "አማ"}</span>
          </button>

          <div className="relative" ref={userMenuRef}>
            <button
              type="button"
              onClick={() => setUserMenuOpen(!userMenuOpen)}
              className="flex max-w-[140px] items-center gap-2 rounded-md border border-white/10 bg-white/5 px-2 py-1 text-left transition-all hover:bg-white/10"
              title={`${userDisplayName} - open profile menu`}
            >
              {user?.avatar_url ? (
                <img
                  src={user.avatar_url}
                  alt={userDisplayName}
                  className="h-7 w-7 shrink-0 rounded-md object-cover"
                />
              ) : (
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-slate-800 text-xs font-semibold text-slate-100">
                  {userInitials}
                </div>
              )}
              <span className="hidden min-w-0 truncate text-xs font-medium text-foreground sm:inline">
                {userDisplayName.split(' ')[0]}
              </span>
            </button>

            {userMenuOpen && (
              <div className="absolute right-0 mt-2 w-64 max-w-[calc(100vw-2rem)] overflow-hidden rounded-2xl border border-white/10 bg-slate-900 shadow-xl shadow-black/40 z-50">
                <div className="border-b border-white/10 px-4 py-3">
                  <p className="truncate text-sm font-medium text-foreground">
                    {userDisplayName}
                  </p>
                  <p className="truncate text-xs text-slate-400">
                    {user?.email}
                  </p>
                </div>

                <div className="py-2">
                  <button
                    type="button"
                    onClick={() => {
                      router.push("/profile");
                      setUserMenuOpen(false);
                    }}
                    className="flex w-full items-center gap-3 px-4 py-3 text-left text-sm text-slate-200 hover:bg-white/5 transition-colors"
                  >
                    <User size={16} className="text-slate-400" />
                    {t("viewProfile", "nav")}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      router.push("/settings");
                      setUserMenuOpen(false);
                    }}
                    className="flex w-full items-center gap-3 px-4 py-3 text-left text-sm text-slate-200 hover:bg-white/5 transition-colors"
                  >
                    <Settings size={16} className="text-slate-500" />
                    {t("settings", "nav")}
                  </button>
                </div>

                <div className="border-t border-white/10" />

                {/* Sign Out */}
                <button
                  type="button"
                  onClick={() => {
                    setShowLogoutConfirm(true);
                    setUserMenuOpen(false);
                  }}
                  className="flex w-full items-center gap-3 px-4 py-3 text-left text-sm text-red-400 hover:bg-red-400/10 transition-colors"
                >
                  <LogOut size={16} />
                  {t("signOut", "nav")}
                </button>
              </div>
            )}
          </div>

          <div className="relative hidden sm:block" ref={notificationMenuRef}>
            <button
              type="button"
              onClick={() => {
                setNotificationMenuOpen((open) => {
                  const next = !open;
                  if (next) {
                    markNotificationsSeen();
                  }
                  return next;
                });
                fetchAlertNotifications();
              }}
              className="relative inline-flex rounded-xl border border-white/10 bg-white/5 p-2 text-slate-200 transition-all hover:bg-white/10"
              aria-label="Notifications"
              title="Notifications"
            >
              <Bell size={16} />
              {newAlertCount > 0 && (
                <span className="absolute -right-1 -top-1 flex min-h-5 min-w-5 items-center justify-center rounded-full border border-slate-950 bg-red-500 px-1 text-[10px] font-semibold text-white shadow-lg shadow-red-500/30">
                  {newAlertCount > 9 ? "9+" : newAlertCount}
                </span>
              )}
            </button>

            {notificationMenuOpen && (
              <div className="absolute right-0 z-50 mt-2 w-80 overflow-hidden rounded-2xl border border-white/10 bg-slate-900 shadow-xl shadow-black/40">
                <div className="border-b border-white/10 px-4 py-3">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-medium text-white">
                        {t("notifications", "nav")}
                      </p>
                      <p className="text-xs text-slate-400">
                        {newAlertCount} {t("unseenAlerts", "nav")}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={fetchAlertNotifications}
                      className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-300 transition-colors hover:bg-white/5"
                    >
                      {t("refresh", "nav")}
                    </button>
                  </div>
                </div>

                <div className="max-h-80 overflow-y-auto">
                  {isLoadingAlerts && recentAlerts.length === 0 ? (
                    <p className="px-4 py-5 text-sm text-slate-400">
                      {t("loadingAlerts", "nav")}
                    </p>
                  ) : alertError ? (
                    <p className="px-4 py-5 text-sm text-red-700">
                      {alertError}
                    </p>
                  ) : recentAlerts.length === 0 ? (
                    <p className="px-4 py-5 text-sm text-slate-400">
                      {t("noAlertsYet", "nav")}
                    </p>
                  ) : (
                    recentAlerts.map((alert) => (
                      <Link
                        key={alert.id}
                        href="/alerts"
                        onClick={() => setNotificationMenuOpen(false)}
                        className="block border-b border-white/5 px-4 py-3 transition-colors last:border-b-0 hover:bg-white/5"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <p className="truncate text-lg font-semibold text-foreground sm:text-xl">
                              {alert.title}
                            </p>
                            <p className="mt-1 line-clamp-2 text-xs leading-5 text-slate-400">
                              {alert.message}
                            </p>
                          </div>
                          <span
                            className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                              alert.status === "new"
                                ? "bg-red-400/15 text-red-700"
                                : "bg-slate-700/70 text-slate-300"
                            }`}
                          >
                            {alert.status}
                          </span>
                        </div>
                        <div className="mt-2 flex items-center justify-between text-[11px] uppercase tracking-[0.16em] text-slate-500">
                          <span>{alert.severity}</span>
                          {alert.source && <span>{alert.source}</span>}
                        </div>
                      </Link>
                    ))
                  )}
                </div>

                <Link
                  href="/alerts"
                  onClick={() => setNotificationMenuOpen(false)}
                  className="block border-t border-white/10 px-4 py-3 text-center text-sm font-medium text-cyan-700 transition-colors hover:bg-cyan-400/10"
                >
                  {t("openAlertCenter", "nav")}
                </Link>
              </div>
            )}
          </div>
        </div>
      </header>

        <div className="flex min-h-screen min-w-0 overflow-x-clip">
        <aside
          className={`sticky top-12 z-40 hidden h-[calc(100vh-3rem)] shrink-0 self-start overflow-visible border-r border-white/10 bg-slate-950/55 py-4 backdrop-blur-xl transition-[width,padding] duration-200 lg:flex lg:flex-col ${
            sidebarCollapsed ? "w-20 px-3" : "w-64 px-4"
          }`}
        >
          <div
            className={`mb-6 flex items-center rounded-2xl border border-cyan-400/15 bg-cyan-400/8 py-3 ${
              sidebarCollapsed ? "justify-center px-2" : "gap-3 px-3"
            }`}
          >
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-emerald-400 text-[#fff] shadow-sm shadow-cyan-500/20">
              <Sparkles size={18} />
            </div>
            {!sidebarCollapsed && (
              <div className="min-w-0 flex-1">
                <div className="mb-0 rounded-2xl">
                  <WorkspaceSelector />
                </div>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={toggleSidebar}
            className="mb-5 inline-flex h-10 w-10 items-center justify-center rounded-2xl border border-white/10 bg-white/5 p-0 text-slate-300 transition-colors hover:bg-white/10 hover:text-white"
            title={sidebarCollapsed ? t("expand", "nav") : t("collapse", "nav")}
            aria-label={sidebarCollapsed ? t("expand", "nav") : t("collapse", "nav")}
          >
            <div className="flex items-center justify-center h-10 w-10">
              {sidebarCollapsed ? <ChevronsRight size={16} /> : <ChevronsLeft size={16} />}
            </div>
          </button>

          {/* WorkspaceSelector moved to top area */}

          <NavList pathname={pathname} collapsed={sidebarCollapsed} />

          {/* Live ingest moved to header */}
        </aside>

        {mobileMenuOpen && (
          <div className="fixed inset-0 z-40 lg:hidden">
            <button
              aria-label="Close navigation drawer"
              className="absolute inset-0 bg-slate-950/70 backdrop-blur-sm"
              onClick={() => setMobileMenuOpen(false)}
            />
            <div className="absolute inset-y-0 left-0 w-[86vw] max-w-sm border-r border-white/10 bg-slate-950 px-4 py-4 shadow-2xl shadow-black/40">
              <div className="mb-6 flex items-center justify-between">
                <div>
                    <p className="text-sm text-slate-400">{t("navigation", "nav")}</p>
                  </div>
                <button
                  type="button"
                  onClick={() => setMobileMenuOpen(false)}
                  className="rounded-full border border-white/10 bg-white/5 p-2 text-slate-200"
                  aria-label="Close menu"
                >
                  <X size={18} />
                </button>
              </div>
              <NavList
                pathname={pathname}
                onNavigate={() => setMobileMenuOpen(false)}
              />
            </div>
          </div>
        )}

        <div className="flex min-h-screen min-w-0 flex-1 flex-col overflow-x-clip">
          <main className="min-w-0 flex-1 px-3 py-4 sm:px-4 lg:px-6">
            <div className="w-full min-w-0">{children}</div>
          </main>
        </div>
      </div>

      <LogoutConfirmationModal
        isOpen={showLogoutConfirm}
        isLoading={isLoggingOut}
        onConfirm={handleConfirmLogout}
        onCancel={() => setShowLogoutConfirm(false)}
      />
    </div>
  );
}
