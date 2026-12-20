"use client";

import { usePathname } from "next/navigation";
import { useLayoutEffect, useRef } from "react";

/** The entrance animation (.rise) welcomes a visitor once, when the site opens. Replaying it on every
 *  menu click hid each new page for about a second, so the first page change switches it off
 *  (globals.css, [data-moved]). A layout effect runs before the new page is painted. */
export function FirstVisitMotion() {
  const pathname = usePathname();
  const first = useRef(pathname);
  useLayoutEffect(() => {
    if (pathname !== first.current) document.documentElement.setAttribute("data-moved", "");
  }, [pathname]);
  return null;
}
