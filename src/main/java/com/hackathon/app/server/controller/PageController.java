package com.hackathon.app.server.controller;

import org.springframework.stereotype.Controller;
import org.springframework.ui.Model;
import org.springframework.web.bind.annotation.GetMapping;

@Controller
public class PageController {
    @GetMapping("/")
    public String home(Model model) {
        model.addAttribute("activeView", "overview");
        return "index";
    }

    @GetMapping("/statistics")
    public String statistics(Model model) {
        model.addAttribute("title", "Statistics");
        model.addAttribute("activeView", "statistics");
        return "analysis";
    }

    @GetMapping("/predictions")
    public String predictions(Model model) {
        model.addAttribute("title", "Hypotheses");
        model.addAttribute("activeView", "predictions");
        return "analysis";
    }
}
