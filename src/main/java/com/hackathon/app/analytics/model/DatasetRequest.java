package com.hackathon.app.analytics.model;

/** A bounded request to sample one local dataset from the analytics catalog. */
public record DatasetRequest(String dataset, Integer limit, String target, String targetKind) {
    public DatasetRequest(String dataset, Integer limit, String target) {
        this(dataset, limit, target, null);
    }
    public DatasetRequest {
        if (limit == null) limit = 300;
        if (dataset == null || dataset.isBlank()) throw new IllegalArgumentException("dataset must not be blank");
        if (limit != null && (limit < 1 || limit > 1000)) throw new IllegalArgumentException("limit must be between 1 and 1000");
        if (target != null && target.isBlank()) throw new IllegalArgumentException("target must not be blank");
        if (targetKind != null && !targetKind.equals("numeric") && !targetKind.equals("categorical"))
            throw new IllegalArgumentException("targetKind must be numeric or categorical");
    }
}
