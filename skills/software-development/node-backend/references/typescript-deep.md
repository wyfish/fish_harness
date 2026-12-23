# TypeScript Deep Patterns

Load on demand for advanced typing. SKILL.md keeps the summary.

## Conditional Types

```typescript
// Distributive conditional — maps over a union
type ToResponse<T> = T extends { id: number } ? T : never;

// infer — extract a type from a structure
type UnwrapPromise<T> = T extends Promise<infer U> ? U : T;
type ReturnOf<T> = T extends (...args: any[]) => infer R ? R : never;

// Recursive conditional (flatten arrays)
type Flatten<T> = T extends (infer U)[] ? Flatten<U> : T;
```

## Mapped Types

```typescript
type ReadonlyAll<T> = { readonly [K in keyof T]: T[K] };
type Nullable<T> = { [K in keyof T]: T[K] | null };
type OptionalKeys<T> = { [K in keyof T]?: T[K] };

// Modifier removal with `-`
type Mutable<T> = { -readonly [K in keyof T]: T[K] };

// Key remapping with `as`
type Getters<T> = { [K in keyof T as `get${Capitalize<string & K>}`]: () => T[K] };
```

## Template Literal Types

```typescript
type EventName = `on${Capitalize<string>}`;         // "onClick", "onChange", ...
type Route = `/api/${"orders" | "users"}/${string}`; // "/api/orders/42"

// Parse string literals with infer
type ExtractId<Route extends string> =
  Route extends `/api/orders/${infer Id}` ? Id : never;
type Id = ExtractId<"/api/orders/42">;  // "42"
```

## satisfies & const assertions

```typescript
// `satisfies` — check against a type WITHOUT widening
const routes = {
  create: "/api/v1/orders",
  list: "/api/v1/orders",
} satisfies Record<string, `/${string}`>;
// routes.create is still the literal "/api/v1/orders" (not widened to string)

// `as const` — deep readonly + literal inference
const statuses = ["PENDING", "CONFIRMED", "SHIPPED"] as const;
type Status = (typeof statuses)[number];  // "PENDING" | "CONFIRMED" | "SHIPPED"

// const type parameter (5.0+) — same as `as const` on a generic
function pick<const T extends string>(v: T): T { return v; }
```

## Type Narrowing

```typescript
// Discriminated union — the `kind`/`status` field narrows
type Event =
  | { kind: "created"; orderId: number }
  | { kind: "shipped"; orderId: number; carrier: string };

function handle(e: Event) {
  if (e.kind === "created") e.orderId;      // narrowed
  else e.carrier;                            // the other branch
}

// Type guard
function isOrder(x: unknown): x is Order {
  return typeof x === "object" && x !== null && "id" in x;
}

// Assertion function (3.7+)
function assertIsOrder(x: unknown): asserts x is Order {
  if (!isOrder(x)) throw new Error("not an order");
}

// `in` operator + typeof narrowing
if ("items" in value) { ... }
if (typeof x === "string") { ... }
```

## Utility Types (built-in)

```typescript
type Partial<T>      // all optional
type Required<T>     // all required
type Pick<T, K>      // subset
type Omit<T, K>      // remove keys
type Record<K, V>    // map keys to a value type
type Exclude<T, U>   // remove from union
type Extract<T, U>   // keep from union
type ReturnType<F>   // function return
type Parameters<F>   // function args tuple
type Awaited<T>      // unwrap a promise (deep)
```

**Rule:** reach for built-ins before hand-rolling a mapped type.

## Generics with Constraints

```typescript
function get<K extends keyof Order>(order: Order, key: K): Order[K] {
  return order[key];
}
const id = get(order, "id");    // number (narrowed by K)
const bad = get(order, "nope"); // type error

// Generic with default + constraint
class Repo<T extends { id: number } = Order> { ... }
```

## Declaration Files (.d.ts)

```typescript
// types.d.ts — ambient declarations for untyped deps
declare module "untyped-lib" {
  export function doThing(x: string): number;
}

// Global augmentation
declare global {
  namespace NodeJS {
    interface ProcessEnv {
      DATABASE_URL: string;
      JWT_SECRET: string;
    }
  }
}
export {};  // makes this file a module

// Module augmentation (extend a library's types)
declare module "fastify" {
  interface FastifyInstance { prisma: PrismaClient }
}
```

## Zod ↔ TypeScript bridge

```typescript
import { z } from "zod";

const CreateOrderSchema = z.object({
  productId: z.string().min(1),
  quantity: z.number().int().min(1).max(999),
});
type CreateOrderInput = z.infer<typeof CreateOrderSchema>;   // input type
type CreateOrderOutput = z.output<typeof CreateOrderSchema>; // output (post-transform)

// Derive a type from a table/entity with zod — single source of truth
const OrderResponseSchema = z.object({ id: z.number(), status: z.enum(["PENDING", "CONFIRMED"]) });
type OrderResponse = z.infer<typeof OrderResponseSchema>;
```

**Rules:** use `z.infer` as the single source of truth (schema + type from one definition); use `z.output` when schemas have `.transform()`.

## Strict Mode & Config

```json
{
  "compilerOptions": {
    "strict": true,
    "noUncheckedIndexedAccess": true,   // arr[i] -> T | undefined
    "exactOptionalPropertyTypes": true, // optional !== T | undefined
    "noImplicitOverride": true,
    "isolatedModules": true,            // required by esbuild/tsup/SWC
    "verbatimModuleSyntax": true        // keep import/export for ESM correctness
  }
}
```

**Rules:** `strict: true` non-negotiable; `isolatedModules` required when transpiling with esbuild/tsup/SWC (not tsc); prefer `unknown` + narrowing over `any`; use `as` only as a last resort (prefer type guards + zod parsing at boundaries).

## Pitfalls

1. **`any` leaks.** One `any` in a return type silently disables checking downstream — use `unknown` and narrow.
2. **`as const` dropped.** Without it, `statuses` widens to `string[]` and `Status` becomes `string` — add `as const` (or `const` type params).
3. **`satisfies` vs annotation.** `: Type` widens literals; `satisfies Type` checks without widening — use `satisfies` for literal-preserving object configs.
4. **`isolatedModules` missing with esbuild/tsup.** Const enums and type-only re-exports break under single-file transpilation — enable it.
5. **`z.infer` vs `z.output`.** With `.transform()`, input and output types differ — use the right one.
