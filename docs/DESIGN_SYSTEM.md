# Connect2Consult — Design System

The visual rules for the public website and the signed-in app. Everything here lives in code:
colours and type in [`apps/web/src/app/globals.css`](../apps/web/src/app/globals.css), fonts in
[`apps/web/src/app/layout.tsx`](../apps/web/src/app/layout.tsx), building blocks in
[`apps/web/src/components/site/`](../apps/web/src/components/site/).

**Status:** working design, updated 2026-12-15 from the founder's *2026 Global Services & Pricing*
brochure: real logo, brand navy and coral, a bold sans for headings and flowing "wave" decoration.

## 1. Direction

"Trust and authority", softened and fluid: calm, precise, premium. It should feel like a serious
finance firm that also runs modern software, not a generic AI start-up. The founder asked for a
fluid design style with less vibrant colours than the brochure itself.

- Brand navy (`#142B50`) and coral (`#D26061`) on soft off-white, or deep navy in dark mode. Navy
  carries headings and buttons; coral is a small accent (eyebrows, prices, the "2" in the logo).
- Flowing wave ribbons (`Waves`, `waves.tsx`) behind heroes and dark panels, and generous rounded cards.
- One clean sans-serif family: heavy and tight for headings, regular for everything else.
- No stock photos, no purple "AI" gradients, no emoji icons. Illustrations are drawn in code and
  always labelled "Illustration only. Not real data."
- Motion is quiet and short. It always respects the visitor's "reduce motion" setting.

## 2. Colours

Components never use raw colour codes. They use these names, which switch automatically in dark mode.

| Name | Light | Dark | Used for |
|---|---|---|---|
| `bg` | `#f6f7fa` | `#0b1426` | Page background |
| `surface` | `#ffffff` | `#121d33` | Cards, forms |
| `surface-muted` | `#eef1f6` | `#18243c` | Alternate sections, hovers |
| `border` / `border-strong` | `#e1e5ec` / `#c9d0db` | `#24314a` / `#33435f` | Dividers, inputs |
| `text` / `text-muted` | `#1c2a40` / `#5a6476` | `#e6eaf1` / `#9aa6b8` | Body text |
| `navy` | `#142b50` | `#f3f5f9` | Headings, primary buttons |
| `accent` | `#a94d4c` | `#e59a98` | Coral for small text: eyebrows, prices, links, focus (darkened in light mode so it passes AA) |
| `coral` | `#d26061` | `#d26061` | Brand coral for shapes only: waves, logo, highlights on large elements |
| `accent-soft` | `#eaeef5` | `#1b2944` | Icon badges, tags |
| `ink` / `on-ink` / `on-ink-accent` | `#0b1426` / `#eef1f6` / `#e59a98` | `#101b30` / same | Deep panels (call-to-action band, AI section, sign-in panel) |
| `danger` / `success` | `#b42318` / `#067647` | `#f97066` / `#47cd89` | Form errors, confirmations |

Text colours meet WCAG AA contrast (4.5:1) on their backgrounds in both modes.

## 3. Type

| Role | Font | Where |
|---|---|---|
| Display headings | Geist Sans, weight 650, tight tracking (`font-display`) | Page and section titles: `display-xl`, `display-lg`, `display-md`; the last words of key headlines in coral |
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
| `Waves` | `waves.tsx` | Flowing brand ribbons behind heroes and dark panels (decorative, slow drift) |
| `PackageCard`, `PriceList`, `OfferBanner` | `pricing.tsx` | Plans, service price lists and the new-client offer |
| `Wordmark`, `LogoMark`, `LogoWordmark` | `components/wordmark.tsx` | The real logo, drawn from `logo-paths.ts`; the navy part turns off-white in dark mode |

## 6. Motion

| Class | Effect |
|---|---|
| `rise` | Fades and lifts content in on load; stagger with `--d` (delay) |
| `reveal` | Fades sections in as they scroll into view (CSS only, no JavaScript) |
| `draw`, `float-slow`, `pulse-dot` | Small touches inside illustrations |
| `wave-drift` | Very slow sideways drift of the brand waves (18 s loop) |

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
| Logo | **Supplied** (2026 brochure). Traced into `components/logo-paths.ts`; site icon `app/icon.svg`. Original SVG files from the designer would still be welcome for sharper large sizes |
| Brand colours | **Supplied** (navy `#142B50`, coral `#D26061`), softened as above |
| Prices and service list | **Supplied** (2026 brochure); in `messages/en.json` under `site.pricing` |
| Final wording | Draft copy in `messages/en.json`, with a "Preview build" banner on every page |
| Contact details, legal entity | Marked "to be confirmed" |
| Photos of the team or office | None, by choice; code-drawn illustrations instead |
