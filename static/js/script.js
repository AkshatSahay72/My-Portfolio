(() => {
  "use strict";

  const INITIAL_PROJECT_COUNT = 6;

  const state = {
    projects: [],
    language: "all",
    topic: "all",
    sort: "updated",
    query: "",
    showAllProjects: false,
    activeRepo: null,
    activeContext: null,
    cmdIndex: 0,
    cmdItems: [],
  };

  /* =====================
     1. Navigation & Mobile Drawer
     ===================== */
  function scrollToSection(id) {
    const el = document.getElementById(id);
    if (!el) return;
    const offset = window.innerWidth <= 1024 ? 68 : 24;
    const top = el.getBoundingClientRect().top + window.scrollY - offset;
    window.scrollTo({ top, behavior: "smooth" });
  }

  function setupNavigation() {
    const sidebar = document.getElementById("workspace-sidebar");
    const backdrop = document.getElementById("sidebar-backdrop");
    const toggleBtn = document.getElementById("sidebar-toggle-btn");
    const closeBtn = document.getElementById("sidebar-close-btn");

    function closeDrawer() {
      if (!sidebar) return;
      sidebar.classList.remove("open");
      if (backdrop) backdrop.classList.add("hidden");
      if (toggleBtn) toggleBtn.setAttribute("aria-expanded", "false");
    }

    function openDrawer() {
      if (!sidebar) return;
      sidebar.classList.add("open");
      if (backdrop) backdrop.classList.remove("hidden");
      if (toggleBtn) toggleBtn.setAttribute("aria-expanded", "true");
    }

    if (toggleBtn) toggleBtn.addEventListener("click", openDrawer);
    if (closeBtn) closeBtn.addEventListener("click", closeDrawer);
    if (backdrop) backdrop.addEventListener("click", closeDrawer);

    document.querySelectorAll(".nav-item[data-target]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-target");
        if (target) scrollToSection(target);
        closeDrawer();
      });
    });

    document.querySelectorAll("[data-jump]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-jump");
        if (target) scrollToSection(target);
      });
    });

    // Scroll spy for sidebar active state & section reveal
    const sections = document.querySelectorAll(".workspace-section[id]");
    const navItems = document.querySelectorAll(".nav-item[data-target]");
    const overviewEl = document.getElementById("overview");
    if (overviewEl) overviewEl.classList.add("in-view");

    if ("IntersectionObserver" in window && sections.length) {
      const revealObserver = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add("in-view");
            }
          });
        },
        { threshold: 0.08 }
      );

      const spyObserver = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            const id = entry.target.id;
            navItems.forEach((item) => {
              item.classList.toggle("active", item.getAttribute("data-target") === id);
            });
          });
        },
        { rootMargin: "-25% 0px -60% 0px" }
      );
      sections.forEach((sec) => {
        revealObserver.observe(sec);
        spyObserver.observe(sec);
      });
    } else {
      sections.forEach((sec) => sec.classList.add("in-view"));
    }
  }

  /* =====================
     2. Project Explorer
     ===================== */
  function populateFilters(repos) {
    const langContainer = document.getElementById("language-pills");
    const topicSelect = document.getElementById("project-topic-select");
    if (!langContainer || !topicSelect) return;

    const languages = new Set();
    const topics = new Set();
    repos.forEach((r) => {
      if (r.language) languages.add(r.language);
      if (Array.isArray(r.topics)) {
        r.topics.forEach((t) => topics.add(t));
      }
    });

    langContainer.innerHTML = "";
    const allPill = document.createElement("button");
    allPill.type = "button";
    allPill.className = `filter-pill mono ${state.language === "all" ? "active" : ""}`;
    allPill.textContent = `All (${repos.length})`;
    allPill.addEventListener("click", () => {
      state.language = "all";
      populateFilters(state.projects);
      renderProjectExplorer();
    });
    langContainer.appendChild(allPill);

    Array.from(languages)
      .sort()
      .forEach((lang) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `filter-pill mono ${state.language === lang ? "active" : ""}`;
        btn.textContent = lang;
        btn.addEventListener("click", () => {
          state.language = lang;
          populateFilters(state.projects);
          renderProjectExplorer();
        });
        langContainer.appendChild(btn);
      });

    const currentTopic = state.topic;
    topicSelect.innerHTML = '<option value="all">All Topics</option>';
    Array.from(topics)
      .sort()
      .forEach((topic) => {
        const opt = document.createElement("option");
        opt.value = topic;
        opt.textContent = topic;
        topicSelect.appendChild(opt);
      });
    topicSelect.value = topics.has(currentTopic) ? currentTopic : "all";
  }

  function renderProjectExplorer() {
    const grid = document.getElementById("projects-explorer-grid");
    if (!grid) return;

    const query = state.query.trim().toLowerCase();
    let filtered = state.projects.filter((repo) => {
      if (state.language !== "all" && repo.language !== state.language) return false;
      if (state.topic !== "all" && !(repo.topics || []).includes(state.topic)) return false;
      if (query) {
        const haystack = [
          repo.name || "",
          repo.description || "",
          repo.language || "",
          ...(repo.topics || []),
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(query)) return false;
      }
      return true;
    });

    filtered.sort((a, b) => {
      if (state.sort === "stars") {
        const diff = (b.stargazers_count || 0) - (a.stargazers_count || 0);
        if (diff !== 0) return diff;
      }
      return (b.pushed_at || b.updated_at || "").localeCompare(a.pushed_at || a.updated_at || "");
    });

    grid.innerHTML = "";
    const moreBtn = document.getElementById("projects-more-btn");
    const resultBadge = document.getElementById("workbench-result-count");
    if (resultBadge) {
      resultBadge.textContent = `${filtered.length} / ${state.projects.length} ACTIVE`;
    }

    if (!filtered.length) {
      grid.innerHTML =
        '<div class="surface-box mono text-muted">No eligible repositories match the current filters.</div>';
      if (moreBtn) moreBtn.classList.add("hidden");
      return;
    }

    const visibleList = state.showAllProjects
      ? filtered
      : filtered.slice(0, INITIAL_PROJECT_COUNT);

    if (moreBtn) {
      if (filtered.length > INITIAL_PROJECT_COUNT) {
        moreBtn.classList.remove("hidden");
        const remaining = filtered.length - INITIAL_PROJECT_COUNT;
        moreBtn.textContent = state.showAllProjects
          ? "Show Featured Only"
          : `View More Projects (+${remaining})`;
      } else {
        moreBtn.classList.add("hidden");
      }
    }

    visibleList.forEach((repo, idx) => {
      const card = document.createElement("article");
      card.className = "explorer-card";
      card.tabIndex = 0;
      card.setAttribute("role", "button");
      card.setAttribute("aria-label", `Open workspace for ${repo.name}`);

      card.innerHTML = `
        <span class="card-corner tl" aria-hidden="true"></span>
        <span class="card-corner tr" aria-hidden="true"></span>
        <span class="card-corner bl" aria-hidden="true"></span>
        <span class="card-corner br" aria-hidden="true"></span>
        <div class="card-scan-sweep" aria-hidden="true"></div>
      `;

      const top = document.createElement("div");
      top.className = "explorer-card-top";

      const title = document.createElement("h3");
      title.className = "explorer-card-title";
      title.textContent = repo.name || "unnamed-repo";

      const indexBadge = document.createElement("span");
      indexBadge.className = "explorer-card-index mono";
      indexBadge.textContent = `PRJ-${String(idx + 1).padStart(2, "0")}`;

      const titleWrap = document.createElement("div");
      titleWrap.appendChild(indexBadge);
      titleWrap.appendChild(title);

      const stars = document.createElement("span");
      stars.className = "explorer-card-stars mono";
      stars.textContent = `★ ${repo.stargazers_count || 0}`;

      top.appendChild(titleWrap);
      top.appendChild(stars);

      const desc = document.createElement("p");
      desc.className = "explorer-card-desc";
      desc.textContent = repo.description || "No repository description provided on GitHub.";

      const meta = document.createElement("div");
      meta.className = "explorer-card-meta mono";
      const updatedStr = repo.pushed_at ? new Date(repo.pushed_at).toLocaleDateString() : "N/A";
      meta.innerHTML = `
        <span>${escapeHtml(repo.language || "Mixed")}</span>
        <span>·</span>
        <span>Updated ${updatedStr}</span>
        ${repo.demo_url ? "<span>· Live Demo</span>" : ""}
      `;

      card.appendChild(top);
      card.appendChild(desc);
      if (Array.isArray(repo.topics) && repo.topics.length) {
        const topicsEl = document.createElement("div");
        topicsEl.className = "card-topics";
        repo.topics.slice(0, 4).forEach((t) => {
          const span = document.createElement("span");
          span.className = "topic-tag mono";
          span.textContent = t;
          topicsEl.appendChild(span);
        });
        card.appendChild(topicsEl);
      }
      card.appendChild(meta);

      // Consistent Visual Bay on every card
      const visualBay = document.createElement("div");
      visualBay.className = "card-visual-bay";
      if (repo.demo_url) {
        visualBay.appendChild(createMiniBrowser(repo.demo_url, repo.name, true));
      } else {
        visualBay.appendChild(createTelemetryBay(repo));
      }
      card.appendChild(visualBay);

      const actions = document.createElement("div");
      actions.className = "explorer-card-actions";

      const hint = document.createElement("span");
      hint.className = "explore-hint mono";
      hint.textContent = "Inspect Workspace →";
      actions.appendChild(hint);

      const extLinks = document.createElement("div");
      extLinks.style.display = "flex";
      extLinks.style.gap = "8px";

      if (repo.demo_url) {
        const demoLink = document.createElement("a");
        demoLink.href = repo.demo_url;
        demoLink.target = "_blank";
        demoLink.rel = "noreferrer";
        demoLink.className = "btn btn-ghost btn-sm mono";
        demoLink.textContent = "Demo ↗";
        demoLink.addEventListener("click", (e) => e.stopPropagation());
        extLinks.appendChild(demoLink);
      }

      if (repo.html_url) {
        const ghLink = document.createElement("a");
        ghLink.href = repo.html_url;
        ghLink.target = "_blank";
        ghLink.rel = "noreferrer";
        ghLink.className = "btn btn-ghost btn-sm mono";
        ghLink.textContent = "GitHub ↗";
        ghLink.addEventListener("click", (e) => e.stopPropagation());
        extLinks.appendChild(ghLink);
      }

      actions.appendChild(extLinks);
      card.appendChild(actions);

      card.addEventListener("click", () => openProjectWorkspace(repo.name, false, card));
      card.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openProjectWorkspace(repo.name, false, card);
        }
      });

      grid.appendChild(card);
      setTimeout(() => card.classList.add("card-visible"), Math.min(idx * 55, 330));
    });
  }

  function createTelemetryBay(repo) {
    const bay = document.createElement("div");
    bay.className = "card-telemetry-bay";
    const langLabel = (repo.language || "CODE").toUpperCase().slice(0, 10);
    const topicLabel = ((repo.topics && repo.topics[0]) || "MODULE").toUpperCase().slice(0, 10);

    bay.innerHTML = `
      <div class="telemetry-bay-head mono">
        <span>REPO TELEMETRY</span>
        <span style="color:var(--success);">README VERIFIED</span>
      </div>
      <svg viewBox="0 0 260 70" class="telemetry-bay-svg" aria-hidden="true">
        <path id="tb-${escapeHtml(repo.name)}" d="M 28 35 L 130 35 L 232 35" stroke="var(--border)" stroke-width="1.5" stroke-dasharray="4 4" fill="none" />
        <circle r="2.5" fill="var(--accent)">
          <animateMotion dur="3s" repeatCount="indefinite">
            <mpath href="#tb-${escapeHtml(repo.name)}" />
          </animateMotion>
        </circle>
        <circle cx="28" cy="35" r="5" fill="var(--surface)" stroke="var(--muted)" stroke-width="1.5" />
        <text x="28" y="56" text-anchor="middle" fill="var(--muted)" font-family="IBM Plex Mono" font-size="8">${escapeHtml(langLabel)}</text>
        <circle cx="130" cy="35" r="6" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.5" />
        <text x="130" y="56" text-anchor="middle" fill="var(--accent)" font-family="IBM Plex Mono" font-size="8">${escapeHtml(topicLabel)}</text>
        <circle cx="232" cy="35" r="5" fill="var(--surface)" stroke="var(--success)" stroke-width="1.5" />
        <text x="232" y="56" text-anchor="middle" fill="var(--success)" font-family="IBM Plex Mono" font-size="8">DOCS</text>
      </svg>
      <div class="telemetry-bay-grid mono">
        <div class="telemetry-bay-cell">
          <span>BRANCH</span>
          <span>${escapeHtml(repo.default_branch || "main")}</span>
        </div>
        <div class="telemetry-bay-cell">
          <span>FORKS</span>
          <span>${repo.forks_count || 0}</span>
        </div>
        <div class="telemetry-bay-cell">
          <span>STATUS</span>
          <span>${repo.archived ? "ARCHIVED" : "ACTIVE"}</span>
        </div>
      </div>
    `;
    return bay;
  }

  function createMiniBrowser(demoUrl, repoName, compact = false) {
    const wrapper = document.createElement("div");
    wrapper.className = compact ? "project-browser project-browser-card" : "project-browser";
    wrapper.addEventListener("click", (e) => e.stopPropagation());

    const toolbar = document.createElement("div");
    toolbar.className = "browser-toolbar";

    const controls = document.createElement("span");
    controls.className = "window-controls";
    controls.setAttribute("aria-hidden", "true");
    controls.innerHTML = "<i></i><i></i><i></i>";

    const connDot = document.createElement("span");
    connDot.className = "browser-conn-dot";
    connDot.title = "Connection idle";

    const urlBar = document.createElement("span");
    urlBar.className = "browser-url mono";
    urlBar.textContent = demoUrl.replace(/^https?:\/\//, "");
    urlBar.title = demoUrl;

    const loadBtn = document.createElement("button");
    loadBtn.type = "button";
    loadBtn.className = "btn btn-ghost btn-sm mono";
    loadBtn.textContent = "Preview";

    const expandBtn = document.createElement("button");
    expandBtn.type = "button";
    expandBtn.className = "btn btn-ghost btn-sm mono";
    expandBtn.textContent = "⤢";
    expandBtn.title = "Inspect in workspace";
    expandBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      openProjectWorkspace(repoName);
    });

    const extBtn = document.createElement("a");
    extBtn.href = demoUrl;
    extBtn.target = "_blank";
    extBtn.rel = "noreferrer";
    extBtn.className = "btn btn-ghost btn-sm mono";
    extBtn.textContent = "↗";
    extBtn.title = "Open externally";

    toolbar.appendChild(controls);
    toolbar.appendChild(connDot);
    toolbar.appendChild(urlBar);
    toolbar.appendChild(loadBtn);
    if (compact) toolbar.appendChild(expandBtn);
    toolbar.appendChild(extBtn);

    const viewport = document.createElement("div");
    viewport.className = "browser-viewport";

    const placeholder = document.createElement("div");
    placeholder.className = "browser-placeholder mono";
    placeholder.textContent = "Lazy preview — click Preview to load";

    const iframe = document.createElement("iframe");
    iframe.title = `${repoName} live preview`;
    iframe.className = "hidden";
    iframe.loading = "lazy";
    iframe.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms allow-popups");

    const fallback = document.createElement("div");
    fallback.className = "browser-fallback hidden";
    fallback.innerHTML = `
      <span class="mono">Embedded preview blocked or unavailable.</span>
      <a href="${escapeHtml(demoUrl)}" target="_blank" rel="noreferrer" class="btn btn-primary btn-sm mono">
        Open Live Site ↗
      </a>
    `;

    const loadingBar = document.createElement("div");
    loadingBar.className = "browser-loading-bar hidden";

    viewport.appendChild(loadingBar);
    viewport.appendChild(placeholder);
    viewport.appendChild(iframe);
    viewport.appendChild(fallback);

    loadBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (iframe.src) return;
      loadBtn.disabled = true;
      loadBtn.textContent = "Loading...";
      connDot.className = "browser-conn-dot connecting";
      connDot.title = "Connecting...";
      loadingBar.classList.remove("hidden");
      placeholder.textContent = "Connecting to live deployment...";

      let settled = false;
      const showFallback = (btnLabel) => {
        if (settled) return;
        settled = true;
        connDot.className = "browser-conn-dot blocked";
        connDot.title = "Embedding blocked";
        loadingBar.classList.add("hidden");
        placeholder.classList.add("hidden");
        iframe.classList.add("hidden");
        fallback.classList.remove("hidden");
        loadBtn.textContent = btnLabel;
      };

      const timer = setTimeout(() => {
        showFallback("Blocked");
      }, 6500);

      iframe.addEventListener("load", () => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        connDot.className = "browser-conn-dot connected";
        connDot.title = "Connected";
        loadingBar.classList.add("hidden");
        placeholder.classList.add("hidden");
        iframe.classList.remove("hidden");
        loadBtn.textContent = "Loaded";
      });

      iframe.addEventListener("error", () => {
        clearTimeout(timer);
        showFallback("Blocked");
      });

      iframe.src = demoUrl;
    });

    wrapper.appendChild(toolbar);
    wrapper.appendChild(viewport);
    return wrapper;
  }

  async function loadProjects(forceRefresh = false) {
    const grid = document.getElementById("projects-explorer-grid");
    const countEl = document.getElementById("overview-repo-count");
    const demoCountEl = document.getElementById("overview-demo-count");
    const lastSyncEl = document.getElementById("overview-last-sync");
    const apiStateEl = document.getElementById("overview-api-state");

    try {
      const url = forceRefresh ? "/api/projects?refresh=true" : "/api/projects";
      const res = await fetch(url);
      if (!res.ok) throw new Error("Failed to fetch projects");
      const repos = await res.json();
      state.projects = Array.isArray(repos) ? repos : [];

      const demoCount = state.projects.filter((r) => Boolean(r.demo_url)).length;
      if (countEl) countEl.textContent = `${state.projects.length} Eligible`;
      if (demoCountEl) demoCountEl.textContent = `${demoCount} Live`;
      if (lastSyncEl) lastSyncEl.textContent = new Date().toLocaleTimeString();
      if (apiStateEl) {
        apiStateEl.textContent = "ONLINE // 200 OK";
        apiStateEl.style.color = "var(--success)";
      }

      populateFilters(state.projects);
      renderProjectExplorer();
    } catch (err) {
      console.error(err);
      if (countEl) countEl.textContent = "Unavailable";
      if (apiStateEl) {
        apiStateEl.textContent = "DEGRADED";
        apiStateEl.style.color = "var(--danger)";
      }
      if (grid) {
        grid.innerHTML =
          '<div class="surface-box mono text-muted">Unable to load repositories from GitHub right now.</div>';
      }
    }
  }

  function setupExplorerControls() {
    const searchInput = document.getElementById("project-search-input");
    const topicSelect = document.getElementById("project-topic-select");
    const sortSelect = document.getElementById("project-sort-select");
    const refreshBtn = document.getElementById("refresh-projects-btn");
    const moreBtn = document.getElementById("projects-more-btn");
    const grid = document.getElementById("projects-explorer-grid");

    document.querySelectorAll(".view-btn[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-view");
        document.querySelectorAll(".view-btn[data-view]").forEach((b) => {
          b.classList.toggle("active", b === btn);
        });
        if (grid) {
          grid.classList.toggle("list-mode", mode === "list");
        }
      });
    });

    if (moreBtn) {
      moreBtn.addEventListener("click", () => {
        state.showAllProjects = !state.showAllProjects;
        renderProjectExplorer();
      });
    }

    if (searchInput) {
      searchInput.addEventListener("input", (e) => {
        state.query = e.target.value || "";
        renderProjectExplorer();
      });
    }
    if (topicSelect) {
      topicSelect.addEventListener("change", (e) => {
        state.topic = e.target.value || "all";
        renderProjectExplorer();
      });
    }
    if (sortSelect) {
      sortSelect.addEventListener("change", (e) => {
        state.sort = e.target.value || "updated";
        renderProjectExplorer();
      });
    }
    if (refreshBtn) {
      refreshBtn.addEventListener("click", async () => {
        refreshBtn.disabled = true;
        refreshBtn.textContent = "Syncing...";
        await loadProjects(true);
        refreshBtn.disabled = false;
        refreshBtn.textContent = "↻ Sync GitHub";
      });
    }
  }

  /* =====================
     3. Secondary Project Workspace
     ===================== */
  function setWorkspaceTab(tabName) {
    document.querySelectorAll(".pw-tab").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-pw-tab") === tabName);
    });
    document.querySelectorAll(".pw-tab-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.getAttribute("data-pw-panel") === tabName);
    });
  }

  function renderWorkflowExplorer(workflow) {
    const seqEl = document.getElementById("pw-workflow-seq");
    const detailEl = document.getElementById("pw-workflow-detail");
    const blockEl = document.getElementById("pw-workflow-block");
    if (!seqEl || !detailEl) return;

    if (!Array.isArray(workflow) || !workflow.length) {
      if (blockEl) blockEl.classList.add("hidden");
      return;
    }
    if (blockEl) blockEl.classList.remove("hidden");

    seqEl.innerHTML = "";
    detailEl.classList.add("hidden");

    function selectStage(stage, idx, btn) {
      seqEl.querySelectorAll(".workflow-step").forEach((el) => el.classList.remove("active"));
      btn.classList.add("active");
      detailEl.classList.remove("hidden");
      detailEl.innerHTML = `
        <div class="mono text-accent" style="font-size:0.74rem;margin-bottom:4px;">STAGE ${String(
          idx + 1
        ).padStart(2, "0")} // ${escapeHtml(stage.stage)}</div>
        <p style="margin:0 0 6px;">${escapeHtml(
          stage.description || "Documented pipeline stage."
        )}</p>
        ${
          stage.input
            ? `<div class="mono" style="font-size:0.78rem;color:var(--muted);">Input: ${escapeHtml(
                stage.input
              )}</div>`
            : ""
        }
        ${
          stage.output
            ? `<div class="mono" style="font-size:0.78rem;color:var(--success);margin-top:2px;">Output: ${escapeHtml(
                stage.output
              )}</div>`
            : ""
        }
        ${
          stage.technology
            ? `<div style="margin-top:6px;"><span class="badge badge-accent mono">${escapeHtml(
                stage.technology
              )}</span></div>`
            : ""
        }
      `;
    }

    workflow.forEach((w, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "workflow-step";
      btn.innerHTML = `
        <div class="workflow-step-num mono">STAGE ${String(idx + 1).padStart(2, "0")}</div>
        <div class="workflow-step-title">${escapeHtml(w.stage)}</div>
        <div class="workflow-step-desc">${escapeHtml(w.description || "")}</div>
      `;
      btn.addEventListener("click", () => selectStage(w, idx, btn));
      seqEl.appendChild(btn);
      if (idx === 0) selectStage(w, idx, btn);
    });
  }

  function renderArchitectureExplorer(archNodes, workflowSteps) {
    const nodesEl = document.getElementById("pw-arch-nodes");
    const detailEl = document.getElementById("pw-arch-detail");
    const diagramWrap = document.getElementById("pw-arch-diagram-wrap");
    const svgEl = document.getElementById("pw-arch-svg");
    if (!nodesEl || !detailEl) return;

    nodesEl.innerHTML = "";
    if (svgEl) svgEl.innerHTML = "";
    if (!Array.isArray(archNodes) || !archNodes.length) {
      if (diagramWrap) diagramWrap.classList.add("hidden");
      const fallbackMsg =
        Array.isArray(workflowSteps) && workflowSteps.length
          ? "No separate module-level architecture diagram was documented in the README; refer to the Workflow Explorer above."
          : "Insufficient architecture details documented in this repository.";
      detailEl.innerHTML = `<p class="mono text-muted">${fallbackMsg}</p>`;
      return;
    }

    if (diagramWrap && svgEl) {
      diagramWrap.classList.remove("hidden");
      const count = archNodes.length;
      const svgW = 640;
      const svgH = 220;
      const positions = archNodes.map((_, i) => {
        const cols = Math.min(count, 4);
        const row = Math.floor(i / 4);
        const col = i % 4;
        const rowCount = Math.ceil(count / 4);
        const x = ((col + 1) / (cols + 1)) * svgW;
        const y = rowCount === 1 ? svgH / 2 : 58 + row * 100;
        return { x, y };
      });

      const nameToIdx = new Map();
      archNodes.forEach((n, i) => nameToIdx.set(n.name.toLowerCase(), i));

      // Directional arrow marker
      const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
      defs.innerHTML = `
        <marker id="arch-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#D99A42" />
        </marker>
      `;
      svgEl.appendChild(defs);

      // Draw edges & data packets
      archNodes.forEach((node, i) => {
        (node.connects_to || []).forEach((targetName) => {
          const j = nameToIdx.get(String(targetName).toLowerCase());
          if (j !== undefined && j !== i) {
            const pathId = `arch-edge-${i}-${j}`;
            const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
            path.setAttribute("id", pathId);
            path.setAttribute("d", `M ${positions[i].x} ${positions[i].y} L ${positions[j].x} ${positions[j].y}`);
            path.setAttribute("class", "arch-svg-edge");
            path.setAttribute("marker-end", "url(#arch-arrow)");
            path.setAttribute("data-src", String(i));
            path.setAttribute("data-dst", String(j));
            svgEl.appendChild(path);

            const packet = document.createElementNS("http://www.w3.org/2000/svg", "circle");
            packet.setAttribute("r", "2.8");
            packet.setAttribute("class", "arch-packet hidden");
            packet.setAttribute("data-src", String(i));
            packet.setAttribute("data-dst", String(j));
            packet.innerHTML = `<animateMotion dur="2.2s" repeatCount="indefinite"><mpath href="#${pathId}" /></animateMotion>`;
            svgEl.appendChild(packet);
          }
        });
      });

      // Draw nodes
      archNodes.forEach((node, i) => {
        const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
        g.setAttribute("class", "arch-svg-node");
        g.setAttribute("data-idx", String(i));
        const label = node.name.length > 16 ? node.name.slice(0, 15) + "…" : node.name;
        const boxW = Math.max(96, label.length * 8 + 20);
        const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
        rect.setAttribute("x", positions[i].x - boxW / 2);
        rect.setAttribute("y", positions[i].y - 18);
        rect.setAttribute("width", boxW);
        rect.setAttribute("height", 36);
        rect.setAttribute("rx", 6);
        const txt = document.createElementNS("http://www.w3.org/2000/svg", "text");
        txt.setAttribute("x", positions[i].x);
        txt.setAttribute("y", positions[i].y + 4);
        txt.setAttribute("text-anchor", "middle");
        txt.textContent = label;
        g.appendChild(rect);
        g.appendChild(txt);
        g.addEventListener("click", () => {
          const btn = nodesEl.querySelectorAll(".arch-node-btn")[i];
          if (btn) btn.click();
        });
        svgEl.appendChild(g);
      });
    }

    function selectNode(node, activeBtn, activeIdx) {
      nodesEl.querySelectorAll(".arch-node-btn").forEach((b) => b.classList.remove("active"));
      activeBtn.classList.add("active");

      if (svgEl) {
        svgEl.querySelectorAll(".arch-svg-node").forEach((g) => {
          g.classList.toggle("active", g.getAttribute("data-idx") === String(activeIdx));
        });
        svgEl.querySelectorAll(".arch-svg-edge").forEach((e) => {
          const hit =
            e.getAttribute("data-src") === String(activeIdx) ||
            e.getAttribute("data-dst") === String(activeIdx);
          e.classList.toggle("active", hit);
        });
        svgEl.querySelectorAll(".arch-packet").forEach((p) => {
          const hit =
            p.getAttribute("data-src") === String(activeIdx) ||
            p.getAttribute("data-dst") === String(activeIdx);
          p.classList.toggle("hidden", !hit);
        });
      }

      const connections =
        Array.isArray(node.connects_to) && node.connects_to.length
          ? `<div style="margin-top:10px;"><span class="mono text-muted">CONNECTS TO:</span> ${node.connects_to
              .map((c) => `<span class="badge mono">${escapeHtml(c)}</span>`)
              .join(" ")}</div>`
          : "";

      const files =
        Array.isArray(node.files) && node.files.length
          ? `<div style="margin-top:10px;"><span class="mono text-muted">RELEVANT FILES:</span> ${node.files
              .map((f) => `<span class="badge mono">${escapeHtml(f)}</span>`)
              .join(" ")}</div>`
          : "";

      detailEl.innerHTML = `
        <h4 style="margin:0 0 6px;">${escapeHtml(node.name)}</h4>
        <p style="margin:0;color:var(--muted);font-size:0.9rem;">${escapeHtml(
          node.responsibility || "No additional description documented."
        )}</p>
        ${connections}
        ${files}
      `;
    }

    archNodes.forEach((node, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "arch-node-btn";
      btn.textContent = node.name;
      btn.addEventListener("click", () => selectNode(node, btn, idx));
      nodesEl.appendChild(btn);
      if (idx === 0) selectNode(node, btn, 0);
    });
  }

  function setupWorkspaceLiveDemo(demoUrl) {
    const box = document.getElementById("pw-live-demo-box");
    const extLink = document.getElementById("pw-demo-ext-link");
    const urlEl = document.getElementById("pw-browser-url");
    const loadBtn = document.getElementById("pw-load-iframe-btn");
    const placeholder = document.getElementById("pw-browser-placeholder");
    const iframe = document.getElementById("pw-browser-iframe");
    const fallback = document.getElementById("pw-browser-fallback");
    const fallbackLink = document.getElementById("pw-browser-fallback-link");
    if (!box || !iframe) return;

    // Reset state
    iframe.removeAttribute("src");
    iframe.classList.add("hidden");
    fallback.classList.add("hidden");
    placeholder.classList.remove("hidden");
    placeholder.textContent = 'Click "Load Preview" to embed the live application, or open externally.';

    if (!demoUrl) {
      box.classList.add("hidden");
      return;
    }

    box.classList.remove("hidden");
    urlEl.textContent = demoUrl.replace(/^https?:\/\//, "");
    extLink.href = demoUrl;
    fallbackLink.href = demoUrl;
    loadBtn.disabled = false;
    loadBtn.textContent = "Load Preview";

    loadBtn.onclick = () => {
      if (iframe.src) return;
      loadBtn.disabled = true;
      loadBtn.textContent = "Loading...";
      placeholder.textContent = "Connecting to live deployment...";

      let settled = false;
      const showFallback = () => {
        if (settled) return;
        settled = true;
        placeholder.classList.add("hidden");
        iframe.classList.add("hidden");
        fallback.classList.remove("hidden");
        loadBtn.textContent = "Blocked";
      };

      const timer = setTimeout(showFallback, 6500);

      iframe.onload = () => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        placeholder.classList.add("hidden");
        iframe.classList.remove("hidden");
        loadBtn.textContent = "Loaded";
      };

      iframe.onerror = () => {
        clearTimeout(timer);
        showFallback();
      };

      iframe.src = demoUrl;
    };
  }

  function renderSimulation(sim) {
    const box = document.getElementById("pw-simulation-box");
    const titleEl = document.getElementById("pw-sim-title");
    const descEl = document.getElementById("pw-sim-desc");
    const stepsEl = document.getElementById("pw-sim-steps");
    const outputEl = document.getElementById("pw-sim-output");
    if (!box || !stepsEl || !outputEl) return;

    if (!sim || !Array.isArray(sim.steps) || !sim.steps.length) {
      box.classList.add("hidden");
      return;
    }

    box.classList.remove("hidden");
    titleEl.textContent = sim.title || "SIMULATED PIPELINE WALKTHROUGH";
    descEl.textContent =
      sim.description || "Simulated walkthrough derived from documented repository stages.";
    stepsEl.innerHTML = "";

    function showStep(step, btn) {
      stepsEl.querySelectorAll(".sim-step-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      outputEl.innerHTML = `
        <div class="mono text-accent" style="margin-bottom:6px;">STAGE: ${escapeHtml(step.label)}</div>
        <p style="margin:0 0 8px;">${escapeHtml(step.explanation || "")}</p>
        ${
          step.input_example
            ? `<div class="mono" style="font-size:0.78rem;color:var(--muted);">Input: ${escapeHtml(
                step.input_example
              )}</div>`
            : ""
        }
        ${
          step.output_example
            ? `<div class="mono" style="font-size:0.78rem;color:var(--success);margin-top:4px;">Output: ${escapeHtml(
                step.output_example
              )}</div>`
            : ""
        }
      `;
    }

    sim.steps.forEach((step, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "sim-step-btn mono";
      btn.textContent = `${idx + 1}. ${step.label}`;
      btn.addEventListener("click", () => showStep(step, btn));
      stepsEl.appendChild(btn);
      if (idx === 0) showStep(step, btn);
    });
  }

  function renderWorkspaceData(data) {
    const repo = data.repository || {};
    const analysis = data.analysis || {};
    const readme = data.readme || {};
    const files = Array.isArray(data.files) ? data.files : [];

    document.getElementById("pw-title").textContent = analysis.project_name || repo.name || "Project";
    const statusBadge = document.getElementById("pw-status-badge");
    if (statusBadge) {
      const cacheLabel = data.cached ? "cached" : "live";
      statusBadge.textContent = `${repo.visibility || "public"} · ${repo.default_branch || "main"} · ${cacheLabel}`;
    }

    const ghLink = document.getElementById("pw-github-link");
    if (ghLink) ghLink.href = repo.html_url || "#";

    const warningEl = document.getElementById("pw-ai-warning");
    const warningText = document.getElementById("pw-ai-warning-text");
    if (data.ai_status !== "ready") {
      warningEl.classList.remove("hidden");
      warningText.textContent = data.ai_error || "AI summary could not be generated.";
    } else {
      warningEl.classList.add("hidden");
    }

    // Overview Tab
    const metaStrip = document.getElementById("pw-meta-strip");
    const updatedDate = repo.pushed_at ? new Date(repo.pushed_at).toLocaleDateString() : "N/A";
    metaStrip.innerHTML = `
      <span>Language: <strong style="color:var(--text)">${escapeHtml(repo.language || "N/A")}</strong></span>
      <span>Stars: <strong style="color:var(--text)">${repo.stargazers_count || 0}</strong></span>
      <span>Forks: <strong style="color:var(--text)">${repo.forks_count || 0}</strong></span>
      <span>Updated: <strong style="color:var(--text)">${updatedDate}</strong></span>
      <span>README: <strong style="color:var(--text)">${readme.found ? escapeHtml(readme.filename || "Available") : "Missing"}</strong></span>
    `;

    document.getElementById("pw-overview-text").textContent =
      analysis.overview || repo.description || "No overview available.";
    document.getElementById("pw-problem-text").textContent =
      analysis.problem || "Not explicitly documented in the repository.";
    document.getElementById("pw-solution-text").textContent =
      analysis.solution || "Not explicitly documented in the repository.";

    const techContainer = document.getElementById("pw-tech-tags");
    const techs =
      Array.isArray(analysis.technologies) && analysis.technologies.length
        ? analysis.technologies
        : repo.language
        ? [repo.language]
        : [];
    techContainer.innerHTML = techs.length
      ? techs.map((t) => `<span class="badge badge-accent mono">${escapeHtml(t)}</span>`).join("")
      : '<span class="mono text-muted">No technologies extracted.</span>';

    // Architecture & Workflow Tab
    const workflow = Array.isArray(analysis.workflow) ? analysis.workflow : [];
    renderWorkflowExplorer(workflow);
    renderArchitectureExplorer(analysis.architecture, workflow);

    // Technical Details Tab (hide blocks with no documented entries)
    const compBlock = document.getElementById("pw-components-block");
    const compList = document.getElementById("pw-components-list");
    const comps = Array.isArray(analysis.key_components) ? analysis.key_components : [];
    if (compBlock) compBlock.classList.toggle("hidden", !comps.length);
    compList.innerHTML = comps
      .map(
        (c) => `
          <div class="component-item">
            <div style="font-weight:600;margin-bottom:4px;">${escapeHtml(c.name)}</div>
            <div style="font-size:0.84rem;color:var(--muted);">${escapeHtml(c.purpose || "")}</div>
          </div>`
      )
      .join("");

    const decisions = Array.isArray(analysis.technical_decisions) ? analysis.technical_decisions : [];
    const decBlock = document.getElementById("pw-decisions-block");
    if (decBlock) decBlock.classList.toggle("hidden", !decisions.length);
    renderBulletList("pw-decisions-list", decisions, "No technical decisions documented.");

    const combinedChallenges = [
      ...(Array.isArray(analysis.challenges) ? analysis.challenges : []),
      ...(Array.isArray(analysis.limitations) ? analysis.limitations : []),
    ];
    const chalBlock = document.getElementById("pw-challenges-block");
    if (chalBlock) chalBlock.classList.toggle("hidden", !combinedChallenges.length);
    renderBulletList("pw-challenges-list", combinedChallenges, "No challenges or limitations documented.");

    const futureItems = Array.isArray(analysis.future_improvements) ? analysis.future_improvements : [];
    const futBlock = document.getElementById("pw-future-block");
    if (futBlock) futBlock.classList.toggle("hidden", !futureItems.length);
    renderBulletList("pw-future-list", futureItems, "No future improvements documented.");

    // Repository & Simulation Tab
    setupWorkspaceLiveDemo(repo.demo_url);
    renderSimulation(analysis.demo_simulation);

    const filesList = document.getElementById("pw-files-list");
    const displayFiles =
      Array.isArray(analysis.source_files) && analysis.source_files.length
        ? analysis.source_files
        : files;
    filesList.innerHTML = displayFiles.length
      ? displayFiles.map((f) => `<li>${escapeHtml(f)}</li>`).join("")
      : "<li>File tree unavailable.</li>";

    const readmeLink = document.getElementById("pw-readme-link");
    const readmeExcerpt = document.getElementById("pw-readme-excerpt");
    if (readme.found && readme.html_url) {
      readmeLink.href = readme.html_url;
      readmeLink.classList.remove("hidden");
    } else {
      readmeLink.classList.add("hidden");
    }
    readmeExcerpt.textContent = readme.found
      ? readme.excerpt
      : readme.reason || "No README found in this repository.";

    // Save AI context for Ask Akshat AI
    state.activeContext = {
      project_name: analysis.project_name || repo.name,
      overview: analysis.overview || repo.description,
      problem: analysis.problem || null,
      solution: analysis.solution || null,
      technologies: techs,
      workflow: workflow,
      architecture: analysis.architecture || [],
    };
    updateAIContextBadge();
  }

  function renderBulletList(elementId, items, emptyMessage) {
    const el = document.getElementById(elementId);
    if (!el) return;
    if (Array.isArray(items) && items.length) {
      el.innerHTML = items.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
    } else {
      el.innerHTML = `<li class="mono text-muted">${escapeHtml(emptyMessage)}</li>`;
    }
  }

  async function openProjectWorkspace(repoName, forceRefresh = false, sourceCardEl = null) {
    if (!repoName) return;
    state.activeRepo = repoName;

    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (sourceCardEl && !prefersReduced) {
      sourceCardEl.classList.add("inspecting");
      await new Promise((resolve) => setTimeout(resolve, 220));
      sourceCardEl.classList.remove("inspecting");
    }

    const overlay = document.getElementById("project-workspace-overlay");
    const loadingEl = document.getElementById("pw-loading");
    const errorEl = document.getElementById("pw-error");
    const contentEl = document.getElementById("pw-content");

    overlay.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    loadingEl.classList.remove("hidden");
    errorEl.classList.add("hidden");
    contentEl.classList.add("hidden");
    document.getElementById("pw-title").textContent = repoName;
    setWorkspaceTab("overview");

    if (window.location.hash !== `#project=${encodeURIComponent(repoName)}`) {
      history.replaceState(null, "", `#project=${encodeURIComponent(repoName)}`);
    }

    try {
      const url = forceRefresh
        ? `/api/projects/${encodeURIComponent(repoName)}/workspace?refresh=true`
        : `/api/projects/${encodeURIComponent(repoName)}/workspace`;
      const res = await fetch(url);
      const data = await res.json();

      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Failed to load repository workspace.");
      }

      renderWorkspaceData(data);
      loadingEl.classList.add("hidden");
      contentEl.classList.remove("hidden");
      contentEl.querySelectorAll(".pw-block").forEach((blk, idx) => {
        blk.classList.remove("pw-stagger");
        void blk.offsetWidth;
        blk.style.animationDelay = `${Math.min(idx * 45, 220)}ms`;
        blk.classList.add("pw-stagger");
      });
    } catch (err) {
      console.error(err);
      loadingEl.classList.add("hidden");
      errorEl.classList.remove("hidden");
      document.getElementById("pw-error-message").textContent =
        err.message || "Unexpected error loading workspace.";
    }
  }

  function closeProjectWorkspace() {
    const overlay = document.getElementById("project-workspace-overlay");
    if (!overlay || overlay.classList.contains("hidden")) return;
    overlay.classList.add("hidden");
    document.body.style.overflow = "";
    state.activeRepo = null;
    state.activeContext = null;
    updateAIContextBadge();
    if (window.location.hash.startsWith("#project=")) {
      history.replaceState(null, "", window.location.pathname);
    }
  }

  function setupProjectWorkspace() {
    const overlay = document.getElementById("project-workspace-overlay");
    const closeBtn = document.getElementById("pw-close-btn");
    const refreshBtn = document.getElementById("pw-refresh-btn");
    const askAiBtn = document.getElementById("pw-ask-ai-btn");

    if (closeBtn) closeBtn.addEventListener("click", closeProjectWorkspace);
    if (overlay) {
      overlay.addEventListener("click", (e) => {
        if (e.target === overlay) closeProjectWorkspace();
      });
    }
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () => {
        if (state.activeRepo) openProjectWorkspace(state.activeRepo, true);
      });
    }
    if (askAiBtn) {
      askAiBtn.addEventListener("click", () => {
        const panel = document.getElementById("ai-chat-panel");
        const input = document.getElementById("ai-chat-input");
        if (panel) panel.classList.remove("hidden");
        if (input) input.focus();
      });
    }

    document.querySelectorAll(".pw-tab[data-pw-tab]").forEach((tab) => {
      tab.addEventListener("click", () => {
        setWorkspaceTab(tab.getAttribute("data-pw-tab"));
      });
    });

    // Support shareable #project=<repo> URLs
    const hash = window.location.hash || "";
    if (hash.startsWith("#project=")) {
      const repoName = decodeURIComponent(hash.replace("#project=", ""));
      if (repoName) openProjectWorkspace(repoName);
    }
  }

  /* =====================
     4. GitHub Stats
     ===================== */
  async function loadGitStats() {
    const grid = document.getElementById("git-stats-grid");
    if (!grid) return;

    try {
      const res = await fetch("/api/git_stats");
      if (!res.ok) throw new Error("Failed to fetch stats");
      const stats = await res.json();

      const items = [
        { label: "PUBLIC REPOS", value: stats.public_repos ?? stats.repositories ?? "0" },
        { label: "TOTAL STARS", value: stats.stars ?? "0" },
        { label: "TOP LANGUAGE", value: stats.top_language || "N/A" },
        { label: "FOLLOWERS", value: stats.followers ?? "0" },
        {
          label: "LAST PUSH",
          value: stats.last_commit ? new Date(stats.last_commit).toLocaleDateString() : "N/A",
        },
        {
          label: "JOINED GITHUB",
          value: stats.created_at ? new Date(stats.created_at).getFullYear() : "N/A",
        },
      ];

      grid.innerHTML = items
        .map(
          (item) => `
          <div class="surface-box stat-card">
            <div class="stat-label mono">${item.label}</div>
            <div class="stat-value mono">${escapeHtml(String(item.value))}</div>
          </div>`
        )
        .join("");
    } catch (err) {
      console.error(err);
      grid.innerHTML =
        '<div class="surface-box stat-card mono text-muted">GitHub stats unavailable.</div>';
    }
  }

  /* =====================
     5. Command Palette (Ctrl + K)
     ===================== */
  function buildCommandItems(filterText) {
    const q = (filterText || "").trim().toLowerCase();
    const baseItems = [
      { label: "Go to Overview / Control Deck", type: "Section", action: () => scrollToSection("overview") },
      { label: "Go to About & Skills", type: "Section", action: () => scrollToSection("about") },
      { label: "Go to Technology Relationship Map", type: "Section", action: () => scrollToSection("tech-map") },
      { label: "Go to Projects Workbench", type: "Section", action: () => scrollToSection("projects") },
      { label: "Go to Certificates", type: "Section", action: () => scrollToSection("certificates") },
      { label: "Go to GitHub & LeetCode", type: "Section", action: () => scrollToSection("github-activity") },
      { label: "Go to Education & Evolution Timeline", type: "Section", action: () => scrollToSection("education") },
      { label: "Go to Engineering Journal / Log", type: "Section", action: () => scrollToSection("engineering-log") },
      { label: "Go to Contact Console", type: "Section", action: () => scrollToSection("contact") },
      { label: "Open Command Centre (Admin)", type: "Admin", action: () => (window.location.href = "/admin") },
      {
        label: "Open GitHub Profile",
        type: "External",
        action: () => window.open(`https://github.com/${window.WORKSPACE_CONFIG.githubUsername}`, "_blank"),
      },
      {
        label: "Open LinkedIn Profile",
        type: "External",
        action: () => window.open("https://www.linkedin.com/in/akshatsahay72/", "_blank"),
      },
    ];

    const projectItems = state.projects.map((repo) => ({
      label: `Open Project: ${repo.name}`,
      type: repo.language || "Project",
      action: () => openProjectWorkspace(repo.name),
    }));

    const combined = [...projectItems, ...baseItems];
    if (!q) return combined.slice(0, 12);
    return combined.filter((item) => item.label.toLowerCase().includes(q)).slice(0, 12);
  }

  function renderCommandResults() {
    const container = document.getElementById("cmd-palette-results");
    if (!container) return;
    container.innerHTML = "";

    if (!state.cmdItems.length) {
      container.innerHTML = '<div class="cmd-item mono text-muted">No matching commands.</div>';
      return;
    }

    state.cmdItems.forEach((item, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `cmd-item ${idx === state.cmdIndex ? "selected" : ""}`;
      btn.innerHTML = `
        <span>${escapeHtml(item.label)}</span>
        <span class="cmd-item-type mono">${escapeHtml(item.type)}</span>
      `;
      btn.addEventListener("click", () => {
        closeCommandPalette();
        item.action();
      });
      container.appendChild(btn);
    });
  }

  function openCommandPalette() {
    const overlay = document.getElementById("command-palette-overlay");
    const input = document.getElementById("cmd-palette-input");
    if (!overlay || !input) return;
    overlay.classList.remove("hidden");
    input.value = "";
    state.cmdIndex = 0;
    state.cmdItems = buildCommandItems("");
    renderCommandResults();
    input.focus();
  }

  function closeCommandPalette() {
    const overlay = document.getElementById("command-palette-overlay");
    if (overlay) overlay.classList.add("hidden");
  }

  function setupCommandPalette() {
    const overlay = document.getElementById("command-palette-overlay");
    const input = document.getElementById("cmd-palette-input");
    const triggers = ["sidebar-cmd-btn", "mobile-cmd-btn", "overview-cmd-btn"];

    triggers.forEach((id) => {
      const btn = document.getElementById(id);
      if (btn) btn.addEventListener("click", openCommandPalette);
    });

    if (overlay) {
      overlay.addEventListener("click", (e) => {
        if (e.target === overlay) closeCommandPalette();
      });
    }

    if (input) {
      input.addEventListener("input", () => {
        state.cmdIndex = 0;
        state.cmdItems = buildCommandItems(input.value);
        renderCommandResults();
      });
      input.addEventListener("keydown", (e) => {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          if (state.cmdItems.length) {
            state.cmdIndex = (state.cmdIndex + 1) % state.cmdItems.length;
            renderCommandResults();
          }
        } else if (e.key === "ArrowUp") {
          e.preventDefault();
          if (state.cmdItems.length) {
            state.cmdIndex = (state.cmdIndex - 1 + state.cmdItems.length) % state.cmdItems.length;
            renderCommandResults();
          }
        } else if (e.key === "Enter") {
          e.preventDefault();
          const selected = state.cmdItems[state.cmdIndex];
          if (selected) {
            closeCommandPalette();
            selected.action();
          }
        }
      });
    }

    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (overlay && overlay.classList.contains("hidden")) {
          openCommandPalette();
        } else {
          closeCommandPalette();
        }
      } else if (e.key === "Escape") {
        if (overlay && !overlay.classList.contains("hidden")) {
          closeCommandPalette();
        } else {
          closeProjectWorkspace();
        }
      }
    });
  }

  /* =====================
     6. Contact Form
     ===================== */
  function setupContactForm() {
    const form = document.getElementById("contact-form");
    const statusEl = document.getElementById("contact-status");
    const submitBtn = document.getElementById("submitBtn");
    if (!form || !statusEl) return;

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const formData = new FormData(form);
      const payload = {
        name: formData.get("name") || "",
        email: formData.get("email") || "",
        message: formData.get("message") || "",
      };

      if (submitBtn) submitBtn.disabled = true;
      statusEl.textContent = "Sending...";
      statusEl.className = "contact-status mono";

      try {
        const res = await fetch("/contact", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data.ok) {
          statusEl.textContent = data.error || "Failed to send message.";
          statusEl.classList.add("error");
        } else {
          statusEl.textContent = "Message sent successfully. I will get back to you soon.";
          statusEl.classList.add("success");
          form.reset();
        }
      } catch (err) {
        console.error(err);
        statusEl.textContent = "Network error sending message.";
        statusEl.classList.add("error");
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    });
  }

  /* =====================
     7. Context-Aware AI Assistant
     ===================== */
  function updateAIContextBadge() {
    const badge = document.getElementById("ai-context-badge");
    if (!badge) return;
    if (state.activeContext && state.activeContext.project_name) {
      badge.textContent = `Active Context: ${state.activeContext.project_name}`;
      badge.classList.remove("hidden");
    } else {
      badge.classList.add("hidden");
    }
  }

  function setupAIChatbot() {
    const toggleBtn = document.getElementById("ai-chat-toggle");
    const closeBtn = document.getElementById("ai-chat-close");
    const panel = document.getElementById("ai-chat-panel");
    const messagesContainer = document.getElementById("ai-chat-messages");
    const inputField = document.getElementById("ai-chat-input");
    const sendBtn = document.getElementById("ai-chat-send");
    let hasOpened = false;

    if (!toggleBtn || !panel || !messagesContainer || !inputField || !sendBtn) return;

    function toggleChat() {
      panel.classList.toggle("hidden");
      if (!panel.classList.contains("hidden")) {
        inputField.focus();
        if (!hasOpened) {
          hasOpened = true;
          appendMessage(
            "bot",
            "Hi! Ask me about Akshat's background, skills, or any project you open in the workspace."
          );
        }
      }
    }

    toggleBtn.addEventListener("click", toggleChat);
    if (closeBtn) closeBtn.addEventListener("click", toggleChat);

    function appendMessage(sender, text) {
      const msgDiv = document.createElement("div");
      msgDiv.className = `ai-msg ${sender}`;
      msgDiv.textContent = text;
      messagesContainer.appendChild(msgDiv);
      messagesContainer.scrollTop = messagesContainer.scrollHeight;
    }

    function showTypingIndicator() {
      const typingDiv = document.createElement("div");
      typingDiv.className = "ai-msg bot ai-typing";
      typingDiv.id = "ai-typing-indicator";
      typingDiv.innerHTML =
        '<div class="ai-dot"></div><div class="ai-dot"></div><div class="ai-dot"></div>';
      messagesContainer.appendChild(typingDiv);
      messagesContainer.scrollTop = messagesContainer.scrollHeight;
    }

    function removeTypingIndicator() {
      const indicator = document.getElementById("ai-typing-indicator");
      if (indicator) indicator.remove();
    }

    async function sendMessage() {
      const text = inputField.value.trim();
      if (!text) return;

      inputField.value = "";
      appendMessage("user", text);
      showTypingIndicator();

      try {
        const res = await fetch("/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message: text,
            context: state.activeContext,
          }),
        });
        const data = await res.json().catch(() => ({}));
        removeTypingIndicator();

        if (!res.ok || !data.ok) {
          appendMessage("error", data.error || "Unable to reach AI service.");
        } else {
          appendMessage("bot", data.reply);
        }
      } catch (err) {
        console.error(err);
        removeTypingIndicator();
        appendMessage("error", "Network error. Please try again.");
      }
    }

    sendBtn.addEventListener("click", sendMessage);
    inputField.addEventListener("keydown", (e) => {
      if (e.key === "Enter") sendMessage();
    });
  }

  /* =====================
     Helpers & Init
     ===================== */
  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  /* =====================
     8. Hero Schematic & Engineering Log Accordion
     ===================== */
  function setupHeroSchematic() {
    const schematic = document.getElementById("hero-schematic");
    const readout = document.getElementById("schematic-readout");
    const detail = document.getElementById("schematic-detail");
    const nodes = document.querySelectorAll(".schematic-node-group[data-id]");
    const links = document.querySelectorAll(".schematic-link[data-nodes]");
    if (!readout || !nodes.length) return;

    function activateNode(nodeEl) {
      const id = nodeEl.getAttribute("data-id");
      const title = nodeEl.getAttribute("data-title") || "System Node";
      const desc = nodeEl.getAttribute("data-detail") || "";

      nodes.forEach((n) => n.classList.toggle("active", n === nodeEl));
      links.forEach((l) => {
        const pair = (l.getAttribute("data-nodes") || "").split(",");
        l.classList.toggle("link-active", pair.includes(id));
      });
      readout.textContent = title;
      if (detail) detail.textContent = desc;
    }

    nodes.forEach((node) => {
      node.addEventListener("mouseenter", () => activateNode(node));
      node.addEventListener("click", () => activateNode(node));
    });

    // Subtle cursor parallax (respects reduced-motion)
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (schematic && !prefersReduced) {
      schematic.addEventListener("mousemove", (e) => {
        const rect = schematic.getBoundingClientRect();
        const dx = ((e.clientX - rect.left) / rect.width - 0.5) * 6;
        const dy = ((e.clientY - rect.top) / rect.height - 0.5) * 6;
        schematic.style.transform = `perspective(700px) rotateY(${dx}deg) rotateX(${-dy}deg)`;
      });
      schematic.addEventListener("mouseleave", () => {
        schematic.style.transform = "";
      });
    }
  }

  function setupEngineeringLog() {
    document.querySelectorAll(".log-entry-trigger").forEach((trigger) => {
      trigger.addEventListener("click", () => {
        const row = trigger.closest(".log-entry-row");
        if (!row) return;
        const body = row.querySelector(".log-entry-body");
        const chevron = trigger.querySelector(".log-chevron");
        if (!body) return;
        const isOpen = !body.classList.contains("hidden");
        body.classList.toggle("hidden", isOpen);
        trigger.setAttribute("aria-expanded", String(!isOpen));
        if (chevron) chevron.textContent = isOpen ? "+" : "−";
      });
    });
  }

  /* =====================
     9. Workshop 4.0 Intelligence Modules (Tech Map, Timeline, Journal, X-Ray Zoom)
     ===================== */
  async function loadTechnologyMap() {
    const pillsEl = document.getElementById("tech-map-pills");
    const projectsEl = document.getElementById("tech-map-projects");
    if (!pillsEl || !projectsEl) return;

    try {
      const res = await fetch("/api/technologies");
      if (!res.ok) throw new Error("Failed to fetch technology map");
      const data = await res.json();
      const techs = Array.isArray(data.technologies) ? data.technologies : [];

      if (!techs.length) {
        pillsEl.innerHTML = '<span class="mono text-muted">No verified technologies synced yet.</span>';
        return;
      }

      pillsEl.innerHTML = "";
      function selectTech(item, activeBtn) {
        pillsEl.querySelectorAll(".filter-pill").forEach((b) => b.classList.remove("active"));
        activeBtn.classList.add("active");
        projectsEl.innerHTML = "";

        (item.projects || []).forEach((p) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "tech-proj-chip mono";
          btn.innerHTML = `<span>${escapeHtml(p.name)}</span><span style="color:var(--accent);">★ ${p.stars || 0}</span><span style="color:var(--muted);">→</span>`;
          btn.addEventListener("click", () => openProjectWorkspace(p.name));
          projectsEl.appendChild(btn);
        });
      }

      techs.slice(0, 14).forEach((item, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "filter-pill mono";
        btn.textContent = `${item.technology} (${item.project_count})`;
        btn.title = item.evidence;
        btn.addEventListener("click", () => selectTech(item, btn));
        pillsEl.appendChild(btn);
        if (idx === 0) selectTech(item, btn);
      });
    } catch (err) {
      console.error(err);
      pillsEl.innerHTML = '<span class="mono text-muted">Technology map unavailable.</span>';
    }
  }

  function setupEvolutionTimeline() {
    const filters = document.getElementById("timeline-filters");
    const listEl = document.getElementById("evolution-timeline-list");
    if (!filters || !listEl) return;

    async function loadTimeline(category) {
      try {
        const url = category && category !== "all"
          ? `/api/timeline?category=${encodeURIComponent(category)}`
          : "/api/timeline";
        const res = await fetch(url);
        if (!res.ok) throw new Error("Failed timeline");
        const events = await res.json();
        if (!Array.isArray(events) || !events.length) {
          listEl.innerHTML = '<div class="surface-box mono text-muted">No milestones in this category.</div>';
          return;
        }
        listEl.innerHTML = events
          .map(
            (ev) => `
            <div class="timeline-entry">
              <div class="timeline-marker"></div>
              <div class="surface-box timeline-body">
                <div class="timeline-top">
                  <h3>${escapeHtml(ev.title)}</h3>
                  <span class="mono timeline-date">${escapeHtml(ev.date)} · ${escapeHtml(ev.category.toUpperCase())}</span>
                </div>
                <p class="timeline-org">${escapeHtml(ev.organization || "")}</p>
                ${ev.detail ? `<p class="timeline-score mono">${escapeHtml(ev.detail)}</p>` : ""}
                ${ev.url ? `<a href="${escapeHtml(ev.url)}" target="_blank" rel="noreferrer" class="mono text-accent" style="font-size:0.78rem;">Source Evidence ↗</a>` : ""}
              </div>
            </div>`
          )
          .join("");
      } catch (err) {
        console.error(err);
      }
    }

    filters.querySelectorAll("[data-tl-cat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        filters.querySelectorAll("[data-tl-cat]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        loadTimeline(btn.getAttribute("data-tl-cat"));
      });
    });

    loadTimeline("all");
  }

  async function loadEngineeringJournal() {
    const listEl = document.getElementById("engineering-log-list");
    if (!listEl) return;
    try {
      const res = await fetch("/api/journal");
      if (!res.ok) return;
      const entries = await res.json();
      if (!Array.isArray(entries) || !entries.length) return;

      listEl.innerHTML = entries
        .map((entry, idx) => {
          const originBadge = entry.origin === "auto_github" ? "AUTO // GITHUB" : "MANUAL";
          const detailsHtml = Array.isArray(entry.details) && entry.details.length
            ? `<ul class="log-details">${entry.details.map((d) => `<li>${escapeHtml(d)}</li>`).join("")}</ul>`
            : "";
          return `
            <article class="log-entry-row">
              <button type="button" class="log-entry-trigger" aria-expanded="${idx === 0 ? "true" : "false"}">
                <div class="log-entry-head">
                  <span class="log-id mono">${escapeHtml(String(entry.id || "").toUpperCase())}</span>
                  <span class="log-date mono">${escapeHtml(entry.date || "")}</span>
                  <span class="badge mono">${escapeHtml(entry.tag || "")}</span>
                  <span class="badge mono">${originBadge}</span>
                  <h3 class="log-title">${escapeHtml(entry.title || "")}</h3>
                </div>
                <span class="log-chevron mono">${idx === 0 ? "−" : "+"}</span>
              </button>
              <div class="log-entry-body ${idx === 0 ? "" : "hidden"}">
                <p class="log-summary">${escapeHtml(entry.summary || "")}</p>
                ${detailsHtml}
              </div>
            </article>`;
        })
        .join("");
      setupEngineeringLog();
    } catch (err) {
      console.error(err);
    }
  }

  function setupArchZoomControls() {
    const svg = document.getElementById("pw-arch-svg");
    const zoomIn = document.getElementById("pw-arch-zoom-in");
    const zoomOut = document.getElementById("pw-arch-zoom-out");
    const reset = document.getElementById("pw-arch-zoom-reset");
    if (!svg) return;
    let scale = 1;
    function applyZoom() {
      svg.style.transform = `scale(${scale.toFixed(2)})`;
    }
    if (zoomIn) zoomIn.addEventListener("click", () => { scale = Math.min(1.8, scale + 0.2); applyZoom(); });
    if (zoomOut) zoomOut.addEventListener("click", () => { scale = Math.max(0.7, scale - 0.2); applyZoom(); });
    if (reset) reset.addEventListener("click", () => { scale = 1; applyZoom(); });
  }

  document.addEventListener("DOMContentLoaded", () => {
    setupNavigation();
    setupHeroSchematic();
    setupEngineeringLog();
    setupExplorerControls();
    setupProjectWorkspace();
    setupArchZoomControls();
    setupCommandPalette();
    setupContactForm();
    setupAIChatbot();
    loadProjects();
    loadGitStats();
    loadTechnologyMap();
    setupEvolutionTimeline();
    loadEngineeringJournal();
  });
})();
