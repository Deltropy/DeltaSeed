import { Boxes } from "lucide-react";
import { describe, expect, it, vi } from "vitest";
import { BRAND } from "@/config/brand";
import {
  collectModuleCommands,
  collectModuleNavItems,
  resolveModuleTitle,
  type ProductModule,
} from "./registry";

const StubPage = () => null;

const sampleModules: ProductModule[] = [
  {
    id: "tickets",
    routes: [{ path: "/tickets", component: StubPage }],
    navItems: [
      {
        to: "/tickets",
        label: (locale) => (locale === "zh" ? "工单" : "Tickets"),
        icon: Boxes,
      },
      {
        to: "/tickets/admin",
        label: () => "Triage",
        icon: Boxes,
        visible: (ctx) => ctx.role === "admin",
      },
    ],
    resolveTitle: (pathname, locale) =>
      pathname.startsWith("/tickets") ? (locale === "zh" ? "工单" : "Tickets") : null,
    commands: (ctx) => [
      {
        id: "tickets:new",
        label: "New ticket",
        group: "Actions",
        icon: Boxes,
        onSelect: () => ctx.navigate("/tickets?new=1"),
      },
    ],
  },
];

describe("frontend product module registry & brand config", () => {
  it("exposes centralized brand defaults", () => {
    expect(BRAND.name).toBe("DeltaSeed");
    expect(BRAND.homeRoute).toBe("/overview");
    expect(BRAND.logoSrc).toMatch(/^\//);
  });

  it("collects nav items with role visibility and locale labels", () => {
    const navigate = vi.fn();
    const viewerNav = collectModuleNavItems(sampleModules, {
      locale: "zh",
      role: "viewer",
      navigate,
    });
    expect(viewerNav).toHaveLength(2);
    expect(viewerNav[0].label).toBe("工单");
    expect(viewerNav[0].hidden).toBe(false);
    expect(viewerNav[1].hidden).toBe(true);

    const adminNav = collectModuleNavItems(sampleModules, {
      locale: "en",
      role: "admin",
      navigate,
    });
    expect(adminNav[0].label).toBe("Tickets");
    expect(adminNav[1].hidden).toBe(false);
  });

  it("resolves module titles and collects commands", () => {
    expect(resolveModuleTitle(sampleModules, "/tickets/123", "en")).toBe("Tickets");
    expect(resolveModuleTitle(sampleModules, "/unknown", "en")).toBeNull();

    const navigate = vi.fn();
    const cmds = collectModuleCommands(sampleModules, {
      locale: "en",
      role: "member",
      navigate,
    });
    expect(cmds).toHaveLength(1);
    cmds[0].onSelect();
    expect(navigate).toHaveBeenCalledWith("/tickets?new=1");
  });
});
