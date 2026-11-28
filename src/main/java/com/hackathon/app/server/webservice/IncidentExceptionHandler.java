package com.hackathon.app.server.webservice;

import com.hackathon.app.service.IncidentConflictException;
import com.hackathon.app.service.IncidentNotFoundException;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import java.util.List;
import com.hackathon.app.server.RequestIds;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import java.util.Objects;

/** Incident and storage errors for the incident API and incident-based analysis. */
@Order(Ordered.HIGHEST_PRECEDENCE)
@RestControllerAdvice(assignableTypes = {IncidentController.class, AnalyticsController.class})
public class IncidentExceptionHandler {
    @ExceptionHandler(IncidentNotFoundException.class)
    ResponseEntity<ApiError> notFound(IncidentNotFoundException error) {
        return body(HttpStatus.NOT_FOUND, "INCIDENT_NOT_FOUND", error.getMessage());
    }

    @ExceptionHandler(IncidentConflictException.class)
    ResponseEntity<ApiError> conflict(IncidentConflictException error) {
        return body(HttpStatus.CONFLICT, "INCIDENT_CONFLICT", error.getMessage());
    }

    @ExceptionHandler(IllegalArgumentException.class)
    ResponseEntity<ApiError> invalid(IllegalArgumentException error) {
        return body(HttpStatus.BAD_REQUEST, "INVALID_REQUEST", Objects.toString(error.getMessage(), "Invalid request"));
    }

    @ExceptionHandler(DataAccessException.class)
    ResponseEntity<ApiError> storageUnavailable(DataAccessException error) {
        return body(HttpStatus.SERVICE_UNAVAILABLE, "STORAGE_UNAVAILABLE", "Redis is unavailable.");
    }

    private static ResponseEntity<ApiError> body(HttpStatus status, String code, String message) {
        return ResponseEntity.status(status).body(new ApiError(code, message, List.of(), RequestIds.current()));
    }
}
