/**
 * The tab bar: text labels only, no icons. The active tab is marked by a short ink rule above
 * its label. Navigation-agnostic: a later milestone wires it to Expo Router's tabs.
 */
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useTheme } from './theme';
import { fonts, minTouchTarget, screenMargin, space, type as typeScale } from './tokens';

export type Tab = { key: string; label: string };

type TabBarProps = {
  tabs: readonly Tab[];
  activeKey: string;
  onSelect: (key: string) => void;
  /** Space for the home indicator, from the safe-area insets. */
  bottomInset?: number;
};

export function TabBar({ tabs, activeKey, onSelect, bottomInset = 0 }: TabBarProps) {
  const { colors } = useTheme();
  return (
    <View
      accessibilityRole="tablist"
      style={[
        styles.bar,
        { borderTopColor: colors.hairline, backgroundColor: colors.background },
        { paddingBottom: bottomInset },
      ]}
    >
      {tabs.map((tab) => {
        const active = tab.key === activeKey;
        return (
          <Pressable
            key={tab.key}
            accessibilityRole="tab"
            accessibilityLabel={tab.label}
            accessibilityState={{ selected: active }}
            onPress={() => onSelect(tab.key)}
            style={styles.tab}
          >
            {/* The rule is as wide as the label; inactive tabs keep a clear one so labels align. */}
            <View style={[styles.marker, { borderTopColor: active ? colors.ink : 'transparent' }]}>
              <Text
                style={[
                  typeScale.body,
                  active ? styles.activeLabel : null,
                  { color: active ? colors.ink : colors.secondary },
                ]}
              >
                {tab.label}
              </Text>
            </View>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { borderTopWidth: 1, flexDirection: 'row', paddingHorizontal: screenMargin },
  tab: { flex: 1, minHeight: minTouchTarget + space.x1 },
  // Sits over the bar's top hairline.
  marker: { alignSelf: 'flex-start', borderTopWidth: 2, marginTop: -1, paddingTop: space.x1 + 2 },
  activeLabel: { fontFamily: fonts.medium },
});
