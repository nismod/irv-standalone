# IRV library

`@nismod/irv-lib` is a private browser ESM package for IRV maps, controls, state,
and API access. Its public subpaths are listed in [package.json](package.json).
The app and Storybook use the built package through those subpaths.

From `frontend`, use `npm install` to install the workspace and
`npm run build:lib` to build its JavaScript, assets, and TypeScript declarations.
Run the workspace unit tests with `npm test --workspace @nismod/irv-lib`.
To build from this directory outside the workspace, run `npm install` followed
by `npm run build`. Run `npm pack` after building to create a tarball for
installation in another project.

Import `@nismod/irv-lib/maplibre.css` in applications that render the base map.
Vite consumers should add `@nismod/irv-lib` to `optimizeDeps.exclude` to keep
the worker URL relative to its module during dev. Add CommonJS dependencies
that Vite otherwise misses, such as `react-dom`, `react/jsx-runtime`, and
imported Lodash subpaths, to `optimizeDeps.include`. Serve the emitted assets
with the application's JavaScript. The MapLibre peer version must match the
MapLibre version used to build the worker. React providers such as Jotai,
React Query, and React Router should wrap components that use their hooks.

API-backed features use same-origin IRV routes and the browser's IRV session.
The package builds with the checked-in client. When updating it against a
running local backend, use `npm run generate-client` and preserve the client's
handling of empty JSON responses in `src/api-client/client/client.gen.ts`.
