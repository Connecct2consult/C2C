"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState, useSyncExternalStore } from "react";
import { decideApproval } from "@/app/(app)/app/orgs/[orgId]/approvals/actions";
import { replyFromOffice, sendFromOffice } from "@/app/(app)/app/orgs/[orgId]/command/actions";
import { type Actions, type Deps, LiveWork } from "@/lib/office/live";
import type { Fact, Snapshot, Words } from "@/lib/office/real";
import { OfficeStage } from "./office-stage";
import { FRAME, LIST_FRAME, mainButton } from "./styles";

/** The live office at the top of the dashboard, with the person's own real requests. */

type Props = {
  orgId: string;
  orgName: string;
  /** The person's first name or display name. */
  name?: string;
  /** Null when it could not be read. */
  first: Snapshot | null;
  canAsk: boolean;
  suggestions: readonly string[];
  children?: ReactNode;
};
const never = () => () => {};

export function LiveOffice(props: Props) {
  const t = useTranslations("office");
  const router = useRouter();
  // The office needs the person's own clock and screen, so it starts in the browser.
  const ready = useSyncExternalStore(never, () => true, () => false);
  if (ready && props.first) return <Office {...props} first={props.first} />;
  return (
    <div className="flex flex-col gap-6">
      <section aria-label={t("label")} className={props.first ? FRAME : LIST_FRAME}>
        <div className="p-5 sm:px-8 sm:py-6">
          <Title org={props.orgName} />
          <div role="status" className="mt-3 text-text-muted">
            {props.first ? (
              t("loading")
            ) : (
              <>
                <p className="font-medium text-navy">{t("failed.title")}</p>
                <p>{t("failed.text")}</p>
                <button type="button" onClick={() => router.refresh()} className={`mt-3 ${mainButton}`}>
                  {t("failed.retry")}
                </button>
              </>
            )}
          </div>
        </div>
      </section>
      {props.children}
    </div>
  );
}

function Title({ greeting, org }: { greeting?: string; org: string }) {
  return (
    <h1 className="font-display text-3xl tracking-tight break-words text-navy">
      {greeting ? <span className="block">{greeting}</span> : null} <span className={greeting ? "block font-sans text-base tracking-normal" : ""}>{org}</span>
    </h1>
  );
}

function browserDeps(orgId: string, actions: Actions): Deps {
  const base = `/app/orgs/${orgId}`;
  return {
    actions,
    async load() {
      const answer = await fetch(`${base}/office`, { cache: "no-store" });
      if (!answer.ok) throw new Error(`office ${answer.status}`);
      return (await answer.json()) as Snapshot;
    },
    stream(taskId, after, on) {
      const source = new EventSource(`${base}/command/${taskId}/stream?after=${after}`);
      source.addEventListener("progress", (e) => on.event(JSON.parse((e as MessageEvent<string>).data) as Fact));
      source.addEventListener("done", on.done);
      // The browser retries by itself; it gives up only if the server says there is nothing to follow.
      source.onerror = () => source.readyState === EventSource.CLOSED && on.lost();
      return () => source.close();
    },
    hidden: () => document.hidden,
    onVisible(fn) {
      document.addEventListener("visibilitychange", fn);
      return () => document.removeEventListener("visibilitychange", fn);
    },
  };
}

function Office({ orgId, orgName, name, first, canAsk, suggestions, children }: Props & { first: Snapshot }) {
  const t = useTranslations("office");
  const format = useFormatter();
  const router = useRouter();
  const [live] = useState(() => {
    const words: Words = {
      doing: (key, title) => t(`doing.${key}`, { title }),
      names: (list) => format.list(list),
      link: (id) => `/app/orgs/${orgId}/command/${id}`,
      approvalLink: (id) => `/app/orgs/${orgId}/approvals/${id}`,
    };
    const actions: Actions = {
      send: (text, agent, follows) => sendFromOffice(orgId, { text, agent, follows }),
      reply: (taskId, answer) => replyFromOffice(orgId, taskId, answer),
      async decide(id, approve) {
        const form = new FormData();
        form.set("decision", approve ? "approved" : "rejected");
        const done = await decideApproval(orgId, id, undefined, form);
        return { error: done?.error };
      },
    };
    return new LiveWork(first, words, browserDeps(orgId, actions));
  });
  useEffect(() => live.onEvent((e) => e.type === "settled" && router.refresh()), [live, router]);

  const hour = new Date().getHours();
  const greeting = t(`greeting.${hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening"}`);
  return (
    <OfficeStage
      source={live}
      canAsk={canAsk}
      suggestions={suggestions}
      title={<Title greeting={name ? t("greeting.named", { greeting, name }) : greeting} org={orgName} />}
    >
      {children}
    </OfficeStage>
  );
}
