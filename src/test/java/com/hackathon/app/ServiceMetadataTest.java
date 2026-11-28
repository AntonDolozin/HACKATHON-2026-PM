package com.hackathon.app;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.config.ServiceMetadata;
import org.junit.jupiter.api.Test;
import org.springframework.boot.info.BuildProperties;
import org.springframework.boot.info.GitProperties;
import java.util.Properties;
import static org.junit.jupiter.api.Assertions.*;

class ServiceMetadataTest {
    @Test void capturesArtifactVersionAndGitCommitWithoutExposingOtherGitProperties() throws Exception {
        Properties build = new Properties();
        build.setProperty("version", "1.2.3");
        build.setProperty("commit", "b".repeat(40));
        Properties git = new Properties();
        git.setProperty("commit.id.full", "a".repeat(40));
        git.setProperty("dirty", "true");
        git.setProperty("remote.origin.url", "private-repository-value");
        var metadata = ServiceMetadata.snapshot(new BuildProperties(build), new GitProperties(git));
        assertEquals("1.2.3", metadata.version());
        assertEquals("a".repeat(40), metadata.commit());
        assertEquals("dirty", metadata.sourceState());
        assertFalse(new ObjectMapper().writeValueAsString(metadata).contains("private-repository-value"));
    }

    @Test void containerBuildArgumentsWorkWithoutAGitDirectory() {
        Properties properties = new Properties();
        properties.setProperty("version", "1.2.3");
        properties.setProperty("commit", "c".repeat(40));
        properties.setProperty("sourceState", "clean");
        assertEquals(new ServiceMetadata.Build("1.2.3", "c".repeat(40), "clean"),
                ServiceMetadata.snapshot(new BuildProperties(properties), null));
    }

    @Test void absentOrMalformedBuildInformationIsReportedHonestly() throws Exception {
        assertEquals(new ServiceMetadata.Build("unknown", "unknown", "unknown"), ServiceMetadata.snapshot(null, null));
        var peer = ServiceMetadata.peerBuild(new ObjectMapper().readTree(
                "{\"version\":\"0.1.0\",\"commit\":\"not-a-commit\",\"sourceState\":\"wrong\",\"secret\":\"hidden\"}"));
        assertEquals(new ServiceMetadata.Build("0.1.0", "unknown", "unknown"), peer);
    }
}
