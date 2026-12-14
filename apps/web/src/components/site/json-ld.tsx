import { siteUrl } from "@/lib/site/config";

/** Organisation structured data for search engines. Only facts we actually know: no address,
 *  phone, logo or social profiles until the founder supplies them. */
export function OrganizationJsonLd({ description }: { description: string }) {
  const data = {
    "@context": "https://schema.org",
    "@type": "ProfessionalService",
    name: "Connect2Consult",
    alternateName: "C2C",
    url: siteUrl(),
    description,
    areaServed: ["United States", "United Arab Emirates"],
    knowsAbout: ["Financial planning and analysis", "Accounting", "Business consulting", "AI workforce automation", "Company formation"],
  };
  return (
    <script
      type="application/ld+json"
      // JSON.stringify output with "<" escaped cannot break out of the script element.
      dangerouslySetInnerHTML={{ __html: JSON.stringify(data).replace(/</g, "\\u003c") }}
    />
  );
}
