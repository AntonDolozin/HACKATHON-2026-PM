package com.hackathon.app.service;

public class IncidentNotFoundException extends RuntimeException {
    public IncidentNotFoundException(String id) {
        super("Incident " + id + " was not found");
    }
}
