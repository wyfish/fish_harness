# OpenTelemetry Integration Example

## Python (FastAPI)

```python
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

# Setup
provider = TracerProvider()
processor = BatchSpanProcessor(OTLPSpanExporter(endpoint="http://otel-collector:4317"))
provider.add_span_processor(processor)
trace.set_tracer_provider(provider)

# Auto-instrument FastAPI
FastAPIInstrumentor.instrument_app(app)

# Manual tracing
tracer = trace.get_tracer(__name__)
with tracer.start_as_current_span("process_order") as span:
    span.set_attribute("order_id", order_id)
    span.set_attribute("payment_method", payment_method)
    # ... business logic
```

## Node.js (Express)

```typescript
import { NodeTracerProvider } from '@opentelemetry/sdk-trace-node';
import { OTLPTraceExporter } from '@opentelemetry/exporter-trace-otlp-grpc';
import { ExpressInstrumentation } from '@opentelemetry/instrumentation-express';
import { registerInstrumentations } from '@opentelemetry/instrumentation';

const provider = new NodeTracerProvider();
const exporter = new OTLPTraceExporter({ url: 'http://otel-collector:4317' });
provider.addSpanProcessor(new BatchSpanProcessor(exporter));
provider.register();

registerInstrumentations({
    instrumentations: [new ExpressInstrumentation()],
});
```

## Trace Context Propagation

### HTTP Headers (W3C Trace-Context)
```
traceparent: 00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01
tracestate: vendor=some-data
```

### Python: Automatic propagation
```python
from opentelemetry.propagate import set_global_textmap
from opentelemetry.propagators.cloud_trace_propagator import CloudTraceFormatPropagator
set_global_textmap(CloudTraceFormatPropagator())
```

### Correlation ID in Logs
```python
import logging
from opentelemetry import trace

class TraceIdFilter(logging.Filter):
    def filter(self, record):
        span = trace.get_current_span()
        ctx = span.get_span_context() if span else None
        record.trace_id = format(ctx.trace_id, '032x') if ctx and ctx.trace_id else '00000000000000000000000000000000'
        return True

logging.getLogger().addFilter(TraceIdFilter())
# Then use %(trace_id)s in your log formatter
```

## Health Check Patterns

```python
# Liveness — is the process alive?
@app.get("/health")
async def health():
    return {"status": "ok"}

# Readiness — can we serve traffic?
@app.get("/ready")
async def ready():
    db_ok = check_db_connection()
    cache_ok = check_cache()
    if not all([db_ok, cache_ok]):
        raise HTTPException(status_code=503, detail="not ready")
    return {"status": "ready", "checks": {"db": db_ok, "cache": cache_ok}}
```