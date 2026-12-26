import { siteUrl } from "@/lib/site/config";
import { SITE_NAME } from "@/lib/site/seo";

/** schema.org structured data for search engines. Only facts we actually know and show: the company's
 *  legal name and address (in every footer); no phone (D-37), ratings or social profiles. Every block must match what the
 *  page visibly shows (search engines ignore or penalise structured data that does not). */
export function JsonLd({ data }: { data: Record<string, unknown> | Record<string, unknown>[] }) {
  return (
    <script
      type="application/ld+json"
      // JSON.stringify output with "<" escaped cannot break out of the script element.
      dangerouslySetInnerHTML={{ __html: JSON.stringify(data).replace(/</g, "\\u003c") }}
    />
  );
}

const orgId = () => `${siteUrl()}/#organization`;

/** The company (home page). Regions match the regions line shown on the site. */
export function organizationData(description: string): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "ProfessionalService",
    "@id": orgId(),
    name: SITE_NAME,
    legalName: "Connect2Consult LLC",
    alternateName: "C2C",
    address: {
      "@type": "PostalAddress",
      streetAddress: "Albuquerque Plaza, Office 806, 201 Third Street NW",
      addressLocality: "Albuquerque",
      addressRegion: "NM",
      postalCode: "87102",
      addressCountry: "US",
    },
    url: siteUrl(),
    logo: `${siteUrl()}/icon.svg`,
    description,
    areaServed: ["United States", "United Arab Emirates", "United Kingdom", "Canada", "Pakistan"],
    knowsAbout: [
      "Bookkeeping and accounting",
      "Financial planning and analysis",
      "Fractional CFO services",
      "US company formation",
      "Business process outsourcing",
      "AI workforce automation",
    ],
  };
}

export function websiteData(): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "WebSite",
    "@id": `${siteUrl()}/#website`,
    name: SITE_NAME,
    url: siteUrl(),
    publisher: { "@id": orgId() },
    inLanguage: "en",
  };
}

/** A service area page (advisory, AI, business solutions). `services` are the offerings listed on it. */
export function serviceData({
  name,
  description,
  path,
  services,
}: {
  name: string;
  description: string;
  path: string;
  services: string[];
}): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "Service",
    name,
    description,
    url: `${siteUrl()}${path}`,
    provider: { "@type": "ProfessionalService", "@id": orgId(), name: SITE_NAME, url: siteUrl() },
    areaServed: "Worldwide",
    hasOfferCatalog: {
      "@type": "OfferCatalog",
      name,
      itemListElement: services.map((s) => ({ "@type": "Offer", itemOffered: { "@type": "Service", name: s } })),
    },
  };
}

/** FAQ data; the same questions and answers must be visible on the page. */
export function faqData(items: { q: string; a: string }[]): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: items.map((i) => ({ "@type": "Question", name: i.q, acceptedAnswer: { "@type": "Answer", text: i.a } })),
  };
}
