CREATE TABLE category (
    id BIGINT PRIMARY KEY,
    name VARCHAR(100) NOT NULL
);

CREATE TABLE items (
    id BIGINT PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    price_cent INTEGER NOT NULL,
    category_id BIGINT REFERENCES category(id)
);
