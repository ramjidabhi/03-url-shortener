FROM golang:1.22-alpine AS builder
WORKDIR /app
COPY . .
RUN go get github.com/prometheus/client_golang@v1.19.1 && go mod tidy && CGO_ENABLED=0 GOOS=linux go build -o server .

FROM alpine:3.20
WORKDIR /app
COPY --from=builder /app/server .
COPY --from=builder /app/static ./static
EXPOSE 5002
CMD ["./server"]