package com.hackathon.app.repository;

import com.hackathon.app.domain.Incident;
import java.util.List;

/** A bounded page, ordered by immutable creation time and ID. */
public record IncidentPage(List<Incident> items, String nextCursor) {
    public IncidentPage { items = List.copyOf(items); }
}
