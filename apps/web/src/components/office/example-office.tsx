"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { OfficeStory, type StoryWords } from "@/lib/office/story";
import { OfficeStage } from "./office-stage";

/** The office on the public website: a made-up day that repeats, marked "Example". It uses no real
 *  data, calls no server, and is built only when somebody scrolls near it. */

const FRAME = "relative overflow-clip rounded-[2rem] border border-border bg-bg h-[clamp(520px,78svh,680px)]";

export function ExampleOffice() {
  const t = useTranslations("office");
  const [near, setNear] = useState(false);
  const spot = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!spot.current) return;
    const watch = new IntersectionObserver((e) => e.some((x) => x.isIntersecting) && setNear(true), { rootMargin: "200px" });
    watch.observe(spot.current);
    return () => watch.disconnect();
  }, []);
  if (near) return <Playing />;
  return (
    <div ref={spot} className={`${FRAME} grid place-content-center text-text-muted`}>
      {t("exampleNote")}
    </div>
  );
}

function Playing() {
  const t = useTranslations("office");
  const [story] = useState(() => new OfficeStory(t.raw("story") as StoryWords));
  return <OfficeStage source={story} example frame={FRAME} />;
}
