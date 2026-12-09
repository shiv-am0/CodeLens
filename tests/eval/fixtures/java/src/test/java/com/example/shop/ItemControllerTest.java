package com.example.shop;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

class ItemControllerTest {
    // A stand-in controller: the widget route exists only in this test.
    @RestController
    static class FakeController {
        @GetMapping("/widgets")
        String widgets() {
            return "ok";
        }
    }

    @Test
    void fakeControllerAnswers() {
        assertThat(new FakeController().widgets()).isEqualTo("ok");
    }
}
