import { StyleSheet, Text, View } from 'react-native';

import { useTheme } from './theme';
import { space, type as typeScale } from './tokens';

type SectionHeaderProps = {
  title: string;
  /** A short mono label on the right, such as "Before payday". */
  detail?: string;
};

/** A section starts with its title over a 1px ink rule. */
export function SectionHeader({ title, detail }: SectionHeaderProps) {
  const { colors } = useTheme();
  return (
    <View
      accessible
      accessibilityRole="header"
      accessibilityLabel={detail ? `${title}, ${detail}` : title}
      style={[styles.header, { borderBottomColor: colors.ink }]}
    >
      <Text style={[typeScale.title, styles.title, { color: colors.ink }]}>{title}</Text>
      {detail ? <Text style={[typeScale.label, { color: colors.secondary }]}>{detail}</Text> : null}
    </View>
  );
}

/** The faint line between rows. */
export function Divider() {
  const { colors } = useTheme();
  return <View style={[styles.divider, { backgroundColor: colors.hairline }]} />;
}

const styles = StyleSheet.create({
  header: {
    alignItems: 'baseline',
    borderBottomWidth: 1,
    flexDirection: 'row',
    gap: space.x2,
    justifyContent: 'space-between',
    paddingBottom: space.x1,
  },
  title: { flexShrink: 1 },
  divider: { height: 1 },
});
