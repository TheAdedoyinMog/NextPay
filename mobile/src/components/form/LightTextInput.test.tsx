import { render, screen } from '@testing-library/react-native';
import { StyleSheet } from 'react-native';

import { colors } from '../theme';
import { TextField } from './fields';
import { LightTextInput } from './LightTextInput';

// iOS's light-mode values. Left unset, dark mode turns them white on these white fields.
const LIGHT = { text: '#000000', placeholder: 'rgba(60, 60, 67, 0.3)' };

it('pins the light-mode text, placeholder and keyboard', async () => {
  await render(<LightTextInput accessibilityLabel="Email" placeholder="you@example.com" />);

  const input = screen.getByLabelText('Email');
  expect(StyleSheet.flatten(input.props.style).color).toBe(LIGHT.text);
  expect(input.props.placeholderTextColor).toBe(LIGHT.placeholder);
  expect(input.props.keyboardAppearance).toBe('light');
});

it('lets an input choose its own text color', async () => {
  await render(
    <TextField label="Name" value="" onChangeText={() => undefined} placeholder="Rent" />,
  );

  const input = screen.getByLabelText('Name');
  expect(StyleSheet.flatten(input.props.style).color).toBe(colors.text);
  expect(input.props.placeholderTextColor).toBe(LIGHT.placeholder);
  expect(input.props.keyboardAppearance).toBe('light');
});
