"use client";

import { useEffect } from "react";

/** Streamed pages arrive after the browser has tried to jump to the address's #part, so the jump
 *  is lost. Rendered at the end of such a page, this makes the jump once the content is there. */
export function ScrollToHash() {
  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (id) document.getElementById(id)?.scrollIntoView({ block: "start" });
  }, []);
  return null;
}
