import { ImageResponse } from "next/og";

/** Default social-sharing card (text only, no logo until brand assets arrive; D-12). */
export const alt = "Connect2Consult — human expertise and AI employees, working as one back office";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: 80,
          background: "#0f1b33",
          color: "#eef1f6",
        }}
      >
        <div style={{ display: "flex", fontSize: 34, fontWeight: 600, letterSpacing: -1 }}>
          Connect<span style={{ color: "#a7c0ff" }}>2</span>Consult
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <div style={{ fontSize: 72, lineHeight: 1.05, letterSpacing: -2, maxWidth: 950 }}>
            Human expertise and AI employees, working as one back office.
          </div>
          <div style={{ fontSize: 28, color: "#aeb7c6" }}>Advisory · C2C AI · Business Solutions</div>
        </div>
      </div>
    ),
    size,
  );
}
