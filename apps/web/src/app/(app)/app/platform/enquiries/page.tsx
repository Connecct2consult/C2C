import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { LoadingText } from "@/components/loading";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { StaffMfaNotice, requireStaff } from "../staff";

type Enquiry = {
  id: string;
  created_at: string;
  kind: "contact" | "consultation";
  status: string;
  name: string;
  email: string;
  company: string | null;
  phone: string | null;
  topic: string;
  message: string | null;
  preferred_times: string | null;
  timezone: string | null;
};

export async function generateMetadata() {
  return { title: (await getTranslations("staff"))("enquiriesTitle") };
}

async function Enquiries() {
  const me = await requireStaff("platform.enquiries.read");
  const t = await getTranslations("staff");
  const topics = await getTranslations("site.form.topics");
  if (!me.mfa_verified) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="text-2xl font-semibold">{t("enquiriesTitle")}</h1>
        <StaffMfaNotice />
      </div>
    );
  }
  const rows = await api<Enquiry[]>("/v1/platform/enquiries");
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("enquiriesTitle")}</h1>
        <p className="text-sm text-text-muted">{t("enquiriesNote")}</p>
      </div>
      {rows.length === 0 ? (
        <p className="text-text-muted">{t("enquiriesEmpty")}</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-sm">
            <thead className="bg-surface-muted text-text-muted">
              <tr>
                {["colWhen", "colType", "colFrom", "colTopic", "colMessage"].map((k) => (
                  <th key={k} scope="col" className="px-4 py-2 text-start font-medium">
                    {t(k)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((e) => (
                <tr key={e.id} className="border-t border-border align-top">
                  <td className="px-4 py-3 whitespace-nowrap">{formatDateTime(e.created_at)} UTC</td>
                  <td className="px-4 py-3">{t(`kind_${e.kind}`)}</td>
                  <td className="px-4 py-3">
                    <div className="font-medium">{e.name}</div>
                    <a href={`mailto:${e.email}`} className="text-accent">
                      {e.email}
                    </a>
                    {e.company ? <div className="text-text-muted">{e.company}</div> : null}
                    {e.phone ? <div className="text-text-muted">{e.phone}</div> : null}
                  </td>
                  <td className="px-4 py-3">{topics.has(e.topic) ? topics(e.topic) : e.topic}</td>
                  <td className="max-w-md px-4 py-3 text-text-muted">
                    {e.message ? <p className="whitespace-pre-line">{e.message}</p> : null}
                    {e.preferred_times ? <p>{t("preferred", { times: e.preferred_times })}</p> : null}
                    {e.timezone ? <p>{t("timezone", { tz: e.timezone })}</p> : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function StaffEnquiriesPage() {
  return (
    <Suspense fallback={<LoadingText ns="staff" k="loading" />}>
      <Enquiries />
    </Suspense>
  );
}
