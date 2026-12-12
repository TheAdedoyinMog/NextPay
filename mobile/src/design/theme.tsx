/**
 * Light or dark, from the iPhone's appearance setting. A `ThemeProvider` can pin one, which the
 * design system screen uses to show both; without a provider everything follows the phone.
 */
import { createContext, type ReactNode, useContext } from 'react';
import { useColorScheme } from 'react-native';

import { type ColorScheme, type Palette, palettes } from './tokens';

const PinnedScheme = createContext<ColorScheme | null>(null);

type ThemeProviderProps = {
  /** Pins the theme for everything inside. Leave it out to follow the phone. */
  scheme?: ColorScheme;
  children: ReactNode;
};

export function ThemeProvider({ scheme, children }: ThemeProviderProps) {
  return <PinnedScheme.Provider value={scheme ?? null}>{children}</PinnedScheme.Provider>;
}

export type Theme = { scheme: ColorScheme; colors: Palette };

export function useTheme(): Theme {
  const pinned = useContext(PinnedScheme);
  // 'unspecified' (no preference reported) reads as light, the app's default.
  const phone = useColorScheme() === 'dark' ? 'dark' : 'light';
  const scheme = pinned ?? phone;
  return { scheme, colors: palettes[scheme] };
}
