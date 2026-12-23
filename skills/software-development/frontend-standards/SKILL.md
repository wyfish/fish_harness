---
name: frontend-standards
description: "Use when building frontend UIs, components, CSS, a11y."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [frontend, react, vue, angular, components, css, a11y, performance, ssr, testing, security]
    related_skills: [node-backend, e2e-testing, i18n-l10n, feature-flags, error-handling-patterns, documentation-standards, security-review]
---

# Frontend Standards

## Role

Frontend development standards: component architecture, state management, CSS methodology, accessibility, performance budgets, SSR/SSG, testing pyramid, API layer patterns, security hardening, and monitoring. Framework-agnostic with React/Vue/Angular specifics.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Designing component architecture or state management
- Choosing SSR vs SSG vs CSR rendering strategy
- Setting up build tooling (Vite/Webpack/Turbopack)
- Designing the API data layer (React Query/tRPC/GraphQL)
- Auditing accessibility, performance, or security
- Setting up frontend testing pyramid
- Reviewing frontend code during dual-review

## Rendering Strategy

| Strategy | Framework | Best For | Tradeoff |
|----------|-----------|----------|----------|
| **CSR** (Client) | React/Vue/Angular SPA | Dashboards, internal tools | Poor SEO, slow FCP |
| **SSR** (Server) | Next.js, Nuxt, Remix | Content sites, e-commerce | Server cost, hydration |
| **SSG** (Static) | Next.js, Astro, Hugo | Blogs, docs, landing pages | No dynamic data |
| **ISR** (Incremental) | Next.js | Product pages, CMS | Stale-while-revalidate |
| **RSC** (React Server) | Next.js 13+ | Hybrid server+client | New paradigm, learning curve |

**Default:** Next.js for new projects (SSR+SSG+ISR in one framework). Astro for content sites. Vite SPA for dashboards. Server vs client directive example: `references/code-examples.md#server-vs-client-rsc`.

> **Version currency:** framework versions and feature gates in examples
> (Next.js, RSC) are snapshots from when this skill was last updated. Always
> check the latest stable release before adopting.

## Component Architecture

```
Page (route-level, data fetching, layout)
├── Section (semantic grouping)
│   ├── FeatureComponent (self-contained, owns its state)
│   │   ├── UIComponent (presentational, props only)
│   │   └── UIComponent
│   └── FeatureComponent
└── Shared/ (reusable: Button, Input, Modal, Card, Layout)
```

**Rules:** Feature components own data + logic; UI components pure presentation. One component = one responsibility. Shared components never import from feature directories. Controlled components preferred.

## State Management

### Decision Tree
```
Local to one component?     → useState / ref
Shared by a subtree?        → React Context / Vue provide-inject
Global (user, theme)?       → Zustand / Pinia
Server state with cache?    → TanStack Query / RTK Query / SWR
Form state (complex)?       → React Hook Form / Formik
URL state (shareable)?      → useSearchParams / router.query
```

### State Placement
```
URL      → filters, sort, page, selected ID  (shareable, bookmarkable)
Server   → fetched data, mutations           (TanStack Query cache)
Client   → UI: form input, dropdown, hover    (useState)
Context  → session: user, theme, cart         (Zustand/Context)
```

**Golden rule:** Server state → caching library. Client state → local/context. Never put server data in a global store manually.

## API Layer Patterns

Three primary patterns; full code samples in `references/code-examples.md#api-layer`:
- **REST + React Query** — auto-cached reads, optimistic-update mutations with rollback.
- **tRPC** — end-to-end typesafe, no code generation.
- **GraphQL + Apollo** — cache-modify mutations for normalized clients.

## Build Tooling

| Tool | Strength | Use When |
|------|----------|----------|
| **Vite** | Fastest dev server (ESM), fast HMR | New projects (default) |
| **Turbopack** | Rust-based, incremental | Next.js projects |
| **Webpack** | Most mature, plugin ecosystem | Legacy, complex configs |
| **esbuild** | Fastest bundler | Library builds, simple projects |
| **Rollup** | Best tree shaking | Library authoring |

Vite `manualChunks` config: `references/code-examples.md#vite-config-essentials`.

## Testing Pyramid

| Layer | Framework | Scope | Speed | Count |
|-------|-----------|-------|-------|-------|
| **Unit** | Vitest / Jest | Pure functions, hooks, utilities | ms | Many |
| **Component** | Testing Library + Vitest | Rendered component, user interactions | ~100ms | Moderate |
| **Integration** | Testing Library + MSW | Component + mocked API | ~500ms | Fewer |
| **E2E** | Playwright / Cypress | Full browser, real backend | seconds | Smoke |

Component / MSW / E2E samples: `references/code-examples.md#testing`.

## CSS Architecture

Design tokens in `:root` (`--spacing-*`, `--color-*`, `--font-*`, `--radius-*`). **Rules:** no hardcoded values outside tokens; CSS Modules or scoped styles per component; no global CSS except reset+tokens. Token example: `references/code-examples.md#css-design-tokens`.

## Accessibility (a11y)

### Checklist
- [ ] All images meaningful `alt` (decorative: `alt=""`)
- [ ] All interactive keyboard-accessible (Tab, Enter, Escape)
- [ ] Focus order logical; no traps; visible focus indicators
- [ ] Color contrast ≥ 4.5:1 (text), 3:1 (large text)
- [ ] Forms: labels + errors via `aria-describedby`
- [ ] Dynamic content uses `aria-live`
- [ ] Touch targets ≥ 44×44px
- [ ] Screen-reader tested (VoiceOver/NVDA)

## Performance Budgets

| Metric | Target | Tool |
|--------|--------|------|
| LCP | < 2.5s | Lighthouse |
| INP | < 200ms | Lighthouse / RUM |
| CLS | < 0.1 | Lighthouse |
| JS bundle (route) | < 150KB gzipped | bundlesize |
| CSS (route) | < 30KB gzipped | Lighthouse |
| Largest image | < 200KB | manual |

**Optimization rules:** code-split by route (`React.lazy`+`Suspense`); images via `srcset`/WebP/AVIF/`loading="lazy"` with reserved dimensions; subset fonts with `font-display: swap`; verify tree-shaking; no render-blocking scripts; dynamic-import heavy deps.

## Error Handling

**Always handle:** Loading → Error (with retry) → Empty → Data. Error boundary + graceful API error samples: `references/code-examples.md#error-handling`.

## Security

- **XSS:** React JSX auto-escapes — never `dangerouslySetInnerHTML` without DOMPurify; sanitize URL inputs before `href`; never user input to `eval()`/`new Function()`/`setTimeout(string)`.
- **Auth tokens:** never localStorage for access tokens (XSS-vulnerable); HttpOnly/Secure/SameSite=Strict cookies for session; BFF pattern for OAuth.
- CSP header example: `references/code-examples.md#security-content-security-policy-csp`.

## Monitoring

| Signal | Tool | What It Catches |
|--------|------|-----------------|
| Core Web Vitals | Lighthouse CI, CrUX | LCP, INP, CLS regression |
| RUM (Real User) | Sentry, Datadog RUM | Real-user performance, JS errors |
| Error Tracking | Sentry, LogRocket | Unhandled errors, error boundaries |
| Bundle Analysis | bundle-analyzer, bundlesize | Size regressions |
| A11y CI | axe-core, pa11y-ci | Accessibility regressions |

## Review Checklist

- [ ] Components single-responsibility; no "and" in names
- [ ] Server state in TanStack Query/RTK Query, not manual store
- [ ] Every async component handles: loading → error(×retry) → empty → data
- [ ] No hardcoded spacing/colors outside tokens
- [ ] All images have alt; keyboard-accessible; contrast ≥ 4.5:1
- [ ] Routes code-split; bundles within budget; images optimized
- [ ] XSS: no raw HTML without DOMPurify; tokens in HttpOnly cookies
- [ ] Error boundaries on feature-level components
- [ ] CSP header configured; no inline scripts except hashed

## Tailwind CSS

**Rules:** use Tailwind tokens (`bg-blue-600`, not `bg-[#2563eb]`); extract repeated patterns to `@apply` in one `index.css`; mobile-first responsive (`md:`/`lg:`); dark mode via `dark:` + `class` strategy; never mix Tailwind with CSS Modules in one component.

## TypeScript Strict

**Rules:** `strict: true` non-negotiable; `noUncheckedIndexedAccess` (array/record returns `T | undefined`); use `as` only as last resort (prefer type guards + zod/valibot parsing); no `any` in production (use `unknown` + narrow). tsconfig sample: `references/code-examples.md#typescript-strict`.

## Auth (NextAuth / Clerk)

**Rules:** middleware for route protection (not per-page); HttpOnly cookies, never localStorage; separate public/authenticated layouts; refresh-token rotation with short-lived access tokens (15min).

## Form Patterns (React Hook Form + Zod)

**Rules:** co-locate validation schema with the form; `isSubmitting` disables submit (prevent double-submit); server-side re-validate the same (shared) zod schema; `aria-invalid` + `role="alert"` on errors. Full sample: `references/code-examples.md#form-patterns-react-hook-form-with-zod`.

## Storybook / Component Library

**Rules:** every shared component has default/disabled/loading/error states; `@storybook/addon-a11y` in stories; Chromatic/Percy visual regression on every PR.

## Monorepo (Turborepo)

```
packages/
├── ui/              # Shared components
├── config-eslint/   # Shared ESLint config
├── config-ts/       # Shared tsconfig
├── database/        # Shared Prisma schema
└── zod-schemas/     # Shared validation schemas
apps/
├── web/  ├── api/  └── docs/
```

**Rules:** shared configs as packages (never copy-paste); `dependsOn: ["^build"]`; no circular deps; each package has `exports` field.

## Pitfalls

1. **Prop drilling 5+ levels.** Use composition, context, or Zustand.
2. **CSS specificity wars.** Scoped styles — no nested/ID selectors.
3. **a11y as afterthought.** Every component ships with a11y from day one.
4. **Monolithic bundles.** Code split at route level. Lazy-load heavy deps.
5. **Missing error/empty states.** Every async component: loading → error → empty → data.
6. **localStorage for tokens.** XSS can read it. Use HttpOnly cookies or BFF.
7. **`dangerouslySetInnerHTML` without DOMPurify.** XSS vector.

## Do Not

- Drill props through >3 unrelated components
- Use global CSS for component styling
- Ship images without `alt` or dimensions
- Bundle entire app in one chunk
- Store auth tokens in localStorage
- Skip error/empty state handling

## References

- `references/code-examples.md` — complete code samples (RSC, React Query, tRPC, GraphQL, Vite, testing, CSP, Tailwind, tsconfig, NextAuth, RHF+Zod, Storybook, Turborepo)
