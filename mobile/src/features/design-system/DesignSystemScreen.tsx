/**
 * Development only: every token and component of the Runway design system (ADR 0024), in the
 * phone's appearance or pinned to light or dark, for checking on a real iPhone.
 */
import { useRouter } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { type ReactNode, useState } from 'react';
import { ScrollView, StyleSheet, Text, useColorScheme, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import {
  Amount,
  Button,
  type ColorScheme,
  contrastRatio,
  formatRatio,
  type Palette,
  Row,
  RunwayBar,
  runwayKinds,
  runwayLabels,
  RunwaySwatch,
  screenMargin,
  SectionHeader,
  space,
  TabBar,
  ThemeProvider,
  type,
  type TypeStyle,
  useTheme,
} from '@/design';

type Choice = 'phone' | ColorScheme;

const CHOICES: { key: Choice; label: string }[] = [
  { key: 'phone', label: 'Phone' },
  { key: 'light', label: 'Light' },
  { key: 'dark', label: 'Dark' },
];

export function DesignSystemScreen() {
  const [choice, setChoice] = useState<Choice>('phone');
  return (
    <ThemeProvider scheme={choice === 'phone' ? undefined : choice}>
      <Catalog choice={choice} onChoose={setChoice} />
    </ThemeProvider>
  );
}

function Catalog({ choice, onChoose }: { choice: Choice; onChoose: (choice: Choice) => void }) {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { scheme, colors } = useTheme();
  const phone = useColorScheme() === 'dark' ? 'Dark' : 'Light';

  return (
    <View style={[styles.fill, { backgroundColor: colors.background }]}>
      <StatusBar style={scheme === 'dark' ? 'light' : 'dark'} />
      <ScrollView
        contentContainerStyle={[
          styles.content,
          { paddingTop: insets.top + space.x1, paddingBottom: insets.bottom + space.x6 },
        ]}
      >
        <View style={styles.intro}>
          <Button title="Back" variant="text" onPress={() => router.back()} />
          <Text style={[type.label, { color: colors.secondary }]}>
            Design system · development only
          </Text>
          <Text accessibilityRole="header" style={[type.figure, { color: colors.ink }]}>
            Runway
          </Text>
          <Text style={[type.caption, { color: colors.secondary }]}>
            {`Phone appearance: ${phone}. Showing: ${scheme === 'dark' ? 'Dark' : 'Light'}.`}
          </Text>
          <View style={styles.choices}>
            {CHOICES.map(({ key, label }) => (
              <Button
                key={key}
                title={label}
                variant={key === choice ? 'solid' : 'outline'}
                accessibilityLabel={`Show ${label}${key === choice ? ', selected' : ''}`}
                onPress={() => onChoose(key)}
              />
            ))}
          </View>
        </View>

        <Section title="Color" detail={scheme}>
          <ColorTokens colors={colors} />
        </Section>
        <Section title="Spacing" detail="8-point">
          <SpacingScale />
        </Section>
        <Section title="Type" detail="Geist · Geist Mono">
          <TypeScale />
        </Section>
        <Section title="Amount">
          <Amounts />
        </Section>
        <Section title="Runway" detail="Pattern, not color">
          <Runways />
        </Section>
        <Section title="Rows">
          <Rows />
        </Section>
        <Section title="Buttons">
          <Buttons />
        </Section>
        <Section title="Tab bar">
          <TabBars />
        </Section>
      </ScrollView>
    </View>
  );
}

function Section({
  title,
  detail,
  children,
}: {
  title: string;
  detail?: string;
  children: ReactNode;
}) {
  return (
    <View>
      <SectionHeader title={title} detail={detail} />
      <View style={styles.sectionBody}>{children}</View>
    </View>
  );
}

const COLOR_TOKENS: { key: keyof Palette; name: string; text: boolean }[] = [
  { key: 'background', name: 'Background', text: false },
  { key: 'ink', name: 'Ink', text: true },
  { key: 'secondary', name: 'Secondary text', text: true },
  { key: 'rule', name: 'Rule', text: false },
  { key: 'hairline', name: 'Hairline', text: false },
];

function ColorTokens({ colors }: { colors: Palette }) {
  return COLOR_TOKENS.map(({ key, name, text }) => (
    <View key={key} style={styles.swatchRow}>
      <View style={[styles.swatch, { backgroundColor: colors[key], borderColor: colors.rule }]} />
      <View style={styles.grow}>
        <Text style={[type.body, { color: colors.ink }]}>{name}</Text>
        <Text style={[type.label, { color: colors.secondary }]}>
          {text
            ? `${colors[key]} · ${formatRatio(contrastRatio(colors[key], colors.background))} on background`
            : colors[key]}
        </Text>
      </View>
    </View>
  ));
}

function SpacingScale() {
  const { colors } = useTheme();
  return Object.entries(space).map(([name, size]) => (
    <View key={name} style={styles.swatchRow}>
      <Text style={[type.label, styles.specLabel, { color: colors.secondary }]}>{size}</Text>
      {/* Not solid ink: solid is reserved for money you can spend. */}
      <View style={[styles.spaceBar, { width: size, backgroundColor: colors.rule }]} />
    </View>
  ));
}

const TYPE_SAMPLES: { style: TypeStyle; spec: string; sample: string }[] = [
  { style: 'display', spec: '80 / 500', sample: '$412' },
  { style: 'figure', spec: '34 / 500', sample: '$1,512.40' },
  { style: 'title', spec: '20 / 500', sample: 'Coming up' },
  { style: 'body', spec: '16 / 400', sample: 'Rows and body 0123456789' },
  { style: 'caption', spec: '13 / 400', sample: 'Set aside · reminder Sun' },
  { style: 'label', spec: 'Mono 11', sample: 'Fri 5 Dec · payday' },
];

function TypeScale() {
  const { colors } = useTheme();
  return TYPE_SAMPLES.map(({ style, spec, sample }) => (
    <View key={style} style={styles.typeRow}>
      <Text style={[type.label, { color: colors.secondary }]}>{`${style} · ${spec}`}</Text>
      <Text style={[type[style], { color: style === 'caption' ? colors.secondary : colors.ink }]}>
        {sample}
      </Text>
    </View>
  ));
}

function Amounts() {
  return (
    <>
      <Amount cents={41218} size="display" />
      <Amount cents={151240} size="figure" />
      <View style={styles.amountRow}>
        <Amount cents={3500} />
        <Amount cents={-2500} />
        <Amount cents={0} />
        <Amount cents={100000000} />
      </View>
    </>
  );
}

function Runways() {
  const { colors } = useTheme();
  return (
    <>
      {runwayKinds.map((kind) => (
        <View key={kind} style={styles.legendRow}>
          <RunwaySwatch kind={kind} />
          <Text style={[type.body, { color: colors.ink }]}>{runwayLabels[kind]}</Text>
        </View>
      ))}
      <Caption>To payday, with a purchase previewed</Caption>
      <RunwayBar
        segments={[
          { kind: 'spendable', cents: 29218 },
          { kind: 'preview', cents: 12000, marker: 'Payday' },
          { kind: 'bills', cents: 7600 },
        ]}
      />
      <Caption>One paycheck, split</Caption>
      <RunwayBar
        segments={[
          { kind: 'bills', cents: 57500 },
          { kind: 'essentials', cents: 26000 },
          { kind: 'goals', cents: 16667 },
          { kind: 'spent', cents: 9855 },
          { kind: 'spendable', cents: 41218 },
        ]}
      />
      <Caption>Nothing yet</Caption>
      <RunwayBar segments={[]} />
    </>
  );
}

function Caption({ children }: { children: string }) {
  const { colors } = useTheme();
  return <Text style={[type.label, styles.caption, { color: colors.secondary }]}>{children}</Text>;
}

function Rows() {
  const [tapped, setTapped] = useState(0);
  return (
    <>
      <SectionHeader title="Coming up" detail="Before payday" />
      <Row date="2026-12-01" title="Gym" secondary="Set aside · reminder Sun" amountCents={3500} />
      <Row
        date="2026-12-03"
        title="Phone"
        secondary="Set aside · reminder Tue"
        amountCents={6500}
      />
      <Row
        date="2026-12-05"
        title="Paycheck"
        secondary="Expected · planned when it lands"
        amountCents={151240}
        emphasized
        divider={false}
      />
      <View style={styles.gap} />
      <Row
        title="Emergency fund"
        secondary={tapped === 0 ? 'A row without a date; tap it' : `Tapped ${tapped} times`}
        amountCents={10000}
        onPress={() => setTapped((count) => count + 1)}
      />
    </>
  );
}

function Buttons() {
  const [presses, setPresses] = useState(0);
  const { colors } = useTheme();
  const press = () => setPresses((count) => count + 1);
  return (
    <>
      <Button title="Plan it now" onPress={press} />
      <Button title="Wait for payday" variant="outline" onPress={press} />
      <Button title="Change amount" variant="text" onPress={press} />
      <Button title="Disabled" disabled onPress={press} />
      <Button title="Commit" isPending pendingTitle="Committing…" onPress={press} />
      <Text style={[type.caption, { color: colors.secondary }]}>{`Pressed ${presses} times`}</Text>
    </>
  );
}

const TABS = [
  { key: 'today', label: 'Today' },
  { key: 'plan', label: 'Plan' },
  { key: 'goals', label: 'Goals' },
];

function TabBars() {
  const [active, setActive] = useState('today');
  return (
    // Bleeds to the screen's edges, as the real bar will.
    <View style={styles.bleed}>
      <TabBar tabs={TABS} activeKey={active} onSelect={setActive} />
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  content: { gap: space.x5, paddingHorizontal: screenMargin },
  intro: { gap: space.x1 },
  choices: { flexDirection: 'row', gap: space.x1, marginTop: space.x1 },
  sectionBody: { gap: space.x2, paddingTop: space.x2 },
  swatchRow: { alignItems: 'center', flexDirection: 'row', gap: space.x2 },
  swatch: { borderWidth: 1, height: 44, width: 44 },
  grow: { flex: 1 },
  specLabel: { width: 32 },
  spaceBar: { height: space.x1 },
  typeRow: { gap: space.half },
  amountRow: { flexDirection: 'row', flexWrap: 'wrap', gap: space.x3 },
  legendRow: { alignItems: 'center', flexDirection: 'row', gap: space.x2 },
  caption: { marginTop: space.x1 },
  gap: { height: space.x3 },
  bleed: { marginHorizontal: -screenMargin },
});
