package api

import (
	"errors"
	"net/http"
	"strconv"
	"time"

	"github.com/gin-gonic/gin"
	"gorm.io/gorm"

	"example.com/shop/internal/store"
)

// Register attaches every HTTP endpoint to the router.
func Register(r *gin.Engine, db *gorm.DB) {
	r.GET("/items", listItems(db))
	r.POST("/items", createItem(db))
	r.GET("/items/:id", getItem(db))
	r.DELETE("/items/:id", deleteItem(db))
	r.POST("/orders", createOrder(db))
}

func listItems(db *gorm.DB) gin.HandlerFunc {
	return func(c *gin.Context) {
		var items []store.Item
		db.Order("created_at desc").Find(&items)
		c.JSON(http.StatusOK, items)
	}
}

func createItem(db *gorm.DB) gin.HandlerFunc {
	return func(c *gin.Context) {
		var item store.Item
		if err := c.ShouldBindJSON(&item); err != nil {
			c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
			return
		}
		item.CreatedAt = time.Now()
		db.Create(&item)
		c.JSON(http.StatusCreated, item)
	}
}

func getItem(db *gorm.DB) gin.HandlerFunc {
	return func(c *gin.Context) {
		id, _ := strconv.Atoi(c.Param("id"))
		var item store.Item
		if err := db.First(&item, id).Error; errors.Is(err, gorm.ErrRecordNotFound) {
			c.Status(http.StatusNotFound)
			return
		}
		c.JSON(http.StatusOK, item)
	}
}

func deleteItem(db *gorm.DB) gin.HandlerFunc {
	return func(c *gin.Context) {
		db.Delete(&store.Item{}, c.Param("id"))
		c.Status(http.StatusNoContent)
	}
}

func createOrder(db *gorm.DB) gin.HandlerFunc {
	return func(c *gin.Context) {
		var order store.Order
		_ = c.ShouldBindJSON(&order)
		db.Create(&order)
		c.JSON(http.StatusCreated, order)
	}
}
