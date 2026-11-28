'use strict';
// Homepage enhancement only. The connected incident workflow uses analysis.js.
(() => {
  const status = document.getElementById('overview-service-status');
  if (!status) return;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);
  fetch('/api/health/ready', { headers: { Accept: 'application/json' }, signal: controller.signal })
    .then(async response => {
      const readiness = await response.json();
      if (!response.ok || readiness.status !== 'UP') {
        status.textContent = 'Analysis services are not ready. Open Analyze incident to check the connection; the figures below remain illustrative.';
        return;
      }
      const mode = readiness.components?.python?.mode;
      status.textContent = mode === 'live'
        ? 'Incident analysis is available in live mode. The overview below remains illustrative.'
        : mode === 'mock'
          ? 'Incident analysis is configured for mock mode (canned responses). The overview below remains illustrative.'
          : 'Services responded, but their analysis mode was not reported. The overview below remains illustrative.';
    })
    .catch(() => {
      status.textContent = 'Service readiness could not be checked. Analyze incident still opens the workflow; the figures below remain illustrative.';
    })
    .finally(() => clearTimeout(timer));
})();