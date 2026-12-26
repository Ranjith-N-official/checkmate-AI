(() => {
  const root = document.documentElement;
  const themeToggle = document.getElementById("themeToggle");
  const mobileMenu = document.getElementById("mobileMenu");
  const sidebar = document.getElementById("sidebar");
  const toast = document.getElementById("toast");

  function showToast(message) {
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add("visible");
    window.setTimeout(() => toast.classList.remove("visible"), 3200);
  }

  if (themeToggle) {
    themeToggle.addEventListener("click", () => {
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      localStorage.setItem("checkmate-theme", next);
      themeToggle.textContent = next === "dark" ? "◐" : "☼";
    });
    themeToggle.textContent = root.dataset.theme === "dark" ? "◐" : "☼";
  }

  if (mobileMenu && sidebar) {
    mobileMenu.addEventListener("click", () => sidebar.classList.toggle("open"));
  }

  const form = document.getElementById("investigationForm");
  if (form) {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const input = document.getElementById("claimInput");
      const button = document.getElementById("investigateButton");
      const claim = input.value.trim();
      if (claim.length < 8) {
        showToast("Please enter a more specific claim.");
        input.focus();
        return;
      }

      button.disabled = true;
      button.innerHTML = "<span>Researching sources...</span><b>◌</b>";
      const results = document.getElementById("resultsSection");
      results.classList.remove("hidden");
      results.scrollIntoView({ behavior: "smooth", block: "start" });
      document.getElementById("resultClaim").textContent = claim;
      document.getElementById("resultSummary").textContent = "Searching the web and attempting to retrieve original source pages...";
      document.getElementById("sourceList").innerHTML = "";
      document.getElementById("resultStatus").textContent = "RESEARCHING";

      try {
        const response = await fetch(window.CHECKMATE_INVESTIGATE_URL, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ claim })
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok || !data.status) throw new Error(data.error || `The server failed (HTTP ${response.status}). Check the Flask terminal.`);
        renderResult(data);
        showToast("Research completed and saved to your archive.");
      } catch (error) {
        document.getElementById("resultStatus").textContent = "REQUEST FAILED";
        document.getElementById("resultSummary").textContent = error.message;
        showToast(error.message);
      } finally {
        button.disabled = false;
        button.innerHTML = "<span>Start investigation</span><b>↗</b>";
      }
    });
  }

  function renderResult(data) {
    document.getElementById("resultStatus").textContent = data.status.toUpperCase();
    document.getElementById("resultVerdict").textContent = data.verdict;
    document.getElementById("resultConfidence").textContent = data.confidence;
    document.getElementById("resultSummary").textContent = data.summary;
    const findingsSection = document.getElementById("keyFindingsSection");
    const findingsList = document.getElementById("keyFindingsList");
    const findings = data.key_findings || [];
    if (findingsSection && findingsList) {
      findingsSection.classList.toggle("hidden", findings.length === 0);
      findingsList.innerHTML = findings.map(item => `<li>${escapeHtml(item)}</li>`).join("");
    }
    const gapsSection = document.getElementById("evidenceGapsSection");
    const gapsList = document.getElementById("evidenceGapsList");
    const gaps = data.evidence_gaps || [];
    if (gapsSection && gapsList) {
      gapsSection.classList.toggle("hidden", gaps.length === 0);
      gapsList.innerHTML = gaps.map(item => `<li>${escapeHtml(item)}</li>`).join("");
    }
    document.getElementById("resultDate").textContent = new Date(data.created_at || Date.now()).toLocaleString();

    const claimPartsList = document.getElementById("claimPartsList");
    const claimParts = data.claim_parts || [];
    if (claimPartsList) {
      claimPartsList.innerHTML = claimParts.length
        ? claimParts.map(part => `<article class="claim-part"><span class="claim-part-number">${String(part.id).padStart(2, "0")}</span><p>${escapeHtml(part.text)}${part.explanation ? `<br><small>${escapeHtml(part.explanation)}</small>` : ""}</p></article>`).join("")
        : '<p class="mapping-note">No separate claim parts could be identified. The original statement is retained as one item.</p>';
    }

    const sourceList = document.getElementById("sourceList");
    const sources = data.sources || [];
    document.getElementById("sourceCount").textContent = `${sources.length} SOURCES`;

    if (!sources.length) {
      sourceList.innerHTML = '<div class="no-sources">No search results were returned. This does not establish anything about the claim.</div>';
    } else {
      sourceList.innerHTML = sources.map((source, index) => `
        <article class="source-card">
          <span class="source-index">${String(index + 1).padStart(2, "0")}</span>
          <div class="source-content">
            <a href="${escapeAttribute(source.final_url || source.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(source.page_title || source.title)} ↗</a>
            <span class="source-domain">${escapeHtml(source.source_type || "WEB SOURCE")} · ${escapeHtml(source.domain || source.source || "")}</span>
            <p><strong>${escapeHtml(source.page_status || "Search lead")}</strong></p>
            ${renderRelevance(source.relevance_matches)}
            <details><summary>View source details</summary><p>${escapeHtml(source.page_excerpt || source.search_snippet || "No readable page excerpt was retrieved. Open the original source.")}</p></details>
          </div>
        </article>`).join("");
    }

    const limitations = document.getElementById("limitationsList");
    limitations.innerHTML = (data.limitations || []).map(item => `<li>${escapeHtml(item)}</li>`).join("");
    const errors = document.getElementById("searchErrors");
    if (data.search_errors && data.search_errors.length) {
      errors.classList.remove("hidden");
      errors.textContent = data.search_errors.join(" ");
    } else {
      errors.classList.add("hidden");
      errors.textContent = "";
    }
  }

  function renderRelevance(matches) {
    if (!matches || !matches.length) return '<p class="mapping-note">No strong keyword overlap detected with the extracted claim parts. This does not mean the source is irrelevant.</p>';
    return `<div class="relevance-list"><span class="relevance-caption">TEXTUAL MATCH — NOT A VERDICT</span>${matches.slice(0, 3).map(match => `<div class="relevance-item"><span>Part ${match.claim_id}</span><strong>${match.match_score}% term overlap</strong><small>${escapeHtml((match.matched_terms || []).join(", "))}</small></div>`).join("")}</div>`;
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, char => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;"
    }[char]));
  }
  function escapeAttribute(value) { return escapeHtml(value); }

  window.loadArchivedInvestigation = async (id) => {
    const panel = document.getElementById("archiveReport");
    panel.classList.remove("hidden");
    panel.innerHTML = "<p>Loading saved investigation...</p>";
    try {
      const url = window.CHECKMATE_GET_URL.replace(/0$/, String(id));
      const response = await fetch(url);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not load this report.");
      panel.innerHTML = `
        <div class="report-topline"><span>CLAIM UNDER REVIEW</span><span>${new Date(data.created_at).toLocaleString()}</span></div>
        <h3>${escapeHtml(data.claim)}</h3>
        <div class="verdict-row"><div><span class="mini-label">CURRENT ASSESSMENT</span><strong class="verdict">${escapeHtml(data.verdict)}</strong></div><div><span class="mini-label">CONFIDENCE</span><strong>${escapeHtml(data.confidence)}</strong></div></div>
        <p class="result-summary">${escapeHtml(data.summary)}</p>
        <div class="source-heading"><h3>Claim breakdown</h3><span>TESTABLE PARTS</span></div>
        <div class="claim-parts-list">${(data.claim_parts || []).map(part => `<article class="claim-part"><span class="claim-part-number">${String(part.id).padStart(2, "0")}</span><p>${escapeHtml(part.text)}</p></article>`).join("")}</div>
        <div class="source-heading"><h3>Retrieved research sources</h3><span>${(data.sources || []).length} SOURCES</span></div>
        ${(data.sources || []).map((source, i) => `<article class="source-card"><span class="source-index">${i + 1}</span><div class="source-content"><a href="${escapeAttribute(source.final_url || source.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(source.page_title || source.title)} ↗</a><span class="source-domain">${escapeHtml(source.source_type || "")} · ${escapeHtml(source.domain || "")}</span>${renderRelevance(source.relevance_matches)}<details><summary>View source details</summary><p>${escapeHtml(source.page_excerpt || source.search_snippet || "Open the original source.")}</p></details></div></article>`).join("")}
        <div class="limitations"><strong>Limitations</strong><ul>${(data.limitations || []).map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul></div>`;
      panel.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
      panel.textContent = error.message;
    }
  };
})();