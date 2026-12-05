package main

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"log"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/redis/go-redis/v9"
)

var (
	rdb *redis.Client
	ctx = context.Background()
)

type ShortenRequest struct {
	URL        string `json:"url" binding:"required"`
	CustomCode string `json:"custom_code"`
}

type LinkInfo struct {
	Code      string `json:"code"`
	URL       string `json:"url"`
	Clicks    int64  `json:"clicks"`
	CreatedAt string `json:"created_at"`
}

func generateCode() string {
	bytes := make([]byte, 3)
	rand.Read(bytes)
	return hex.EncodeToString(bytes)
}

func main() {
	redisAddr := os.Getenv("REDIS_ADDR")
	if redisAddr == "" {
		redisAddr = "redis:6379"
	}

	rdb = redis.NewClient(&redis.Options{
                Addr: redisAddr,
                Password: os.Getenv("REDIS_PASSWORD"),
        })

        pingCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
        defer cancel()

        if err := rdb.Ping(pingCtx).Err(); err != nil {
                log.Fatalf("Redis connection failed at %s: %v", redisAddr, err)
        }

        gin.SetMode(gin.ReleaseMode)
	r := gin.Default()
        r.GET("/healthz", func(c *gin.Context) {
                healthCtx, cancel := context.WithTimeout(c.Request.Context(), 2*time.Second)
                defer cancel()

                if err := rdb.Ping(healthCtx).Err(); err != nil {
                        c.JSON(http.StatusServiceUnavailable, gin.H{
                                "status": "unhealthy",
                                "redis": "disconnected",
                        })
                        return
                }

                c.JSON(http.StatusOK, gin.H{
                        "status": "healthy",
                        "redis": "connected",
                })
        })

	r.Static("/static", "./static")
	r.StaticFile("/", "./static/index.html")

	// API to create short link
	r.POST("/api/shorten", func(c *gin.Context) {
		var req ShortenRequest
		if err := c.ShouldBindJSON(&req); err != nil {
			c.JSON(http.StatusBadRequest, gin.H{"error": "Invalid URL"})
			return
		}

		targetURL := strings.TrimSpace(req.URL)
		if !strings.HasPrefix(targetURL, "http://") && !strings.HasPrefix(targetURL, "https://") {
			targetURL = "https://" + targetURL
		}

		code := strings.TrimSpace(req.CustomCode)
		if code == "" {
			code = generateCode()
		}

		// Check if code exists
		exists, _ := rdb.Exists(ctx, "url:"+code).Result()
		if exists > 0 && req.CustomCode != "" {
			c.JSON(http.StatusConflict, gin.H{"error": "Custom code already in use"})
			return
		}

		now := time.Now().Format("2006-01-02 15:04:05")
		pipe := rdb.Pipeline()
		pipe.HSet(ctx, "url:"+code, map[string]interface{}{
			"url":        targetURL,
			"clicks":     0,
			"created_at": now,
		})
		pipe.SAdd(ctx, "all_codes", code)
		_, err := pipe.Exec(ctx)
		if err != nil {
			c.JSON(http.StatusInternalServerError, gin.H{"error": "Failed to store URL"})
			return
		}

		c.JSON(http.StatusCreated, gin.H{
			"code":       code,
			"url":        targetURL,
			"clicks":     0,
			"created_at": now,
		})
	})

	// API to list all short links
	r.GET("/api/links", func(c *gin.Context) {
		codes, err := rdb.SMembers(ctx, "all_codes").Result()
		if err != nil {
			c.JSON(http.StatusOK, []LinkInfo{})
			return
		}

		var links []LinkInfo
		for _, code := range codes {
			data, err := rdb.HGetAll(ctx, "url:"+code).Result()
			if err == nil && len(data) > 0 {
				clicks, _ := strconv.ParseInt(data["clicks"], 10, 64)
				links = append(links, LinkInfo{
					Code:      code,
					URL:       data["url"],
					Clicks:    clicks,
					CreatedAt: data["created_at"],
				})
			}
		}

		c.JSON(http.StatusOK, links)
	})

	// Redirect handler
	r.GET("/r/:code", func(c *gin.Context) {
		code := c.Param("code")
		targetURL, err := rdb.HGet(ctx, "url:"+code, "url").Result()
		if err != nil || targetURL == "" {
			c.String(http.StatusNotFound, "Short link not found or expired")
			return
		}

		// Increment clicks
		rdb.HIncrBy(ctx, "url:"+code, "clicks", 1)
		c.Redirect(http.StatusMovedPermanently, targetURL)
	})

	port := os.Getenv("PORT")
	if port == "" {
		port = "8003"
	}
	if err := if err := r.Run(":" + port); err != nil { log.Fatalf("HTTP server failed: %v", err) }; err != nil { log.Fatalf("HTTP server failed: %v", err) }
}
