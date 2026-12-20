import type { ComponentType } from "react";
import type { LucideIcon } from "lucide-react";
import type { ShellCommand, ShellNavItem } from "@/components/shell";
import type { Locale } from "@/i18n";

export interface ProductRoute {
  /** Route path mounted inside the authenticated AppShell (e.g. "/tickets"). */
  path: string;
  /** Lazily or eagerly loaded page component. */
  component: ComponentType;
}

export interface ProductModuleContext {
  locale: Locale;
  role: string;
  navigate: (to: string) => void;
}

export interface ProductNavEntry {
  to: string;
  label: (locale: Locale) => string;
  shortLabel?: (locale: Locale) => string;
  icon: LucideIcon;
  exact?: boolean;
  /** Optional role guard; return false to hide from sidebar and ⌘K. */
  visible?: (ctx: ProductModuleContext) => boolean;
}

export interface ProductModule {
  /** Unique module slug (matches the backend feature key by convention). */
  id: string;
  /** Authenticated routes mounted under `<AppShell />`. */
  routes: ProductRoute[];
  /** Sidebar and mobile tab navigation items. */
  navItems: ProductNavEntry[];
  /** Optional path-prefix to page-title resolver for the top bar. */
  resolveTitle?: (pathname: string, locale: Locale) => string | null;
  /** Optional extra commands appended to the ⌘K palette. */
  commands?: (ctx: ProductModuleContext) => ShellCommand[];
}

/**
 * Register product-specific SaaS modules here.
 *
 * Each module owns its routes, navigation items, page titles, and ⌘K commands,
 * so adding a new business vertical never requires editing App.tsx or AppShell.tsx.
 */
export const PRODUCT_MODULES: readonly ProductModule[] = [];

export function collectModuleNavItems(
  modules: readonly ProductModule[],
  ctx: ProductModuleContext,
): ShellNavItem[] {
  const items: ShellNavItem[] = [];
  for (const mod of modules) {
    for (const entry of mod.navItems) {
      const hidden = entry.visible ? !entry.visible(ctx) : false;
      items.push({
        to: entry.to,
        label: entry.label(ctx.locale),
        shortLabel: entry.shortLabel ? entry.shortLabel(ctx.locale) : entry.label(ctx.locale),
        icon: entry.icon,
        exact: entry.exact,
        hidden,
      });
    }
  }
  return items;
}

export function resolveModuleTitle(
  modules: readonly ProductModule[],
  pathname: string,
  locale: Locale,
): string | null {
  for (const mod of modules) {
    const title = mod.resolveTitle?.(pathname, locale);
    if (title) return title;
  }
  return null;
}

export function collectModuleCommands(
  modules: readonly ProductModule[],
  ctx: ProductModuleContext,
): ShellCommand[] {
  const result: ShellCommand[] = [];
  for (const mod of modules) {
    if (mod.commands) {
      result.push(...mod.commands(ctx));
    }
  }
  return result;
}
