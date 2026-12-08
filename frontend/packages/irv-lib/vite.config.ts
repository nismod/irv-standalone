import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import url from '@rollup/plugin-url';
import svgr from '@svgr/rollup';
import { defineConfig } from 'vite';

const manifest = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8'));
const externalPackages = new Set([
  ...Object.keys(manifest.dependencies),
  ...Object.keys(manifest.peerDependencies),
]);
const entries = Object.fromEntries(
  Object.values(manifest.exports)
    .filter((target): target is { import: string } => typeof target === 'object')
    .map((target) => {
      const name = target.import.slice('./dist/esm/'.length, -'.js'.length);
      const stem = path.resolve(import.meta.dirname, 'src', name);
      const source = [`${stem}.ts`, `${stem}.tsx`].find((candidate) => existsSync(candidate));
      if (!source) throw new Error(`Missing source for ${target.import}`);
      return [name, source];
    }),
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
