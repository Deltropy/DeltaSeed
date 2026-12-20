import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Building2, KeyRound, Users } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { AgentExampleCard } from "@/components/agent-example/AgentExampleCard";
import { Badge, Button, Card } from "@/components/ui/primitives";
import { BRAND } from "@/config/brand";
import { useI18n } from "@/i18n";
import { localize } from "@/lib/copy";
import { useAuthStore } from "@/stores/authStore";

export function OverviewPage() {
  const { locale } = useI18n();
  const navigate = useNavigate();
  const { currentUser, activeTenant, tenants, totalUsers, totalTenants } = useAuthStore();
  const role = currentUser?.effective_role ?? currentUser?.role;
  const canRunExample = !!activeTenant && (role === "admin" || role === "member");

  const { data: health } = useQuery({
    queryKey: ["system-health"],
    queryFn: () => api.getHealth(),
    enabled: canRunExample,
    staleTime: 60_000,
    retry: false,
  });

  const { data: keys } = useQuery({
    queryKey: ["api-keys", activeTenant?.tenant_id],
    queryFn: () => api.listApiKeys(activeTenant?.tenant_id ?? "default"),
    enabled: Boolean(activeTenant?.tenant_id),
  });

  const activeKeys = (keys ?? []).filter((key) => !key.revoked).length;

  const stats = [
    { icon: Users, label: localize(locale, "平台成员", "Members"), value: String(totalUsers || 1) },
    { icon: Building2, label: localize(locale, "工作区", "Workspaces"), value: String(totalTenants || tenants.length || 1) },
    { icon: KeyRound, label: localize(locale, "启用中的 API 密钥", "Active API keys"), value: String(activeKeys) },
  ];

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-fg">
          {localize(locale, "欢迎回来", "Welcome back")}
          {currentUser ? `, ${currentUser.username}` : ""}
        </h1>
        <p className="mt-0.5 text-xs text-fg-muted">
          {localize(
            locale,
            `这是 ${BRAND.name} 的起点：账号、工作区、成员、API 密钥与用量都已就绪。`,
            `This is the ${BRAND.name} starting point: accounts, workspaces, members, API keys and usage are wired up.`,
          )}
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        {stats.map((card) => (
          <Card key={card.label} className="p-4">
            <div className="flex items-center gap-2 text-[11px] text-fg-muted">
              <card.icon className="h-3.5 w-3.5" />
              {card.label}
            </div>
            <p className="mt-2 text-xl font-semibold tabular-nums text-fg">{card.value}</p>
          </Card>
        ))}
      </div>

      <Card className="p-5">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-semibold text-fg">{activeTenant?.name ?? "Workspace"}</h2>
          <Badge>{activeTenant?.plan ?? "personal"}</Badge>
        </div>
        <dl className="mt-3 grid gap-2 text-xs sm:grid-cols-2">
          <div className="flex justify-between gap-3 border-b border-hairline py-1.5">
            <dt className="text-fg-muted">ID</dt>
            <dd className="truncate font-mono text-fg-secondary">{activeTenant?.tenant_id}</dd>
          </div>
          <div className="flex justify-between gap-3 border-b border-hairline py-1.5">
            <dt className="text-fg-muted">{localize(locale, "我的角色", "My role")}</dt>
            <dd className="text-fg-secondary">{currentUser?.role ?? ""}</dd>
          </div>
          <div className="flex justify-between gap-3 border-b border-hairline py-1.5">
            <dt className="text-fg-muted">{localize(locale, "邮箱", "Email")}</dt>
            <dd className="truncate text-fg-secondary">{currentUser?.email ?? ""}</dd>
          </div>
          <div className="flex justify-between gap-3 border-b border-hairline py-1.5">
            <dt className="text-fg-muted">{localize(locale, "工作区数量", "Workspaces")}</dt>
            <dd className="text-fg-secondary">{tenants.length}</dd>
          </div>
        </dl>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button size="sm" onClick={() => navigate("/people")}>
            {localize(locale, "管理成员", "Manage members")}
            <ArrowRight className="h-3.5 w-3.5" />
          </Button>
          <Button variant="secondary" size="sm" onClick={() => navigate("/settings")}>
            {localize(locale, "工作区设置", "Workspace settings")}
          </Button>
        </div>
      </Card>

      {canRunExample && activeTenant && health?.features?.includes("agent_example") && (
        <AgentExampleCard key={activeTenant.tenant_id} workspaceId={activeTenant.tenant_id} />
      )}

      <Card className="space-y-2 p-5">
        <h2 className="text-sm font-semibold text-fg">
          {localize(locale, "下一步该做什么", "What to build next")}
        </h2>
        <ul className="space-y-1.5 text-xs text-fg-secondary">
          {[
            localize(locale, "在「成员」里邀请同事，或用加入链接开放加入。", "Invite teammates from People, or open joining with a join link."),
            localize(locale, "在「设置 → API 密钥」创建机器凭据，接入你的服务端。", "Create machine credentials in Settings → API keys and wire them into your backend."),
            localize(locale, "打开 AI 模块（DELTASEED_AI_ENABLED=1）获得对话与流式输出。", "Turn on the AI module (DELTASEED_AI_ENABLED=1) for chat and streaming."),
            localize(locale, "把计费接到你的支付网关，用量事件已经按租户/成员记录。", "Attach billing to your payment gateway; usage events are already recorded per tenant and member."),
          ].map((item) => (
            <li key={item} className="flex gap-2">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-accent" />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
