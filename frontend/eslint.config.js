import js from '@eslint/js';
import prettier from 'eslint-config-prettier';
import reactRecommended from 'eslint-plugin-react/configs/recommended.js';
import reactJSXRuntime from 'eslint-plugin-react/configs/jsx-runtime.js';
import reactHooks from 'eslint-plugin-react-hooks';
import importPlugin from 'eslint-plugin-import';
import { defaultConditionNames } from 'eslint-import-resolver-typescript';
import typescript from 'typescript-eslint';
import storybook from 'eslint-plugin-storybook';

export default [
  {
    ignores: ['packages/irv-lib/src/api-client/**', 'packages/irv-lib/dist/**'],
  },
  js.configs.recommended,
  reactRecommended,
  reactJSXRuntime,
  ...typescript.configs.recommended,
  prettier,
  reactHooks.configs.flat.recommended,
  importPlugin.flatConfigs.recommended,
  ...storybook.configs['flat/recommended'],
  {
    linterOptions: {
      reportUnusedDisableDirectives: 'off',
    },
    ignores: ['!.storybook'],
    settings: {
      react: {
        version: 'detect',
      },
      'import/resolver': {
        typescript: {
          // https://github.com/import-js/eslint-plugin-import/issues/1872#issuecomment-789895457
          project: ['./tsconfig.json', './packages/irv-lib/tsconfig.json'],
          noWarnOnMultipleProjects: true,
          // Jotai v3 otherwise resolves every subpath to its TypeScript-version error stub.
          conditionNames: ['types@>=5.5', ...defaultConditionNames],
        },
      },
    },
    rules: {
      'react/prop-types': 'off',
      'no-unused-vars': 'off',
      '@typescript-eslint/no-unused-vars': 'warn',
      '@typescript-eslint/no-explicit-any': 'warn',
      eqeqeq: ['warn', 'smart'],
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': [
        'warn',
        {
          additionalHooks: '(useRecoilCallback|useRecoilTransaction_UNSTABLE)',
        },
      ],
      'import/no-restricted-paths': [
        'error',
        {
          zones: [
            {
              target: './packages/irv-lib/src',
              from: ['./src', './.storybook'],
              message: 'The IRV library cannot import frontend application code.',
            },
            {
              target: ['./src', './.storybook'],
              from: './packages/irv-lib/src',
              message: 'Import IRV library code through @nismod/irv-lib package exports.',
            },
          ],
        },
      ],
    },
  },
  {
    files: ['packages/irv-lib/src/**/*.{ts,tsx}'],
    rules: {
      'import/no-extraneous-dependencies': [
        'error',
        { packageDir: './packages/irv-lib', devDependencies: ['**/*.test.{ts,tsx}'] },
      ],
    },
  },
];
