package com.hackathon.app.server.webservice;

import java.util.List;

public record ApiError(String code, String message, List<Detail> details, String requestId) {
    public ApiError {
        details = details == null ? List.of() : List.copyOf(details);
    }
    public record Detail(String field, String message) {}
}
