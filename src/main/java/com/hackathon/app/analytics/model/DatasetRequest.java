package com.hackathon.app.analytics.model;

/** A bounded request to sample one local dataset from the analytics catalog. */
public record DatasetRequest(String dataset, Integer limit, String target) {
    public DatasetRequest {
        if (dataset == null || dataset.isBlank()) throw new IllegalArgumentException("dataset must not be blank");
        if (limit != null && (limit < 1 || limit > 1000)) throw new IllegalArgumentException("limit must be between 1 and 1000");
        if (target != null && target.isBlank()) throw new IllegalArgumentException("target must not be blank");
    }
}
