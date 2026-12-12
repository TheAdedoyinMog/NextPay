import { render, screen } from '@testing-library/react-native';
import { Text } from 'react-native';

import { ThemeProvider, useTheme } from './theme';

// What the phone reports. React Native's hook reads Appearance directly, so it's mocked here.
let mockPhoneScheme: 'light' | 'dark' | null = 'light';
jest.mock('react-native/Libraries/Utilities/useColorScheme', () => ({
  __esModule: true,
  default: () => mockPhoneScheme,
}));

function Probe() {
  const { scheme, colors } = useTheme();
  return <Text>{`${scheme} ${colors.background}`}</Text>;
}

it.each([
  ['dark', 'dark #0C0C0D'],
  ['light', 'light #F6F6F3'],
  // No preference reported reads as light.
  [null, 'light #F6F6F3'],
] as const)('follows the phone when it says %s', async (phone, expected) => {
  mockPhoneScheme = phone;

  await render(<Probe />);

  expect(screen.getByText(expected)).toBeTruthy();
});

it('can be pinned, and unpinned again inside', async () => {
  mockPhoneScheme = 'dark';

  await render(
    <ThemeProvider scheme="light">
      <Probe />
      <ThemeProvider>
        <Probe />
      </ThemeProvider>
    </ThemeProvider>,
  );

  expect(screen.getByText('light #F6F6F3')).toBeTruthy();
  expect(screen.getByText('dark #0C0C0D')).toBeTruthy();
});
