import type { Metadata } from "next";

export const SITE_NAME = "Connect2Consult";

/** Per-page search and sharing metadata: title, description, canonical link, and Open Graph /
 *  Twitter cards that use this page's own title and description (without this, every page would
 *  share the home page's card, because a page's openGraph replaces the layout's rather than merging).
 *  The share image comes from app/opengraph-image.tsx. `absoluteTitle` skips the "· Connect2Consult"
 *  suffix (the home page). */
export function pageMetadata({
  path,
  title,
  description,
  absoluteTitle = false,
}: {
  path: string;
  title: string;
  description: string;
  absoluteTitle?: boolean;
}): Metadata {
  const fullTitle = absoluteTitle ? title : `${title} · ${SITE_NAME}`;
  return {
    title: absoluteTitle ? { absolute: title } : title,
    description,
    alternates: { canonical: path },
    openGraph: { type: "website", siteName: SITE_NAME, url: path, title: fullTitle, description, locale: "en_US" },
    twitter: { card: "summary_large_image", title: fullTitle, description },
  };
}
