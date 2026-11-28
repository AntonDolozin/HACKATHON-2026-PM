package com.hackathon.app.server;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.server.webservice.ApiError;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ReadListener;
import jakarta.servlet.ServletException;
import jakarta.servlet.ServletInputStream;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletRequestWrapper;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.List;

/** Bound incident writes before JSON parsing, including chunked requests without Content-Length. */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE + 1)
public class IncidentRequestSizeFilter extends OncePerRequestFilter {
    private final ObjectMapper mapper;
    private final int maxBytes;
    public IncidentRequestSizeFilter(ObjectMapper mapper,
            @Value("${analytics.max-body-bytes:1048576}") int maxBytes) {
        if (maxBytes < 1 || maxBytes == Integer.MAX_VALUE) throw new IllegalArgumentException("Invalid body limit");
        this.mapper = mapper;
        this.maxBytes = maxBytes;
    }
    @Override protected boolean shouldNotFilter(HttpServletRequest request) {
        String path = request.getRequestURI().substring(request.getContextPath().length());
        return !"POST".equals(request.getMethod())
                || !path.matches("/api/incidents/?|/api/incidents/[^/]+/(evidence|sources)/?");
    }
    @Override protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
            FilterChain chain) throws IOException, ServletException {
        if (request.getContentLengthLong() > maxBytes) { reject(response); return; }
        byte[] body = request.getInputStream().readNBytes(maxBytes + 1);
        if (body.length > maxBytes) { reject(response); return; }
        chain.doFilter(new HttpServletRequestWrapper(request) {
            @Override public ServletInputStream getInputStream() {
                var source = new ByteArrayInputStream(body);
                return new ServletInputStream() {
                    @Override public int read() { return source.read(); }
                    @Override public int read(byte[] target, int offset, int length) { return source.read(target, offset, length); }
                    @Override public boolean isFinished() { return source.available() == 0; }
                    @Override public boolean isReady() { return true; }
                    @Override public void setReadListener(ReadListener listener) { throw new UnsupportedOperationException("Synchronous body"); }
                };
            }
            @Override public BufferedReader getReader() { return new BufferedReader(new InputStreamReader(getInputStream(), StandardCharsets.UTF_8)); }
        }, response);
    }
    private void reject(HttpServletResponse response) throws IOException {
        response.setStatus(413);
        response.setContentType("application/json");
        mapper.writeValue(response.getOutputStream(), new ApiError("PAYLOAD_TOO_LARGE",
                "The request exceeds the configured size limit.", List.of(), RequestIds.current()));
    }
}
