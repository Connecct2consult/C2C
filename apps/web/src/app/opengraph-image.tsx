import { ImageResponse } from "next/og";
import { LOGO_MARK, LOGO_WORDMARK } from "@/components/logo-paths";

/** Default social-sharing card: brochure-style dark navy with the logo, headline and a coral wave. */
export const alt = "Connect2Consult — your global business back office, reimagined";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const OFF_WHITE = "#eef1f6";
const CORAL = "#d26061";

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
          background: "#0b1426",
          color: OFF_WHITE,
          position: "relative",
        }}
      >
        <svg width="1200" height="630" viewBox="0 0 1200 630" style={{ position: "absolute", top: 0, left: 0 }}>
          <path d="M-60 470 C 160 360, 320 420, 470 520 S 800 640, 960 520 S 1180 430, 1300 560" fill="none" stroke="rgba(210,96,97,0.28)" strokeWidth="26" strokeLinecap="round" />
          <path d="M-60 140 C 180 40, 360 120, 520 240 S 860 380, 1060 300 S 1240 250, 1300 330" fill="none" stroke="rgba(169,179,195,0.09)" strokeWidth="32" strokeLinecap="round" />
        </svg>
        <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
          <svg width={56} height={65} viewBox={`0 0 ${LOGO_MARK.width} ${LOGO_MARK.height}`}>
            <path fill={OFF_WHITE} fillRule="evenodd" d={LOGO_MARK.navy} />
            <path fill={CORAL} fillRule="evenodd" d={LOGO_MARK.coral} />
          </svg>
          <svg width={300} height={19} viewBox={`0 0 ${LOGO_WORDMARK.width} ${LOGO_WORDMARK.height}`}>
            <path fill={OFF_WHITE} fillRule="evenodd" d={LOGO_WORDMARK.navy} />
            <path fill={CORAL} fillRule="evenodd" d={LOGO_WORDMARK.coral} />
          </svg>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <div style={{ display: "flex", flexDirection: "column", fontSize: 76, fontWeight: 700, lineHeight: 1.04, letterSpacing: -3 }}>
            <span>Your global business back office.</span>
            <span style={{ color: "#e59a98" }}>Reimagined.</span>
          </div>
          <div style={{ fontSize: 28, color: "#a9b3c3" }}>Finance · Operations · Growth · Technology · AI</div>
        </div>
      </div>
    ),
    size,
  );
}
