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

    // Keep existing bookmarks while exposing one analysis workspace.
    @GetMapping({"/analysis", "/statistics", "/predictions"})
    public String analysis(Model model) {
        model.addAttribute("title", "Analysis");
        model.addAttribute("activeView", "analysis");
        return "index";
    }
}
