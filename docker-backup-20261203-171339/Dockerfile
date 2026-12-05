# syntax=docker/dockerfile:1

FROM golang:1.27-alpine AS builder

WORKDIR /src

COPY go.mod go.sum ./

RUN go mod download && go mod verify

COPY . .

RUN CGO_ENABLED=0 GOOS=linux go build \
    -mod=readonly \
    -trimpath \
    -ldflags="-s -w" \
    -o /out/url-shortener .

FROM alpine:3.23 AS runtime

RUN apk add --no-cache ca-certificates wget \
    && addgroup -S app \
    && adduser -S -D -H -u 10001 -G app app

WORKDIR /app

COPY --from=builder --chown=10001:10001 /out/url-shortener ./url-shortener
COPY --from=builder --chown=10001:10001 /src/static ./static

ENV PORT=5002
ENV REDIS_ADDR=db_redis:6379

EXPOSE 5002

USER 10001:10001

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:5002/healthz || exit 1

ENTRYPOINT ["/app/url-shortener"]
