const BASE = "/api";

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {}
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  // Projects
  listProjects:    ()           => request("/projects"),
  getProject:      (id)         => request(`/projects/${id}`),
  createProject:   (name, plat) => request("/projects", {method:"POST", body:JSON.stringify({name, platform:plat})}),

  // Scope
  listScope:       (pid)        => request(`/projects/${pid}/scope`),
  addScopeTarget:  (pid, t)     => request(`/projects/${pid}/scope`, {method:"POST", body:JSON.stringify(t)}),

  // Scope intake
  parseScopeText:  (plat, txt)  => request("/scope/parse-text", {method:"POST", body:JSON.stringify({platform:plat, raw_text:txt})}),
  parseScopeFile:  (plat, filename, content) => request("/scope/parse-file", {method:"POST", body:JSON.stringify({platform:plat, filename, content})}),
  confirmScope:    (payload)    => request("/scope/confirm", {method:"POST", body:JSON.stringify(payload)}),

  // Pipeline
  startScan:       (pid)        => request(`/projects/${pid}/scan`, {method:"POST"}),
  listPhaseRuns:   (pid)        => request(`/projects/${pid}/phase-runs`),

  // Findings
  listFindings:    (pid)        => request(`/projects/${pid}/findings`),
  triageFinding:   (fid)        => request(`/findings/${fid}/triage`, {method:"POST"}),
  triageAll:       (pid)        => request(`/projects/${pid}/triage-all`, {method:"POST"}),
  getReadiness:    (fid)        => request(`/findings/${fid}/readiness`),

  // Outcomes
  logOutcome:      (payload)    => request("/outcomes", {method:"POST", body:JSON.stringify(payload)}),
  getSignatureStats: (sig)      => request(`/outcomes/signature-stats${sig ? `?signature=${encodeURIComponent(sig)}` : ""}`),

  // Health
  health:          ()           => request("/health"),
  modelHealth:     ()           => request("/health/models"),
};
