# Build, Deploy & Publish

Load on demand for deep build/packaging patterns. SKILL.md keeps the summary.

## Build Tools

| Tool | Speed | Type-check | Use when |
|------|-------|-----------|----------|
| `tsc` | Slow | Yes (full) | Libraries, correctness-first |
| `tsup` (esbuild) | Very fast | No (strip types) | Apps, CI, monorepos |
| `esbuild` | Very fast | No | Bundling, minification |
| `@swc/cli` | Very fast | No | Replace tsc for speed |
| `tsx` | Fast (dev) | No | Dev/run TS directly |

**Rule:** `tsc --noEmit` for type-checking (always), then a fast transpiler (`tsup`/`esbuild`) for emit. Never ship code that only passed a transpiler without a `tsc --noEmit` pass.

```json
// package.json — build via tsup, typecheck via tsc
{
  "scripts": {
    "build": "tsup src/index.ts --format esm,cjs --dts",
    "typecheck": "tsc --noEmit",
    "prepublishOnly": "npm run build && npm run typecheck"
  }
}
```

## ESM vs CJS

```json
// package.json — dual package (ESM + CJS)
{
  "type": "module",
  "main": "./dist/index.cjs",
  "module": "./dist/index.js",
  "exports": {
    ".": {
      "import": "./dist/index.js",
      "require": "./dist/index.cjs",
      "types": "./dist/index.d.ts"
    }
  }
}
```

**Dual-package hazard:** if the same package is imported as both ESM and CJS, two copies load (state is duplicated). Avoid by: shipping ESM-only (`"type": "module"`) when consumers are modern, or using `tsup` to emit both and keeping the package stateless.

**Rules:** prefer ESM for new code (`"type": "module"`); use `exports` map with explicit `import`/`require`/`types`; never mix `import`/`require` in one file.

## Monorepo (pnpm workspaces + Turborepo)

```yaml
# pnpm-workspace.yaml
packages:
  - "apps/*"
  - "packages/*"
```

```json
// turbo.json
{ "pipeline": { "build": { "dependsOn": ["^build"], "outputs": ["dist/**"] },
                "test": { "dependsOn": ["build"] },
                "typecheck": { "dependsOn": ["^build"] } } }
```

**Rules:** shared configs as packages (`config-eslint`, `config-ts`) — never copy-paste; `dependsOn: ["^build"]` so packages build before dependents; no circular deps; each package declares `exports`.

## Package Manager

| Manager | Speed | Lockfile | Notes |
|---------|-------|----------|-------|
| `pnpm` | Fast | `pnpm-lock.yaml` | Strict, content-addressable (default) |
| `npm` | Medium | `package-lock.json` | Default, most compatible |
| `yarn` | Medium | `yarn.lock` | Classic |
| `bun` | Fastest | `bun.lock` | Runtime + manager + bundler |

**Rule:** pick one and commit the lockfile; never mix managers in a repo.

## Versioning & Changelog

- **SemVer** (`MAJOR.MINOR.PATCH`); `0.x` = unstable (breaking on minor).
- Keep `CHANGELOG.md` (Keep a Changelog) + annotated git tags `v1.2.3`.
- Read the version at runtime from `package.json` (single source of truth).

```typescript
import pkg from "./package.json" with { type: "json" };  // Node 20.10+
export const VERSION = pkg.version;
```

## Publishing to npm

```bash
# 1. Verify the tarball contents
npm pack --dry-run

# 2. Publish (auth via `npm login` / CI token NODE_AUTH_TOKEN)
npm publish                # public (default for unscoped)
npm publish --access public   # scoped packages

# 3. Dist-tags (staged release)
npm publish --tag next     # prerelease channel
npm dist-tag add mypkg@1.2.3 latest
```

**Automated publishing (CI):** publish from a tagged commit via GitHub Actions with `NODE_AUTH_TOKEN`; run `npm publish` only on version tags.

**Rules:** `npm pack --dry-run` to inspect the tarball before publish; add `files` in `package.json` (or `.npmignore`) to keep the tarball lean; never commit `.env`; use `prepublishOnly` to build+typecheck before every publish.

## Release Checklist

- [ ] Version bumped in `package.json` + `CHANGELOG.md`
- [ ] `npm run typecheck` + `npm test` green
- [ ] `npm pack --dry-run` shows expected files only
- [ ] `git tag -a vX.Y.Z` on the release commit
- [ ] CI published (or `npm publish` run) successfully

## Pitfalls

1. **Dual-package state duplication.** ESM+CJS dual package imported both ways → two instances. Ship ESM-only when possible.
2. **Ship without `tsc --noEmit`.** A transpiler strips types without checking — always typecheck separately.
3. **`.npmignore` vs `files`.** Missing `files` field leaks `.env`/tests/src into the tarball — set `files` explicitly.
4. **Lockfile drift in CI.** `npm ci`/`pnpm install --frozen-lockfile` (not `install`) to use the lockfile exactly.
5. **Unscoped package name collision.** `npm publish` fails if the name is taken — scope it or verify availability first.
