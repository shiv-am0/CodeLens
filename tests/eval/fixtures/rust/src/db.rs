use serde::Serialize;
use sqlx::postgres::PgPoolOptions;
use sqlx::PgPool;

#[derive(Serialize, sqlx::FromRow)]
pub struct Item {
    pub id: i64,
    pub name: String,
    pub price_cent: i32,
}

pub async fn connect(url: &str) -> PgPool {
    let pool = PgPoolOptions::new().max_connections(5).connect(url).await.unwrap();
    sqlx::migrate!("./migrations").run(&pool).await.unwrap();
    pool
}

pub async fn all_items(pool: &PgPool) -> Vec<Item> {
    sqlx::query_as::<_, Item>("SELECT id, name, price_cent FROM items ORDER BY id")
        .fetch_all(pool)
        .await
        .unwrap()
}

pub async fn find_item(pool: &PgPool, id: i64) -> Option<Item> {
    sqlx::query_as::<_, Item>("SELECT id, name, price_cent FROM items WHERE id = $1")
        .bind(id)
        .fetch_optional(pool)
        .await
        .unwrap()
}

pub async fn insert_item(pool: &PgPool, name: &str, price_cent: i32) -> Item {
    sqlx::query_as::<_, Item>("INSERT INTO items (name, price_cent) VALUES ($1, $2) RETURNING id, name, price_cent")
        .bind(name)
        .bind(price_cent)
        .fetch_one(pool)
        .await
        .unwrap()
}

pub async fn delete_item(pool: &PgPool, id: i64) {
    let _ = sqlx::query("DELETE FROM items WHERE id = $1").bind(id).execute(pool).await;
}
