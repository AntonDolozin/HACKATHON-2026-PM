package com.hackathon.app;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.web.servlet.MockMvc;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.not;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class FrontendPagesTest {
    @Autowired MockMvc mvc;

    @Test
    void everyRouteUsesTheExistingConnectedWorkspaceAndSharedAnalysisFragment() throws Exception {
        String[][] pages = {{"/", "overview"}, {"/analysis", "analysis"}, {"/statistics", "analysis"}, {"/predictions", "analysis"}};
        for (String[] page : pages) {
            mvc.perform(get(page[0])).andExpect(status().isOk())
                    .andExpect(content().string(containsString("data-page=\"" + page[1] + "\"")))
                    .andExpect(content().string(containsString("id=\"breadcrumb\"")))
                    .andExpect(content().string(containsString("id=\"incident-analysis\"")))
                    .andExpect(content().string(containsString("id=\"dataset\"")))
                    .andExpect(content().string(containsString("id=\"analyze\"")))
                    .andExpect(content().string(containsString("/css/template.css")))
                    .andExpect(content().string(containsString("/js/relationship-charts.js")))
                    .andExpect(content().string(not(containsString("th:replace"))));
        }
    }

    @Test
    void overviewShowsApiCountsAndDoesNotInventReliabilityOrCases() throws Exception {
        mvc.perform(get("/")).andExpect(status().isOk())
                .andExpect(content().string(containsString("id=\"metric-cases\">—")))
                .andExpect(content().string(containsString("id=\"more-cases\"")))
                .andExpect(content().string(containsString("data-nav=\"analysis\"")))
                .andExpect(content().string(not(containsString("Retail is slowing"))))
                .andExpect(content().string(not(containsString("Mean reliability"))))
                .andExpect(content().string(not(containsString("const cases ="))));
    }

    @Test
    void savedRevisionsCanReceiveEvidenceSourcesAndBeExported() throws Exception {
        String html = mvc.perform(get("/predictions")).andExpect(status().isOk()).andReturn().getResponse().getContentAsString();
        for (String id : new String[]{"append-evidence-form", "append-source-form", "new-input", "export-analysis", "refresh-analysis", "statistics", "diagnosis"}) {
            assertEquals(1, html.split("id=\"" + id + "\"", -1).length - 1, id + " must appear exactly once");
        }
    }

    @Test
    void connectedScriptsAndExistingStylesAreServedWithoutDependencies() throws Exception {
        mvc.perform(get("/js/app.js")).andExpect(status().isOk())
                .andExpect(content().string(containsString("/api/incidents")))
                .andExpect(content().string(containsString("X-Next-Cursor")));
        mvc.perform(get("/js/analysis.js")).andExpect(status().isOk())
                .andExpect(content().string(containsString("/api/datasets/request")))
                .andExpect(content().string(containsString("/api/predictions")))
                .andExpect(content().string(containsString("appendRecord")));
        mvc.perform(get("/js/relationship-charts.js")).andExpect(status().isOk())
                .andExpect(content().string(containsString("SignalSenseCharts")));
        mvc.perform(get("/css/template.css")).andExpect(status().isOk())
                .andExpect(content().string(containsString("prefers-reduced-motion")));
    }

    @Test
    void routeLinksRemainUsableWithKeyboardAndWithoutClientRouting() throws Exception {
        mvc.perform(get("/statistics")).andExpect(status().isOk())
                .andExpect(content().string(containsString("href=\"/analysis\"")))
                .andExpect(content().string(not(containsString("data-nav=\"statistics\""))))
                .andExpect(content().string(not(containsString("data-nav=\"predictions\""))))
                .andExpect(content().string(containsString("aria-label=\"Search saved cases\"")))
                .andExpect(content().string(containsString("Enable JavaScript to load the project API")));
    }
    @Test
    void financeStarterCasesAndFormatFiltersReplaceTheWatchlist() throws Exception {
        mvc.perform(get("/")).andExpect(status().isOk())
                .andExpect(content().string(containsString("id=\"starter-cases\"")))
                .andExpect(content().string(containsString("id=\"dataset-library\"")))
                .andExpect(content().string(containsString("data-format=\"csv\"")))
                .andExpect(content().string(containsString("data-format=\"json\"")))
                .andExpect(content().string(not(containsString("Watchlist"))))
                .andExpect(content().string(not(containsString("watchlist-view"))));
        mvc.perform(get("/samples/finance-scenarios.json")).andExpect(status().isOk())
                .andExpect(content().string(containsString("premium-churn")))
                .andExpect(content().string(containsString("missing-evidence")));
    }    @Test
    void requestedLayoutCleanupKeepsAccessibleIconNavigation() throws Exception {
        String html = mvc.perform(get("/")).andExpect(status().isOk()).andReturn().getResponse().getContentAsString();
        org.junit.jupiter.api.Assertions.assertFalse(html.contains("Current case"));
        org.junit.jupiter.api.Assertions.assertFalse(html.contains("id=\"metric-selected\""));
        org.junit.jupiter.api.Assertions.assertFalse(html.contains("Our methodology"));
        org.junit.jupiter.api.Assertions.assertTrue(html.contains("class=\"nav-icon\""));
        org.junit.jupiter.api.Assertions.assertTrue(html.contains("title=\"Analysis\""));
        assertEquals(1, html.split("data-nav=\"analysis\"", -1).length - 1);
        org.junit.jupiter.api.Assertions.assertFalse(html.contains("data-nav=\"incident-analysis\""));
        org.junit.jupiter.api.Assertions.assertFalse(html.contains("data-nav=\"statistics\""));
        org.junit.jupiter.api.Assertions.assertFalse(html.contains("data-nav=\"predictions\""));
        java.util.regex.Matcher header = java.util.regex.Pattern.compile("<header\\b.*?</header>", java.util.regex.Pattern.DOTALL).matcher(html);
        org.junit.jupiter.api.Assertions.assertTrue(header.find());
        org.junit.jupiter.api.Assertions.assertFalse(header.group().contains("data-refresh-cases"));
        org.junit.jupiter.api.Assertions.assertFalse(html.contains("<h2 id=\"incident-analysis-title\">From an incident to an explanation.</h2>"));
    }}
