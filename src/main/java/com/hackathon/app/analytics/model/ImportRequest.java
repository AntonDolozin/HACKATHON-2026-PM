package com.hackathon.app.analytics.model;

public record ImportRequest(String format, String content, String incidentId) {
    public ImportRequest {
        if (!"csv".equals(format) && !"json".equals(format)) throw new IllegalArgumentException("format must be csv or json");
        Evidence.requireText(content, "content");
        if (incidentId != null) Evidence.requireText(incidentId, "incidentId");
    }
}
