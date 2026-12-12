import { useTranslations } from "next-intl";

export function LoadingText({ k = "loading", ns = "common" }: { k?: string; ns?: string }) {
  const t = useTranslations(ns);
  return <p className="text-sm text-text-muted">{t(k)}</p>;
}
