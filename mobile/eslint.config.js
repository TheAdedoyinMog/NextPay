const { defineConfig } = require('eslint/config');
const expoConfig = require('eslint-config-expo/flat');
const prettierConfig = require('eslint-config-prettier');

module.exports = defineConfig([
  expoConfig,
  prettierConfig,
  { ignores: ['src/api/schema.d.ts', 'dist/*', '.expo/*'] },
  {
    rules: {
      'no-restricted-globals': [
        'error',
        { name: 'fetch', message: 'All HTTP goes through src/api/client.ts (ADR 0012).' },
      ],
      'no-restricted-imports': [
        'error',
        {
          paths: [
            {
              name: 'react-native',
              importNames: ['TextInput'],
              message:
                'Use LightTextInput from @/components/form, which keeps old screens light in dark mode (ADR 0024).',
            },
          ],
        },
      ],
    },
  },
  {
    // The wrapper itself, and the design system, which colors its own inputs from the theme.
    files: ['src/components/form/LightTextInput.tsx', 'src/design/**'],
    rules: { 'no-restricted-imports': 'off' },
  },
]);
