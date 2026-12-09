package store

import (
	"time"

	"gorm.io/driver/postgres"
	"gorm.io/gorm"
)

type Item struct {
	ID        uint      `gorm:"primaryKey"`
	Name      string    `gorm:"size:200;not null"`
	PriceCent int       `gorm:"not null"`
	CreatedAt time.Time `gorm:"index"`
}

type Order struct {
	ID     uint   `gorm:"primaryKey"`
	ItemID uint   `gorm:"not null;index"`
	Item   Item   `gorm:"foreignKey:ItemID"`
	Status string `gorm:"size:20;default:pending"`
}

// Open connects to PostgreSQL and creates missing tables.
func Open(dsn string) *gorm.DB {
	db, err := gorm.Open(postgres.Open(dsn), &gorm.Config{})
	if err != nil {
		panic(err)
	}
	_ = db.AutoMigrate(&Item{}, &Order{})
	return db
}
