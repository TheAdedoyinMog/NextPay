import { fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { StyleSheet } from 'react-native';

import {
  Amount,
  Button,
  describeRunway,
  hatchSegments,
  palettes,
  Row,
  RunwayBar,
  runwayKinds,
  SectionHeader,
  TabBar,
  ThemeProvider,
} from '.';

const { light, dark } = palettes;

function colorOf(text: string) {
  return StyleSheet.flatten(screen.getByText(text).props.style).color;
}

type Node = { type: string; props: { style?: unknown }; children: (Node | string)[] | null };

/** Every host view in what was rendered whose fill is `color`. */
function solidFills(color: string): Node[] {
  const found: Node[] = [];
  const walk = (node: Node | string) => {
    if (typeof node === 'string') {
      return;
    }
    if (StyleSheet.flatten(node.props.style as never)?.backgroundColor === color) {
      found.push(node);
    }
    node.children?.forEach(walk);
  };
  const tree = screen.toJSON() as Node | Node[] | null;
  (Array.isArray(tree) ? tree : tree ? [tree] : []).forEach(walk);
  return found;
}

async function renderIn(scheme: 'light' | 'dark', ui: ReactElement) {
  await render(<ThemeProvider scheme={scheme}>{ui}</ThemeProvider>);
}

afterEach(() => jest.restoreAllMocks());

describe('Amount', () => {
  it('shows dollars, then raised cents in the secondary color, with no decimal point', async () => {
    await renderIn('light', <Amount cents={41218} size="display" />);

    expect(screen.getByLabelText('$412.18')).toBeTruthy();
    expect(colorOf('$412')).toBe(light.ink);
    expect(colorOf('18')).toBe(light.secondary);
    expect(screen.queryByText(/\./)).toBeNull();
  });

  it('puts the sign before the dollar sign', async () => {
    await renderIn('light', <Amount cents={-2500} />);

    expect(screen.getByText('-$25')).toBeTruthy();
    expect(screen.getByText('00')).toBeTruthy();
    expect(screen.getByLabelText('-$25.00')).toBeTruthy();
  });

  it('refuses a fraction of a cent', async () => {
    jest.spyOn(console, 'error').mockImplementation(() => undefined);

    await expect(render(<Amount cents={1.5} />)).rejects.toThrow(RangeError);
  });
});

describe('RunwayBar', () => {
  it('describes its parts and markers for VoiceOver', async () => {
    await renderIn(
      'light',
      <RunwayBar
        segments={[
          { kind: 'spendable', cents: 29218 },
          { kind: 'preview', cents: 12000, marker: 'Payday' },
          { kind: 'bills', cents: 7600 },
        ]}
      />,
    );

    expect(
      screen.getByRole('image', {
        name: 'Runway: Yours to spend $292.18, Previewed $120.00, then Payday, Set aside for bills $76.00',
      }),
    ).toBeTruthy();
    expect(screen.getByText('Payday')).toBeTruthy();
  });

  it('sizes each part by its cents, leaving the proportion to layout', async () => {
    await renderIn(
      'light',
      <RunwayBar
        testID="bar"
        segments={[
          { kind: 'bills', cents: 57500 },
          { kind: 'goals', cents: 0 },
          { kind: 'spendable', cents: 41218 },
        ]}
      />,
    );

    expect(StyleSheet.flatten(screen.getByTestId('bar-bills').props.style).flexGrow).toBe(57500);
    expect(StyleSheet.flatten(screen.getByTestId('bar-spendable').props.style).flexGrow).toBe(
      41218,
    );
    // An empty part takes no room.
    expect(screen.queryByTestId('bar-goals')).toBeNull();
  });

  it.each(['light', 'dark'] as const)('draws only spendable money solid, in %s', async (scheme) => {
    await renderIn(
      scheme,
      <RunwayBar segments={runwayKinds.map((kind) => ({ kind, cents: 1000 }))} />,
    );

    expect(solidFills(palettes[scheme].ink)).toHaveLength(1);
  });

  it('shows an empty track when there is nothing to draw', async () => {
    await renderIn('light', <RunwayBar segments={[]} />);

    expect(screen.getByRole('image', { name: 'Runway: empty' })).toBeTruthy();
    expect(solidFills(light.ink)).toHaveLength(0);
  });

  it.each([-1, 0.5])('refuses %d cents', async (cents) => {
    jest.spyOn(console, 'error').mockImplementation(() => undefined);

    await expect(render(<RunwayBar segments={[{ kind: 'spendable', cents }]} />)).rejects.toThrow(
      RangeError,
    );
  });

  it('keeps a marker on an empty part', () => {
    expect(describeRunway([{ kind: 'spendable', cents: 0, marker: 'Payday' }])).toBe(
      'Runway: then Payday',
    );
  });
});

describe('hatch', () => {
  /** Distance from point (x, y) to a segment. */
  function distance(x: number, y: number, s: { x1: number; y1: number; x2: number; y2: number }) {
    const dx = s.x2 - s.x1;
    const dy = s.y2 - s.y1;
    const t = Math.max(0, Math.min(1, ((x - s.x1) * dx + (y - s.y1) * dy) / (dx * dx + dy * dy)));
    return Math.hypot(x - (s.x1 + t * dx), y - (s.y1 + t * dy));
  }

  it.each([6, 10])('draws every line through a %dpt tile unbroken, to the tile edges', (tile) => {
    const segments = hatchSegments(tile, 1.5);
    // Every hatch line crossing the tile is x + y = 0, tile or 2 * tile. Sample each one
    // inside the tile, right up to its edges: a gap anywhere would break the line there.
    for (const c of [0, tile, 2 * tile]) {
      for (let x = Math.max(0, c - tile); x <= Math.min(tile, c); x += 0.25) {
        const covered = segments.some((segment) => distance(x, c - x, segment) < 1e-9);
        expect({ c, x, covered }).toEqual({ c, x, covered: true });
      }
    }
  });

  it('ends every piece outside the tile, so the clip trims it instead of leaving a seam', () => {
    const tile = 6;
    const outside = (x: number, y: number) => x < 0 || x > tile || y < 0 || y > tile;
    for (const { x1, y1, x2, y2 } of hatchSegments(tile, 1.5)) {
      expect(outside(x1, y1)).toBe(true);
      expect(outside(x2, y2)).toBe(true);
      // Rising to the right: as x grows, y falls.
      expect(Math.sign(x2 - x1)).toBe(-Math.sign(y2 - y1));
    }
  });

  it('sends iOS an upright pattern, with nothing rotated for it to clip', async () => {
    await renderIn('light', <RunwayBar segments={[{ kind: 'bills', cents: 1 }]} />);

    const tree = JSON.stringify(screen.toJSON());
    const transforms = [...tree.matchAll(/"patternTransform":(\[[^\]]*\])/g)].map((m) => m[1]);
    expect(transforms).toEqual(['[1,0,0,1,0,0]']);
  });
});

describe('SectionHeader', () => {
  it('is a header, with its detail', async () => {
    await renderIn('light', <SectionHeader title="Coming up" detail="Before payday" />);

    expect(screen.getByRole('header', { name: 'Coming up, Before payday' })).toBeTruthy();
    const rule = StyleSheet.flatten(screen.getByRole('header').props.style);
    expect(rule).toMatchObject({ borderBottomWidth: 1, borderBottomColor: light.ink });
  });
});

describe('Row', () => {
  it('leads with the date and reads as one line', async () => {
    await renderIn(
      'light',
      <Row
        date="2026-12-05"
        title="Paycheck"
        secondary="Expected"
        amountCents={151240}
        emphasized
      />,
    );

    expect(screen.getByLabelText('Dec 5, 2026, Paycheck, Expected, $1,512.40')).toBeTruthy();
    expect(screen.getByText('05')).toBeTruthy();
    expect(screen.getByText('Sat')).toBeTruthy();
  });

  it('is a button when it can be tapped', async () => {
    const onPress = jest.fn();
    await renderIn('light', <Row title="Emergency fund" amountCents={10000} onPress={onPress} />);

    await fireEvent.press(screen.getByRole('button', { name: 'Emergency fund, $100.00' }));

    expect(onPress).toHaveBeenCalledTimes(1);
  });
});

describe('Button', () => {
  it.each(['solid', 'outline', 'text'] as const)(
    'is a 44pt touch target when %s',
    async (variant) => {
      await renderIn('light', <Button title="Go" variant={variant} onPress={() => undefined} />);

      const style = StyleSheet.flatten(
        screen.getByRole('button', { name: 'Go' }).props.style as never,
      ) as { minHeight?: number; minWidth?: number };
      expect(style.minHeight).toBeGreaterThanOrEqual(44);
      expect(style.minWidth).toBeGreaterThanOrEqual(44);
    },
  );

  it('inverts with the theme when solid', async () => {
    await renderIn('dark', <Button title="Plan it now" onPress={() => undefined} />);

    expect(colorOf('Plan it now')).toBe(dark.background);
    expect(solidFills(dark.ink)).toHaveLength(1);
  });

  it('ignores presses while disabled or pending', async () => {
    const onPress = jest.fn();
    await renderIn(
      'light',
      <>
        <Button title="Disabled" disabled onPress={onPress} />
        <Button title="Commit" isPending pendingTitle="Committing…" onPress={onPress} />
      </>,
    );

    await fireEvent.press(screen.getByRole('button', { name: 'Disabled' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Committing…' }));

    expect(onPress).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Committing…', busy: true })).toBeTruthy();
  });
});

describe('TabBar', () => {
  const tabs = [
    { key: 'today', label: 'Today' },
    { key: 'plan', label: 'Plan' },
    { key: 'goals', label: 'Goals' },
  ];

  it('marks the active tab with an ink rule, and the others not at all', async () => {
    await renderIn('light', <TabBar tabs={tabs} activeKey="plan" onSelect={() => undefined} />);

    expect(screen.getAllByRole('tab')).toHaveLength(3);
    expect(screen.getByRole('tab', { name: 'Plan', selected: true })).toBeTruthy();
    expect(screen.getByRole('tab', { name: 'Today', selected: false })).toBeTruthy();
    expect(colorOf('Plan')).toBe(light.ink);
    expect(colorOf('Today')).toBe(light.secondary);
  });

  it('says which tab was chosen', async () => {
    const onSelect = jest.fn();
    await renderIn('light', <TabBar tabs={tabs} activeKey="today" onSelect={onSelect} />);

    await fireEvent.press(screen.getByRole('tab', { name: 'Goals' }));

    expect(onSelect).toHaveBeenCalledWith('goals');
  });
});
