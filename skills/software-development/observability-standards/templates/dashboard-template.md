# Grafana Dashboard — Service Overview Template

Copy this JSON to Grafana → Dashboards → Import. Replace `<service-name>` and
datasource UIDs with your actual values.

```json
{
  "dashboard": {
    "title": "<service-name> — Service Overview",
    "tags": ["auto-generated", "observability-standards", "<service-name>"],
    "timezone": "browser",
    "refresh": "30s",
    "panels": [
      {
        "id": 1,
        "title": "Request Rate",
        "type": "graph",
        "gridPos": {"x": 0, "y": 0, "w": 12, "h": 8},
        "targets": [
          {
            "expr": "sum(rate(http_requests_total{service=\"<service-name>\"}[5m])) by (status)",
            "legendFormat": "{{status}}"
          }
        ],
        "yaxes": [{"format": "reqps"}],
        "description": "HTTP request rate by status code (5-minute rate)"
      },
      {
        "id": 2,
        "title": "Error Rate (5xx)",
        "type": "graph",
        "gridPos": {"x": 12, "y": 0, "w": 12, "h": 8},
        "targets": [
          {
            "expr": "sum(rate(http_requests_total{service=\"<service-name>\",status=~\"5..\"}[5m])) / sum(rate(http_requests_total{service=\"<service-name>\"}[5m])) * 100",
            "legendFormat": "Error Rate %"
          }
        ],
        "yaxes": [{"format": "percent", "max": 5}],
        "thresholds": [{"value": 1, "color": "red"}],
        "description": "Percentage of 5xx responses. Alert: >1% for 5 minutes."
      },
      {
        "id": 3,
        "title": "Latency (p50, p95, p99)",
        "type": "graph",
        "gridPos": {"x": 0, "y": 8, "w": 12, "h": 8},
        "targets": [
          {
            "expr": "histogram_quantile(0.50, sum(rate(http_request_duration_seconds_bucket{service=\"<service-name>\"}[5m])) by (le))",
            "legendFormat": "p50"
          },
          {
            "expr": "histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket{service=\"<service-name>\"}[5m])) by (le))",
            "legendFormat": "p95"
          },
          {
            "expr": "histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket{service=\"<service-name>\"}[5m])) by (le))",
            "legendFormat": "p99"
          }
        ],
        "yaxes": [{"format": "s"}],
        "description": "Request latency percentiles. Alert: p95 > 2x baseline for 10 minutes."
      },
      {
        "id": 4,
        "title": "Availability (SLO: 99.9%)",
        "type": "stat",
        "gridPos": {"x": 12, "y": 8, "w": 6, "h": 4},
        "targets": [
          {
            "expr": "sum(rate(http_requests_total{service=\"<service-name>\",status=~\"2..|3..|404\"}[28d])) / sum(rate(http_requests_total{service=\"<service-name>\"}[28d])) * 100"
          }
        ],
        "thresholds": [
          {"value": 99.9, "color": "green"},
          {"value": 99.0, "color": "orange"},
          {"value": 0, "color": "red"}
        ],
        "description": "28-day rolling availability. Target: 99.9%"
      },
      {
        "id": 5,
        "title": "Error Budget Remaining",
        "type": "stat",
        "gridPos": {"x": 18, "y": 8, "w": 6, "h": 4},
        "targets": [
          {
            "expr": "100 - (sum(rate(http_requests_total{service=\"<service-name>\",status=~\"5..\"}[28d])) / sum(rate(http_requests_total{service=\"<service-name>\"}[28d])) * 100 / 0.1 * 100)"
          }
        ],
        "thresholds": [
          {"value": 100, "color": "green"},
          {"value": 50, "color": "orange"},
          {"value": 0, "color": "red"}
        ],
        "description": "Error budget remaining (%). Target is 0.1% error budget."
      },
      {
        "id": 6,
        "title": "Resource Utilization",
        "type": "graph",
        "gridPos": {"x": 0, "y": 16, "w": 8, "h": 6},
        "targets": [
          {
            "expr": "process_cpu_seconds_total{service=\"<service-name>\"}",
            "legendFormat": "CPU"
          },
          {
            "expr": "process_resident_memory_bytes{service=\"<service-name>\"}",
            "legendFormat": "Memory"
          }
        ],
        "description": "CPU and memory usage. Alert: memory >80% for 10 minutes."
      },
      {
        "id": 7,
        "title": "DB Connection Pool",
        "type": "graph",
        "gridPos": {"x": 8, "y": 16, "w": 8, "h": 6},
        "targets": [
          {
            "expr": "db_connections_used{service=\"<service-name>\"}",
            "legendFormat": "Used"
          },
          {
            "expr": "db_connections_max{service=\"<service-name>\"}",
            "legendFormat": "Max"
          }
        ],
        "description": "Database connection pool saturation."
      },
      {
        "id": 8,
        "title": "Business Metrics",
        "type": "graph",
        "gridPos": {"x": 16, "y": 16, "w": 8, "h": 6},
        "targets": [
          {
            "expr": "sum(rate(orders_created_total{service=\"<service-name>\"}[5m]))",
            "legendFormat": "Orders/min"
          }
        ],
        "description": "Key business metrics. Customize per service."
      },
      {
        "id": 9,
        "title": "Active Alerts",
        "type": "table",
        "gridPos": {"x": 0, "y": 22, "w": 24, "h": 6},
        "targets": [
          {
            "expr": "ALERTS{alertstate=\"firing\",service=\"<service-name>\"}"
          }
        ],
        "description": "Currently firing alerts for this service."
      }
    ]
  }
}
```

## Datadog Dashboard Template (alternative)

For Datadog users, replace the above with this equivalent:

```json
{
  "title": "<service-name> — Service Overview",
  "description": "Auto-generated from observability-standards template",
  "widgets": [
    {
      "definition": {
        "type": "timeseries",
        "title": "Request Rate",
        "requests": [
          {
            "q": "sum:http.requests.total{service:<service-name>} by {status}.as_rate()",
            "display_type": "line"
          }
        ]
      }
    },
    {
      "definition": {
        "type": "timeseries",
        "title": "Error Rate (5xx)",
        "requests": [
          {
            "q": "(sum:http.requests.total{service:<service-name>,status:5*}.as_rate() / sum:http.requests.total{service:<service-name>}.as_rate()) * 100"
          }
        ]
      }
    },
    {
      "definition": {
        "type": "timeseries",
        "title": "Latency (p95)",
        "requests": [
          {
            "q": "p95:trace.http.request.duration{service:<service-name>}"
          }
        ]
      }
    },
    {
      "definition": {
        "type": "query_value",
        "title": "Availability SLO",
        "requests": [
          {
            "q": "(sum:http.requests.total{service:<service-name>,!(status:5*)}.as_count() / sum:http.requests.total{service:<service-name>}.as_count()) * 100"
          }
        ],
        "autoscale": false,
        "custom_links": []
      }
    }
  ]
}
```
