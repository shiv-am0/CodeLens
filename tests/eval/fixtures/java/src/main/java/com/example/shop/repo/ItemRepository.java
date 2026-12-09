package com.example.shop.repo;

import org.springframework.data.jpa.repository.JpaRepository;

import com.example.shop.model.Item;

public interface ItemRepository extends JpaRepository<Item, Long> {
}
