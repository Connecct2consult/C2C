import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import type { AgentEntry, AgentVersion } from "@/lib/ai-runs";
import { api } from "@/lib/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import { StaffMfaNotice, requireStaff } from "../staff";

export async function generateMetadata() {
  return { title: (await getTranslations("aiEmployees"))("title") };
}

/** Read only on purpose: a new version must pass the evaluation before it is used
 *  (docs/AI_AGENT_SPECIFICATIONS.md, section 10), so changes are made by an engineer. */
async function Employees() {
  const me = await requireStaff("platform.agents.manage");
  const t = await getTranslations("aiEmployees");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const agents = await api<AgentEntry[]>("/v1/platform/agents");
  const versions = await Promise.all(
    agents.map((a) => api<AgentVersion[]>(`/v1/platform/agents/${encodeURIComponent(a.key)}/versions`)),
  );
  const tier = (key: string) => (key === "large" ? t("large") : t("small"));
  const tools = (names: string[]) => (names.length > 0 ? names.join(", ") : t("noTools"));

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-3xl text-navy">{t("title")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-text-muted">{t("intro")}</p>
      </div>
      {agents.map((a, i) => (
        <section key={a.key} aria-labelledby={`agent-${a.key}`} className="rounded-2xl glass-card p-5">
          <h2 id={`agent-${a.key}`} className="text-lg font-medium text-navy">
            {a.name}
          </h2>
          <p className={`text-sm ${a.active ? "text-success" : "text-danger"}`}>
            {a.active ? t("on", { version: a.prompt_version }) : t("off")}
          </p>
          <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-text-muted">{t("model")}</dt>
              <dd>{tier(a.model_tier)}</dd>
            </div>
            <div>
              <dt className="text-text-muted">{t("tools")}</dt>
              <dd className="break-words">{tools(a.allowed_tools)}</dd>
            </div>
            <div>
              <dt className="text-text-muted">{t("limits")}</dt>
              <dd>{t("limitsValue", { tools: a.max_tool_calls, tokens: formatNumber(a.max_output_tokens) })}</dd>
            </div>
          </dl>
          <details className="mt-4">
            <summary className="cursor-pointer text-sm text-navy">{t("history", { count: versions[i].length })}</summary>
            <ol className="mt-3 flex flex-col gap-4">
              {versions[i].map((v) => (
                <li key={v.version} className="border-t border-border pt-3 text-sm">
                  <p className="font-medium">
                    {t("version", { version: v.version })}
                    {v.active ? <span className="ms-2 text-success">{t("inUse")}</span> : null}
                  </p>
                  <p className="text-text-muted">
                    {formatDateTime(v.created_at)} UTC · {v.note}
                  </p>
                  <p className="text-text-muted">
                    {tier(v.model_tier)} · {tools(v.allowed_tools)}
                  </p>
                  <details className="mt-2">
                    <summary className="cursor-pointer text-navy">{t("instructions")}</summary>
                    <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap rounded-lg bg-surface-muted p-3 font-sans text-xs">
                      {v.system_prompt}
                    </pre>
                  </details>
                </li>
              ))}
            </ol>
          </details>
        </section>
      ))}
    </div>
  );
}

export default function StaffAIEmployeesPage() {
  return (
    <Suspense fallback={<LoadingText ns="staff" k="loading" />}>
      <Employees />
    </Suspense>
  );
}
