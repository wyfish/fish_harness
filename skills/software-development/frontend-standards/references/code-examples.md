# Frontend Code Examples

Load this file on-demand for complete code samples. The SKILL.md keeps only decision tables, rules, and checklists.

## Server vs Client (RSC)

```tsx
// 'use client' — runs in browser: interactivity, state, effects, browser APIs
'use client'
function AddToCart({ productId }: { productId: string }) {
  const [loading, setLoading] = useState(false);
  return <button onClick={() => addToCart(productId)}>Add to Cart</button>;
}

// No directive — runs on server: data fetching, DB queries, secrets
async function ProductPage({ params }: { params: { id: string } }) {
  const product = await db.product.findUnique({ where: { id: params.id } });
  return <ProductDetail product={product} />;
}
```

## API Layer

### REST with React Query

```tsx
// Query (read) — auto-cached, auto-refetched, stale management
const { data, isLoading, error } = useQuery({
  queryKey: ['orders', filters],
  queryFn: () => fetch(`/api/orders?${params}`).then(r => r.json()),
  staleTime: 5 * 60 * 1000,  // 5 min before refetch
});

// Mutation (write) — optimistic update + rollback
const mutation = useMutation({
  mutationFn: (order) => fetch('/api/orders', { method: 'POST', body: JSON.stringify(order) }),
  onMutate: async (newOrder) => {
    await queryClient.cancelQueries({ queryKey: ['orders'] });
    const previous = queryClient.getQueryData(['orders']);
    queryClient.setQueryData(['orders'], old => [...old, newOrder]);  // optimistic
    return { previous };  // rollback context
  },
  onError: (err, newOrder, context) => {
    queryClient.setQueryData(['orders'], context.previous);  // rollback
  },
});
```

### tRPC (end-to-end typesafe)

```tsx
// Backend
const appRouter = router({
  order: router({
    list: publicProcedure.input(z.object({ status: z.string() })).query(({ input }) => {
      return db.order.findMany({ where: { status: input.status } });
    }),
    create: publicProcedure.input(createOrderSchema).mutation(({ input }) => {
      return db.order.create({ data: input });
    }),
  }),
});

// Frontend — fully typed, no code generation
const { data } = trpc.order.list.useQuery({ status: 'pending' });
const mutation = trpc.order.create.useMutation();
```

### GraphQL with Apollo

```tsx
const { data, loading } = useQuery(GET_ORDERS, { variables: { status: 'pending' } });
const [createOrder] = useMutation(CREATE_ORDER, {
  update(cache, { data }) {
    cache.modify({ fields: { orders(existing = []) { return [...existing, data.createOrder]; } } });
  },
});
```

## Build Tooling

### Vite Config Essentials

```ts
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ['react', 'react-dom'],
          ui: ['@headlessui/react', '@heroicons/react'],
        },
      },
    },
    chunkSizeWarningLimit: 500,  // KB
  },
});
```

## Testing

### Component Test

```tsx
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

test('adds item to cart on click', async () => {
  render(<ProductCard product={mockProduct} />);
  await userEvent.click(screen.getByRole('button', { name: /add to cart/i }));
  expect(screen.getByText(/added/i)).toBeVisible();
});
```

### Integration Test with MSW (Mock Service Worker)

```tsx
import { http, HttpResponse } from 'msw';

const handlers = [
  http.get('/api/products', () => HttpResponse.json([mockProduct])),
];

test('renders product list from API', async () => {
  render(<ProductList />);
  expect(await screen.findByText('Widget')).toBeVisible();
});
```

### E2E Smoke

```tsx
test('user can complete checkout', async ({ page }) => {
  await page.goto('/products');
  await page.getByRole('button', { name: 'Add to cart' }).first().click();
  await page.getByRole('link', { name: 'Cart' }).click();
  await page.getByRole('button', { name: 'Checkout' }).click();
  await expect(page.getByText('Order confirmed')).toBeVisible();
});
```

## CSS Design Tokens

```css
:root {
  --spacing-xs: 4px;  --spacing-sm: 8px;  --spacing-md: 16px;  --spacing-lg: 24px;
  --color-primary: #2563eb;  --color-text: #1f2937;  --color-border: #e5e7eb;
  --font-sm: 0.875rem;  --font-base: 1rem;  --font-lg: 1.25rem;
  --radius-sm: 4px;  --radius-md: 8px;
}
```

## Accessibility (Minimum per Component)

```tsx
<img src="chart.png" alt="Monthly revenue: $12K" />
<button aria-label="Submit order">Place Order</button>
<label htmlFor="email">Email</label>
<input id="email" aria-describedby="email-hint" aria-invalid="true" aria-errormessage="email-error" />
<div aria-live="polite">{statusMessage}</div>
<a href="#main" className="sr-only focus:not-sr-only">Skip to content</a>
```

## Performance CI Check

```yaml
- run: npm run build
- run: npx bundlesize
- run: npx lhci autorun --upload.target=temporary-public-storage
```

## Error Handling

### Error Boundary (React)

```tsx
class OrderErrorBoundary extends React.Component {
  state = { error: null };
  static getDerivedStateFromError(error) { return { error }; }
  render() {
    if (this.state.error) return <OrderErrorFallback error={this.state.error} onRetry={() => this.setState({ error: null })} />;
    return this.props.children;
  }
}
```

### Graceful API Error UI

```tsx
const { data, isLoading, error } = useQuery({...});

if (isLoading) return <Skeleton />;
if (error) return <ErrorCard message={error.message} onRetry={() => refetch()} />;
if (!data?.length) return <EmptyState message="No orders yet" action={<CreateOrderButton />} />;
return <OrderList orders={data} />;
```

## Security: Content Security Policy (CSP)

```html
<meta http-equiv="Content-Security-Policy"
  content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' https:; connect-src 'self' https://api.example.com;" />
```

## Tailwind CSS

```css
/* Utility-first -- no custom CSS files per component */
<button className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700
  disabled:opacity-50 disabled:cursor-not-allowed transition-colors">
  Submit
</button>
```

## TypeScript Strict

```json
// tsconfig.json
{
  "compilerOptions": {
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "exactOptionalPropertyTypes": true,
    "noFallthroughCasesInSwitch": true,
    "forceConsistentCasingInFileNames": true,
    "isolatedModules": true
  }
}
```

## Auth (NextAuth / Clerk)

```tsx
// NextAuth -- middleware protection
export { auth as middleware } from "@/auth";
export const config = { matcher: ["/dashboard/:path*", "/api/protected/:path*"] };

// Server component -- get session
import { auth } from "@/auth";
export default async function Dashboard() {
  const session = await auth();
  if (!session) redirect("/login");
  return <DashboardContent user={session.user} />;
}
```

## Form Patterns (React Hook Form with Zod)

```tsx
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

const schema = z.object({
  email: z.string().email(),
  quantity: z.number().int().min(1).max(999),
});

type FormData = z.infer<typeof schema>;

function OrderForm() {
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<FormData>({
    resolver: zodResolver(schema),
  });

  return (
    <form onSubmit={handleSubmit(onSubmit)}>
      <input {...register("email")} aria-invalid={!!errors.email} />
      {errors.email && <span role="alert">{errors.email.message}</span>}
      <button type="submit" disabled={isSubmitting}>Submit</button>
    </form>
  );
}
```

## Storybook / Component Library

```tsx
// Button.stories.tsx
import type { Meta, StoryObj } from "@storybook/react";
import { Button } from "./Button";

const meta: Meta<typeof Button> = {
  component: Button,
  args: { children: "Click me", variant: "primary", size: "md" },
  argTypes: { onClick: { action: "clicked" } },
};
export default meta;

export const Primary: StoryObj = {};
export const Disabled: StoryObj = { args: { disabled: true } };
export const Small: StoryObj = { args: { size: "sm" } };
```

## Monorepo (Turborepo)

```json
// turbo.json
{ "pipeline": { "build": { "dependsOn": ["^build"] },
                "test": { "dependsOn": ["build"] },
                "lint": {},
                "dev": { "cache": false } } }
```
