# Connect2Consult — Design System

The visual rules for the public website and the signed-in app. Everything here lives in code:
colours and type in [`apps/web/src/app/globals.css`](../apps/web/src/app/globals.css), fonts in
[`apps/web/src/app/layout.tsx`](../apps/web/src/app/layout.tsx), building blocks in
[`apps/web/src/components/site/`](../apps/web/src/components/site/).

**Status:** working design, 2026-12-13. The logo and final brand colours are placeholders until the
founder supplies them (see §8).

## 1. Direction

"Trust and authority": calm, precise, premium. It should feel like a serious finance firm that also
runs modern software, not a generic AI start-up.

- Navy, warm off-white, silver and one trust blue. Blue is kept for actions and highlights.
- An editorial serif for headings, and a clean sans-serif for everything else.
- No stock photos, no purple "AI" gradients, no emoji icons. Illustrations are drawn in code and
  always labelled "Illustration only. Not real data."
- Motion is quiet and short. It always respects the visitor's "reduce motion" setting.

## 2. Colours

Components never use raw colour codes. They use these names, which switch automatically in dark mode.

| Name | Light | Dark | Used for |
|---|---|---|---|
| `bg` | `#fafaf8` | `#0a0e15` | Page background |
| `surface` | `#ffffff` | `#111723` | Cards, forms |
| `surface-muted` | `#f2f3f5` | `#171e2c` | Alternate sections, hovers |
| `border` / `border-strong` | `#e4e6ea` / `#cfd4dc` | `#232c3b` / `#33405a` | Dividers, inputs |
| `text` / `text-muted` | `#1b2130` / `#576072` | `#e7eaf0` / `#9aa4b4` | Body text |
| `navy` | `#0f1b33` | `#f2f4f8` | Headings, primary buttons |
| `accent` | `#2a56c6` | `#8aabff` | Links, highlights, focus |
| `accent-soft` | `#edf1fb` | `#151f36` | Icon badges, tags |
| `ink` / `on-ink` | `#0f1b33` / `#eef1f6` | `#121a2a` / `#eef1f6` | Deep panels (call-to-action band, sign-in panel) |
| `danger` / `success` | `#b42318` / `#067647` | `#f97066` / `#47cd89` | Form errors, confirmations |

Text colours meet WCAG AA contrast (4.5:1) on their backgrounds in both modes.

## 3. Type

| Role | Font | Where |
|---|---|---|
| Display headings | Instrument Serif (`font-display`) | Page and section titles: `display-xl`, `display-lg`, `display-md` |
| Body and interface | Geist Sans | Everything else; 16 px base, line height about 1.6 |
| Labels and data | Geist Mono | Section labels (`eyebrow`), numbers in illustrations |

The fonts are self-hosted through `next/font`, so no request leaves the site.

## 4. Layout and spacing

- The content width is at most 1200 px (`Container`). Sections use generous vertical space (`Section`).
- Mobile first. Checked on every page at phone (375 px), tablet (768 px) and desktop widths: nothing scrolls sideways.
- Corners: inputs and cards are rounded (`rounded-2xl`/`3xl`); buttons are fully rounded.
- Shadows: `shadow-soft` (resting) and `shadow-lift` (raised cards, menus), tinted navy, never grey.

## 5. Building blocks

| Component | File | Purpose |
|---|---|---|
| `Container`, `Section`, `SectionHeader`, `Eyebrow` | `ui.tsx` | Page structure |
| `ButtonLink` / `buttonClass` | `ui.tsx` | Variants: primary, secondary, ghost, light, outlineLight |
| `Card`, `IconBadge`, `CheckList`, `Tag`, `ArrowLink` | `ui.tsx` | Content pieces; `Tag` "draft" marks placeholders |
| `PageHero`, `CtaBand`, `Faq`, `Steps` | `blocks.tsx` | Repeated page sections |
| `Breadcrumbs` | `breadcrumbs.tsx` | "Home › (Services ›) Page" trail at the top of every inner page, also readable by search engines |
| `SiteNav`, `SiteFooter` | `site-nav.tsx`, `footer.tsx` | Header (services menu, phone menu, theme switch) and footer |
| `EnquiryForm` | `enquiry-form.tsx` | Contact and consultation forms |
| `LegalPage` | `legal-page.tsx` | Privacy and Terms, with contents list |
| `Icon` | `icons.tsx` | One line-icon set, 24 px grid, 1.6 stroke |
| `CommandCenterVisual`, `ForecastVisual`, `RouteVisual` | `visuals.tsx` | Code-drawn illustrations |

## 6. Motion

| Class | Effect |
|---|---|
| `rise` | Fades and lifts content in on load; stagger with `--d` (delay) |
| `reveal` | Fades sections in as they scroll into view (CSS only, no JavaScript) |
| `draw`, `float-slow`, `pulse-dot` | Small touches inside illustrations |

Durations are 200–700 ms with a soft ease-out. With "reduce motion" on, everything appears
immediately.

## 7. Accessibility rules

- Every page has a "Skip to main content" link, one `h1`, and landmarks (header, nav, main, footer).
- Keyboard: every control is reachable and has a visible focus ring. Menus close with Escape.
- Forms have visible labels (never only placeholders). Errors appear next to the field, are linked
  to it for screen readers, and clear once the field is edited. Messages receive focus.
- Icon-only buttons have spoken labels. Decorative icons are hidden from screen readers.
- Touch targets are at least 40–44 px.

## 8. Waiting on the founder

| Item | Today |
|---|---|
| Logo | Text wordmark "Connect**2**Consult" (`components/wordmark.tsx`) |
| Brand colours | The palette above, which can be swapped in one file |
| Final wording | Draft copy in `messages/en.json`, with a "Preview build" banner on every page |
| Contact details, legal entity | Marked "to be confirmed" |
| Photos of the team or office | None, by choice; code-drawn illustrations instead |
