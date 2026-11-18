"use client"

import { FormEvent, useEffect, useState } from "react"
import { useRouter } from "next/navigation"
import { Link2, Loader2, Plus, Save, Tag, Target, Trash2, User, Users, Video, X } from "@/components/ui/icons"
import { useAuth } from "@/contexts/AuthContext"
import { useWorkspace } from "@/contexts/WorkspaceContext"
import { useLanguage } from "@/contexts/LanguageContext"
import { api, Aspect, AspectSummary, BrandProfile, SocialAccount } from "@/lib/api-client"

export default function SettingsPage() {
  const router = useRouter()
  const { user } = useAuth()
  const { activeWorkspace, deleteWorkspace, updateWorkspace } = useWorkspace()
  const { t } = useLanguage()
  const [workspaceName, setWorkspaceName] = useState("")
  const [workspaceDescription, setWorkspaceDescription] = useState("")
  const [isSaving, setIsSaving] = useState(false)
  const [saveMessage, setSaveMessage] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false)
  const [confirmName, setConfirmName] = useState("")
  const [isDeleting, setIsDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [aspects, setAspects] = useState<Aspect[]>([])
  const [aspectSummaries, setAspectSummaries] = useState<AspectSummary[]>([])
  const [aspectName, setAspectName] = useState("")
  const [aspectDescription, setAspectDescription] = useState("")
  const [isLoadingAspects, setIsLoadingAspects] = useState(false)
  const [isSavingAspect, setIsSavingAspect] = useState(false)
  const [aspectMessage, setAspectMessage] = useState<string | null>(null)
  const [aspectError, setAspectError] = useState<string | null>(null)
  const [socialAccounts, setSocialAccounts] = useState<SocialAccount[]>([])
  const [brandProfile, setBrandProfile] = useState<BrandProfile | null>(null)
  const [brandAlias, setBrandAlias] = useState("")
  const [editingAliasId, setEditingAliasId] = useState<string | null>(null)
  const [editingAliasValue, setEditingAliasValue] = useState("")
  const [isLoadingBrandProfile, setIsLoadingBrandProfile] = useState(false)
  const [isSavingBrandProfile, setIsSavingBrandProfile] = useState(false)
  const [brandMessage, setBrandMessage] = useState<string | null>(null)
  const [brandError, setBrandError] = useState<string | null>(null)
  const [editingAspectId, setEditingAspectId] = useState<string | null>(null)
  const [editingAspectName, setEditingAspectName] = useState("")
  const [editingAspectDescription, setEditingAspectDescription] = useState("")

  useEffect(() => {
    setWorkspaceName(activeWorkspace?.name ?? "")
    setWorkspaceDescription(activeWorkspace?.description ?? "")
    setSaveMessage(null)
    setSaveError(null)
  }, [activeWorkspace])

  const formatPercent = (value: number | null | undefined) => `${Number(value ?? 0).toFixed(1)}%`

  const loadAspects = async () => {
    if (!activeWorkspace) {
      setAspects([])
      setAspectSummaries([])
      return
    }
    setIsLoadingAspects(true)
    setAspectError(null)
    try {
      const [aspectRows, summaryRows] = await Promise.all([
        api.workspaces.getAspects(activeWorkspace.id),
        api.workspaces.getAspectSummaries(activeWorkspace.id),
      ])
      setAspects(aspectRows)
      setAspectSummaries(summaryRows)
    } catch (err) {
      setAspectError(err instanceof Error ? err.message : t("failedLoadAspects", "settings"))
    } finally {
      setIsLoadingAspects(false)
    }
  }

  useEffect(() => {
    loadAspects()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspace?.id])

  const loadBrandProfile = async () => {
    if (!activeWorkspace) {
      setSocialAccounts([])
      setBrandProfile(null)
      return
    }
    setIsLoadingBrandProfile(true)
    setBrandError(null)
    try {
      const [accounts, profile] = await Promise.all([
        api.socialAccounts.list(),
        api.workspaces.getBrandProfile(activeWorkspace.id),
      ])
      setSocialAccounts(accounts.filter((account) => account.platform === "youtube"))
      setBrandProfile(profile)
    } catch (err) {
      setBrandError(err instanceof Error ? err.message : t("failedLoadBrandProfile", "settings"))
    } finally {
      setIsLoadingBrandProfile(false)
    }
  }

  useEffect(() => {
    loadBrandProfile()
    setBrandMessage(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspace?.id])

  const handleOpenDeleteModal = () => {
    setConfirmName("")
    setDeleteError(null)
    setIsDeleteModalOpen(true)
  }

  const handleCloseDeleteModal = () => {
    setIsDeleteModalOpen(false)
    setConfirmName("")
    setDeleteError(null)
  }

  const handleDeleteWorkspace = async () => {
    if (!activeWorkspace || confirmName !== activeWorkspace.name) return
    setIsDeleting(true)
    setDeleteError(null)
    try {
      await deleteWorkspace(activeWorkspace.id)
      router.push("/dashboard")
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : t("failedDeleteWorkspace", "settings"))
      setIsDeleting(false)
    }
  }

  const handleSaveWorkspace = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!activeWorkspace || !workspaceName.trim()) return

    setIsSaving(true)
    setSaveMessage(null)
    setSaveError(null)
    try {
      await updateWorkspace(activeWorkspace.id, {
        name: workspaceName.trim(),
        description: workspaceDescription.trim(),
      })
      setSaveMessage(t("workspaceUpdated", "settings"))
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : t("failedUpdateWorkspace", "settings"))
    } finally {
      setIsSaving(false)
    }
  }

  const handleAddAspect = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!activeWorkspace || !aspectName.trim()) return

    setIsSavingAspect(true)
    setAspectError(null)
    setAspectMessage(null)
    try {
      const created = await api.workspaces.addAspect(activeWorkspace.id, {
        name: aspectName.trim(),
        description: aspectDescription.trim() || undefined,
      })
      setAspects((current) => [created, ...current])
      setAspectName("")
      setAspectDescription("")
      setAspectMessage(t("aspectAddedNotice", "settings"))
    } catch (err) {
      setAspectError(err instanceof Error ? err.message : t("failedAddAspect", "settings"))
    } finally {
      setIsSavingAspect(false)
    }
  }

  const connectYoutube = async () => {
    window.location.href = await api.socialAccounts.connectYoutubeUrl()
  }

  const setBrandAccount = async (accountId: string | null) => {
    if (!activeWorkspace) return
    setIsSavingBrandProfile(true)
    setBrandMessage(null)
    setBrandError(null)
    try {
      const profile = await api.workspaces.updateBrandProfile(activeWorkspace.id, {
        primary_social_account_id: accountId,
      })
      setBrandProfile(profile)
      setBrandMessage(accountId ? t("brandAccountSelectedNotice", "settings") : t("brandAccountClearedNotice", "settings"))
    } catch (err) {
      setBrandError(err instanceof Error ? err.message : t("failedUpdateBrandAccount", "settings"))
    } finally {
      setIsSavingBrandProfile(false)
    }
  }

  const addBrandAlias = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!activeWorkspace || !brandAlias.trim()) return
    setIsSavingBrandProfile(true)
    setBrandMessage(null)
    setBrandError(null)
    try {
      const created = await api.workspaces.addBrandAlias(activeWorkspace.id, brandAlias.trim())
      setBrandProfile((current) =>
        current
          ? { ...current, aliases: [created, ...current.aliases.filter((alias) => alias.id !== created.id)] }
          : current,
      )
      setBrandAlias("")
      setBrandMessage(t("brandAliasAddedNotice", "settings"))
    } catch (err) {
      setBrandError(err instanceof Error ? err.message : t("failedAddBrandAlias", "settings"))
    } finally {
      setIsSavingBrandProfile(false)
    }
  }

  const removeBrandAlias = async (aliasId: string) => {
    if (!activeWorkspace) return
    setIsSavingBrandProfile(true)
    setBrandMessage(null)
    setBrandError(null)
    try {
      await api.workspaces.deleteBrandAlias(activeWorkspace.id, aliasId)
      setBrandProfile((current) =>
        current ? { ...current, aliases: current.aliases.filter((alias) => alias.id !== aliasId) } : current,
      )
      setBrandMessage(t("brandAliasRemovedNotice", "settings"))
    } catch (err) {
      setBrandError(err instanceof Error ? err.message : t("failedRemoveBrandAlias", "settings"))
    } finally {
      setIsSavingBrandProfile(false)
    }
  }

  const startEditingAlias = (aliasId: string, alias: string) => {
    setEditingAliasId(aliasId)
    setEditingAliasValue(alias)
    setBrandMessage(null)
    setBrandError(null)
  }

  const updateBrandAlias = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!activeWorkspace || !editingAliasId || !editingAliasValue.trim()) return
    setIsSavingBrandProfile(true)
    setBrandMessage(null)
    setBrandError(null)
    try {
      const updated = await api.workspaces.updateBrandAlias(
        activeWorkspace.id,
        editingAliasId,
        editingAliasValue.trim(),
      )
      setBrandProfile((current) =>
        current
          ? {
              ...current,
              aliases: current.aliases.map((alias) =>
                alias.id === updated.id ? updated : alias,
              ),
            }
          : current,
      )
      setEditingAliasId(null)
      setEditingAliasValue("")
      setBrandMessage(t("brandAliasUpdatedNotice", "settings"))
    } catch (err) {
      setBrandError(err instanceof Error ? err.message : t("failedUpdateBrandAlias", "settings"))
    } finally {
      setIsSavingBrandProfile(false)
    }
  }

  const toggleAspect = async (aspect: Aspect) => {
    if (!activeWorkspace) return
    setAspectError(null)
    setAspectMessage(null)
    try {
      const updated = await api.workspaces.updateAspect(activeWorkspace.id, aspect.id, {
        is_active: !aspect.is_active,
      })
      setAspects((current) =>
        current.map((item) => (item.id === aspect.id ? updated : item)),
      )
    } catch (err) {
      setAspectError(err instanceof Error ? err.message : t("failedUpdateAspect", "settings"))
    }
  }

  const startEditingAspect = (aspect: Aspect) => {
    setEditingAspectId(aspect.id)
    setEditingAspectName(aspect.name)
    setEditingAspectDescription(aspect.description ?? "")
    setAspectMessage(null)
    setAspectError(null)
  }

  const updateAspectDetails = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!activeWorkspace || !editingAspectId || !editingAspectName.trim()) return
    setAspectError(null)
    setAspectMessage(null)
    try {
      const updated = await api.workspaces.updateAspect(activeWorkspace.id, editingAspectId, {
        name: editingAspectName.trim(),
        description: editingAspectDescription.trim() || undefined,
      })
      setAspects((current) =>
        current.map((aspect) => (aspect.id === updated.id ? updated : aspect)),
      )
      setEditingAspectId(null)
      setEditingAspectName("")
      setEditingAspectDescription("")
      setAspectMessage(t("aspectUpdatedNotice", "settings"))
    } catch (err) {
      setAspectError(err instanceof Error ? err.message : t("failedUpdateAspect", "settings"))
    }
  }

  const removeAspect = async (aspectId: string) => {
    if (!activeWorkspace) return
    setAspectError(null)
    setAspectMessage(null)
    try {
      await api.workspaces.deleteAspect(activeWorkspace.id, aspectId)
      setAspects((current) => current.filter((aspect) => aspect.id !== aspectId))
      setAspectSummaries((current) => current.filter((summary) => summary.aspect_id !== aspectId))
      setAspectMessage(t("aspectRemovedNotice", "settings"))
    } catch (err) {
      setAspectError(err instanceof Error ? err.message : t("failedRemoveAspect", "settings"))
    }
  }

  const canDelete = activeWorkspace && confirmName === activeWorkspace.name
  const canSave = Boolean(activeWorkspace && workspaceName.trim())
  const userDisplayName = user?.display_name || user?.email?.split("@")[0] || "User"
  const selectedBrandAccount = brandProfile?.primary_social_account ?? null

  return (
    <div className="min-w-0 space-y-6 overflow-x-clip text-slate-100">
      <section className="dashboard-panel p-6 sm:p-8">
        <div className="max-w-3xl space-y-3">
          <span className="section-label">{t("settings", "nav")}</span>
          <h2 className="text-3xl font-medium text-white">{t("manageAccount", "settings")}</h2>
          <p className="text-sm leading-7 text-slate-300">
            {t("settingsExplanation", "settings")}
          </p>
        </div>
      </section>

      <section className="dashboard-panel p-6">
        <div className="grid min-w-0 gap-6 md:grid-cols-3">
          <div>
            <div className="flex items-center gap-2 text-sm text-slate-400">
              <User size={16} className="text-cyan-700" />
              {t("signedInAs", "settings")}
            </div>
            <p className="mt-2 break-words text-lg font-medium text-white">{userDisplayName}</p>
          </div>
          <div>
            <div className="flex items-center gap-2 text-sm text-slate-400">
              <Video size={16} className="text-cyan-700" />
              {t("brandAccount", "settings")}
            </div>
            <p className="mt-2 break-all text-lg font-medium text-white">
              {selectedBrandAccount?.platform_username || selectedBrandAccount?.platform_user_id || t("noBrandChannelSelected", "settings")}
            </p>
          </div>
          <div>
            <div className="flex items-center gap-2 text-sm text-slate-400">
              <Users size={16} className="text-cyan-700" />
              {t("workspace", "settings")}
            </div>
            <p className="mt-2 break-words text-lg font-medium text-white">{activeWorkspace?.name ?? t("noWorkspaceSelected", "settings")}</p>
          </div>
        </div>
      </section>

      <section className="dashboard-panel p-6">
        <div className="grid min-w-0 gap-8 xl:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
          <div className="min-w-0">
            <div className="flex items-start justify-between gap-4">
              <div>
                <span className="section-label">{t("brandIdentity", "settings")}</span>
                <h3 className="mt-3 text-xl font-medium text-white">{t("connectedYoutube", "settings")}</h3>
                <p className="mt-2 text-sm leading-6 text-slate-400">
                  {t("chooseYoutubeChannel", "settings")}
                </p>
              </div>
              <Video className="text-cyan-700" size={22} />
            </div>

            <div className="mt-6 space-y-3">
              {isLoadingBrandProfile ? (
                <div className="flex items-center gap-2 text-sm text-slate-400">
                  <Loader2 size={16} className="animate-spin text-cyan-700" />
                  {t("loadingConnectedAccounts", "settings")}
                </div>
              ) : socialAccounts.length === 0 ? (
                <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                  <p className="text-sm text-slate-300">{t("noYoutubeConnected", "settings")}</p>
                  <button
                    type="button"
                    onClick={connectYoutube}
                    className="mt-4 inline-flex items-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 text-sm font-semibold text-[#fff] hover:bg-cyan-300"
                  >
                    <Link2 size={16} />
                    {t("connectYoutubeButton", "settings")}
                  </button>
                </div>
              ) : (
                socialAccounts.map((account) => {
                  const selected = brandProfile?.primary_social_account?.id === account.id
                  return (
                    <div key={account.id} className="min-w-0 rounded-2xl border border-white/10 bg-white/5 p-4">
                      <div className="flex items-start gap-3">
                        {account.avatar_url ? (
                          <img src={account.avatar_url} alt={account.platform_username || t("youtubeChannelAlt", "settings")} className="h-12 w-12 rounded-2xl object-cover" />
                        ) : (
                          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-red-400/20 text-red-700">
                            <Video size={20} />
                          </div>
                        )}
                        <div className="min-w-0 flex-1">
                          <p className="break-words font-medium text-white">{account.platform_username || account.platform_user_id}</p>
                          <p className="mt-1 break-all text-xs text-slate-500">{account.platform_email || account.platform_user_id}</p>
                        </div>
                        {selected && (
                          <span className="rounded-full bg-emerald-400/10 px-3 py-1 text-xs font-semibold text-emerald-700">
                            {t("brandLabel", "settings")}
                          </span>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => setBrandAccount(selected ? null : account.id)}
                        disabled={isSavingBrandProfile}
                        className="mt-4 rounded-full border border-white/10 bg-white/5 px-3 py-2 text-xs text-slate-200 hover:bg-white/10 disabled:opacity-50"
                      >
                        {selected ? t("clearBrandChannel", "settings") : t("useAsBrandChannel", "settings")}
                      </button>
                    </div>
                  )
                })
              )}
            </div>
          </div>

          <div className="min-w-0">
            <div className="flex items-start justify-between gap-4">
              <div>
                <span className="section-label">{t("brandAliases", "settings")}</span>
                <h3 className="mt-3 text-xl font-medium text-white">{t("namesHandles", "settings")}</h3>
                <p className="mt-2 text-sm leading-6 text-slate-400">
                  {t("manageEveryName", "settings")}
                </p>
              </div>
              <Tag className="text-cyan-700" size={20} />
            </div>

            <form onSubmit={addBrandAlias} className="mt-6 flex flex-col gap-3 sm:flex-row">
              <input
                value={brandAlias}
                onChange={(event) => setBrandAlias(event.target.value)}
                placeholder={t("addAliasPlaceholder", "settings")}
                className="min-w-0 flex-1 rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white placeholder-slate-500 outline-none focus:border-cyan-400/50"
              />
              <button
                type="submit"
                disabled={!activeWorkspace || !brandAlias.trim() || isSavingBrandProfile}
                className="inline-flex items-center justify-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 text-sm font-semibold text-[#fff] hover:bg-cyan-300 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <Plus size={16} />
                {t("addAliasButton", "settings")}
              </button>
            </form>

            {brandMessage && <p className="mt-4 text-sm text-emerald-700">{brandMessage}</p>}
            {brandError && <p className="mt-4 text-sm text-red-400">{brandError}</p>}

            <div className="mt-5 overflow-hidden rounded-2xl border border-white/10">
              {(brandProfile?.aliases.length ?? 0) === 0 ? (
                <p className="bg-white/5 p-4 text-sm text-slate-500">{t("noAliasesYet", "settings")}</p>
              ) : (
                brandProfile?.aliases.map((alias) => (
                  <div key={alias.id} className="border-b border-white/10 bg-white/5 p-4 last:border-b-0">
                    {editingAliasId === alias.id ? (
                      <form onSubmit={updateBrandAlias} className="flex flex-col gap-3 sm:flex-row">
                        <input
                          value={editingAliasValue}
                          onChange={(event) => setEditingAliasValue(event.target.value)}
                          className="min-w-0 flex-1 rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2 text-sm text-white outline-none focus:border-cyan-400/50"
                        />
                        <button type="submit" className="rounded-xl bg-cyan-400 px-3 py-2 text-sm font-semibold text-[#fff]">
                          {t("save", "settings")}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingAliasId(null)
                            setEditingAliasValue("")
                          }}
                          className="rounded-xl border border-white/10 px-3 py-2 text-sm text-slate-200 hover:bg-white/10"
                        >
                          {t("cancel", "settings")}
                        </button>
                      </form>
                    ) : (
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <span className="min-w-0 break-words text-sm font-medium text-white">{alias.alias}</span>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => startEditingAlias(alias.id, alias.alias)}
                            className="rounded-full border border-white/10 px-3 py-1.5 text-xs text-slate-200 hover:bg-white/10"
                          >
                            {t("edit", "settings")}
                          </button>
                          <button
                            type="button"
                            onClick={() => removeBrandAlias(alias.id)}
                            className="rounded-full border border-rose-400/30 bg-rose-400/10 px-3 py-1.5 text-xs text-rose-700 hover:bg-rose-400/20"
                          >
                            {t("delete", "settings")}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </section>

      <section className="dashboard-panel p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <span className="section-label">{t("sentimentAspects", "settings")}</span>
            <h3 className="mt-3 text-xl font-medium text-white">{t("aspectBasedTargets", "settings")}</h3>
            <p className="mt-2 text-sm leading-6 text-slate-400">
              {t("aspectExplanation", "settings")}
            </p>
          </div>
          <Target className="text-cyan-700" size={20} />
        </div>

        <form onSubmit={handleAddAspect} className="mt-6 grid min-w-0 gap-3 lg:grid-cols-[minmax(0,0.45fr)_minmax(0,1fr)_auto]">
          <input
            value={aspectName}
            onChange={(event) => setAspectName(event.target.value)}
            placeholder={t("aspectNamePlaceholder", "settings")}
            className="rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white placeholder-slate-500 outline-none focus:border-cyan-400/50"
          />
          <input
            value={aspectDescription}
            onChange={(event) => setAspectDescription(event.target.value)}
            placeholder={t("optionalDescription", "settings")}
            className="rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white placeholder-slate-500 outline-none focus:border-cyan-400/50"
          />
          <button
            type="submit"
            disabled={!activeWorkspace || !aspectName.trim() || isSavingAspect}
            className="inline-flex items-center justify-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 text-sm font-semibold text-[#fff] hover:bg-cyan-300 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSavingAspect ? <Loader2 size={16} className="animate-spin" /> : <Plus size={16} />}
            {t("addAspect", "settings")}
          </button>
        </form>

        {aspectMessage && <p className="mt-4 text-sm text-emerald-700">{aspectMessage}</p>}
        {aspectError && <p className="mt-4 text-sm text-red-400">{aspectError}</p>}

        <div className="mt-6 overflow-hidden rounded-2xl border border-white/10">
          {isLoadingAspects ? (
            <div className="flex items-center gap-2 bg-white/5 p-4 text-sm text-slate-400">
              <Loader2 size={16} className="animate-spin text-cyan-700" />
              {t("loadingAspects", "settings")}
            </div>
          ) : aspects.length === 0 ? (
            <p className="bg-white/5 p-4 text-sm text-slate-400">{t("noAspectsConfigured", "settings")}</p>
          ) : (
            aspects.map((aspect) => (
              <div key={aspect.id} className="border-b border-white/10 bg-white/5 p-4 last:border-b-0">
                {editingAspectId === aspect.id ? (
                  <form onSubmit={updateAspectDetails} className="grid min-w-0 gap-3 lg:grid-cols-[minmax(0,0.35fr)_minmax(0,1fr)_auto_auto]">
                    <input
                      value={editingAspectName}
                      onChange={(event) => setEditingAspectName(event.target.value)}
                      className="rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2 text-sm text-white outline-none focus:border-cyan-400/50"
                    />
                    <input
                      value={editingAspectDescription}
                      onChange={(event) => setEditingAspectDescription(event.target.value)}
                      placeholder={t("descriptionPlaceholder", "settings")}
                      className="rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2 text-sm text-white outline-none focus:border-cyan-400/50"
                    />
                    <button type="submit" className="rounded-xl bg-cyan-400 px-3 py-2 text-sm font-semibold text-[#fff]">
                      {t("save", "settings")}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setEditingAspectId(null)
                        setEditingAspectName("")
                        setEditingAspectDescription("")
                      }}
                      className="rounded-xl border border-white/10 px-3 py-2 text-sm text-slate-200 hover:bg-white/10"
                    >
                      {t("cancel", "settings")}
                    </button>
                  </form>
                ) : (
                  <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-3">
                        <p className="break-words font-medium text-white">{aspect.name}</p>
                        <span className={`rounded-full px-3 py-1 text-xs font-semibold ${aspect.is_active ? "bg-emerald-400/10 text-emerald-700" : "bg-slate-400/10 text-slate-300"}`}>
                          {aspect.is_active ? t("active", "settings") : t("inactive", "settings")}
                        </span>
                      </div>
                      <p className="mt-1 break-words text-sm text-slate-400">{aspect.description || t("noDescription", "settings")}</p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => startEditingAspect(aspect)}
                        className="rounded-full border border-white/10 px-3 py-1.5 text-xs text-slate-200 hover:bg-white/10"
                      >
                        {t("edit", "settings")}
                      </button>
                      <button
                        type="button"
                        onClick={() => toggleAspect(aspect)}
                        className="rounded-full border border-white/10 px-3 py-1.5 text-xs text-slate-200 hover:bg-white/10"
                      >
                        {aspect.is_active ? t("disable", "settings") : t("enable", "settings")}
                      </button>
                      <button
                        type="button"
                        onClick={() => removeAspect(aspect.id)}
                        className="rounded-full border border-rose-400/30 bg-rose-400/10 px-3 py-1.5 text-xs text-rose-700 hover:bg-rose-400/20"
                      >
                        {t("delete", "settings")}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </section>

      <section className="dashboard-panel p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <span className="section-label">{t("aspectRollups", "settings")}</span>
            <h3 className="mt-3 text-xl font-medium text-white">{t("perSourceSummary", "settings")}</h3>
            <p className="mt-2 text-sm leading-6 text-slate-400">
              {t("refreshedAfterAnalysis", "settings")}
            </p>
          </div>
          <button
            type="button"
            onClick={loadAspects}
            className="rounded-2xl border border-white/10 bg-white/5 px-3 py-2 text-xs text-slate-200 hover:bg-white/10"
          >
            {t("refresh", "settings")}
          </button>
        </div>

        <div className="mt-6 overflow-hidden rounded-2xl border border-white/10">
          {aspectSummaries.length === 0 ? (
            <p className="bg-white/5 p-4 text-sm text-slate-400">
              {t("noAspectSummaryData", "settings")}
            </p>
          ) : (
            aspectSummaries.map((summary) => {
              const neutralPct = summary.total_mentions > 0
                ? (summary.neutral_count / summary.total_mentions) * 100
                : 0

              return (
                <div key={`${summary.source_id}-${summary.aspect_id}`} className="grid min-w-0 gap-3 border-b border-white/10 bg-white/5 p-4 text-sm last:border-b-0 md:grid-cols-[minmax(0,1.2fr)_minmax(0,0.8fr)_repeat(4,minmax(0,0.5fr))]">
                  <div>
                    <p className="break-words font-medium text-white">{summary.aspect_name}</p>
                    <p className="mt-1 break-words text-slate-500">{summary.channel_name || t("unknownSource", "settings")}</p>
                  </div>
                  <div>
                    <p className="text-slate-400">{t("mentions", "settings")}</p>
                    <p className="mt-1 text-white">{summary.total_mentions}</p>
                  </div>
                  <div>
                    <p className="text-slate-400">{t("avg", "settings")}</p>
                    <p className="mt-1 text-white">{summary.avg_score === null ? "n/a" : summary.avg_score.toFixed(2)}</p>
                  </div>
                  <div>
                    <p className="text-slate-400">{t("positive", "settings")}</p>
                    <p className="mt-1 text-emerald-700">{formatPercent(summary.positive_pct)}</p>
                  </div>
                  <div>
                    <p className="text-slate-400">{t("neutral", "settings")}</p>
                    <p className="mt-1 text-amber-700">{formatPercent(neutralPct)}</p>
                  </div>
                  <div>
                    <p className="text-slate-400">{t("negative", "settings")}</p>
                    <p className="mt-1 text-rose-700">{formatPercent(summary.negative_pct)}</p>
                  </div>
                </div>
              )
            })
          )}
        </div>
      </section>

      <form onSubmit={handleSaveWorkspace} className="dashboard-panel p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <span className="section-label">{t("workspaceSettings", "settings")}</span>
            <h3 className="mt-3 text-xl font-medium text-white">{t("workspaceProfile", "settings")}</h3>
            <p className="mt-2 text-sm leading-6 text-slate-400">
              {t("modifyWorkspaceDetails", "settings")}
            </p>
          </div>
          <Users className="text-cyan-700" size={20} />
        </div>

        <div className="mt-6 grid gap-4 md:grid-cols-2">
          <label className="block space-y-2">
            <span className="text-sm text-slate-300">{t("workspaceName", "settings")}</span>
            <input
              value={workspaceName}
              onChange={(event) => setWorkspaceName(event.target.value)}
              disabled={!activeWorkspace}
              placeholder={t("workspaceName", "settings")}
              className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white placeholder-slate-500 outline-none focus:border-cyan-400/50 disabled:cursor-not-allowed disabled:opacity-50"
            />
          </label>
          <label className="block space-y-2">
            <span className="text-sm text-slate-300">{t("description", "settings")}</span>
            <textarea
              value={workspaceDescription}
              onChange={(event) => setWorkspaceDescription(event.target.value)}
              disabled={!activeWorkspace}
              placeholder={t("whatAreYouMonitoring", "settings")}
              rows={3}
              className="w-full resize-none rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white placeholder-slate-500 outline-none focus:border-cyan-400/50 disabled:cursor-not-allowed disabled:opacity-50"
            />
          </label>
        </div>

        {saveMessage && <p className="mt-4 text-sm text-emerald-700">{saveMessage}</p>}
        {saveError && <p className="mt-4 text-sm text-red-400">{saveError}</p>}

        <button
          type="submit"
          disabled={!canSave || isSaving}
          className="mt-6 inline-flex items-center gap-2 rounded-2xl bg-cyan-400 px-4 py-3 text-sm font-semibold text-[#fff] shadow-lg shadow-cyan-500/20 hover:bg-cyan-300 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isSaving ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
          {isSaving ? t("saving", "settings") : t("saveWorkspaceButton", "settings")}
        </button>
      </form>

      {/* Danger Zone */}
      <section className="dashboard-panel border-red-500/30 p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="text-lg font-medium text-red-400">{t("dangerZone", "settings")}</h3>
            <p className="mt-2 text-sm leading-6 text-slate-400">
              {t("deletingIrreversible", "settings")}
            </p>
          </div>
          <button
            onClick={handleOpenDeleteModal}
            disabled={!activeWorkspace}
            className="flex w-fit items-center gap-2 rounded-2xl border border-red-500/50 bg-red-500/10 px-4 py-2 text-sm font-medium text-red-400 transition-colors hover:bg-red-500/20 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Trash2 size={16} />
            {t("deleteWorkspaceButton", "settings")}
          </button>
        </div>
      </section>

      {/* Delete Confirmation Modal */}
      {isDeleteModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 px-4 backdrop-blur-sm">
          <div className="dashboard-panel max-h-[92vh] w-full max-w-md overflow-y-auto p-6">
            <div className="flex items-start justify-between gap-4 border-b border-white/10 pb-4">
              <div>
                <h3 className="text-lg font-medium text-white">{t("deleteModalTitle", "settings")}</h3>
                <p className="mt-1 text-sm text-slate-400">
                  {t("deleteModalWarning", "settings")}
                </p>
              </div>
              <button
                onClick={handleCloseDeleteModal}
                className="text-slate-400 transition-colors hover:text-white"
              >
                <X size={20} />
              </button>
            </div>

            <div className="mt-6 space-y-4">
              <div className="rounded-2xl border border-white/10 bg-red-500/5 p-4">
                <p className="text-sm text-slate-300">
                  {t("workspace", "settings")}: <span className="font-medium text-white">{activeWorkspace?.name}</span>
                </p>
              </div>

              <label className="block space-y-2">
                <span className="text-sm text-slate-400">{t("typeToConfirm", "settings").replace("{name}", activeWorkspace?.name || "")}</span>
                <input
                  type="text"
                  value={confirmName}
                  onChange={(e) => setConfirmName(e.target.value)}
                  placeholder={activeWorkspace?.name ?? t("workspaceName", "settings")}
                  className="w-full rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-white placeholder-slate-500 focus:border-red-500/50 focus:outline-none focus:ring-1 focus:ring-red-500/50"
                />
              </label>

              {deleteError && (
                <p className="text-sm text-red-400">{deleteError}</p>
              )}

              <div className="flex gap-3 pt-2">
                <button
                  type="button"
                  onClick={handleCloseDeleteModal}
                  className="flex-1 rounded-2xl border border-white/10 bg-white/5 px-4 py-2 text-sm font-medium text-slate-300 transition-colors hover:bg-white/10"
                >
                  {t("cancel", "settings")}
                </button>
                <button
                  type="button"
                  onClick={handleDeleteWorkspace}
                  disabled={!canDelete || isDeleting}
                  className="flex flex-1 items-center justify-center gap-2 rounded-2xl border border-red-500/50 bg-red-500/20 px-4 py-2 text-sm font-medium text-red-400 transition-colors hover:bg-red-500/30 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {isDeleting ? (
                    <>
                      <Loader2 size={16} className="animate-spin" />
                      {t("deleting", "settings")}
                    </>
                  ) : (
                    t("deleteWorkspaceButton", "settings")
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
