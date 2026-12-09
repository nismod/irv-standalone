import { globSync, readFileSync } from 'node:fs';
import path from 'node:path';
import url from '@rollup/plugin-url';
import svgr from '@svgr/rollup';
import { defineConfig } from 'vite';

const manifest = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8'));
const externalPackages = new Set([
  ...Object.keys(manifest.dependencies),
  ...Object.keys(manifest.peerDependencies),
]);
const sourceDir = path.resolve(import.meta.dirname, 'src');
const publicModules = globSync('**/*.{ts,tsx}', {
  cwd: sourceDir,
  exclude: ['**/*.d.ts', '**/*.test.{ts,tsx}', 'api-client/**', 'assets/**', 'internal/**'],
}).sort();
const entries = Object.fromEntries(
  ['api-client/index.ts', ...publicModules].map((file) => [
    file
      .split(path.sep)
      .join('/')
      .replace(/\.tsx?$/, ''),
    path.join(sourceDir, file),
  ]),
);

export default defineConfig({
  base: './',
  plugins: [url(), svgr()],
  build: {
    outDir: 'dist/esm',
    lib: {
      entry: entries,
      formats: ['es'],
      fileName: (_format, name) => `${name}.js`,
      cssFileName: 'maplibre',
    },
    rolldownOptions: {
      output: {
        chunkFileNames: 'assets/[name]-[hash].js',
      },
      external: (id) => {
        if (id.includes('?worker') || id.endsWith('.css')) return false;
        const packageName = id
          .split('/')
          .slice(0, id.startsWith('@') ? 2 : 1)
          .join('/');
        return externalPackages.has(packageName);
      },
    },
  },
});
