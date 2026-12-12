# 0024. The Runway design system: monochrome, patterns carry meaning

- Status: Accepted
- Date: 2026-12-12

## Context
Phase 5 rebuilds the app's screens to the monochrome "Runway" design (the design canvas's
Identity board). Before any screen moves, the system has to exist as code, so each later
screen is assembled from it rather than restyled by hand. Three constraints shape it:

- **The app must not become a second place where money is calculated** (ADR 0001, ADR 0012),
  yet its signature element is a bar drawn in proportion to amounts.
- **Meaning has to survive light mode, dark mode, grayscale and color-blind vision.** A palette
  of hues can't guarantee that.
- **Development happens on Windows with no Simulator** (ADR 0012), so every check that a
  screenshot can't make has to be a test.

## Decision

### Monochrome only
- Five colors per theme, and no others: background, ink, secondary text, rule, hairline.
  Light: `#F6F6F3`, `#0C0C0D`, `#5A5B60`, `#CFCFCA`, `#E4E4DF`.
  Dark: `#0C0C0D`, `#F2F2EF`, `#A3A4A8`, `#38383C`, `#1F1F22`.
- **The theme follows the iPhone's appearance setting.** `app.json` sets
  `userInterfaceStyle: "automatic"`. `useTheme()` reads the phone's setting, and a
  `ThemeProvider` can pin light or dark for what's inside it.
- **Text is at least 4.5:1 in both themes.** Ink on background is 17–18:1, and secondary on
  background is 6.3:1 (light) and 7.9:1 (dark). A test holds every text color to this, and
  another fails if a color literal appears anywhere in the design system outside `tokens.ts`.

### Patterns carry meaning; solid always means money you can spend
The runway draws each part of the money with a pattern, never a color:

| Pattern | Meaning |
|---|---|
| Solid ink | Yours to spend |
| Dashed outline | Previewed (what a purchase would use) |
| Outline | Spent |
| Diagonal hatch | Set aside for bills |
| Dots | Set aside for essentials |
| Light hatch (secondary color, sparser) | Toward goals |

**Nothing but spendable money is ever solid** in a runway. A test renders all six kinds in both
themes and finds exactly one solid-ink fill. Other ink areas, such as the solid button, are
controls, not amounts, and never sit inside a runway.

### Drawing amounts without money math
- **`Amount` only formats.** It renders `splitCents` (from `formatCents.ts`, still the only
  money code in the app): dollars large, cents raised, smaller and secondary, with no decimal
  point. VoiceOver reads it as one value, "$412.18".
- **`RunwayBar` never adds, subtracts or divides amounts.** Each segment is a flex child whose
  `flexGrow` is its cents, so the layout engine works out the proportions. A date marker
  (such as "Payday") sits at the end of the segment that carries it, which covers every
  marker in the designs and needs no arithmetic. Positioning a marker anywhere else would
  need a position worked out from amounts, which belongs to the server.
- Both refuse non-integer cents, and the bar refuses negative cents, as `formatCents` does,
  because either means a bug upstream.

### Type and space
- **Geist and Geist Mono, from `@expo-google-fonts/geist` and `@expo-google-fonts/geist-mono`**,
  Expo's packaged copies of the Google Fonts files (SIL Open Font License). Only the three faces
  in use are embedded at build time through the `expo-font` config plugin: Geist 400 and 500,
  and Geist Mono 400. Embedded fonts are there on the first frame, so there is no loading
  state and no flash of the system font.
- iOS finds an embedded font only by its PostScript name, and a wrong name silently falls back
  to the system font. So the tokens use those names (`Geist-Regular`, `Geist-Medium`,
  `GeistMono-Regular`), and a test reads them out of the very files `app.json` embeds.
- Scale: 80/500 (the one number), 34/500, 20/500, 16/400 body, 13 secondary, Mono 11 uppercase
  with 1.4 letter spacing. **Every style sets tabular digits.** Geist has the `tnum` feature
  (tested), and Geist Mono's digits are already equal width.
- Spacing is on an 8-point scale with one half step (4). The screen margin is 24.

### Components
`Amount`, `RunwayBar` (with `RunwaySwatch` for legends), `SectionHeader` (title over a 1px ink
rule), `Row` (date block, title, secondary line, amount), `Divider` (hairline), `Button`
(solid ink, outline, text; at least 44pt) and `TabBar` (three text labels, the active one
under a short ink rule, no icons). They live in `src/design/` and are used only by the
development-only design system screen until screens move to them.

### Native dependencies, in one build
`react-native-svg` draws the hatches and dots. React Native 0.88's built-in gradients have no
repeating form, so the hatches would need hand-tuned tiles that can't be checked without a
device. SVG, the embedded fonts and the appearance setting all need a new development build,
so they ship together, as ADR 0012 asks.

## Consequences
- Later milestones rebuild screens by composing these components. A screen's colors, type and
  spacing come from tokens, never from literals.
- **Screens not yet moved stay light in dark mode.** They use the old fixed colors, and two
  pins cover what iOS would otherwise switch to dark:
  - The root layout pins the status bar to dark text.
  - Every old text input is a `LightTextInput`, which pins iOS's light-mode text color, its
    placeholder gray and a light keyboard. Left unset, dark mode made typed text and
    placeholders white on the white fields: invisible on sign-in, and placeholders in every
    setup form. Lint allows React Native's `TextInput` only in that wrapper and in
    `src/design/`.

  System alerts still follow the phone; they are iOS's own and change nothing the app draws.
  Both pins go when the last screen moves.
- **Hatches are drawn upright.** A seamless diagonal tile is used instead of a rotated pattern,
  because iOS clips a rotated pattern to the unrotated tile and breaks each line into ticks
  (found on the device; a test now holds the pattern transform to the identity).
- The runway can't place a marker in the middle of a segment. If a design needs that, the
  caller splits the segment in two, or the server supplies the position.
- Motion from the Identity board (the line drawing in, digits rolling) is not part of this
  foundation.
