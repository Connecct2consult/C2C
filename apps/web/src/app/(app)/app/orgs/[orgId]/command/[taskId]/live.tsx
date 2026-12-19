"use client";

import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { formatTime } from "@/lib/format";
import type { TaskEvent } from "@/lib/tasks";

type Connection = "live" | "paused" | "done";

/** The task's timeline. While the task runs, new entries arrive as they happen (Server-Sent
 *  Events through this site's own server); when it ends the page reloads its answer. */
export function LiveTimeline({
  orgId,
  taskId,
  initial,
  running,
}: {
  orgId: string;
  taskId: string;
  initial: TaskEvent[];
  running: boolean;
}) {
  const t = useTranslations("command");
  const router = useRouter();
  const [events, setEvents] = useState<TaskEvent[]>(initial);
  const [connection, setConnection] = useState<Connection>(running ? "live" : "done");
  const after = initial.length ? initial[initial.length - 1].id : 0;

  useEffect(() => {
    if (!running) return;
    const source = new EventSource(`/app/orgs/${orgId}/command/${taskId}/stream?after=${after}`);
    source.addEventListener("progress", (e) => {
      const event = JSON.parse((e as MessageEvent<string>).data) as TaskEvent;
      setEvents((list) => (list.some((x) => x.id === event.id) ? list : [...list, event]));
      setConnection("live");
    });
    source.addEventListener("done", () => {
      source.close();
      setConnection("done");
      router.refresh(); // show the answer (or the error) from the server
    });
    source.onerror = () => {
      // The browser retries by itself; it gives up only if the server says there is nothing to follow.
      setConnection(source.readyState === EventSource.CLOSED ? "paused" : "live");
    };
    return () => source.close();
  }, [orgId, taskId, running, after, router]);

  return (
    <section aria-labelledby="timeline-title" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="timeline-title" className="text-lg font-medium text-navy">
          {t("timelineTitle")}
        </h2>
        {connection === "live" ? (
          <span className="flex items-center gap-2 text-xs text-text-muted" role="status">
            <span className="size-2 animate-pulse rounded-full bg-accent motion-reduce:animate-none" aria-hidden />
            {t("working")}
          </span>
        ) : connection === "paused" ? (
          <span className="text-xs text-text-muted" role="status">
            {t("paused")}
          </span>
        ) : null}
      </div>
      <ol className="flex flex-col gap-2 border-s-2 border-border ps-4" aria-live="polite">
        {events.map((e) => (
          <li key={e.id} className="text-sm">
            <span className="me-2 text-xs whitespace-nowrap text-text-muted tabular-nums">{formatTime(e.at)}</span>
            <span className={e.type === "tool.blocked" || e.type === "task.failed" ? "text-danger" : undefined}>
              {e.message}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
