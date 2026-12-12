/** The few colors and sizes the app uses, so screens agree. */
export const colors = {
  text: '#111111',
  muted: '#666666',
  label: '#444444',
  border: '#CCCCCC',
  surface: '#F2F2F7',
  background: '#FFFFFF',
  accent: '#208AEF',
  onAccent: '#FFFFFF',
  error: '#B00020',
  danger: '#D32F2F',
  noticeBackground: '#FFF4E5',
  noticeText: '#663C00',
  /** iOS's light-mode defaults for an input, pinned so dark mode can't change them. */
  inputText: '#000000',
  placeholder: 'rgba(60, 60, 67, 0.3)',
} as const;

export const spacing = { xs: 4, s: 8, m: 12, l: 16, xl: 24 } as const;
