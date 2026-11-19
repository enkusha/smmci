/*
  Drop-in replacement for lucide-react.

  Re-exports Heroicons v2 (24/outline) under the lucide names the codebase
  already uses. Each adapter passes through className/aria/etc. and also
  honours lucide's `size` prop by translating it to inline width/height.

  Replacing the import line (`from "lucide-react"` -> `from "@/components/ui/icons"`)
  is the only edit needed per file. The Sparkles export is deliberately rebound
  to the neutral <BrandMark />.
*/

import * as React from 'react'
import {
  ArrowDownTrayIcon,
  ArrowPathIcon,
  ArrowRightIcon,
  ArrowRightOnRectangleIcon,
  ArrowTrendingUpIcon,
  Bars3Icon,
  BellIcon,
  BoltIcon,
  BriefcaseIcon,
  CalendarDaysIcon,
  ChartBarIcon,
  ChartBarSquareIcon,
  ChatBubbleLeftEllipsisIcon,
  CheckBadgeIcon,
  CheckCircleIcon,
  CheckIcon,
  ChevronDoubleLeftIcon,
  ChevronDoubleRightIcon,
  ChevronDownIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ChevronUpIcon,
  CircleStackIcon,
  ClockIcon,
  Cog6ToothIcon,
  CpuChipIcon,
  EnvelopeIcon,
  ExclamationCircleIcon,
  ExclamationTriangleIcon,
  EyeIcon,
  EyeSlashIcon,
  FunnelIcon,
  GlobeAltIcon,
  InformationCircleIcon,
  LinkIcon,
  MagnifyingGlassIcon,
  MegaphoneIcon,
  PlayCircleIcon,
  LanguageIcon,
  SunIcon,
  MoonIcon,
  PlayIcon,
  PlusIcon,
  PresentationChartLineIcon,
  ServerIcon,
  ShieldCheckIcon,
  ShieldExclamationIcon,
  Square3Stack3DIcon,
  TagIcon,
  TrashIcon,
  UserCircleIcon,
  UserIcon,
  UsersIcon,
  VideoCameraIcon,
  ViewfinderCircleIcon,
  XMarkIcon,
  PencilIcon,
} from '@heroicons/react/24/outline'

import { BrandMark } from './brand-mark'
 

type HeroIconComponent = React.ComponentType<React.SVGProps<SVGSVGElement>>

export interface IconProps extends React.SVGProps<SVGSVGElement> {
  size?: number | string
}

function adapt(Inner: HeroIconComponent) {
  const Component = ({ size, className, style, ...rest }: IconProps) => (
    <Inner
      className={className}
      style={size != null ? { width: size, height: size, ...style } : style}
      aria-hidden="true"
      {...rest}
    />
  )
  Component.displayName = `Icon(${Inner.displayName || Inner.name || 'Anonymous'})`
  return Component
}

// Navigation / chevrons
export const ChevronDown = adapt(ChevronDownIcon)
export const ChevronUp = adapt(ChevronUpIcon)
export const ChevronLeft = adapt(ChevronLeftIcon)
export const ChevronRight = adapt(ChevronRightIcon)
export const ChevronsLeft = adapt(ChevronDoubleLeftIcon)
export const ChevronsRight = adapt(ChevronDoubleRightIcon)
export const ArrowRight = adapt(ArrowRightIcon)
export const Menu = adapt(Bars3Icon)
export const X = adapt(XMarkIcon)

// Status / signals
export const Bell = adapt(BellIcon)
export const AlertCircle = adapt(ExclamationCircleIcon)
export const AlertTriangle = adapt(ExclamationTriangleIcon)
export const Info = adapt(InformationCircleIcon)
export const CheckCircle2 = adapt(CheckCircleIcon)
export const Check = adapt(CheckIcon)
export const BadgeCheck = adapt(CheckBadgeIcon)
export const ShieldAlert = adapt(ShieldExclamationIcon)
export const ShieldCheck = adapt(ShieldCheckIcon)
export const Shield = adapt(ShieldCheckIcon)
export const Clock3 = adapt(ClockIcon)

// Loader / refresh
export const Loader2 = adapt(ArrowPathIcon)
export const RefreshCw = adapt(ArrowPathIcon)

// Data / analytics
export const BarChart3 = adapt(ChartBarIcon)
export const Activity = adapt(ChartBarSquareIcon)
export const TrendingUp = adapt(ArrowTrendingUpIcon)
export const CircleGauge = adapt(PresentationChartLineIcon)
export const Database = adapt(CircleStackIcon)
export const Layers3 = adapt(Square3Stack3DIcon)
export const Server = adapt(ServerIcon)

// People
export const User = adapt(UserIcon)
export const UserCircle = adapt(UserCircleIcon)
export const Users = adapt(UsersIcon)
export const Mail = adapt(EnvelopeIcon)
export const BriefcaseBusiness = adapt(BriefcaseIcon)
export const CalendarDays = adapt(CalendarDaysIcon)

// Auth / visibility
export const Eye = adapt(EyeIcon)
export const EyeOff = adapt(EyeSlashIcon)
export const LogOut = adapt(ArrowRightOnRectangleIcon)

// Actions
export const Search = adapt(MagnifyingGlassIcon)
export const Filter = adapt(FunnelIcon)
export const Plus = adapt(PlusIcon)
export const Trash2 = adapt(TrashIcon)
export const Download = adapt(ArrowDownTrayIcon)
export const Save = adapt(CheckIcon)
export const Play = adapt(PlayIcon)
export const PlayCircle = adapt(PlayCircleIcon)
export const Languages = adapt(LanguageIcon)
export const Sun = adapt(SunIcon)
export const Moon = adapt(MoonIcon)
export const Link2 = adapt(LinkIcon)
export const Tag = adapt(TagIcon)
export const Target = adapt(ViewfinderCircleIcon)
export const Settings = adapt(Cog6ToothIcon)
export const Settings2 = adapt(Cog6ToothIcon)
export const Zap = adapt(BoltIcon)

// Content
export const MessageSquareText = adapt(ChatBubbleLeftEllipsisIcon)
export const Megaphone = adapt(MegaphoneIcon)
export const Video = adapt(VideoCameraIcon)
export const Globe2 = adapt(GlobeAltIcon)
export const BrainCircuit = adapt(CpuChipIcon)

// Brand mark — replaces the legacy Sparkles motif everywhere.
export const Sparkles = BrandMark
  export const Pencil = adapt(PencilIcon)
export { BrandMark }
