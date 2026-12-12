/**
 * The Runway design system's tokens (ADR 0024). Monochrome: five colors per theme and nothing
 * else. Meaning is carried by pattern and weight, never by hue.
 */
import type { TextStyle } from 'react-native';

export type ColorScheme = 'light' | 'dark';

export type Palette = {
  /** The page. Warm paper white, or near-black: never pure #FFF or #000. */
  background: string;
  /** Text, the one number, solid fills, section rules. */
  ink: string;
  /** Secondary text: cents, captions, labels, inactive tabs. */
  secondary: string;
  /** A visible line that is not ink, such as an empty runway track. */
  rule: string;
  /** The faint line between rows. */
  hairline: string;
};

export const palettes: Record<ColorScheme, Palette> = {
  light: {
    background: '#F6F6F3',
    ink: '#0C0C0D',
    secondary: '#5A5B60',
    rule: '#CFCFCA',
    hairline: '#E4E4DF',
  },
  dark: {
    background: '#0C0C0D',
    ink: '#F2F2EF',
    secondary: '#A3A4A8',
    rule: '#38383C',
    hairline: '#1F1F22',
  },
};

/** The 8-point scale. `half` is its one step below 8, for tight pairs such as a weekday under its day. */
export const space = {
  half: 4,
  x1: 8,
  x2: 16,
  x3: 24,
  x4: 32,
  x5: 40,
  x6: 48,
  x8: 64,
} as const;

/** One left edge: everything sits 24 from the screen's sides. */
export const screenMargin = space.x3;

/** Apple's minimum touch target. */
export const minTouchTarget = 44;

/**
 * PostScript names of the embedded faces. iOS finds an embedded font only by this name, and a
 * wrong one silently falls back to the system font, so a test checks them against the files
 * that app.json embeds.
 */
export const fonts = {
  regular: 'Geist-Regular',
  medium: 'Geist-Medium',
  mono: 'GeistMono-Regular',
} as const;

/** Every number uses tabular digits, so figures line up and change in place. */
const tabular: TextStyle['fontVariant'] = ['tabular-nums'];

/**
 * The type scale. Styles carry no color, because color comes from the theme: combine them as
 * `[type.body, { color: colors.ink }]`.
 */
export const type = {
  /** 80/500: the one number on a screen. */
  display: {
    fontFamily: fonts.medium,
    fontSize: 80,
    lineHeight: 84,
    letterSpacing: -4,
    fontVariant: tabular,
  },
  /** 34/500: a screen's figure, such as a paycheck amount. */
  figure: {
    fontFamily: fonts.medium,
    fontSize: 34,
    lineHeight: 40,
    letterSpacing: -1.2,
    fontVariant: tabular,
  },
  /** 20/500: section titles, and the day number in a row's date. */
  title: {
    fontFamily: fonts.medium,
    fontSize: 20,
    lineHeight: 26,
    letterSpacing: -0.4,
    fontVariant: tabular,
  },
  /** 16/400: rows and body text. */
  body: { fontFamily: fonts.regular, fontSize: 16, lineHeight: 22, fontVariant: tabular },
  /** 13/400: the secondary line under a row's title, captions. */
  caption: { fontFamily: fonts.regular, fontSize: 13, lineHeight: 18, fontVariant: tabular },
  /** Mono 11, uppercase: dates, labels, time. */
  label: {
    fontFamily: fonts.mono,
    fontSize: 11,
    lineHeight: 16,
    letterSpacing: 1.4,
    textTransform: 'uppercase',
    fontVariant: tabular,
  },
} satisfies Record<string, TextStyle>;

export type TypeStyle = keyof typeof type;
