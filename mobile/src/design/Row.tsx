/**
 * One line in a list. Dates lead: a row that happens on a day starts with that day, large, and
 * its weekday in mono beneath. Amounts sit flush right.
 */
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { type CalendarDate, dateBlockParts, formatCalendarDate } from '@/lib/dates';
import { formatCents } from '@/lib/formatCents';

import { Amount } from './Amount';
import { Divider } from './SectionHeader';
import { useTheme } from './theme';
import { fonts, space, type as typeScale } from './tokens';

type RowProps = {
  title: string;
  /** The line under the title, such as "Set aside · reminder Sun". */
  secondary?: string;
  /** "YYYY-MM-DD". */
  date?: CalendarDate;
  amountCents?: number;
  /** The row that matters most in its list, such as the paycheck. */
  emphasized?: boolean;
  /** A hairline under the row. Leave it off the last row of a section. */
  divider?: boolean;
  onPress?: () => void;
  /** Replaces the label built from the date, title, secondary line and amount. */
  accessibilityLabel?: string;
};

export function Row({
  title,
  secondary,
  date,
  amountCents,
  emphasized = false,
  divider = true,
  onPress,
  accessibilityLabel,
}: RowProps) {
  const { colors } = useTheme();
  const label =
    accessibilityLabel ??
    [
      date ? formatCalendarDate(date) : null,
      title,
      secondary ?? null,
      amountCents === undefined ? null : formatCents(amountCents),
    ]
      .filter((part) => part !== null)
      .join(', ');

  const content = (
    <View style={styles.row}>
      {date ? <DateBlock date={date} /> : null}
      <View style={styles.text}>
        <Text
          style={[typeScale.body, emphasized ? styles.emphasized : null, { color: colors.ink }]}
        >
          {title}
        </Text>
        {secondary ? (
          <Text style={[typeScale.caption, { color: colors.secondary }]}>{secondary}</Text>
        ) : null}
      </View>
      {amountCents === undefined ? null : <Amount cents={amountCents} />}
    </View>
  );

  return (
    <View>
      {onPress ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={label}
          onPress={onPress}
          style={({ pressed }) => (pressed ? styles.pressed : null)}
        >
          {content}
        </Pressable>
      ) : (
        <View accessible accessibilityLabel={label}>
          {content}
        </View>
      )}
      {divider ? <Divider /> : null}
    </View>
  );
}

function DateBlock({ date }: { date: CalendarDate }) {
  const { colors } = useTheme();
  const { day, weekday } = dateBlockParts(date);
  return (
    <View style={styles.dateBlock}>
      <Text style={[typeScale.title, styles.day, { color: colors.ink }]}>{day}</Text>
      <Text style={[typeScale.label, { color: colors.secondary }]}>{weekday}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    alignItems: 'center',
    flexDirection: 'row',
    gap: space.x2,
    minHeight: 56,
    paddingVertical: space.x1,
  },
  text: { flex: 1, gap: 2 },
  emphasized: { fontFamily: fonts.medium },
  dateBlock: { width: 32 },
  day: { lineHeight: 22 },
  pressed: { opacity: 0.6 },
});
