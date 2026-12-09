use std::collections::HashMap;
use std::sync::Arc;

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    routing::{delete, get, post},
    Json, Router,
};
use serde::Deserialize;
use sqlx::PgPool;

use crate::db::{self, Item};

#[derive(Deserialize)]
pub struct NewItem {
    name: String,
    price_cent: i32,
}

pub fn router(pool: PgPool) -> Router {
    let state = Arc::new(pool);
    Router::new()
        .route("/items", get(list_items).post(create_item))
        .route("/items/:id", get(get_item))
        .route("/items/:id", delete(delete_item))
        .route("/orders", post(create_order))
        .with_state(state)
}

async fn list_items(State(pool): State<Arc<PgPool>>, Query(_q): Query<HashMap<String, String>>) -> Json<Vec<Item>> {
    Json(db::all_items(&pool).await)
}

async fn create_item(State(pool): State<Arc<PgPool>>, Json(new): Json<NewItem>) -> (StatusCode, Json<Item>) {
    (StatusCode::CREATED, Json(db::insert_item(&pool, &new.name, new.price_cent).await))
}

async fn get_item(State(pool): State<Arc<PgPool>>, Path(id): Path<i64>) -> Result<Json<Item>, StatusCode> {
    db::find_item(&pool, id).await.map(Json).ok_or(StatusCode::NOT_FOUND)
}

async fn delete_item(State(pool): State<Arc<PgPool>>, Path(id): Path<i64>) -> StatusCode {
    db::delete_item(&pool, id).await;
    StatusCode::NO_CONTENT
}

async fn create_order(State(_pool): State<Arc<PgPool>>) -> StatusCode {
    StatusCode::CREATED
}
