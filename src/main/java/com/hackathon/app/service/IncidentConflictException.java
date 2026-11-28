package com.hackathon.app.service;

/** The request clashes with stored data: a duplicate ID or a concurrent change. */
public class IncidentConflictException extends RuntimeException {
    public IncidentConflictException(String message) {
        super(message);
    }
}
