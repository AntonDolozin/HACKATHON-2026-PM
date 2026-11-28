package com.hackathon.app.server.webservice;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

import java.util.Map;

@RestControllerAdvice(assignableTypes = AnalyticsController.class)
public class AnalyticsExceptionHandler {
    @ExceptionHandler(RestClientResponseException.class)
    ResponseEntity<Map<String, String>> upstreamError(RestClientResponseException error) {
        if (error.getStatusCode().value() == 501) {
            return ResponseEntity.status(HttpStatus.NOT_IMPLEMENTED)
                    .body(Map.of("code", "NOT_IMPLEMENTED",
                            "message", "Calculations and Python script execution are not implemented yet."));
        }
        return ResponseEntity.status(HttpStatus.BAD_GATEWAY)
                .body(Map.of("code", "ANALYTICS_ERROR",
                        "message", "The Python service returned an error."));
    }

    @ExceptionHandler(RestClientException.class)
    ResponseEntity<Map<String, String>> unavailable(RestClientException error) {
        return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                .body(Map.of("code", "ANALYTICS_UNAVAILABLE",
                        "message", "The Python service is unavailable."));
    }
}
