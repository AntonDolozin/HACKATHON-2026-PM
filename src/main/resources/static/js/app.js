'use strict';
// Keeps the overview honest about backend readiness; analysis.js drives connected workflows.
(() => {
  const status = document.getElementById('overview-service-status');
  if (!status) return;
  const connection = document.querySelector('#connection-status span');
  const setConnection = text => { if (connection) connection.textContent = text; };
  if (location.protocol === 'file:') {
    status.textContent = 'This file preview cannot reach saved data. Run the app and open its local server address (Docker default: http://localhost:18080).';
    setConnection('Backend unavailable');
    return;
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);
  fetch('/api/health/ready', { headers: { Accept: 'application/json' }, signal: controller.signal })
    .then(async response => {
      const readiness = await response.json();
      if (!response.ok || readiness.status !== 'UP') {
        const redis = readiness.components?.redis?.status || 'unknown';
        const python = readiness.components?.python?.status || 'unknown';
        status.textContent = `Analysis services are not ready (Redis: ${redis}; analytics: ${python}). Dashboard figures remain illustrative.`;
        setConnection('Backend unavailable');
        return;
      }
      const mode = readiness.components?.python?.mode;
      setConnection(mode === 'live' ? 'Connected · live' : mode === 'mock' ? 'Connected · mock' : 'Connected');
      status.textContent = mode === 'live'
        ? 'Connected analysis is ready in live mode. Dashboard figures remain illustrative.'
        : mode === 'mock'
          ? 'Connected analysis is using mock mode (canned responses). Dashboard figures remain illustrative.'
          : 'Services responded, but their analysis mode was not reported. Dashboard figures remain illustrative.';
    })
    .catch(error => {
      status.textContent = error.name === 'AbortError'
        ? 'The backend did not respond in time. Dashboard figures remain illustrative.'
        : 'The backend could not be reached. Start the app server to use saved incidents and analysis.';
      setConnection('Backend unavailable');
    })
    .finally(() => clearTimeout(timer));
})();