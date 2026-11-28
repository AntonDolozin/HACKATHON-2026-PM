package com.hackathon.app.domain;

/** Analysis operations whose results are stored per incident revision. */
public enum AnalysisKind {
    STATISTICS("statistics"),
    DIAGNOSIS("diagnosis");

    private final String key;

    AnalysisKind(String key) {
        this.key = key;
    }

    public String key() {
        return key;
    }
}
