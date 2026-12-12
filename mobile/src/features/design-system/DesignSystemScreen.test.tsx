import { fireEvent, screen, waitFor } from 'expo-router/testing-library';

import { palettes } from '@/design';
import { launch, settle, setUp } from '@/test/app';

jest.mock('@/api/config', () => ({ API_BASE_URL: 'http://api.test' }));
jest.mock('expo-secure-store', () => jest.requireActual('@/test/fakeSecureStore'));
jest.mock('expo-splash-screen', () => jest.requireActual('@/test/app').splashScreenMock);
jest.mock('@/api/queryClient', () => jest.requireActual('@/test/app').queryClientMock());

beforeEach(async () => {
  await setUp({ withIncome: true });
});

afterEach(settle);

/** Development builds show it from the Setup tab's development panel. */
async function openDesignSystem() {
  await launch();
  await waitFor(() => expect(screen.queryByTestId('deciding-cover')).toBeNull());
  await fireEvent.press(await screen.findByRole('button', { name: /^Setup, tab/ }));
  await fireEvent.press(await screen.findByRole('button', { name: 'Design system' }));
  await screen.findByRole('header', { name: 'Runway' });
}

it('opens from the development panel and follows the phone at first', async () => {
  await openDesignSystem();

  expect(screen).toHavePathname('/design-system');
  // Jest's phone reports light.
  expect(screen.getByText('Phone appearance: Light. Showing: Light.')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Show Phone, selected' })).toBeTruthy();
});

it('shows every component, and both themes on demand', async () => {
  await openDesignSystem();

  for (const name of ['Color', 'Spacing', 'Type', 'Runway']) {
    expect(screen.getByRole('header', { name: new RegExp(`^${name}, `) })).toBeTruthy();
  }
  for (const name of ['Amount', 'Rows', 'Buttons', 'Tab bar', 'Coming up, Before payday']) {
    expect(screen.getByRole('header', { name })).toBeTruthy();
  }
  expect(screen.getAllByRole('tab')).toHaveLength(3);
  expect(screen.getByLabelText('$412.18')).toBeTruthy();

  await fireEvent.press(screen.getByRole('button', { name: 'Show Dark' }));

  expect(screen.getByText('Phone appearance: Light. Showing: Dark.')).toBeTruthy();
  expect(
    screen.getByText(new RegExp(`^${palettes.dark.ink} · \\d+\\.\\d:1 on background$`)),
  ).toBeTruthy();

  await fireEvent.press(screen.getByRole('button', { name: 'Show Light' }));

  expect(screen.getByText('Phone appearance: Light. Showing: Light.')).toBeTruthy();
});

it('goes back to where it was opened', async () => {
  await openDesignSystem();

  await fireEvent.press(screen.getByRole('button', { name: 'Back' }));

  await waitFor(() => expect(screen).toHavePathname('/setup'));
});
