package com.hackathon.app.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.PayloadTooLargeException;
import com.hackathon.app.domain.Incident;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import java.nio.charset.StandardCharsets;

/** Validate the complete candidate before any incident or revision is stored. */
@Component
public class IncidentLimits {
    private final ObjectMapper mapper;
    private final int maxBytes;

    public IncidentLimits(ObjectMapper mapper, @Value("${analytics.max-body-bytes:1048576}") int maxBytes) {
        if (maxBytes < 1) throw new IllegalArgumentException("analytics.max-body-bytes must be positive");
        this.mapper = mapper;
        this.maxBytes = maxBytes;
    }

    public void validate(Incident incident) {
        if (incident.title().length() > 500 || incident.symptoms().size() > 100
                || incident.evidence().size() > 1000 || incident.sources().size() > 100
                || incident.sources().stream().mapToLong(source -> source.records().size()).sum() > 1000)
            throw new PayloadTooLargeException();
        // Use the same serialized envelope and UTF-8 byte count as the Python gateway.
        var request = new AnalysisRequest(incident.toAnalysisData());
        if (mapper.valueToTree(request).toString().getBytes(StandardCharsets.UTF_8).length > maxBytes)
            throw new PayloadTooLargeException();
    }
}
