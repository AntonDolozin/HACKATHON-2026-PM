package com.hackathon.app.analytics.model;

import java.time.Instant;

public record ResultMeta(String mode, String llm, Instant generatedAt) {}
