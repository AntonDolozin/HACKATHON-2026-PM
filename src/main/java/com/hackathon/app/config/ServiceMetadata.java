package com.hackathon.app.config;

import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.boot.info.BuildProperties;
import org.springframework.boot.info.GitProperties;
import org.springframework.stereotype.Component;
import java.util.Locale;

/** Immutable artifact metadata; never runs Git or reads environment secrets at request time. */
@Component
public class ServiceMetadata {
    public record Build(String version, String commit, String sourceState) {}
    private final Build build;

    public ServiceMetadata(ObjectProvider<BuildProperties> builds, ObjectProvider<GitProperties> git) {
        build = snapshot(builds.getIfAvailable(), git.getIfAvailable());
    }

    public Build build() { return build; }

    public static Build snapshot(BuildProperties properties, GitProperties git) {
        String version = properties == null ? "unknown" : text(properties.getVersion());
        String commit = "unknown";
        String state = "unknown";
        if (git != null) {
            commit = commit(git.get("commit.id.full"));
            if ("unknown".equals(commit)) commit = commit(git.getCommitId());
            state = "true".equals(git.get("dirty")) ? "dirty"
                    : "false".equals(git.get("dirty")) ? "clean" : "unknown";
        }
        if (properties != null) {
            if ("unknown".equals(commit)) commit = commit(properties.get("commit"));
            if ("unknown".equals(state)) state = state(properties.get("sourceState"));
        }
        return new Build(version, commit, state);
    }

    public static Build peerBuild(JsonNode node) {
        return new Build(text(node.path("version").asText(null)),
                commit(node.path("commit").asText(null)), state(node.path("sourceState").asText(null)));
    }

    private static String text(String value) {
        return value != null && !value.isBlank() && value.length() <= 128 ? value : "unknown";
    }

    private static String commit(String value) {
        return value != null && value.matches("(?i)([0-9a-f]{40}|[0-9a-f]{64})")
                ? value.toLowerCase(Locale.ROOT) : "unknown";
    }

    private static String state(String value) {
        return "clean".equals(value) || "dirty".equals(value) ? value : "unknown";
    }
}
