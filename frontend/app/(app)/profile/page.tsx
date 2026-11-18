"use client";

import { Mail, Shield, UserCircle, CalendarDays, BriefcaseBusiness } from "@/components/ui/icons";
import { useAuth } from "@/contexts/AuthContext";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { useLanguage } from "@/contexts/LanguageContext";
import { AccountSecurity, ActiveSessions } from "@/components/account-security";

function formatDate(dateString?: string | null, lang: string = "en") {
  if (!dateString) return "Not available";
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return "Not available";

  const locale = lang === "am" ? "am-ET" : "en-US";
  return date.toLocaleDateString(locale, {
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}

function initials(name: string) {
  return name
    .split(" ")
    .filter(Boolean)
    .map((part) => part[0])
    .join("")
    .toUpperCase()
    .slice(0, 2) || "U";
}

export default function ProfilePage() {
  const { user, isLoading } = useAuth();
  const { activeWorkspace, workspaces } = useWorkspace();
  const { t, language } = useLanguage();

  const displayName = user?.display_name || user?.email?.split("@")[0] || "User";
  const accountStatus = user?.is_active ? t("active", "profile") : t("inactive", "profile");
  const verificationStatus = user?.is_verified ? t("verified", "profile") : t("notVerified", "profile");

  if (isLoading) {
    return (
      <div className="dashboard-panel p-6 text-slate-300">
        {t("loadingProfile", "profile")}
      </div>
    );
  }

  if (!user) {
    return (
      <div className="dashboard-panel p-6 text-slate-300">
        {t("signInToView", "profile")}
      </div>
    );
  }

  return (
    <div className="min-w-0 space-y-6 overflow-x-clip text-slate-100">
      <section className="dashboard-panel p-6 sm:p-8">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-w-0 flex-col gap-4 sm:flex-row sm:items-center">
            {user.avatar_url ? (
              <img
                src={user.avatar_url}
                alt={displayName}
                className="h-20 w-20 rounded-3xl object-cover"
              />
            ) : (
              <div className="flex h-20 w-20 items-center justify-center rounded-3xl bg-gradient-to-br from-cyan-400 to-emerald-400 text-2xl font-bold text-[#fff]">
                {initials(displayName)}
              </div>
            )}
            <div className="min-w-0">
              <span className="section-label">{t("account", "profile")}</span>
              <h2 className="mt-2 break-words text-3xl font-medium text-white">{displayName}</h2>
              <p className="mt-1 break-all text-sm text-slate-400">{user.email}</p>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <span className="rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-1 text-sm text-emerald-700">
              {accountStatus}
            </span>
            <span className="rounded-full border border-cyan-400/20 bg-cyan-400/10 px-3 py-1 text-sm text-cyan-700">
              {verificationStatus}
            </span>
          </div>
        </div>
      </section>

      <section className="grid min-w-0 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {[
          { label: t("displayName", "profile"), value: user.display_name || "Not set", icon: UserCircle },
          { label: t("email", "profile"), value: user.email, icon: Mail },
          { label: t("joined", "profile"), value: formatDate(user.created_at, language), icon: CalendarDays },
          { label: t("workspaces", "profile"), value: String(workspaces.length), icon: BriefcaseBusiness },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <div key={item.label} className="dashboard-panel-soft min-w-0 p-5">
              <div className="flex items-center justify-between gap-3 text-sm text-slate-400">
                <span className="min-w-0 break-words">{item.label}</span>
                <Icon size={17} className="text-cyan-700" />
              </div>
              <div className="mt-4 break-words text-lg font-medium text-white">{item.value}</div>
            </div>
          );
        })}
      </section>

      <section className="dashboard-panel p-6">
        <div className="flex items-start gap-3">
          <Shield size={20} className="mt-1 text-cyan-700" />
          <div className="min-w-0">
            <h3 className="text-xl font-medium text-white">{t("workspaceAccess", "profile")}</h3>
            <p className="mt-2 text-sm leading-6 text-slate-400">
              {t("currentWorkspaceIs", "profile")}{" "}
              <span className="break-words font-medium text-white">
                {activeWorkspace?.name || "not selected"}
              </span>
              {t("workspaceRolesEnforced", "profile")}
            </p>
          </div>
        </div>
      </section>

      <AccountSecurity />
      <ActiveSessions />
    </div>
  );
}
