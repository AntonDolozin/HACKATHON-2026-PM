package com.hackathon.app.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.web.client.RestTemplateBuilder;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.client.RestTemplate;

import java.time.Duration;

@Configuration
public class AnalyticsConfiguration {
    @Bean
    RestTemplate analyticsRestTemplate(
            RestTemplateBuilder builder,
            @Value("${analytics.base-url}") String baseUrl,
            @Value("${analytics.connect-timeout}") Duration connectTimeout,
            @Value("${analytics.read-timeout}") Duration readTimeout) {
        return builder.rootUri(baseUrl)
                .connectTimeout(connectTimeout)
                .readTimeout(readTimeout)
                .build();
    }

    @Bean
    RestTemplate analyticsHealthRestTemplate(RestTemplateBuilder builder,
            @Value("${analytics.base-url}") String baseUrl) {
        return builder.rootUri(baseUrl).connectTimeout(Duration.ofSeconds(2))
                .readTimeout(Duration.ofSeconds(2)).build();
    }
}
