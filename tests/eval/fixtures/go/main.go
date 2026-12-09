package main

import (
	"log"
	"os"

	"github.com/gin-gonic/gin"

	"example.com/shop/internal/api"
	"example.com/shop/internal/store"
)

func main() {
	db := store.Open(os.Getenv("DATABASE_URL"))
	router := gin.Default()
	api.Register(router, db)
	log.Fatal(router.Run(":8080"))
}
