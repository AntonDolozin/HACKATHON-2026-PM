package com.hackathon.app.service;

/** The analytics service returned a result that violates the shared contract or references unknown evidence. */
public class InvalidAnalyticsResultException extends RuntimeException {
    public InvalidAnalyticsResultException(String message) {
        super(message);
    }
}
