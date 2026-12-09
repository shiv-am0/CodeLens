# Design notes

The service exposes a route for each resource. The router, endpoint, handler and
schema layers are described below, together with the model, migration, table and
database decisions. Main entry points, service boundaries, config and docker
deployment are covered in the operations guide.

- route router endpoint handler: one per resource
- model migration table database: GORM plus SQL files
- main service config docker: see operations
