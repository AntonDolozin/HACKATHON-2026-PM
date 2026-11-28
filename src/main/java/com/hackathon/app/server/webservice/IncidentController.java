package com.hackathon.app.server.webservice;

import com.hackathon.app.analytics.model.AnalysisData.InitialHypothesis;
import com.hackathon.app.analytics.model.AnalysisData.Source;
import com.hackathon.app.analytics.model.Evidence;
import com.hackathon.app.domain.Incident;
import com.hackathon.app.service.AnalysisSnapshot;
import com.hackathon.app.service.IncidentService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.support.ServletUriComponentsBuilder;

import java.util.List;

@RestController
@RequestMapping("/api/incidents")
public class IncidentController {
    private final IncidentService incidents;

    public IncidentController(IncidentService incidents) {
        this.incidents = incidents;
    }

    /** {@code title} is required; {@code id} is generated when omitted. Fields match the analysis contract. */
    public record CreateIncidentRequest(String id, String title, List<String> symptoms,
                                        InitialHypothesis initialHypothesis, List<Evidence> evidence,
                                        List<Source> sources) {}

    @GetMapping
    public ResponseEntity<List<Incident>> list(@RequestParam(defaultValue = "50") int limit,
            @RequestParam(required = false) String after) {
        var page = incidents.list(limit, after);
        var response = ResponseEntity.ok().header("X-Page-Limit", String.valueOf(limit));
        if (page.nextCursor() != null) {
            var next = ServletUriComponentsBuilder.fromCurrentRequest()
                    .replaceQueryParam("limit", limit).replaceQueryParam("after", page.nextCursor()).build().toUriString();
            response.header("X-Next-Cursor", page.nextCursor()).header("Link", "<" + next + ">; rel=\"next\"");
        }
        return response.body(page.items());
    }

    @PostMapping
    public ResponseEntity<Incident> create(@RequestBody CreateIncidentRequest request) {
        Incident created = incidents.create(request.id(), request.title(), request.symptoms(),
                request.initialHypothesis(), request.evidence(), request.sources());
        var location = ServletUriComponentsBuilder.fromCurrentRequest().path("/{id}").buildAndExpand(created.id()).toUri();
        return ResponseEntity.created(location).body(created);
    }

    @GetMapping("/{id}")
    public Incident get(@PathVariable String id) {
        return incidents.get(id);
    }

    @PostMapping("/{id}/evidence")
    public Incident addEvidence(@PathVariable String id, @RequestBody Evidence evidence) {
        return incidents.addEvidence(id, evidence);
    }

    @PostMapping("/{id}/sources")
    public Incident addSource(@PathVariable String id, @RequestBody Source source) {
        return incidents.addSource(id, source);
    }

    /** Results computed for the current revision; outdated ones are not returned. */
    @GetMapping("/{id}/analysis")
    public AnalysisSnapshot analysis(@PathVariable String id) {
        return incidents.latestResults(id);
    }
}
