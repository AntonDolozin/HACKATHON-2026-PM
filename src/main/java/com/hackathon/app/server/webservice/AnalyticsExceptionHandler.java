package com.hackathon.app.server.webservice;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.analytics.PayloadTooLargeException;
import com.hackathon.app.server.RequestIds;
import com.hackathon.app.service.InvalidAnalyticsResultException;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.client.*;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;
import java.net.SocketTimeoutException;
import java.net.http.HttpTimeoutException;
import java.util.List;

/** Common API errors, preserving local request IDs across upstream failures. */
@RestControllerAdvice
public class AnalyticsExceptionHandler extends ResponseEntityExceptionHandler {
    private final ObjectMapper mapper;

    public AnalyticsExceptionHandler(ObjectMapper mapper) { this.mapper = mapper; }

    @Override
    protected ResponseEntity<Object> handleExceptionInternal(Exception error, Object body,
            HttpHeaders headers, HttpStatusCode status, WebRequest request) {
        String code = switch (status.value()) {
            case 400 -> "INVALID_REQUEST";
            case 404 -> "NOT_FOUND";
            case 405 -> "METHOD_NOT_ALLOWED";
            case 413 -> "PAYLOAD_TOO_LARGE";
            case 415 -> "JSON_REQUIRED";
            default -> "REQUEST_FAILED";
        };
        return new ResponseEntity<>(new ApiError(code, "The request could not be processed.", List.of(), RequestIds.current()), headers, status);
    }

    @ExceptionHandler(RestClientResponseException.class)
    ResponseEntity<ApiError> upstream(RestClientResponseException error) {
        int status = error.getStatusCode().value();
        if (status == 404) {
            try {
                ApiError upstream = mapper.readValue(error.getResponseBodyAsByteArray(), ApiError.class);
                if ("DATASET_NOT_FOUND".equals(upstream.code())) {
                    return ResponseEntity.status(404).body(new ApiError(upstream.code(),
                            upstream.message(), upstream.details(), RequestIds.current()));
                }
            } catch (Exception ignored) { }
        }
        if (status == 400 || status == 413 || status == 415 || status == 422) {
            try {
                ApiError upstream = mapper.readValue(error.getResponseBodyAsByteArray(), ApiError.class);
                if (upstream.code() != null && upstream.message() != null) {
                    return ResponseEntity.status(status).body(new ApiError(upstream.code(), upstream.message(), upstream.details(), RequestIds.current()));
                }
            } catch (Exception ignored) { }
            return response(status, "INVALID_DATA", "The Python service rejected the request.");
        }
        if (status == 501) return response(501, "NOT_IMPLEMENTED", "The analytics service could not run this calculation.");
        return response(502, "ANALYTICS_ERROR", "The Python service returned an error.");
    }

    @ExceptionHandler(RestClientException.class)
    ResponseEntity<ApiError> unavailable(RestClientException error) {
        for (Throwable cause = error; cause != null; cause = cause.getCause()) {
            if (cause instanceof SocketTimeoutException || cause instanceof HttpTimeoutException) {
                return response(504, "ANALYTICS_TIMEOUT", "Analysis exceeded the configured time limit.");
            }
        }
        return response(503, "ANALYTICS_UNAVAILABLE", "The Python service is unavailable.");
    }

    @ExceptionHandler(PayloadTooLargeException.class)
    ResponseEntity<ApiError> tooLarge(PayloadTooLargeException error) {
        return response(413, "PAYLOAD_TOO_LARGE", "The request exceeds the configured size limit.");
    }

    @ExceptionHandler(InvalidAnalyticsResultException.class)
    ResponseEntity<ApiError> invalidAnalyticsResult(InvalidAnalyticsResultException error) {
        return response(502, "ANALYTICS_INVALID_RESULT", error.getMessage());
    }

    @ExceptionHandler(Exception.class)
    ResponseEntity<ApiError> internal(Exception error) {
        return response(500, "INTERNAL_ERROR", "An internal error occurred.");
    }

    private static ResponseEntity<ApiError> response(int status, String code, String message) {
        return ResponseEntity.status(status).body(new ApiError(code, message, List.of(), RequestIds.current()));
    }
}
