package com.hackathon.app.server.controller;

import org.springframework.stereotype.Controller;
import org.springframework.ui.Model;
import org.springframework.web.bind.annotation.GetMapping;

@Controller
public class PageController {
    @GetMapping("/")
    public String home() {
        return "index";
    }

    @GetMapping("/statistics")
    public String statistics(Model model) {
        model.addAttribute("title", "Statistics");
        return "placeholder";
    }

    @GetMapping("/predictions")
    public String predictions(Model model) {
        model.addAttribute("title", "Predictions");
        return "placeholder";
    }
}
