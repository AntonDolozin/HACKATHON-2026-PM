package com.hackathon.app.analytics.model;

import java.time.OffsetDateTime;

/** Marks whether a result came from a live calculation or from a demo fixture. */
public record ResultMeta(String mode, String llm, OffsetDateTime generatedAt) {}
