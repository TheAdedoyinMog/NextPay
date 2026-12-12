/**
 * The runway: one line that splits money into parts, each drawn with a pattern, never a color
 * (ADR 0024). Solid always means money you can spend; nothing else is ever solid.
 *
 * It draws proportions of the amounts it is given and does no money math: each segment is a
 * flex child whose weight is its cents, so the layout engine sizes it.
 */
import { useId } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Svg, { Circle, Defs, Line, Pattern, Rect } from 'react-native-svg';

import { formatCents } from '@/lib/formatCents';

import { useTheme } from './theme';
import { type as typeScale } from './tokens';

export type RunwayKind = 'spendable' | 'preview' | 'spent' | 'bills' | 'essentials' | 'goals';

/** What each pattern means, for legends and VoiceOver. */
export const runwayLabels: Record<RunwayKind, string> = {
  spendable: 'Yours to spend',
  preview: 'Previewed',
  spent: 'Spent',
  bills: 'Set aside for bills',
  essentials: 'Set aside for essentials',
  goals: 'Toward goals',
};

/** In the order a legend lists them. */
export const runwayKinds: readonly RunwayKind[] = [
  'spendable',
  'preview',
  'spent',
  'bills',
  'essentials',
  'goals',
];

export type RunwaySegment = {
  kind: RunwayKind;
  /** Integer cents, zero or more. */
  cents: number;
  /** A date marker at this segment's end, such as "Payday". */
  marker?: string;
};

type RunwayBarProps = {
  segments: readonly RunwaySegment[];
  /** Replaces the description built from the segments. */
  accessibilityLabel?: string;
  testID?: string;
};

const BAR_HEIGHT = 12;
const GAP = 2;
/** How far a marker's tick reaches above and below the bar. */
const TICK_OVERHANG = 4;
const MARKER_LABEL_WIDTH = 96;

export function RunwayBar({ segments, accessibilityLabel, testID }: RunwayBarProps) {
  const { colors } = useTheme();
  for (const segment of segments) {
    if (!Number.isSafeInteger(segment.cents) || segment.cents < 0) {
      throw new RangeError(`RunwayBar needs whole, non-negative cents, got ${segment.cents}`);
    }
  }
  // An empty segment takes no room, unless it carries a marker that still has to show.
  const shown = segments.filter((segment) => segment.cents > 0 || segment.marker);
  const hasMarker = shown.some((segment) => segment.marker);

  return (
    <View
      accessible
      accessibilityRole="image"
      accessibilityLabel={accessibilityLabel ?? describeRunway(segments)}
      testID={testID}
      style={[styles.frame, hasMarker ? styles.frameWithLabels : null]}
    >
      <View style={styles.bar}>
        {shown.length === 0 ? (
          <View style={[styles.track, { backgroundColor: colors.rule }]} />
        ) : (
          shown.map((segment, index) => (
            <View
              // Segments have no identity besides their place in the line.
              key={index}
              style={[styles.segment, { flexGrow: segment.cents }]}
              testID={testID ? `${testID}-${segment.kind}` : undefined}
            >
              <View style={styles.fill}>
                <PatternFill kind={segment.kind} />
              </View>
              {segment.marker ? <Marker label={segment.marker} /> : null}
            </View>
          ))
        )}
      </View>
    </View>
  );
}

/** "Runway: Yours to spend $412.18, then Payday, Set aside for bills $76.00." */
export function describeRunway(segments: readonly RunwaySegment[]): string {
  const parts: string[] = [];
  for (const segment of segments) {
    if (segment.cents > 0) {
      parts.push(`${runwayLabels[segment.kind]} ${formatCents(segment.cents)}`);
    }
    if (segment.marker) {
      parts.push(`then ${segment.marker}`);
    }
  }
  return parts.length === 0 ? 'Runway: empty' : `Runway: ${parts.join(', ')}`;
}

function Marker({ label }: { label: string }) {
  const { colors } = useTheme();
  return (
    <>
      {/* The tick fills the gap after the segment and reaches past the bar. */}
      <View style={[styles.tick, { backgroundColor: colors.ink }]} />
      <View style={styles.markerLabel}>
        <Text numberOfLines={1} style={[typeScale.label, { color: colors.ink }]}>
          {label}
        </Text>
      </View>
    </>
  );
}

/** A small sample of one pattern, for a legend row. Decorative: the text beside it says what it is. */
export function RunwaySwatch({ kind }: { kind: RunwayKind }) {
  return (
    <View
      style={styles.swatch}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      <PatternFill kind={kind} />
    </View>
  );
}

/** Fills its parent with one kind's pattern. */
function PatternFill({ kind }: { kind: RunwayKind }) {
  const { colors } = useTheme();
  switch (kind) {
    case 'spendable':
      return <View style={[StyleSheet.absoluteFill, { backgroundColor: colors.ink }]} />;
    case 'preview':
      return <View style={[styles.outline, styles.dashed, { borderColor: colors.ink }]} />;
    case 'spent':
      return <View style={[styles.outline, { borderColor: colors.ink }]} />;
    // Bills: dense and dark, lines about 4 apart. Goals: the same direction, but sparser, thinner
    // and secondary, so the two differ in density and weight, not only in shade.
    case 'bills':
      return <Hatch color={colors.ink} strokeWidth={1.5} tile={6} />;
    case 'essentials':
      return <Dots color={colors.ink} />;
    case 'goals':
      return <Hatch color={colors.secondary} strokeWidth={1} tile={10} />;
  }
}

/** SVG ids must be unique on screen and can't contain the colons React's ids have. */
function usePatternId(): string {
  return `runway${useId().replace(/[^a-zA-Z0-9]/g, '')}`;
}

export type Segment = { x1: number; y1: number; x2: number; y2: number };

/**
 * One tile of a seamless diagonal hatch, rising to the right: the diagonal from the bottom-left
 * corner to the top-right, plus the two corner pieces of its neighbors' diagonals. Each piece
 * runs `overhang` past the tile on both ends, so the clipped ends meet and the lines join
 * across tiles. Lines are `tile / √2` apart.
 *
 * The tile is drawn upright on purpose. A rotated pattern (`patternTransform`) is clipped to
 * the unrotated tile on iOS, which breaks each line into short ticks.
 */
export function hatchSegments(tile: number, overhang: number): Segment[] {
  // Each line x + y = c, extended by `overhang` along itself in both directions.
  const along = (c: number, fromX: number, toX: number): Segment => ({
    x1: fromX - overhang,
    y1: c - fromX + overhang,
    x2: toX + overhang,
    y2: c - toX - overhang,
  });
  return [along(0, 0, 0), along(tile, 0, tile), along(2 * tile, tile, tile)];
}

/** Diagonal lines rising to the right. */
function Hatch({ color, strokeWidth, tile }: { color: string; strokeWidth: number; tile: number }) {
  const id = usePatternId();
  return (
    <Svg style={StyleSheet.absoluteFill} width="100%" height="100%">
      <Defs>
        <Pattern id={id} patternUnits="userSpaceOnUse" width={tile} height={tile}>
          {hatchSegments(tile, strokeWidth).map((segment, index) => (
            <Line
              // A tile's pieces are fixed: the corner, the diagonal, the other corner.
              key={index}
              {...segment}
              stroke={color}
              strokeWidth={strokeWidth}
            />
          ))}
        </Pattern>
      </Defs>
      <Rect width="100%" height="100%" fill={`url(#${id})`} />
    </Svg>
  );
}

/** One-point dots on a 4-point grid. */
function Dots({ color }: { color: string }) {
  const id = usePatternId();
  return (
    <Svg style={StyleSheet.absoluteFill} width="100%" height="100%">
      <Defs>
        <Pattern id={id} patternUnits="userSpaceOnUse" width={4} height={4}>
          <Circle cx={2} cy={2} r={1} fill={color} />
        </Pattern>
      </Defs>
      <Rect width="100%" height="100%" fill={`url(#${id})`} />
    </Svg>
  );
}

const styles = StyleSheet.create({
  frame: { paddingVertical: TICK_OVERHANG },
  // Room under the bar for marker labels.
  frameWithLabels: { paddingBottom: TICK_OVERHANG + 20 },
  bar: { flexDirection: 'row', gap: GAP, height: BAR_HEIGHT },
  track: { alignSelf: 'center', flexGrow: 1, height: 1 },
  segment: { flexBasis: 0, flexShrink: 1 },
  fill: { ...StyleSheet.absoluteFill, overflow: 'hidden' },
  outline: { ...StyleSheet.absoluteFill, borderWidth: 1 },
  dashed: { borderStyle: 'dashed' },
  tick: {
    position: 'absolute',
    top: -TICK_OVERHANG,
    bottom: -TICK_OVERHANG,
    right: -GAP,
    width: GAP,
  },
  // Centered on the tick.
  markerLabel: {
    alignItems: 'center',
    position: 'absolute',
    right: -(MARKER_LABEL_WIDTH + GAP) / 2,
    top: BAR_HEIGHT + TICK_OVERHANG + 4,
    width: MARKER_LABEL_WIDTH,
  },
  // As tall as the bar and wide enough for several repeats, so each pattern reads at a glance.
  swatch: { height: BAR_HEIGHT, width: 28 },
});
