"use client";

import { useEffect, useState } from "react";
import { Loader2, LogOut, Mail } from "@/components/ui/icons";
import { Notice } from "@/components/auth-card";
import { useAuth } from "@/contexts/AuthContext";
import { useLanguage } from "@/contexts/LanguageContext";
import { api } from "@/lib/api-client";

/**
 * Full-screen step shown after sign-up (and on every login) until the e-mail
 * address is verified. The server refuses everything except account actions
 * for unverified users, so this is the only thing they can do.
 */
export function VerifyEmailRequired() {
  const { user, logout } = useAuth();
  const { t } = useLanguage();
  const [sendState, setSendState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [checking, setChecking] = useState(false);
  const [message, setMessage] = useState("");

  // Continue by itself once the link has been opened (in this or another browser).
  // A full reload, so workspaces and accounts load with the verified session.
  useEffect(() => {
    const id = window.setInterval(async () => {
      try {
        const fresh = await api.auth.me();
        if (!fresh.email_verification_required) window.location.href = "/dashboard";
      } catch {
        // offline or signed out: keep waiting; the buttons still work
      }
    }, 5000);
    return () => window.clearInterval(id);
  }, []);

  const resend = async () => {
    setSendState("sending");
    setMessage("");
    try {
      await api.auth.resendVerification();
      setSendState("sent");
    } catch (err) {
      setSendState("error");
      setMessage(err instanceof Error ? err.message : "Could not send the email.");
    }
  };

  const check = async () => {
    setChecking(true);
    setMessage("");
    try {
      const fresh = await api.auth.me();
      if (fresh.email_verification_required) {
        setMessage(t("notVerifiedYet", "account"));
      } else {
        // Full reload so workspaces and accounts load with the verified session.
        window.location.href = "/dashboard";
      }
    } catch {
      setMessage(t("notVerifiedYet", "account"));
    } finally {
      setChecking(false);
    }
  };

  const leave = async () => {
    await logout();
    window.location.href = "/login";
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[radial-gradient(circle_at_top_left,_rgba(249,115,22,0.06),_transparent_40%),linear-gradient(180deg,_var(--color-background),_var(--color-muted))] px-4 py-8 text-foreground">
      <div className="dashboard-panel w-full max-w-lg p-8 text-center">
        <div className="mb-6 flex justify-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 to-emerald-400 text-[#fff]">
            <Mail size={26} />
          </div>
        </div>
        <h1 className="text-2xl font-semibold text-white">{t("verifyRequiredTitle", "account")}</h1>
        <p className="mt-3 text-sm leading-6 text-slate-400">
          {t("verifyRequiredText", "account").replace("{email}", user?.email ?? "")}
        </p>
        <p className="mt-2 text-xs text-slate-500">{t("verifySpamHint", "account")}</p>

        <div className="mt-6 space-y-3 text-left">
          {sendState === "sent" && <Notice kind="success">{t("resent", "account")}</Notice>}
          {message && <Notice kind="error">{message}</Notice>}
        </div>

        <div className="mt-6 flex flex-col gap-3">
          <button
            type="button"
            onClick={check}
            disabled={checking}
            className="inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 font-semibold text-[#fff] hover:bg-cyan-300 disabled:opacity-50"
          >
            {checking && <Loader2 size={18} className="animate-spin" />}
            {t("verifiedContinue", "account")}
          </button>
          <button
            type="button"
            onClick={resend}
            disabled={sendState === "sending"}
            className="inline-flex w-full items-center justify-center gap-2 rounded-2xl border border-white/10 px-4 py-3 text-sm font-medium text-slate-300 hover:bg-white/5 disabled:opacity-50"
          >
            {sendState === "sending" && <Loader2 size={16} className="animate-spin" />}
            {t("resend", "account")}
          </button>
          <button
            type="button"
            onClick={leave}
            className="inline-flex items-center justify-center gap-2 text-sm text-slate-500 hover:text-slate-300"
          >
            <LogOut size={14} />
            {t("useAnotherAccount", "account")}
          </button>
        </div>
      </div>
    </div>
  );
}
