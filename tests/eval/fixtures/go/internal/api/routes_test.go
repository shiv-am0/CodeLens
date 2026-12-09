package api

import (
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/gin-gonic/gin"
)

// A throwaway router: these widget routes exist only in this test.
func TestFakeRouter(t *testing.T) {
	r := gin.New()
	r.GET("/widgets", func(c *gin.Context) { c.String(http.StatusOK, "ok") })
	r.POST("/widgets", func(c *gin.Context) { c.Status(http.StatusCreated) })
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/widgets", nil))
	if w.Code != http.StatusOK {
		t.Fatalf("got %d", w.Code)
	}
}
