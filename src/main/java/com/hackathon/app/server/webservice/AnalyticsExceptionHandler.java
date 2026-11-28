package com.hackathon.app.server.webservice;

import com.fasterxml.jackson.core.JsonParseException;
import com.fasterxml.jackson.databind.JsonMappingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.server.RequestIds;
import com.hackathon.app.analytics.PayloadTooLargeException;
import com.hackathon.app.service.InvalidAnalyticsResultException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.servlet.NoHandlerFoundException;
import org.springframework.web.servlet.resource.NoResourceFoundException;
import java.util.List;

@RestControllerAdvice
public class AnalyticsExceptionHandler {
    private static final Logger log = LoggerFactory.getLogger(AnalyticsExceptionHandler.class);
    private final ObjectMapper mapper;

    public AnalyticsExceptionHandler(ObjectMapper mapper) {
        this.mapper = mapper;
    }

    private ResponseEntity<ApiError> error(HttpStatus status, String code, String message, List<ApiError.Detail> details) {
        return ResponseEntity.status(status).body(new ApiError(code, message, details, RequestIds.current()));
    }

    @ExceptionHandler(PayloadTooLargeException.class)
    ResponseEntity<ApiError> payloadTooLarge(PayloadTooLargeException exception) {
        return error(HttpStatus.PAYLOAD_TOO_LARGE, "PAYLOAD_TOO_LARGE", "Request body exceeds the size limit.", List.of());
    }

    @ExceptionHandler(RestClientResponseException.class)
    ResponseEntity<ApiError> upstreamError(RestClientResponseException exception) {
        int status = exception.getStatusCode().value();
        if (status == 501) {
            return error(HttpStatus.NOT_IMPLEMENTED, "NOT_IMPLEMENTED",
                    "Calculations and Python script execution are not implemented yet.", List.of());
        }
        if (status == 400 || status == 413) {
            HttpStatus clientStatus = HttpStatus.valueOf(status);
            try {
                ApiError upstream = mapper.readValue(exception.getResponseBodyAsByteArray(), ApiError.class);
                if (upstream.code() != null && upstream.code().matches("[A-Z][A-Z0-9_]*")
                        && upstream.message() != null && !upstream.message().isBlank()) {
                    List<ApiError.Detail> details = upstream.details().stream()
                            .filter(d -> d.field() != null && d.message() != null).limit(20).toList();
                    return error(clientStatus, upstream.code(), upstream.message(), details);
                }
            } catch (Exception ignored) {
                // A malformed upstream error must still use the local error contract.
            }
            return error(clientStatus, status == 413 ? "PAYLOAD_TOO_LARGE" : "INVALID_DATA",
                    status == 413 ? "Request body exceeds the size limit." : "Request does not match the contract.", List.of());
        }
        log.warn("Python service error: status={}", status);
        return error(HttpStatus.BAD_GATEWAY, "ANALYTICS_ERROR", "The Python service returned an error.", List.of());
    }

    @ExceptionHandler(ResourceAccessException.class)
    ResponseEntity<ApiError> unavailable(ResourceAccessException exception) {
        return error(HttpStatus.SERVICE_UNAVAILABLE, "ANALYTICS_UNAVAILABLE", "The Python service is unavailable.", List.of());
    }

    @ExceptionHandler(InvalidAnalyticsResultException.class)
    ResponseEntity<ApiError> invalidResult(InvalidAnalyticsResultException exception) {
        return error(HttpStatus.BAD_GATEWAY, "ANALYTICS_INVALID_RESULT", exception.getMessage(), List.of());
    }

    @ExceptionHandler(RestClientException.class)
    ResponseEntity<ApiError> invalidUpstream(RestClientException exception) {
        return error(HttpStatus.BAD_GATEWAY, "ANALYTICS_ERROR", "The Python service returned an invalid response.", List.of());
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    ResponseEntity<ApiError> invalidInput(HttpMessageNotReadableException exception) {
        Throwable cause = exception.getCause();
        String field = "body";
        if (cause instanceof JsonMappingException mapping) {
            StringBuilder path = new StringBuilder();
            for (JsonMappingException.Reference ref : mapping.getPath()) {
                if (ref.getFieldName() != null) {
                    if (!path.isEmpty()) path.append('.');
                    path.append(ref.getFieldName());
                } else if (ref.getIndex() >= 0) path.append('[').append(ref.getIndex()).append(']');
            }
            if (!path.isEmpty()) field = path.toString();
        }
        boolean malformed = cause == null || cause instanceof JsonParseException;
        return error(HttpStatus.BAD_REQUEST, malformed ? "INVALID_JSON" : "INVALID_DATA",
                malformed ? "Malformed JSON request." : "Request does not match the contract.",
                List.of(new ApiError.Detail(field, "Invalid value or malformed JSON.")));
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    ResponseEntity<ApiError> unsupportedMethod(HttpRequestMethodNotSupportedException exception) {
        var response = error(HttpStatus.METHOD_NOT_ALLOWED, "METHOD_NOT_ALLOWED", "HTTP method is not supported.", List.of());
        if (exception.getSupportedMethods() == null) return response;
        return ResponseEntity.status(response.getStatusCode()).header("Allow", String.join(", ", exception.getSupportedMethods())).body(response.getBody());
    }

    @ExceptionHandler(HttpMediaTypeNotSupportedException.class)
    ResponseEntity<ApiError> unsupportedMedia(HttpMediaTypeNotSupportedException exception) {
        return error(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "JSON_REQUIRED", "Content-Type must be application/json.", List.of());
    }

    @ExceptionHandler({NoResourceFoundException.class, NoHandlerFoundException.class})
    ResponseEntity<ApiError> notFound(Exception exception) {
        return error(HttpStatus.NOT_FOUND, "NOT_FOUND", "Endpoint not found.", List.of());
    }

    @ExceptionHandler(Exception.class)
    ResponseEntity<ApiError> internalError(Exception exception) {
        log.error("Unhandled request failure", exception);
        return error(HttpStatus.INTERNAL_SERVER_ERROR, "INTERNAL_ERROR", "An internal error occurred.", List.of());
    }
}
