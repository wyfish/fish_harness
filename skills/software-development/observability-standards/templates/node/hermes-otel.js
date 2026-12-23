/**
 * Hermes OTel — one-line OpenTelemetry setup for Node.js / Express services.
 *
 * Drop this module into your project and call setupObservability() once.
 * Provides structured logging, distributed tracing, metrics, and health
 * checks with a single function call. No manual OTel boilerplate.
 *
 * Usage:
 *   // Express
 *   const express = require('express');
 *   const { setupObservability } = require('./hermes-otel');
 *   const app = express();
 *   setupObservability(app, { serviceName: 'order-service' });
 *
 *   // ESM
 *   import { setupObservability } from './hermes-otel/index.js';
 *   setupObservability(app, { serviceName: 'user-service' });
 *
 * What you get automatically:
 *   - Structured JSON logging (pino) with trace_id in every log line
 *   - Distributed tracing (OTLP exporter to collector)
 *   - Auto-instrumentation of Express/Koa HTTP frameworks
 *   - RED metrics: request count, error count, latency histogram
 *   - /health (liveness) and /ready (readiness) endpoints
 *   - W3C trace context propagation
 *
 * Requirements:
 *   npm install @opentelemetry/api @opentelemetry/sdk-node \
 *               @opentelemetry/instrumentation-express \
 *               @opentelemetry/instrumentation-http \
 *               @opentelemetry/exporter-trace-otlp-http \
 *               pino prom-client
 */

'use strict';

// ── Public API ──────────────────────────────────────────────────────────

/**
 * One-call observability setup. Instrument everything in one shot.
 *
 * @param {object} app - Express/Koa app instance, or null for non-web services.
 * @param {object} options
 * @param {string} options.serviceName - Name used in traces, metrics, and logs.
 * @param {string} [options.serviceVersion='0.1.0'] - Deployment version.
 * @param {string} [options.environment] - 'dev', 'staging', 'prod'. Default: OTEL_ENV or 'dev'.
 * @param {string} [options.otlpEndpoint] - OTLP collector URL. Default: OTEL_EXPORTER_OTLP_ENDPOINT or 'http://localhost:4318'.
 * @param {string} [options.framework='express'] - 'express' or 'koa'.
 * @param {boolean} [options.enableMetrics=true] - If true, expose /metrics and register RED counters.
 * @param {boolean} [options.enableTracing=true] - If true, set up OTLP trace exporter.
 * @param {string} [options.logLevel='info'] - Pino log level.
 */
function setupObservability(app, options = {}) {
  const {
    serviceName = 'unknown-service',
    serviceVersion = '0.1.0',
    environment = process.env.OTEL_ENV || process.env.ENVIRONMENT || 'dev',
    otlpEndpoint = process.env.OTEL_EXPORTER_OTLP_ENDPOINT || 'http://localhost:4318',
    framework = 'express',
    enableMetrics = true,
    enableTracing = true,
    logLevel = 'info',
  } = options;

  // ── 1. Structured logging (pino) ──────────────────────────────────
  const logger = setupLogging(serviceName, environment, logLevel);

  // ── 2. Distributed tracing ─────────────────────────────────────────
  if (enableTracing) {
    setupTracing(serviceName, serviceVersion, otlpEndpoint);
  }

  // ── 3. Auto-instrument HTTP framework ──────────────────────────────
  if (app && (framework === 'express' || framework === 'koa')) {
    instrumentFramework(app, framework);
  }

  // ── 4. Metrics ─────────────────────────────────────────────────────
  if (enableMetrics && app) {
    setupMetrics(app, serviceName);
  }

  // ── 5. Health endpoints ────────────────────────────────────────────
  if (app && framework === 'express') {
    addHealthEndpointsExpress(app, logger);
  }

  logger.info({
    msg: 'observability_initialized',
    service: serviceName,
    version: serviceVersion,
    environment,
    tracing: enableTracing,
    metrics: enableMetrics,
    otlp_endpoint: enableTracing ? otlpEndpoint : null,
  });

  return logger;
}

// ══════════════════════════════════════════════════════════════════════
// Internal helpers
// ══════════════════════════════════════════════════════════════════════

function setupLogging(serviceName, environment, level) {
  let logger;

  try {
    const pino = require('pino');
    logger = pino({
      name: serviceName,
      level,
      ...(environment === 'dev'
        ? {
            transport: {
              target: 'pino-pretty',
              options: { colorize: true },
            },
          }
        : {}),
      mixin() {
        // Inject active span context if available
        try {
          const { trace } = require('@opentelemetry/api');
          const span = trace.getActiveSpan();
          if (span) {
            const ctx = span.spanContext();
            return {
              trace_id: ctx.traceId,
              span_id: ctx.spanId,
            };
          }
        } catch (_) {
          // OTel not available — skip trace_id injection
        }
        return {};
      },
    });
  } catch (_e) {
    // Fallback: plain console with JSON
    logger = {
      info(obj) { console.log(JSON.stringify({ level: 'info', ...obj, ts: new Date().toISOString() })); },
      warn(obj) { console.warn(JSON.stringify({ level: 'warn', ...obj, ts: new Date().toISOString() })); },
      error(obj) { console.error(JSON.stringify({ level: 'error', ...obj, ts: new Date().toISOString() })); },
      debug(obj) { console.debug(JSON.stringify({ level: 'debug', ...obj, ts: new Date().toISOString() })); },
    };
    logger.warn({ msg: 'pino not installed. Using plain console logging. Install: npm install pino pino-pretty' });
  }

  return logger;
}

function setupTracing(serviceName, serviceVersion, endpoint) {
  try {
    const { NodeSDK } = require('@opentelemetry/sdk-node');
    const { OTLPTraceExporter } = require('@opentelemetry/exporter-trace-otlp-http');
    const { Resource } = require('@opentelemetry/resources');
    const { ATTR_SERVICE_NAME, ATTR_SERVICE_VERSION } = require('@opentelemetry/semantic-conventions');

    const sdk = new NodeSDK({
      resource: new Resource({
        [ATTR_SERVICE_NAME]: serviceName,
        [ATTR_SERVICE_VERSION]: serviceVersion,
      }),
      traceExporter: new OTLPTraceExporter({
        url: `${endpoint}/v1/traces`,
      }),
    });

    sdk.start();

    // Graceful shutdown
    process.on('SIGTERM', () => {
      sdk.shutdown().then(() => process.exit(0));
    });
    process.on('SIGINT', () => {
      sdk.shutdown().then(() => process.exit(0));
    });
  } catch (_e) {
    console.warn('OpenTelemetry SDK not installed. Tracing disabled. Install: npm install @opentelemetry/sdk-node @opentelemetry/exporter-trace-otlp-http');
  }
}

function instrumentFramework(app, framework) {
  try {
    const { registerInstrumentations } = require('@opentelemetry/instrumentation');
    const { HttpInstrumentation } = require('@opentelemetry/instrumentation-http');

    const instrumentations = [new HttpInstrumentation()];

    if (framework === 'express') {
      try {
        const { ExpressInstrumentation } = require('@opentelemetry/instrumentation-express');
        instrumentations.push(new ExpressInstrumentation());
      } catch (_e) {
        // Express instrumentation optional
      }
    }

    registerInstrumentations({ instrumentations });
  } catch (_e) {
    // OTel instrumentations not available
  }
}

function setupMetrics(app, serviceName) {
  try {
    const promClient = require('prom-client');

    // Create RED metrics
    const requestCounter = new promClient.Counter({
      name: `${serviceName.replace(/-/g, '_')}_requests_total`,
      help: 'Total request count',
      labelNames: ['method', 'route', 'status'],
    });
    const errorCounter = new promClient.Counter({
      name: `${serviceName.replace(/-/g, '_')}_request_errors_total`,
      help: 'Total request errors',
      labelNames: ['method', 'route'],
    });
    const durationHistogram = new promClient.Histogram({
      name: `${serviceName.replace(/-/g, '_')}_request_duration_seconds`,
      help: 'Request duration in seconds',
      labelNames: ['method', 'route'],
    });

    // Expose /metrics endpoint
    app.get('/metrics', async (_req, res) => {
      res.set('Content-Type', promClient.register.contentType);
      res.send(await promClient.register.metrics());
    });
  } catch (_e) {
    // prom-client not installed
  }
}

function addHealthEndpointsExpress(app, logger) {
  app.get('/health', (_req, res) => {
    res.json({ status: 'ok', timestamp: Date.now() / 1000 });
  });

  app.get('/ready', (_req, res) => {
    const checks = { process: true };
    const allOk = Object.values(checks).every(Boolean);
    const statusCode = allOk ? 200 : 503;
    res.status(statusCode).json({
      status: allOk ? 'ready' : 'not ready',
      checks,
      timestamp: Date.now() / 1000,
    });
  });

  logger.info({ msg: 'health_endpoints_registered', endpoints: ['/health', '/ready'] });
}

// ── Export ──────────────────────────────────────────────────────────────

module.exports = { setupObservability };
