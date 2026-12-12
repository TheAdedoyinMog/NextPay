/**
 * The only money code in the app: turns integer cents into display text.
 * Works on the digits and never divides, so no float is involved (ADR 0012).
 */

/** The display parts of an amount: `{ sign: '-', dollars: '1,234', cents: '56' }`. */
export type CentsParts = { sign: '' | '-'; dollars: string; cents: string };

export function splitCents(cents: number): CentsParts {
  if (!Number.isSafeInteger(cents)) {
    throw new RangeError(`formatCents needs an integer number of cents, got ${cents}`);
  }
  const digits = String(Math.abs(cents)).padStart(3, '0');
  return {
    sign: cents < 0 ? '-' : '',
    dollars: digits.slice(0, -2).replace(/\B(?=(\d{3})+$)/g, ','),
    cents: digits.slice(-2),
  };
}

export function formatCents(cents: number): string {
  const { sign, dollars, cents: rest } = splitCents(cents);
  return `${sign}$${dollars}.${rest}`;
}
