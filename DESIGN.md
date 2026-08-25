# Vivek Grover Online Portfolio Design System

## 0. Research Log

- Embedded references: shortlisted Notion, Wired, and Claude for their warm editorial/readable systems; selected `minimalist-skill.md` + `notion.md` because this assignment needs academic credibility, fast scanning, generous whitespace, and paper-like surfaces rather than startup gloss.
- Lazyweb: 2 desktop queries, 2 screens viewed (`caboodle-studio` portfolio and Codecademy projects) -> harvested a concise proof-first profile, categorical skills, grid-based project summaries, prominent project metadata, and a long-page information hierarchy that remains easy to scan.
- UI/UX database: queried `applied AI student data science portfolio professional editorial` and `professional portfolio accessibility responsive` -> retained a neutral canvas, sparse blue accent, clear grid, 16px minimum body text, explicit focus, and 375/768/1280 responsive checks; rejected the suggested Exo/Roboto Mono pairing because it conflicts with the chosen warm editorial reference and minimalist anti-generic constraints.
- Imagen drafts: `/Users/vivekgrover/.codex/generated_images/019ff447-aa82-79e2-ae92-194a093b4ae7/exec-0da6cd79-7fea-495a-8140-abb0b67107fe.png` and `/Users/vivekgrover/.codex/generated_images/019ff447-aa82-79e2-ae92-194a093b4ae7/exec-e3371040-ee19-4018-be35-5d34080a788f.png` -> selected the second draft as the reference-fidelity contract for its indexed project-dossier rail, oversized name, and restrained Swiss structure; carry forward the first draft's warmer paper texture and softer data-card depth. Generated example facts are not content authority and must be replaced by verified portfolio facts.
- Direction: a warm, precise project dossier. The signature is a numbered `01` through `05` index that connects the hero to five verified work samples, making the academic evidence visible before the visitor scrolls.

## 1. Atmosphere & Identity

The portfolio feels like a carefully prepared technical dossier: calm, specific, approachable, and credible. It combines Swiss grid discipline with warm paper surfaces so a professor can grade it quickly and an employer can understand Vivek's direction without deciphering visual effects. The memorable moment is the five-part project index in the opening view, echoed by numbered project cards below. Visual polish comes from type scale, thin rules, paper texture, and exact alignment rather than decorative animation.

### Brief and users

- Primary task: a professor opens the link, confirms all rubric sections, inspects work samples, and downloads the resume.
- Secondary task: a co-op recruiter scans role, skills, projects, education, and contact links in under two minutes.
- Tone: plain, specific, first-person where appropriate, and free of inflated claims.

### Inclusive personas

- Keyboard-first professor: must reach skip link, navigation, resume, project evidence, and contact links in logical order with strong focus indicators.
- Low-vision recruiter at 200% zoom: must read and operate the entire page without horizontal scrolling or clipped metadata.
- Motion-sensitive visitor: must receive an equivalent static experience under `prefers-reduced-motion`.
- Time-constrained mobile reviewer: must see role, primary actions, project index, skills, and credentials in a clear single-column order at 375px.

## 2. Color

### Palette

| Role | Token | Value | Usage |
|---|---|---:|---|
| Page paper | `--color-page` | `#f7f4ed` | Main canvas |
| Surface | `--color-surface` | `#fffdf8` | Cards and header |
| Surface muted | `--color-surface-muted` | `#efebe2` | Alternate bands and metadata |
| Text primary | `--color-text` | `#171816` | Headings and body |
| Text secondary | `--color-muted` | `#565b56` | Descriptions and metadata |
| Border | `--color-border` | `#d4d0c7` | Rules and cards |
| Border strong | `--color-border-strong` | `#9b9b94` | High-emphasis dividers |
| Primary accent | `--color-accent` | `#155eef` | Primary action and project numerals |
| Accent hover | `--color-accent-hover` | `#0b46bd` | Hover/active action |
| Signal | `--color-signal` | `#087f78` | Small labels and status dot |
| Signal muted | `--color-signal-muted` | `#d9efeb` | Skill/credential label fill |
| Focus | `--color-focus` | `#b54708` | 3px keyboard focus ring |
| On accent | `--color-on-accent` | `#ffffff` | Text on primary action |

### Rules

- Accent colors identify actions, numbered project structure, and verified status only.
- Body text uses `--color-text` or `--color-muted`; no lighter text colors.
- No raw color values outside the root token block in CSS.
- No dark theme is required for this academic submission; browser color-scheme remains light.

## 3. Typography

### Font stacks

- Primary: `"Aptos", "Segoe UI Variable", "Helvetica Neue", Arial, sans-serif`.
- Editorial accent: Georgia, `"Times New Roman"`, serif.
- Metadata: `"SFMono-Regular", Consolas, "Liberation Mono", monospace`.
- No remote fonts: system stacks avoid third-party requests and layout shift.

### Scale

| Token | Size | Weight | Line height | Tracking | Usage |
|---|---:|---:|---:|---:|---|
| `--type-display` | `clamp(3.5rem, 10vw, 7.5rem)` | 650 | 0.92 | -0.055em | Hero name |
| `--type-h1` | `clamp(2.5rem, 6vw, 4.5rem)` | 650 | 1.00 | -0.04em | Major closing statement |
| `--type-h2` | `clamp(2rem, 4vw, 3rem)` | 650 | 1.05 | -0.03em | Section titles |
| `--type-h3` | `1.375rem` | 650 | 1.25 | -0.015em | Card titles |
| `--type-lead` | `1.25rem` | 450 | 1.50 | -0.01em | Hero and section leads |
| `--type-body` | `1rem` | 400 | 1.65 | 0 | Body |
| `--type-small` | `0.875rem` | 500 | 1.45 | 0 | Metadata |
| `--type-label` | `0.75rem` | 600 | 1.35 | 0.07em | Uppercase labels |

### Rules

- Prose measure is at most 68 characters.
- Serif appears only in the hero eyebrow and brief editorial annotations.
- Monospace appears only in metadata, project numbers, and labels.
- Body text never drops below 1rem.

## 4. Spacing & Layout

### Tokens

All intent spacing uses a 4px base.

| Token | Value | Usage |
|---|---:|---|
| `--space-1` | `0.25rem` | Micro gaps |
| `--space-2` | `0.5rem` | Inline grouping |
| `--space-3` | `0.75rem` | Compact control padding |
| `--space-4` | `1rem` | Standard gap |
| `--space-5` | `1.25rem` | Comfortable gap |
| `--space-6` | `1.5rem` | Card padding mobile |
| `--space-8` | `2rem` | Card/group spacing |
| `--space-10` | `2.5rem` | Subsection spacing |
| `--space-12` | `3rem` | Section interior mobile |
| `--space-16` | `4rem` | Major section spacing |
| `--space-20` | `5rem` | Desktop section spacing |
| `--space-24` | `6rem` | Hero vertical space |

### Grid

- Content width: `--content-width: 72rem`.
- Gutters: `--gutter: clamp(1rem, 4vw, 2.5rem)`.
- Page uses a single document scroll owner.
- Desktop hero is a 12-column grid: content spans columns 1-9; project dossier spans columns 10-12.
- Breakpoints: 48rem and 64rem. At 375px all primary content becomes one readable column.
- The dossier rail moves below the hero actions at widths below 64rem.
- Asymmetry is intentional: the hero name and introduction carry broad negative space while the narrow rail provides fast project navigation.

## 5. Components

### Skip Link

- **Structure**: first focusable anchor targeting `#main-content`.
- **States**: visually hidden at rest; visible on focus.
- **Accessibility**: high-contrast surface, 3px focus ring, no motion dependency.

### Site Header and Navigation

- **Structure**: site mark, navigation links, mobile menu button, collapsible link cluster.
- **Variants**: wide horizontal and narrow disclosure menu.
- **States**: default, hover underline, active press, focus ring, expanded/collapsed.
- **Accessibility**: button exposes `aria-expanded` and `aria-controls`; Escape closes and restores focus; 44px minimum targets.
- **Motion**: 180ms opacity/transform only; instant under reduced motion.

### Action Link

- **Structure**: semantic anchor with label and optional inline SVG arrow/download mark.
- **Variants**: primary solid, secondary outline, inline text.
- **States**: default, hover color shift, active `translateY(1px)`, focus ring. Disabled/loading do not apply because every action is a static link.
- **Accessibility**: descriptive text, 44px minimum height, external links identify new-tab behavior in accessible text when used.

### Project Index Item

- **Structure**: number, short project label, anchor to project card.
- **States**: default, hover accent, active, focus.
- **Accessibility**: full row is linked; label includes project name, not number alone.
- **Motion**: arrow translates 4px on hover; removed under reduced motion.

### Section Header

- **Structure**: monospace overline, h2, optional lead.
- **Variants**: standard and inverse emphasis band.
- **Accessibility**: headings preserve sequential hierarchy.

### Skill Group

- **Structure**: h3, short description, list of skill chips.
- **States**: static; chips are labels, not controls, and therefore have no hover affordance.
- **Empty/error/loading**: not applicable; content is authored and always present.

### Project Card

- **Structure**: project number/type, h3, problem, contribution, tools, outcome, and evidence link when public-safe.
- **Variants**: group project and individual project labels.
- **States**: default, hover border emphasis, focus-within ring, active link state.
- **Accessibility**: group contribution is stated in text; cards are articles; no whole-card nested links.
- **Layout**: one column mobile, two detail columns at tablet width, and four detail columns desktop, with equal visual weight and no forced fixed height.

### Credential Entry

- **Structure**: date/period, title, institution/issuer, status text.
- **States**: static; credential names are not falsely styled as downloadable certificates.
- **Accessibility**: chronological list semantics and plain-language status.

### Contact Link

- **Structure**: SVG mark, channel label, destination text.
- **States**: default, hover border/accent, active, focus.
- **Accessibility**: icon is decorative; complete text remains visible; minimum target size 44px.

## 6. Motion & Interaction

| Token | Value | Usage |
|---|---|---|
| `--duration-fast` | `120ms` | Press and focus feedback |
| `--duration-standard` | `180ms` | Menu and hover states |
| `--ease-out` | `cubic-bezier(0.16, 1, 0.3, 1)` | All entry transitions |

- Animate only transform and opacity.
- No scroll-triggered entrance effects; the portfolio prioritizes immediate evidence and zero motion distraction.
- Smooth scrolling is allowed only when reduced motion is not requested.
- Under `prefers-reduced-motion: reduce`, transitions and smooth scrolling are disabled.

## 7. Depth & Surface

Strategy: mixed whisper borders and one soft paper shadow.

- Flat: page canvas and text regions.
- Whisper: `1px solid var(--color-border)` for project cards, dossier rows, and contact links.
- Paper card: `--shadow-paper: 0 1rem 2.5rem rgb(23 24 22 / 0.07), 0 0.2rem 0.8rem rgb(23 24 22 / 0.04)` for the hero dossier only.
- Texture: CSS-only micro-dot/grid using token-colored linear backgrounds at very low opacity; it must not reduce text contrast.
- No glass, blur, gradient color washes, or multiple arbitrary shadows.

## 8. Accessibility Constraints & Accepted Debt

### Constraints

- Target WCAG 2.2 AA with 4.5:1 normal-text and 3:1 large-text contrast floors.
- Every interactive element is keyboard reachable and has a 3px `:focus-visible` ring.
- Touch targets are at least 44 by 44 CSS pixels.
- Heading order is h1 -> h2 -> h3 with no skipped level.
- At 200% zoom and 375px width, primary content has no horizontal scroll.
- Menu state is announced with `aria-expanded` and focus returns after Escape.
- Link purpose is understandable without surrounding visual context.
- `prefers-reduced-motion` produces an equivalent static experience.
- No information is conveyed by color alone.

### Accepted Debt

None. Any discovered accessibility, privacy, or rubric gap blocks publication until fixed.
