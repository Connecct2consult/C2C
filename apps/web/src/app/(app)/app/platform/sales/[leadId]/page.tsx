import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { ApiError, api } from "@/lib/api";
import { isUuid } from "@/lib/business";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";
import { type LeadDetail, type Staff, staffName } from "@/lib/sales";
import { StaffMfaNotice, requireStaff } from "../../staff";
import { deleteActivity } from "../actions";
import { ActivityForm, DeleteLeadForm, LeadForm } from "../forms";

type Props = PageProps<"/app/platform/sales/[leadId]">;

export async function generateMetadata() {
  return { title: (await getTranslations("sales"))("detailsTitle") };
}

async function Lead({ params }: Pick<Props, "params">) {
  const { leadId } = await params;
  if (!isUuid(leadId)) notFound();
  const me = await requireStaff("platform.sales.read");
  const t = await getTranslations("sales");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="text-2xl font-semibold">{t("detailsTitle")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  let lead: LeadDetail;
  let staff: Staff[];
  try {
    [lead, staff] = await Promise.all([
      api<LeadDetail>(`/v1/platform/sales/leads/${leadId}`),
      api<Staff[]>("/v1/platform/sales/staff"),
    ]);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 403)) notFound();
    throw e;
  }
  const canWrite = me.platform_permissions.includes("platform.sales.write");
  const canDelete = me.platform_permissions.includes("platform.sales.delete");

  const facts: [string, string][] = [
    [t("fields.company"), lead.company ?? t("none")],
    [t("fields.email"), lead.email ?? t("none")],
    [t("fields.phone"), lead.phone ?? t("none")],
    [t("fields.stage"), t(`options.stage.${lead.stage}`)],
    [t("fields.source"), t(`options.source.${lead.source}`)],
    [t("fields.interest"), t(`options.interest.${lead.interest}`)],
    [t("fields.owner_id"), lead.owner_name ?? t("unassigned")],
    [
      t("fields.estimated_value"),
      lead.estimated_value && lead.currency ? formatMoney(lead.estimated_value, lead.currency) : t("none"),
    ],
    [t("fields.next_follow_up"), lead.next_follow_up ? formatDate(lead.next_follow_up) : t("none")],
    ...(lead.stage === "lost" ? ([[t("fields.lost_reason"), lead.lost_reason ?? t("none")]] as [string, string][]) : []),
    [t("fields.notes"), lead.notes ?? t("none")],
  ];

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold break-words">{lead.name}</h1>
        <p className="mt-1 text-sm text-text-muted">
          {t("meta", { created: formatDate(lead.created_at), stage: formatDate(lead.stage_changed_at) })}
          {lead.closed_at ? ` · ${t("closedOn", { date: formatDate(lead.closed_at) })}` : ""}
        </p>
        {lead.enquiry_id ? (
          <p className="mt-1 text-sm">
            <Link href="/app/platform/enquiries" className="text-navy hover:underline">
              {t("fromEnquiry")}
            </Link>
          </p>
        ) : null}
      </div>

      <div className="grid gap-6 xl:grid-cols-[3fr_2fr]">
        <section aria-labelledby="lead-main" className="rounded-lg border border-border bg-surface p-6">
          <h2 id="lead-main" className="mb-4 text-lg font-medium">
            {t("detailsTitle")}
          </h2>
          {canWrite ? (
            <LeadForm
              leadId={lead.id}
              values={{
                name: lead.name,
                company: lead.company,
                email: lead.email,
                phone: lead.phone,
                stage: lead.stage,
                source: lead.source,
                interest: lead.interest,
                owner_id: lead.owner_id,
                estimated_value: lead.estimated_value,
                currency: lead.currency,
                next_follow_up: lead.next_follow_up,
                lost_reason: lead.lost_reason,
                notes: lead.notes,
              }}
              staff={staff.map((s) => ({ id: s.id, label: staffName(s) }))}
              submitLabel={t("save")}
            />
          ) : (
            <>
              <p className="mb-4 text-sm text-text-muted">{t("readOnly")}</p>
              <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[10rem_1fr]">
                {facts.map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="font-medium text-text-muted">{k}</dt>
                    <dd className="break-words whitespace-pre-line">{v}</dd>
                  </div>
                ))}
              </dl>
            </>
          )}
        </section>

        <section aria-labelledby="lead-activity" className="flex flex-col gap-4 rounded-lg border border-border bg-surface p-6">
          <div>
            <h2 id="lead-activity" className="text-lg font-medium">
              {t("activityTitle")}
            </h2>
            <p className="text-sm text-text-muted">{t("activityIntro")}</p>
          </div>
          {canWrite ? (
            <div className="rounded-md bg-surface-muted p-4">
              <h3 className="mb-2 text-sm font-medium">{t("logTitle")}</h3>
              <ActivityForm leadId={lead.id} />
            </div>
          ) : null}
          {lead.activities.length === 0 ? (
            <p className="text-sm">{t("activityEmpty")}</p>
          ) : (
            <ol className="flex flex-col divide-y divide-border">
              {lead.activities.map((a) => (
                <li key={a.id} className="flex items-start justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{t(`options.kind.${a.kind}`)}</p>
                    <p className="text-sm break-words whitespace-pre-line">{a.summary}</p>
                    <p className="text-xs text-text-muted">
                      {t("activityBy", { who: a.created_by_name ?? t("none"), when: formatDateTime(a.happened_at) })}
                    </p>
                  </div>
                  {canDelete ? (
                    <form action={deleteActivity.bind(null, lead.id, a.id)}>
                      <button type="submit" className="text-xs text-danger hover:underline">
                        {t("deleteActivity")}
                        <span className="sr-only">: {a.summary.slice(0, 40)}</span>
                      </button>
                    </form>
                  ) : null}
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>

      {canDelete ? (
        <section aria-labelledby="lead-delete" className="rounded-lg border border-danger/40 bg-surface p-6">
          <h2 id="lead-delete" className="mb-2 text-lg font-medium text-danger">
            {t("deleteTitle")}
          </h2>
          <DeleteLeadForm leadId={lead.id} />
        </section>
      ) : null}

      <p>
        <Link href="/app/platform/sales" className="text-sm text-text-muted hover:text-text">
          ← {t("back")}
        </Link>
      </p>
    </div>
  );
}

export default function LeadPage({ params }: Props) {
  return (
    <Suspense fallback={<LoadingText ns="sales" k="loading" />}>
      <Lead params={params} />
    </Suspense>
  );
}
