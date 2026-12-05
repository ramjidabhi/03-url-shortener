package main

import (
"strconv"
"time"

"github.com/gin-gonic/gin"
"github.com/prometheus/client_golang/prometheus"
"github.com/prometheus/client_golang/prometheus/promhttp"
)

var (
appHTTPRequestsTotal = prometheus.NewCounterVec(
prometheus.CounterOpts{
Name: "app_http_requests_total",
Help: "Total number of HTTP requests",
},
[]string{"method", "route", "status_code"},
)

appHTTPRequestDuration = prometheus.NewHistogramVec(
prometheus.HistogramOpts{
Name:    "app_http_request_duration_seconds",
Help:    "HTTP request latency in seconds",
Buckets: prometheus.DefBuckets,
},
[]string{"method", "route", "status_code"},
)
)

func init() {
prometheus.MustRegister(appHTTPRequestsTotal, appHTTPRequestDuration)
}

func registerMetrics(r *gin.Engine) {
r.Use(func(c *gin.Context) {
start := time.Now()
c.Next()
route := c.FullPath()
if route == "" {
route = c.Request.URL.Path
}
if route == "/metrics" {
return
}
statusCode := strconv.Itoa(c.Writer.Status())
appHTTPRequestsTotal.WithLabelValues(c.Request.Method, route, statusCode).Inc()
appHTTPRequestDuration.WithLabelValues(c.Request.Method, route, statusCode).Observe(time.Since(start).Seconds())
})
r.GET("/metrics", gin.WrapH(promhttp.Handler()))
}