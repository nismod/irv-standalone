import path from 'node:path';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';
import url from '@rollup/plugin-url';
import svgr from '@svgr/rollup';
import { storybookTest } from '@storybook/addon-vitest/vitest-plugin';
import { playwright } from '@vitest/browser-playwright';

/**
 * To set up a development proxy, create and edit the file dev-proxy/proxy-table.js
 * You can copy and rename one of the included examples.
 * See https://vitejs.dev/config/server-options.html#server-proxy for syntax
 */
let devProxy;
try {
  const proxyModule = await import('./dev-proxy/proxy-table.js');
  devProxy = proxyModule.devProxy;
} catch (e) {
  console.warn('No dev proxy config found, skipping proxy setup');
  console.warn(e);
  devProxy = undefined;
}

const library = '@nismod/irv-lib';
const librarySource = path.resolve(import.meta.dirname, 'packages/irv-lib/src');

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react(), url(), svgr()],
  build: {
    outDir: 'build',
  },
  resolve: {
    tsconfigPaths: true,
  },
  optimizeDeps: {
    exclude: [library],
    include: [
      '@deck.gl/maplibre',
      '@mui/icons-material',
      '@mui/icons-material/Search',
      '@mui/material/ToggleButton',
      'lodash/merge',
      'maplibre-gl',
      'react-dom',
      'usehooks-ts',
    ],
    // Scan dependencies behind the excluded package before serving app or test modules.
    entries: [
      'index.html',
      'packages/irv-lib/dist/esm/**/*.js',
      '!packages/irv-lib/dist/esm/assets/**',
    ],
  },
  server: {
    open: true,
    proxy: devProxy,
  },
  test: {
    projects: [
      {
        extends: true,
        // These unit tests mock individual modules before the library bundles them.
        resolve: {
          alias: { [library]: librarySource },
        },
        test: {
          name: 'unit',
          environment: 'node',
          include: ['src/**/*.test.ts', 'packages/irv-lib/src/**/*.test.ts'],
        },
      },
      {
        extends: true,
        plugins: [
          // The plugin will run tests for the stories defined in your Storybook config
          // See options at: https://storybook.js.org/docs/next/writing-tests/integrations/vitest-addon#storybooktest
          storybookTest({ configDir: path.join(import.meta.dirname, '.storybook') }),
        ],
        test: {
          name: 'storybook',
          browser: {
            enabled: true,
            headless: true,
            provider: playwright(),
            instances: [{ browser: 'chromium' }],
          },
        },
      },
    ],
  },
});
