/**
 * Buttons: solid ink for the one main action, outline for its alternative, text for the
 * least. Square corners, no color. Every one is at least 44pt tall.
 */
import { ActivityIndicator, Pressable, StyleSheet, Text } from 'react-native';

import { useTheme } from './theme';
import { fonts, minTouchTarget, space, type as typeScale } from './tokens';

export type ButtonVariant = 'solid' | 'outline' | 'text';

type ButtonProps = {
  title: string;
  onPress: () => void;
  variant?: ButtonVariant;
  disabled?: boolean;
  /** Shows a spinner and `pendingTitle`, and ignores presses, so no double submit. */
  isPending?: boolean;
  pendingTitle?: string;
  /** For VoiceOver when several buttons share a title. */
  accessibilityLabel?: string;
};

export function Button({
  title,
  onPress,
  variant = 'solid',
  disabled = false,
  isPending = false,
  pendingTitle = 'Saving…',
  accessibilityLabel,
}: ButtonProps) {
  const { colors } = useTheme();
  const inactive = disabled || isPending;
  // Solid is ink with the page color as text, so it inverts with the theme.
  const textColor = variant === 'solid' ? colors.background : colors.ink;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={isPending ? pendingTitle : (accessibilityLabel ?? title)}
      accessibilityState={{ disabled: inactive, busy: isPending }}
      disabled={inactive}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        variant === 'solid' ? { backgroundColor: colors.ink } : null,
        variant === 'outline' ? [styles.outline, { borderColor: colors.ink }] : null,
        variant === 'text' ? styles.text : null,
        inactive ? styles.inactive : null,
        pressed ? styles.pressed : null,
      ]}
    >
      {isPending ? <ActivityIndicator color={textColor} /> : null}
      <Text style={[typeScale.body, styles.title, { color: textColor }]}>
        {isPending ? pendingTitle : title}
      </Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    alignItems: 'center',
    alignSelf: 'flex-start',
    flexDirection: 'row',
    gap: space.x1,
    justifyContent: 'center',
    minHeight: minTouchTarget,
    minWidth: minTouchTarget,
    paddingHorizontal: space.x2,
  },
  outline: { borderWidth: 1 },
  text: { paddingHorizontal: space.x1 },
  title: { fontFamily: fonts.medium },
  // Disabled controls are exempt from the 4.5:1 rule (WCAG 1.4.3); the faded look is the signal.
  inactive: { opacity: 0.4 },
  pressed: { opacity: 0.6 },
});
