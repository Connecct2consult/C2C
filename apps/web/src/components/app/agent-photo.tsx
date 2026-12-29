import Image, { type StaticImageData } from "next/image";
import { useTranslations } from "next-intl";
import adam from "@/assets/faces/adam.webp";
import adam2 from "@/assets/faces/adam-2.webp";
import david from "@/assets/faces/david.webp";
import david2 from "@/assets/faces/david-2.webp";
import emma from "@/assets/faces/emma.webp";
import emma2 from "@/assets/faces/emma-2.webp";
import maya from "@/assets/faces/maya.webp";
import maya2 from "@/assets/faces/maya-2.webp";
import omar from "@/assets/faces/omar.webp";
import omar2 from "@/assets/faces/omar-2.webp";
import sarah from "@/assets/faces/sarah.webp";
import sarah2 from "@/assets/faces/sarah-2.webp";

const PHOTOS: Record<string, StaticImageData> = {
  adam, "adam-2": adam2, maya, "maya-2": maya2, sarah, "sarah-2": sarah2,
  david, "david-2": david2, omar, "omar-2": omar2, emma, "emma-2": emma2,
};

/** The lifelike picture of an AI employee: an invented person, made by AI. It always carries the
 *  "AI" mark, so nobody takes it for a photo of a real person. */
export function AgentPhoto({ face, name, className = "size-40" }: { face: string; name?: string; className?: string }) {
  const t = useTranslations("team");
  return (
    <span className={`relative inline-block shrink-0 overflow-hidden rounded-2xl ${className}`}>
      <Image src={PHOTOS[face] ?? adam} alt={name ? t("photoAlt", { name }) : ""} unoptimized className="size-full object-cover" />
      <span className="absolute top-1.5 right-1.5 rounded-md bg-ink px-1.5 py-0.5 text-xs font-medium text-on-ink">{t("aiMark")}</span>
    </span>
  );
}
