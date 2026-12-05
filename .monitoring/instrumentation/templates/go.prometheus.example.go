// Example net/http instrumentation using official prometheus/client_golang.
// go get github.com/prometheus/client_golang/prometheus
package main

import (
	"net/http"
	"strconv"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/collectors"
	"github.com/prometheus/client_golang/prometheus/promhttp"
)

type statusRecorder struct {
	http.ResponseWriter
	status int
}

func (r *statusRecorder) WriteHeader(code int) {
	r.status = code
	r.ResponseWriter.WriteHeader(code)
}

func main() {
	registry := prometheus.NewRegistry()
	registry.MustRegister(
		collectors.NewGoCollector(),
		collectors.NewProcessCollector(collectors.ProcessCollectorOpts{}),
	)
	requests := prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "app_http_requests_total", Help: "HTTP requests",
	}, []string{"method", "route", "status_code"})
	errors := prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "app_http_errors_total", Help: "HTTP 5xx errors",
	}, []string{"method", "route", "status_code"})
	duration := prometheus.NewHistogramVec(prometheus.HistogramOpts{
		Name: "app_http_request_duration_seconds", Help: "HTTP request duration in seconds",
		Buckets: []float64{0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0},
	}, []string{"method", "route"})
	registry.MustRegister(requests, errors, duration)

	instrument := func(route string, next http.HandlerFunc) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			start := time.Now()
			rec := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
			next(rec, r)
			code := strconv.Itoa(rec.status)
			requests.WithLabelValues(r.Method, route, code).Inc()
			if rec.status >= 500 {
				errors.WithLabelValues(r.Method, route, code).Inc()
			}
			duration.WithLabelValues(r.Method, route).Observe(time.Since(start).Seconds())
		}
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/api/health", instrument("/api/health", func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"status":"ok"}`))
	}))
	mux.Handle("/metrics", promhttp.HandlerFor(registry, promhttp.HandlerOpts{}))
	_ = http.ListenAndServe(":8080", mux)
}
