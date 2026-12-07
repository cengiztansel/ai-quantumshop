package com.quantumshop.productservice.config;

import com.quantumshop.productservice.dto.response.ProductResponse;
import org.junit.jupiter.api.Test;
import org.springframework.data.redis.serializer.GenericJackson2JsonRedisSerializer;

import java.math.BigDecimal;
import java.time.LocalDateTime;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;

class RedisConfigTest {

    @Test
    void productResponseWithDatesSurvivesARedisRoundTrip() {
        GenericJackson2JsonRedisSerializer serializer = RedisConfig.jsonSerializer();
        LocalDateTime created = LocalDateTime.of(2026, 10, 7, 22, 43, 11);
        ProductResponse original = ProductResponse.builder()
                .id(4L)
                .sku("AUD-SON-001")
                .name("Sony WH-1000XM5 Kulaklık")
                .description("Aktif gürültü engelleme, Bluetooth")
                .price(new BigDecimal("11999.00"))
                .stockQuantity(35)
                .active(true)
                .createdAt(created)
                .updatedAt(created)
                .build();

        Object restored = serializer.deserialize(serializer.serialize(original));

        ProductResponse copy = assertInstanceOf(ProductResponse.class, restored);
        assertEquals(created, copy.getCreatedAt());
        assertEquals(created, copy.getUpdatedAt());
        assertEquals(new BigDecimal("11999.00"), copy.getPrice());
        assertEquals("Sony WH-1000XM5 Kulaklık", copy.getName());
        assertEquals(35, copy.getStockQuantity());
    }
}
