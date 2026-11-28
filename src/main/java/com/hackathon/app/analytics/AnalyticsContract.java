package com.hackathon.app.analytics;

/** The analytic result schema understood by this Java build. */
public final class AnalyticsContract {
    public static final String VERSION = "0.1";
    private AnalyticsContract() {}

    public static boolean supports(String version) {
        return VERSION.equals(version);
    }
}
