/**
 * An amount of money: dollars large, cents raised, smaller and in the secondary color, with no
 * decimal point. It only formats the cents it is given (ADR 0012): no money math.
 */
import { StyleSheet, Text, type TextStyle, View } from 'react-native';

import { formatCents, splitCents } from '@/lib/formatCents';

import { useTheme } from './theme';
import { type as typeScale } from './tokens';

export type AmountSize = 'display' | 'figure' | 'body';

/** Cents are about a third of the dollars' size, raised to sit near their cap height. */
const sizes: Record<AmountSize, { dollars: TextStyle; cents: TextStyle }> = {
  display: {
    dollars: typeScale.display,
    cents: {
      ...typeScale.display,
      fontSize: 28,
      lineHeight: 32,
      letterSpacing: -0.5,
      marginTop: 8,
    },
  },
  figure: {
    dollars: typeScale.figure,
    cents: { ...typeScale.figure, fontSize: 16, lineHeight: 20, letterSpacing: 0, marginTop: 4 },
  },
  body: {
    dollars: typeScale.body,
    cents: { ...typeScale.body, fontSize: 11, lineHeight: 14, marginTop: 1 },
  },
};

type AmountProps = {
  cents: number;
  size?: AmountSize;
  testID?: string;
};

export function Amount({ cents, size = 'body', testID }: AmountProps) {
  const { colors } = useTheme();
  const parts = splitCents(cents);
  const style = sizes[size];
  return (
    // One element for VoiceOver, read as "$412.18", not as two numbers.
    <View
      accessible
      accessibilityRole="text"
      accessibilityLabel={formatCents(cents)}
      style={styles.row}
      testID={testID}
    >
      <Text style={[style.dollars, { color: colors.ink }]}>{`${parts.sign}$${parts.dollars}`}</Text>
      <Text style={[style.cents, styles.cents, { color: colors.secondary }]}>{parts.cents}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { alignItems: 'flex-start', flexDirection: 'row' },
  cents: { marginLeft: 2 },
});
