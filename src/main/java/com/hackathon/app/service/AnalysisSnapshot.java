package com.hackathon.app.service;

import com.hackathon.app.analytics.model.DiagnosisResult;
import com.hackathon.app.analytics.model.StatisticsResult;

/**
 * Stored results for the incident's current revision.
 * A result is {@code null} if it was never computed or the evidence changed after it was computed.
 */
public record AnalysisSnapshot(String incidentId, long revision,
                               StatisticsResult statistics, DiagnosisResult diagnosis) {}
