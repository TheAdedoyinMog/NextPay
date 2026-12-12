/**
 * A text input that always looks as it does in light mode. The app follows the phone's
 * appearance (ADR 0024), and iOS gives any input color the app leaves unset its dark-mode
 * value: white typed text and a near-white placeholder, invisible in these white fields.
 * Screens not yet on the design system use this, so they look the same in dark mode.
 *
 * Lint allows importing React Native's TextInput only here and in src/design/.
 */
import { TextInput, type TextInputProps } from 'react-native';

import { colors } from '../theme';

export function LightTextInput({ style, ...props }: TextInputProps) {
  return (
    <TextInput
      placeholderTextColor={colors.placeholder}
      keyboardAppearance="light"
      {...props}
      // First, so an input's own style can still choose its text color.
      style={[{ color: colors.inputText }, style]}
    />
  );
}
