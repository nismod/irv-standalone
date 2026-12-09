# ADR 0004: IRV library ESM package

- Status: Accepted
- Date: 2026-12-08

## Context

The frontend kept shared map components, controls, state, and API access in
`frontend/src/lib`. ESLint blocked the library from importing app code.
The app's manifest, TypeScript aliases, and Vite asset transforms supplied
everything needed to build the library. A separate consumer needs a package
interface, declared dependencies, and built assets for the maps.

## Decision

Move the library to `frontend/packages/irv-lib` as the private npm workspace
`@nismod/irv-lib`. Keep one lockfile in `frontend`. The app and Storybook
import built modules through the package's `exports` subpath pattern. ESLint
guards against imports from the library into app source and against direct
imports of library source by app code.

Build browser ESM with Vite and emit TypeScript declarations. The package
build transforms the SVG shapes and emits the MapLibre stylesheet and worker.
Other browser apps can install the tarball and use the same compiled entry
points and assets as the IRV frontend.
Shared runtime dependencies such as React, Jotai, and MapLibre are peers so
the app and library can use the same instances.

The package owns the checked-in OpenAPI client and its generation
configuration. API-backed features use the same-origin IRV routes and
browser session. Package builds use the checked-in client and run
independently of the backend.

## Consequences

Frontend and Storybook builds compile the package first. Development commands
watch both ESM and declarations. The Vitest unit project resolves package
imports to source so it can mock individual modules. Storybook browser tests
exercise the compiled package.

Consumers import the MapLibre stylesheet explicitly. The packaged worker
uses a URL relative to its module, so Vite dev servers exclude the package
from dependency prebundling. The MapLibre peer version is pinned to match the
worker in the package build. Consumer setup is documented in the
[package README](../frontend/packages/irv-lib/README.md).
