import { useQueryClient } from "@tanstack/react-query";
import { Activity, Gauge, Globe, LogOut, Monitor, Moon, Settings2, Sun, Users } from "lucide-react";
import { useMemo, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api } from "@/api/client";
import {
  AppShell as Shell,
  type ShellCommand,
  type ShellLabels,
  type ShellMenuItem,
  type ShellNavItem,
  type ShellWorkspace,
} from "@/components/shell";
import { BrandLogo } from "@/components/ui/BrandLogo";
import { LocaleSwitcher } from "@/components/ui/LocaleSwitcher";
import { ConfirmDialog } from "@/components/ui/primitives";
import { BRAND } from "@/config/brand";
import { LOCALE_META, SUPPORTED_LOCALES, useI18n } from "@/i18n";
import { localize } from "@/lib/copy";
import {
  collectModuleCommands,
  collectModuleNavItems,
  PRODUCT_MODULES,
  resolveModuleTitle,
} from "@/modules/registry";
import { useAuthStore } from "@/stores/authStore";
import { useWorkspaceStore } from "@/stores/workspaceStore";

const PRODUCT_NAME = BRAND.name;
const HOME_ROUTE = BRAND.homeRoute;

/**
 * DeltaSeed wiring for the shell kit: it turns the auth and workspace stores into the
 * props `AppShell` expects. Product code edits this file; the layout itself lives in
 * `@/components/shell` and is shared unchanged.
 */
export function AppShell() {
  const { t, locale, setLocale } = useI18n();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const {
    currentUser,
    activeTenant,
    tenants,
    demoMode,
    allowWorkspaceCreation,
    refresh,
    logout,
    switchTenant,
  } = useAuthStore();
  const theme = useWorkspaceStore((s) => s.theme);
  const setTheme = useWorkspaceStore((s) => s.setTheme);
  const [signOutOpen, setSignOutOpen] = useState(false);

  const moduleCtx = useMemo(
    () => ({
      locale,
      role: currentUser?.effective_role ?? currentUser?.role ?? "viewer",
      navigate: (to: string) => navigate(to),
    }),
    [locale, currentUser?.effective_role, currentUser?.role, navigate],
  );

  const navItems: ShellNavItem[] = useMemo(
    () => [
      {
        to: "/overview",
        label: t("nav.overview"),
        shortLabel: t("nav.overviewShort"),
        icon: Activity,
        exact: true,
      },
      ...collectModuleNavItems(PRODUCT_MODULES, moduleCtx),
      {
        to: "/people",
        label: t("nav.people"),
        shortLabel: t("nav.peopleShort"),
        icon: Users,
        exact: true,
        hidden: currentUser?.people_enabled === false,
      },
      { to: "/usage", label: t("nav.usage"), shortLabel: t("nav.usageShort"), icon: Gauge },
      {
        to: "/settings",
        label: t("nav.settings"),
        shortLabel: t("nav.settingsShort"),
        icon: Settings2,
      },
    ],
    [t, currentUser?.people_enabled, moduleCtx],
  );

  const labels: Partial<ShellLabels> = useMemo(
    () => ({
      openMenu: t("shell.openMenu"),
      closeMenu: localize(locale, "关闭", "Close"),
      collapseSidebar: t("shell.collapseSidebar"),
      expandSidebar: t("shell.expandSidebar"),
      quickJump: t("shell.quickJump"),
      search: t("shell.search"),
      workspaces: t("shell.workspaces"),
      newWorkspace: t("shell.newWorkspace"),
      mobileNavigation: localize(locale, "移动端导航", "Mobile navigation"),
      commandPalette: localize(locale, "命令面板", "Command palette"),
      noResults: t("cmd.empty"),
      themeSystem: t("shell.themeSystem"),
      themeLight: t("shell.themeLight"),
      themeDark: t("shell.themeDark"),
      localUser: t("shell.localUser"),
      localWorkspace: t("shell.localWorkspace"),
      userMenuHint: t("shell.userWorkspaceHint"),
      createWorkspaceTitle: t("shell.createWorkspaceTitle"),
      createWorkspaceDescription: t("shell.createWorkspaceDesc"),
      workspaceNameLabel: t("shell.workspaceNameLabel"),
      workspaceNamePlaceholder: localize(locale, "例如 Acme", "e.g. Acme"),
      workspacePlanLabel: t("shell.workspacePlanLabel"),
      cancel: t("shell.cancel"),
      create: t("shell.create"),
      creating: t("shell.creating"),
    }),
    [t, locale],
  );

  const workspaces: ShellWorkspace[] = useMemo(
    () => tenants.map((tenant) => ({ id: tenant.tenant_id, name: tenant.name, plan: tenant.plan })),
    [tenants],
  );

  const canCreateWorkspace = Boolean(
    currentUser
      && currentUser.role !== "pending"
      && currentUser.access_status !== "disabled"
      && currentUser.access_status !== "banned"
      && !demoMode
      && (currentUser.role === "admin" || allowWorkspaceCreation),
  );
  const isAdmin = currentUser?.role === "admin";

  const title = useMemo(() => {
    const path = location.pathname;
    if (path === "/" || path.startsWith("/overview")) return t("page.overview");
    const moduleTitle = resolveModuleTitle(PRODUCT_MODULES, path, locale);
    if (moduleTitle) return moduleTitle;
    if (path.startsWith("/people")) return t("page.people");
    if (path.startsWith("/usage")) return t("page.usage");
    if (path.startsWith("/settings")) return t("page.settings");
    return PRODUCT_NAME;
  }, [location.pathname, locale, t]);

  const userMenuItems: ShellMenuItem[] = useMemo(
    () => [
      {
        id: "settings",
        label: t("nav.settings"),
        icon: Settings2,
        onSelect: () => navigate("/settings"),
      },
      {
        id: "sign-out",
        label: t("auth.signOut"),
        icon: LogOut,
        tone: "danger",
        separatorBefore: true,
        onSelect: () => setSignOutOpen(true),
      },
    ],
    [t, navigate],
  );

  const commands: ShellCommand[] = useMemo(() => {
    const navigation: ShellCommand[] = navItems
      .filter((item) => !item.hidden)
      .map((item) => ({
        id: `nav:${item.to}`,
        label: item.label,
        group: t("cmd.nav"),
        icon: item.icon,
        onSelect: () => navigate(item.to),
      }));

    const appearance: ShellCommand[] = [
      {
        id: "theme:system",
        label: t("cmd.themeSystem"),
        group: t("cmd.appearance"),
        icon: Monitor,
        onSelect: () => setTheme("system"),
      },
      {
        id: "theme:light",
        label: t("cmd.themeLight"),
        group: t("cmd.appearance"),
        icon: Sun,
        onSelect: () => setTheme("light"),
      },
      {
        id: "theme:dark",
        label: t("cmd.themeDark"),
        group: t("cmd.appearance"),
        icon: Moon,
        onSelect: () => setTheme("dark"),
      },
      ...SUPPORTED_LOCALES.map((code) => ({
        id: `locale:${code}`,
        label: LOCALE_META[code].label,
        group: t("cmd.appearance"),
        icon: Globe,
        hint: LOCALE_META[code].shortLabel,
        onSelect: () => setLocale(code),
      })),
    ];

    const moduleCommands = collectModuleCommands(PRODUCT_MODULES, moduleCtx);
    return [...navigation, ...moduleCommands, ...appearance];
  }, [navItems, moduleCtx, t, navigate, setTheme, setLocale]);

  const switchWorkspace = (tenantId: string) => {
    void (async () => {
      try {
        await switchTenant(tenantId);
        await queryClient.invalidateQueries();
        const name = tenants.find((tenant) => tenant.tenant_id === tenantId)?.name ?? "";
        toast.success(t("rbac.switchedTenant", { name }));
      } catch (error) {
        toast.error(error instanceof Error ? error.message : String(error));
      }
    })();
  };

  const createWorkspace = async (name: string, plan: string) => {
    // Errors propagate so the dialog stays open and shows the reason.
    const tenant = await api.createTenant({ name, plan: isAdmin ? plan : "team" });
    await refresh();
    try {
      await switchTenant(tenant.tenant_id);
    } catch {
      // Already active, or the caller cannot switch into the new workspace.
    }
    await queryClient.invalidateQueries();
    toast.success(t("rbac.tenantCreated", { name: tenant.name }));
  };

  const confirmSignOut = () => {
    void (async () => {
      try {
        await logout();
        setSignOutOpen(false);
        toast.success(t("auth.signedOut"));
        navigate("/login", { replace: true });
      } catch (error) {
        toast.error(error instanceof Error ? error.message : String(error));
      }
    })();
  };

  return (
    <>
      <Shell
        brand={{
          name: PRODUCT_NAME,
          logo: <BrandLogo className="h-7 w-7" />,
          homeTo: HOME_ROUTE,
        }}
        navItems={navItems}
        labels={labels}
        user={
          currentUser
            ? {
                name: currentUser.username,
                email: currentUser.email,
                role: currentUser.effective_role ?? currentUser.role,
                avatarUrl: currentUser.avatar_url,
                avatarColor: currentUser.avatar_color,
                online: true,
              }
            : null
        }
        userMenuItems={userMenuItems}
        workspaces={workspaces}
        activeWorkspaceId={activeTenant?.tenant_id}
        onSwitchWorkspace={switchWorkspace}
        onCreateWorkspace={canCreateWorkspace ? createWorkspace : undefined}
        workspacePlans={
          isAdmin
            ? [
                { value: "personal", label: localize(locale, "个人", "Personal") },
                { value: "team", label: localize(locale, "团队", "Team") },
                { value: "enterprise", label: localize(locale, "企业", "Enterprise") },
              ]
            : [{ value: "team", label: localize(locale, "团队", "Team") }]
        }
        title={title}
        headerActions={<LocaleSwitcher variant="ghost" />}
        commands={commands}
        theme={theme}
        onThemeChange={setTheme}
        storageKey={`${BRAND.storagePrefix}-sidebar-collapsed`}
      />

      <ConfirmDialog
        open={signOutOpen}
        onOpenChange={setSignOutOpen}
        title={t("auth.signOutConfirmTitle")}
        description={t("auth.signOutConfirmDescription")}
        cancelLabel={t("shell.cancel")}
        confirmLabel={t("auth.signOut")}
        onConfirm={confirmSignOut}
      />
    </>
  );
}
