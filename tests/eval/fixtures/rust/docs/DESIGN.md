# Design

Every route is registered on one router; endpoint, handler and schema types live
next to it. The model, migration, table and database layers use sqlx. Main entry
points, service boundaries, config and docker deployment are covered elsewhere.

- route router endpoint handler
- model migration table database
- main service config docker
