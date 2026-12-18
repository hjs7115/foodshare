package com.hjs.foodshare;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication
public class FoodshareApplication {
    @org.springframework.context.annotation.Configuration
    @org.springframework.boot.autoconfigure.condition.ConditionalOnProperty(name="app.scheduling.enabled", havingValue="true", matchIfMissing=true)
    @EnableScheduling
    static class ScheduledJobs {}

    public static void main(String[] args) {
        SpringApplication.run(FoodshareApplication.class, args);
    }
}
