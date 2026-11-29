package com.hackathon.app;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.web.servlet.MockMvc;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.not;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class FrontendPagesTest {
    @Autowired MockMvc mvc;

    @Test
    void routesRenderTheCorrectWorkspaceAndResolveSharedFragments() throws Exception {
        String[][] pages = {{"/", "overview"}, {"/statistics", "statistics"}, {"/predictions", "predictions"}};
        for (String[] page : pages) {
            mvc.perform(get(page[0])).andExpect(status().isOk())
                    .andExpect(content().string(containsString("data-page=\"" + page[1] + "\"")))
                    .andExpect(content().string(not(containsString("th:replace"))));
            if ("overview".equals(page[1])) {
                mvc.perform(get(page[0]))
                        .andExpect(content().string(containsString("id=\"breadcrumb\"")))
                        .andExpect(content().string(containsString("id=\"sidebar-method\"")))
                        .andExpect(content().string(containsString("id=\"footer-data-label\"")));
            } else {
                mvc.perform(get(page[0]))
                        .andExpect(content().string(containsString("id=\"analyze\"")))
                        .andExpect(content().string(containsString("/js/analysis.js")));
            }
        }
    }

    @Test
    void workspaceAssetsAreServedWithoutAnalyticsOrRedis() throws Exception {
        mvc.perform(get("/js/app.js")).andExpect(status().isOk())
                .andExpect(content().string(containsString("/api/health/ready")));
        mvc.perform(get("/css/template.css")).andExpect(status().isOk())
                .andExpect(content().string(containsString("prefers-reduced-motion")));
    }
    @Test
    void overviewKeepsConnectedWorkflowWithoutPlaceholderIdentity() throws Exception {
        mvc.perform(get("/")).andExpect(status().isOk())
                .andExpect(content().string(containsString("Illustrative overview · synthetic data")))
                .andExpect(content().string(containsString("not computed from saved incidents")))
                .andExpect(content().string(containsString("data-nav=\"incident-analysis\"")))
                .andExpect(content().string(not(containsString("workflow-entry"))))
                .andExpect(content().string(not(containsString("id=\"analyze-incident-cta\""))))
                .andExpect(content().string(not(containsString("Start an incident analysis"))))
                .andExpect(content().string(containsString("src=\"/js/app.js\"")))
                .andExpect(content().string(containsString("src=\"/js/analysis.js\"")))
                .andExpect(content().string(containsString("id=\"dataset\"")))
                .andExpect(content().string(containsString("id=\"more-incidents\"")))
                .andExpect(content().string(not(containsString("Alex Lee"))))
                .andExpect(content().string(not(containsString("Research analyst"))));
        mvc.perform(get("/predictions")).andExpect(status().isOk())
                .andExpect(content().string(containsString("id=\"sample\"")))
                .andExpect(content().string(containsString("id=\"analyze\"")))
                .andExpect(content().string(containsString("src=\"/js/analysis.js\"")))
                .andExpect(content().string(not(containsString("src=\"/js/app.js\""))));
    }

    @Test
    void connectedNavigationUsesRealRoutesAndMarksTheCurrentPage() throws Exception {
        mvc.perform(get("/statistics")).andExpect(status().isOk())
                .andExpect(content().string(containsString("href=\"/statistics\"")))
                .andExpect(content().string(containsString("href=\"/predictions\"")))
                .andExpect(content().string(containsString("aria-current=\"page\"")));
        mvc.perform(get("/predictions")).andExpect(status().isOk())
                .andExpect(content().string(containsString("href=\"/predictions\"")))
                .andExpect(content().string(containsString("href=\"/statistics\"")))
                .andExpect(content().string(containsString("aria-current=\"page\"")));
    }
}
