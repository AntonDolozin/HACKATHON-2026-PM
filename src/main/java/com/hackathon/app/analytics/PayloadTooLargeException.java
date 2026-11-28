package com.hackathon.app.analytics;

public class PayloadTooLargeException extends RuntimeException {
    public PayloadTooLargeException() {
        super("Request body exceeds the size limit.");
    }
}
