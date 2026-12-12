/// <reference types="node" />
/**
 * The design system's rules that a screenshot can't prove: contrast, the 8-point scale,
 * tabular digits, no colors outside the palette, and font names that iOS will find.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

import { contrastRatio, formatRatio } from './contrast';
import { fonts, palettes, screenMargin, space, type } from './tokens';

const MOBILE = join(__dirname, '..', '..');

describe('contrast', () => {
  it('matches known WCAG ratios', () => {
    expect(contrastRatio('#000000', '#FFFFFF')).toBeCloseTo(21, 5);
    expect(contrastRatio('#FFFFFF', '#FFFFFF')).toBe(1);
    expect(formatRatio(contrastRatio('#767676', '#FFFFFF'))).toBe('4.5:1');
  });

  it.each(['light', 'dark'] as const)('keeps every text color at 4.5:1 or more in %s', (scheme) => {
    const { background, ink, secondary } = palettes[scheme];
    expect(contrastRatio(ink, background)).toBeGreaterThanOrEqual(4.5);
    expect(contrastRatio(secondary, background)).toBeGreaterThanOrEqual(4.5);
  });

  it('refuses anything but #RRGGBB', () => {
    expect(() => contrastRatio('black', '#FFFFFF')).toThrow(RangeError);
  });
});

describe('palette', () => {
  it('has the same five colors in each theme, as #RRGGBB', () => {
    for (const palette of Object.values(palettes)) {
      expect(Object.keys(palette).sort()).toEqual(
        ['background', 'hairline', 'ink', 'rule', 'secondary'].sort(),
      );
      for (const color of Object.values(palette)) {
        expect(color).toMatch(/^#[0-9A-F]{6}$/);
      }
    }
  });

  it('is the only place the design system names a color', () => {
    const files = [
      ...sourceFiles(join(MOBILE, 'src', 'design')),
      ...sourceFiles(join(MOBILE, 'src', 'features', 'design-system')),
    ].filter((file) => !file.endsWith('tokens.ts') && !/\.test\.tsx?$/.test(file));
    expect(files.length).toBeGreaterThan(0);
    for (const file of files) {
      const source = readFileSync(file, 'utf8');
      expect({ file, colors: source.match(/#[0-9a-f]{3,8}\b|\brgba?\(|\bhsla?\(/gi) }).toEqual({
        file,
        colors: null,
      });
    }
  });
});

describe('spacing', () => {
  it('is on the 8-point scale, with one half step', () => {
    for (const [name, value] of Object.entries(space)) {
      expect({ name, onScale: value % 8 === 0 || name === 'half' }).toEqual({
        name,
        onScale: true,
      });
    }
    expect(space.half).toBe(4);
    expect(screenMargin).toBe(24);
  });
});

describe('type', () => {
  it('follows the scale', () => {
    expect([type.display, type.figure, type.title].map((style) => style.fontSize)).toEqual([
      80, 34, 20,
    ]);
    expect([type.display, type.figure, type.title].map((style) => style.fontFamily)).toEqual([
      fonts.medium,
      fonts.medium,
      fonts.medium,
    ]);
    expect(type.body).toMatchObject({ fontSize: 16, fontFamily: fonts.regular });
    expect(type.caption).toMatchObject({ fontSize: 13, fontFamily: fonts.regular });
    expect(type.label).toMatchObject({
      fontSize: 11,
      fontFamily: fonts.mono,
      letterSpacing: 1.4,
      textTransform: 'uppercase',
    });
  });

  it('uses tabular digits in every style', () => {
    for (const style of Object.values(type)) {
      expect(style.fontVariant).toContain('tabular-nums');
    }
  });
});

describe('fonts', () => {
  const embedded = embeddedFontFiles();

  it('embeds exactly the faces the tokens name, under their PostScript names', () => {
    expect(embedded.map(postScriptName).sort()).toEqual(Object.values(fonts).sort());
  });

  it('embeds a Geist with tabular figures', () => {
    const geist = embedded.filter((file) => postScriptName(file).startsWith('Geist-'));
    expect(geist.length).toBeGreaterThan(0);
    for (const file of geist) {
      expect(openTypeFeatures(file)).toContain('tnum');
    }
  });
});

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) {
      return sourceFiles(path);
    }
    return /\.tsx?$/.test(name) ? [path] : [];
  });
}

/** The font files app.json gives the expo-font plugin, which the build embeds. */
function embeddedFontFiles(): string[] {
  const config = JSON.parse(readFileSync(join(MOBILE, 'app.json'), 'utf8')) as {
    expo: { plugins: (string | [string, { fonts?: string[] }])[] };
  };
  const plugin = config.expo.plugins.find(
    (entry): entry is [string, { fonts?: string[] }] =>
      Array.isArray(entry) && entry[0] === 'expo-font',
  );
  return (plugin?.[1].fonts ?? []).map((file) => join(MOBILE, file));
}

/** The table directory of a TrueType file: tag to offset. */
function tables(font: Buffer): Map<string, number> {
  const count = font.readUInt16BE(4);
  const result = new Map<string, number>();
  for (let i = 0; i < count; i += 1) {
    const record = 12 + 16 * i;
    result.set(font.toString('latin1', record, record + 4), font.readUInt32BE(record + 8));
  }
  return result;
}

/** Name ID 6 in the `name` table: what iOS matches `fontFamily` against. */
function postScriptName(file: string): string {
  const font = readFileSync(file);
  const name = tables(font).get('name') ?? 0;
  const count = font.readUInt16BE(name + 2);
  const strings = name + font.readUInt16BE(name + 4);
  for (let i = 0; i < count; i += 1) {
    const record = name + 6 + 12 * i;
    if (font.readUInt16BE(record + 6) !== 6) {
      continue;
    }
    const platform = font.readUInt16BE(record);
    const start = strings + font.readUInt16BE(record + 10);
    const raw = Buffer.from(font.subarray(start, start + font.readUInt16BE(record + 8)));
    // Windows and Unicode records are UTF-16 big-endian; Mac records are single-byte.
    return platform === 1 ? raw.toString('latin1') : raw.swap16().toString('utf16le');
  }
  throw new Error(`${file} has no PostScript name`);
}

/** The feature tags in the GSUB table, such as `tnum`. */
function openTypeFeatures(file: string): string[] {
  const font = readFileSync(file);
  const gsub = tables(font).get('GSUB');
  if (gsub === undefined) {
    return [];
  }
  const list = gsub + font.readUInt16BE(gsub + 6);
  const tags: string[] = [];
  for (let i = 0; i < font.readUInt16BE(list); i += 1) {
    const record = list + 2 + 6 * i;
    tags.push(font.toString('latin1', record, record + 4));
  }
  return tags;
}
