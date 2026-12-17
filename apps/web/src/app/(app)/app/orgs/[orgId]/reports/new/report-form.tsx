"use client";

import { useTranslations } from "next-intl";
import { useActionState, useState } from "react";
import { Field, FormMessage, SubmitButton } from "@/components/forms";
import { PRESETS, type Preset, presetPeriod } from "@/lib/reports";
import { createReport } from "../actions";

/** Name and dates of a new report. The inputs keep their values after a failed try (they are
 *  controlled), and a quick choice fills both days and a matching name. */
export function ReportForm({ orgId, today }: { orgId: string; today: string }) {
  const t = useTranslations("reports");
  const [state, action] = useActionState(createReport.bind(null, orgId), undefined);
  const first = presetPeriod("last30", today);
  const [start, setStart] = useState(first.start);
  const [end, setEnd] = useState(first.end);
  const [title, setTitle] = useState(t("presets.last30"));

  const pick = (p: Preset) => {
    const period = presetPeriod(p, today);
    setStart(period.start);
    setEnd(period.end);
    setTitle(t(`presets.${p}`));
  };

  return (
    <form action={action} className="flex max-w-xl flex-col gap-4">
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t("presetsLabel")}</legend>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => pick(p)}
              className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-surface-muted"
            >
              {t(`presets.${p}`)}
            </button>
          ))}
        </div>
      </fieldset>
      <Field
        label={t("fieldTitle")}
        name="title"
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        required
        minLength={2}
        maxLength={200}
        error={state?.fieldErrors?.title}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={t("fieldStart")}
          name="period_start"
          type="date"
          value={start}
          max={today}
          onChange={(e) => setStart(e.target.value)}
          required
          error={state?.fieldErrors?.period_start}
        />
        <Field
          label={t("fieldEnd")}
          name="period_end"
          type="date"
          value={end}
          min={start}
          onChange={(e) => setEnd(e.target.value)}
          required
          error={state?.fieldErrors?.period_end}
        />
      </div>
      <FormMessage state={state} />
      <div>
        <SubmitButton pendingText={t("creating")}>{t("create")}</SubmitButton>
      </div>
    </form>
  );
}
