---
name: node-backend
description: "Build Node backends with Express, Fastify, NestJS, Prisma."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [node, typescript, express, fastify, nestjs, prisma, trpc, serverless]
    related_skills: [frontend-standards, ci-cd-integration, security-review, e2e-testing, language-debuggers]
---

# Node.js Backend

## Role

Node.js/TypeScript backend patterns: framework selection (Express/Fastify/NestJS), database (Prisma/Drizzle), API patterns (tRPC/REST/GraphQL), serverless deployment (Vercel/Cloudflare Workers/Lambda), and production practices. Complements `frontend-standards` (frontend) and `ci-cd-integration` (Node CI).

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Building Node.js/TypeScript backend services
- Choosing between Express, Fastify, or NestJS
- Designing tRPC or GraphQL APIs
- Setting up Prisma/Drizzle database layer
- Deploying to serverless platforms (Vercel, Lambda, Cloudflare Workers)
- Reviewing Node.js backend code during dual-review

---

## Framework Selection

| Framework | Performance | DX | Learning Curve | Best For |
|-----------|------------|-----|---------------|----------|
| **Express** | Medium | Excellent | Low | Simple APIs, rapid prototyping |
| **Fastify** | High | Good | Low-Medium | Performance-critical APIs, microservices |
| **NestJS** | Medium | Excellent | High | Enterprise apps, complex architectures |
| **Hono** | Very High | Good | Low | Edge/serverless (Cloudflare Workers) |
| **tRPC standalone** | High | Excellent | Medium | Full-stack TypeScript monorepos |

**Default:** Express for prototypes, Fastify for production APIs, NestJS for enterprise microservices.

> **Version currency:** pinned versions and platform limits in examples
> (Prisma, Fastify, serverless quotas) are snapshots from when this skill was
> last updated. Always check for the latest stable release before adopting.

---

## Project Structure (Fastify + Prisma)

```
server/
├── package.json
├── tsconfig.json           # strict, esm
├── prisma/
│   └── schema.prisma       # Single source of truth for DB
├── src/
│   ├── index.ts            # Entry point
│   ├── config.ts           # Environment config (zod-validated)
│   ├── plugins/
│   │   ├── auth.ts         # Fastify plugin
│   │   └── cors.ts
│   ├── modules/
│   │   └── orders/
│   │       ├── orders.routes.ts
│   │       ├── orders.service.ts
│   │       ├── orders.schema.ts   # Zod schemas
│   │       └── orders.test.ts
│   └── lib/
│       ├── prisma.ts       # Singleton Prisma client
│       └── errors.ts       # Custom error classes
├── tests/
│   └── e2e/
│       └── orders.e2e.test.ts
└── Dockerfile
```

---

## Fastify Patterns

```typescript
// src/index.ts
import Fastify from "fastify";
import { ordersRoutes } from "./modules/orders/orders.routes";
import { prismaPlugin } from "./plugins/prisma";

const app = Fastify({ logger: true });

// Register plugins
await app.register(prismaPlugin);
await app.register(ordersRoutes, { prefix: "/api/v1/orders" });

// Health check
app.get("/health", async () => ({ status: "ok" }));

await app.listen({ port: 3000, host: "0.0.0.0" });
```

```typescript
// src/modules/orders/orders.routes.ts
import { FastifyInstance } from "fastify";
import { CreateOrderSchema, OrderResponseSchema } from "./orders.schema";
import { OrderService } from "./orders.service";

export async function ordersRoutes(app: FastifyInstance) {
  const service = new OrderService(app.prisma);

  app.post("/", {
    schema: { body: CreateOrderSchema, response: { 201: OrderResponseSchema } },
    handler: async (req, reply) => {
      const order = await service.create(req.body);
      return reply.status(201).send(order);
    },
  });

  app.get("/:id", {
    schema: { response: { 200: OrderResponseSchema } },
    handler: async (req) => {
      return service.findById(req.params.id);
    },
  });
}
```

```typescript
// src/modules/orders/orders.schema.ts — Zod (shared frontend/backend)
import { z } from "zod";

export const CreateOrderSchema = z.object({
  productId: z.string().min(1).max(64),
  quantity: z.number().int().min(1).max(999),
  email: z.string().email().optional(),
});

export const OrderResponseSchema = z.object({
  id: z.number(),
  status: z.enum(["PENDING", "CONFIRMED", "SHIPPED"]),
  total: z.number(),
  createdAt: z.string(),
});
```

---

## NestJS Patterns (Enterprise)

```typescript
// orders.controller.ts
@Controller("api/v1/orders")
export class OrdersController {
  constructor(private readonly ordersService: OrdersService) {}

  @Post()
  @HttpCode(201)
  async create(@Body() dto: CreateOrderDto): Promise<OrderResponseDto> {
    return this.ordersService.create(dto);
  }

  @Get(":id")
  async findById(@Param("id", ParseIntPipe) id: number): Promise<OrderResponseDto> {
    return this.ordersService.findById(id);
  }
}
```

```typescript
// orders.module.ts
@Module({
  imports: [PrismaModule],
  controllers: [OrdersController],
  providers: [OrdersService],
  exports: [OrdersService],
})
export class OrdersModule {}
```

**Rules:**
- One module per feature; controllers thin (delegate to service).
- `ValidationPipe` globally: `app.useGlobalPipes(new ValidationPipe({ whitelist: true, forbidNonWhitelisted: true }))`
- Class-validator decorators for DTOs; Zod transforms in services for business validation.
- `@nestjs/testing` + `Test.createTestingModule` for unit tests without full app bootstrap.

---

## Prisma Patterns

```prisma
// prisma/schema.prisma
generator client { provider = "prisma-client-js" }

datasource db {
  provider = "postgresql"
  url      = env("DATABASE_URL")
}

model Order {
  id        Int      @id @default(autoincrement())
  status    Status   @default(PENDING)
  total     Decimal
  items     OrderItem[]
  createdAt DateTime @default(now()) @map("created_at")

  @@map("orders")
}

model OrderItem {
  id       Int    @id @default(autoincrement())
  orderId  Int    @map("order_id")
  order    Order  @relation(fields: [orderId], references: [id])
  product  String
  quantity Int

  @@index([orderId])
  @@map("order_items")
}

enum Status { PENDING CONFIRMED SHIPPED CANCELLED }
```

```typescript
// Query patterns
// 1. N+1 prevention — include relations
const orders = await prisma.order.findMany({
  include: { items: true },
  where: { status: "PENDING" },
});

// 2. Transaction
const [order] = await prisma.$transaction([
  prisma.order.create({ data: { total, items: { create: items } } }),
  prisma.inventory.decrement({ where: { productId }, data: { stock: quantity } }),
]);

// 3. Raw query (complex analytics)
const report = await prisma.$queryRaw<Report[]>`
  SELECT date_trunc('day', created_at) as day, COUNT(*) as total
  FROM orders WHERE created_at > NOW() - INTERVAL '30 days'
  GROUP BY day ORDER BY day
`;
```

**Pitfalls:**
1. **Prisma client singleton.** Create once (`lib/prisma.ts`), attach to Fastify as plugin.
2. **N+1 with `include`.** Always list relations in `include` or `select` — Prisma doesn't auto-include.
3. **Connection pool.** `connection_limit=20` in datasource URL for production.
4. **Migration in production.** Use `prisma migrate deploy` (not `dev`) — safe, auto-retry.

---

## tRPC Patterns

```typescript
// server/trpc/router.ts — end-to-end type safety
import { z } from "zod";
import { publicProcedure, router } from "../trpc";

export const ordersRouter = router({
  create: publicProcedure
    .input(z.object({ productId: z.string(), quantity: z.number().min(1) }))
    .mutation(async ({ input, ctx }) => {
      const order = await ctx.prisma.order.create({ data: { ...input, total: calcTotal(input) } });
      return { id: order.id, status: order.status };
    }),

  list: publicProcedure
    .input(z.object({ status: z.enum(["PENDING", "CONFIRMED"]).optional() }))
    .query(async ({ input, ctx }) => {
      return ctx.prisma.order.findMany({ where: { status: input.status } });
    }),
});
```

**When to use tRPC:** Full-stack TypeScript monorepo where frontend and backend share types. **When NOT to use:** Public APIs consumed by non-TS clients — use REST or GraphQL.

---

## GraphQL (Apollo Server)

```typescript
// schema.graphql
type Order { id: Int!; status: OrderStatus!; total: Float!; items: [OrderItem!]! }
type Query { orders(status: OrderStatus): [Order!]!; order(id: Int!): Order }
type Mutation { createOrder(input: CreateOrderInput!): Order! }

// N+1 prevention: DataLoader
const orderLoader = new DataLoader(async (ids: readonly number[]) => {
  const orders = await prisma.order.findMany({ where: { id: { in: ids } }, include: { items: true } });
  return ids.map(id => orders.find(o => o.id === id));
});
```

---

## Serverless Deployment

```typescript
// Vercel serverless — export named handler
export default async function handler(req: VercelRequest, res: VercelResponse) {
  await app.ready();  // Fastify
  app.server.emit("request", req, res);
}

// Cloudflare Workers — Hono
import { Hono } from "hono";
const app = new Hono();
app.get("/api/v1/orders/:id", async (c) => {
  const order = await db.find(c.req.param("id"));
  return c.json(order);
});
export default app;
```

| Platform | Cold Start | Max Duration | Best For |
|----------|-----------|-------------|----------|
| **Vercel** | ~50ms | 10s (pro: 60s) | Next.js backends |
| **Lambda** | ~200ms | 15min | AWS ecosystem |
| **Cloudflare Workers** | 0ms | 30s | Edge compute, global distribution |

---

## Review Checklist

- [ ] Shared Zod schemas between frontend and backend (monorepo)
- [ ] Prisma client singleton — not instantiated per request
- [ ] Connection pool tuned: `connection_limit` in datasource URL
- [ ] N+1 prevention: `include`/`select` on all relation queries
- [ ] Zod input validation on ALL route handlers
- [ ] Structured logging: `pino` (Fastify default) with correlation ID
- [ ] `helmet` (security headers), `rate-limit`, CORS configured
- [ ] Graceful shutdown: `process.on("SIGTERM", ...)` closing Prisma + HTTP server
- [ ] Tests: Vitest unit + `inject`/`supertest` integration; coverage threshold met
- [ ] `tsc --noEmit` typecheck passing (not just a transpiler)
- [ ] Build: `tsup`/`esbuild` with an ESM `exports` map

## Pitfalls

1. **Blocking the event loop.** `JSON.parse(largeFile)` / `crypto.pbkdf2Sync` → use async variants.
2. **Prisma client per request.** Instantiate once at startup, attach to context — DB connections are pooled.
3. **No input validation.** Express/Fastify without Zod/schema → injection risk.
4. **Unhandled promise rejections.** Node 16+ kills process on unhandledRejection → always `.catch()`.
5. **Memory leaks in serverless.** Global state between invocations persists → don't cache per-request data.
6. **No graceful shutdown.** `process.exit()` on error drops in-flight requests → drain connections.

## Do Not

- Use `any` in production TypeScript — `unknown` and narrow
- Instantiate Prisma client per request
- Skip Zod/validation on route inputs
- Use sync crypto/file operations in request handlers
- Cache mutable data globally in serverless functions

## References

- `references/testing-node.md` — Vitest/Jest, mocking, supertest/inject, testcontainers, fake timers, coverage
- `references/typescript-deep.md` — conditional/mapped/template-literal types, infer, satisfies, narrowing, z.infer
- `references/build-deploy-publish.md` — tsup/esbuild/SWC, ESM/CJS dual package, monorepo, npm publish
- `references/async-runtime.md` — event loop, streams/backpressure, worker threads, error handling, graceful shutdown
