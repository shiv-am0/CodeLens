use axum::{routing::get, Router};

// A throwaway router: the widget route exists only in this test.
#[tokio::test]
async fn fake_router_builds() {
    let _app: Router = Router::new()
        .route("/widgets", get(|| async { "ok" }))
        .route("/widgets/:id", get(|| async { "ok" }));
}
