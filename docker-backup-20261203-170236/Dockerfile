# syntax=docker/dockerfile:1

FROM golang:1.27-alpine AS builder

WORKDIR /src

COPY go.mod ./

RUN go mod download

COPY main.go ./
COPY static ./static

RUN mkdir -p /out && \
    CGO_ENABLED=0 GOOS=linux go build \
    -trimpath \
    -ldflags="-s -w" \
    -o /out/url-shortener .

FROM alpine:3.23 AS runtime

RUN apk add --no-cache ca-certificates wget \
    && addgroup -S app \
    && adduser -S -D -H -u 10001 -G app app

WORKDIR /app

COPY --from=builder --chown=10001:10001 /out/url-shortener /app/url-shortener
COPY --chown=10001:10001 static /app/static

ENV HOST=0.0.0.0
ENV PORT=5002

EXPOSE 5002

USER 10001:10001

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:5002/ || exit 1

ENTRYPOINT ["/app/url-shortener"]
