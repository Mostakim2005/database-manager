"use strict";
/* ==========================================================================
   GameRank — js/awards.js
   15-Year Game Awards (2011-2026) Browser, Console-Exclusive Port Watcher &
   Coherent Vega 7 / Upgrade-GPU Compatibility Scoring.
   Strictly safe DOM construction (createElement + textContent, zero innerHTML).
   ========================================================================== */

(function () {
  var awardsState = {
    loaded: false,
    items: [],
    search: "",
    year: "all",
    result: "all",
    pcStatus: "all",
    catalogLink: "all",
    gpu: "none",
    portTimer: null
  };

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function pcStatusLabel(status) {
    if (status === "native_pc") return "Native PC";
    if (status === "official_pc_port") return "Official PC Port";
    if (status === "unofficial_pc_port") return "Unofficial PC Port";
    return "Console Exclusive";
  }

  function pcStatusClass(status) {
    if (status === "native_pc") return "badge-port-native";
    if (status === "official_pc_port") return "badge-port-official";
    if (status === "unofficial_pc_port") return "badge-port-unofficial";
    return "badge-console-only";
  }

  function computeAwardCompat(item) {
    if (!item || item.pc_status === "console_exclusive" || item.gpuMinTier === null || item.gpuMinTier === undefined) {
      return null;
    }
    var synthetic = {
      id: item.catalog_game_id || item.id,
      name: item.game_title,
      gpuMinTier: Number(item.gpuMinTier),
      gpuRecTier: Number(item.gpuRecTier !== null && item.gpuRecTier !== undefined ? item.gpuRecTier : item.gpuMinTier),
      cpuDemand: item.cpuDemand || "medium",
      installGB: Number(item.installGB || 25),
      size: item.installGB ? { install: "~" + Math.round(Number(item.installGB)) + " GB" } : null,
      specs: item.specs || {
        min: { gpu: "Tier " + item.gpuMinTier, ram: "8 GB" },
        rec: { gpu: "Tier " + (item.gpuRecTier || item.gpuMinTier), ram: "16 GB" }
      }
    };
    if (awardsState.gpu !== "none" && typeof window.computeUpgradedCompat === "function") {
      return window.computeUpgradedCompat(synthetic, awardsState.gpu);
    }
    if (typeof window.computeCompat === "function") {
      return window.computeCompat(synthetic);
    }
    return null;
  }

  function populateGpuDropdown() {
    var libGpu = document.getElementById("gpu");
    var awGpu = document.getElementById("awards-gpu");
    if (!libGpu || !awGpu) return;
    awGpu.replaceChildren();
    Array.prototype.forEach.call(libGpu.options, function (opt) {
      var clone = document.createElement("option");
      clone.value = opt.value;
      clone.textContent = opt.textContent;
      awGpu.appendChild(clone);
    });
    awGpu.value = awardsState.gpu;
  }

  function populateYears() {
    var sel = document.getElementById("awards-year");
    if (!sel) return;
    var years = {};
    awardsState.items.forEach(function (it) {
      if (it.year) years[it.year] = true;
    });
    var sorted = Object.keys(years).map(Number).sort(function (a, b) { return b - a; });
    sel.replaceChildren();
    sel.appendChild(el("option", "", "All years (2011-2026)"));
    sel.lastChild.value = "all";
    sorted.forEach(function (y) {
      var o = el("option", "", String(y));
      o.value = String(y);
      sel.appendChild(o);
    });
    sel.value = awardsState.year;
  }

  function filteredAwards() {
    var q = awardsState.search.trim().toLowerCase();
    return awardsState.items.filter(function (it) {
      if (awardsState.year !== "all" && String(it.year) !== awardsState.year) return false;
      if (awardsState.result === "goty_winner" && it.goty_status !== "goty_winner") return false;
      if (awardsState.result === "goty_any" && it.goty_status !== "goty_winner" && it.goty_status !== "goty_nominee") return false;
      if (awardsState.result === "winner" && it.result !== "winner") return false;
      if (awardsState.result === "nominee" && it.result !== "nominee") return false;
      if (awardsState.result === "featured" && it.result !== "featured") return false;
      if (awardsState.pcStatus !== "all" && it.pc_status !== awardsState.pcStatus) return false;
      if (awardsState.catalogLink === "linked" && !it.catalog_game_id) return false;
      if (awardsState.catalogLink === "benchmarked" && !it.hasBenchmarks) return false;
      if (awardsState.catalogLink === "unlinked" && it.catalog_game_id) return false;
      if (q) {
        var hay = [
          it.game_title || "",
          it.studio || "",
          (it.wins || []).join(" "),
          (it.nominations || []).join(" "),
          it.port_notes || ""
        ].join(" ").toLowerCase();
        if (hay.indexOf(q) < 0) return false;
      }
      return true;
    });
  }

  function renderStats(list) {
    var box = document.getElementById("awards-stats");
    if (!box) return;
    box.replaceChildren();
    var total = awardsState.items.length;
    var winners = list.filter(function (x) { return x.result === "winner"; }).length;
    var consoleOnly = list.filter(function (x) { return x.pc_status === "console_exclusive"; }).length;
    var ports = list.filter(function (x) { return x.pc_status === "official_pc_port" || x.pc_status === "unofficial_pc_port"; }).length;
    var inLib = list.filter(function (x) { return Boolean(x.catalog_game_id); }).length;

    function addStat(val, label) {
      var span = el("span");
      var strong = el("strong", "", val);
      span.appendChild(strong);
      span.appendChild(document.createTextNode(" " + label));
      box.appendChild(span);
    }
    addStat(list.length + " / " + total, "award entries");
    addStat(winners, "winners");
    addStat(consoleOnly, "console exclusives watched");
    addStat(ports, "PC ports detected");
    addStat(inLib, "linked to My Library / Vega 7");
  }

  function buildCover(item) {
    var wrap = el("div", "card-cover");
    if (item.steam_app_id) {
      var img = document.createElement("img");
      img.loading = "lazy";
      img.alt = item.game_title;
      img.src = "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/" + item.steam_app_id + "/header.jpg";
      img.addEventListener("error", function () {
        img.remove();
      });
      wrap.appendChild(img);
    } else {
      var ph = el("div", "award-cover-placeholder");
      ph.appendChild(el("span", "award-cover-year", item.event + " " + item.year));
      ph.appendChild(el("span", "award-cover-title", item.game_title));
      wrap.appendChild(ph);
    }
    wrap.appendChild(el("div", "cover-scrim-top"));
    wrap.appendChild(el("div", "cover-scrim-bot"));

    var tl = el("div", "cover-pill-tl");
    var yrBadge = el("span", "badge " + (item.goty_status === "goty_winner" ? "badge-goty" : (item.result === "winner" ? "badge-winner" : "")), item.year + (item.goty_status === "goty_winner" ? " GOTY" : (item.result === "winner" ? " Winner" : " Nominee")));
    tl.appendChild(yrBadge);
    wrap.appendChild(tl);

    var tr = el("div", "cover-pill-tr");
    var pcBadge = el("span", "badge " + pcStatusClass(item.pc_status), pcStatusLabel(item.pc_status));
    tr.appendChild(pcBadge);
    wrap.appendChild(tr);

    var compat = computeAwardCompat(item);
    if (compat) {
      var br = el("div", "cover-pill-br");
      var cBadge = el("span", "badge compat-" + compat.tier, compat.score + " " + (compat.tier === "great" ? "Great" : compat.tier === "ok" ? "OK" : "Struggles"));
      br.appendChild(cBadge);
      wrap.appendChild(br);
    }
    return wrap;
  }

  function renderAwardsList() {
    var container = document.getElementById("awards-results");
    var countEl = document.getElementById("awards-count");
    if (!container) return;
    var list = filteredAwards();
    renderStats(list);
    if (countEl) countEl.textContent = list.length + " / " + awardsState.items.length + " entries";

    container.replaceChildren();
    if (!list.length) {
      var empty = el("div", "empty-state");
      empty.appendChild(el("p", "", "No Game Awards entries match the active filters."));
      var btn = el("button", "", "Reset Game Awards filters");
      btn.type = "button";
      btn.addEventListener("click", resetAwardsFilters);
      empty.appendChild(btn);
      container.appendChild(empty);
      return;
    }

    var grid = el("div", "cards");
    list.slice(0, 180).forEach(function (it) {
      var card = el("article", "card row");
      card.tabIndex = 0;
      card.setAttribute("role", "button");
      card.appendChild(buildCover(it));

      var body = el("div", "card-body");
      var head = el("div", "card-h");
      head.appendChild(el("h3", "", it.game_title));

      var sub = el("div", "card-subtags");
      sub.appendChild(el("span", "", it.event + " " + it.year));
      if (it.studio) {
        sub.appendChild(el("span", "dot-sep", "\u00B7"));
        sub.appendChild(el("span", "", it.studio));
      }
      if (it.catalog_game_id) {
        sub.appendChild(el("span", "dot-sep", "\u00B7"));
        sub.appendChild(el("span", "strong", it.catalog_ownership === "owned" ? "In Library (Owned)" : "In Wishlist"));
      }
      head.appendChild(sub);
      body.appendChild(head);

      var bar = el("div", "hero-metrics-bar");
      var winCount = (it.wins || []).length;
      var nomCount = (it.nominations || []).length;
      var leftTxt = (winCount ? winCount + " Win" + (winCount > 1 ? "s" : "") : "0 Wins") + " \u00B7 " + nomCount + " Nom" + (nomCount !== 1 ? "s" : "");
      bar.appendChild(el("span", "hero-fps", leftTxt));
      var rightTxt = it.hasBenchmarks ? "8-GPU Benchmarked" : (it.installGB ? "~" + Math.round(it.installGB) + " GB" : (it.pc_status === "console_exclusive" ? "Watching Ports" : "Specs pending"));
      bar.appendChild(el("span", "hero-disk", rightTxt));
      body.appendChild(bar);

      var gridStats = el("div", "card-stats-grid");
      function addCell(k, v) {
        var c = el("div", "cs-cell");
        c.appendChild(el("span", "cs-k", k));
        c.appendChild(el("span", "cs-v", v));
        gridStats.appendChild(c);
      }
      var topCat = (it.wins && it.wins[0]) || (it.nominations && it.nominations[0]) || (it.featured_in && it.featured_in[0]) || "Featured";
      addCell("Top Cat.", topCat);
      addCell("Steam", it.priceUsd !== null && it.priceUsd !== undefined ? (it.priceUsd === 0 ? "Free" : "$" + Number(it.priceUsd).toFixed(2)) : (it.pc_status === "console_exclusive" ? "N/A" : "Unenriched"));
      addCell("Reviews", it.reviewScorePct ? it.reviewScorePct + "%" : "—");
      addCell("Players", it.currentPlayers !== null && it.currentPlayers !== undefined ? Number(it.currentPlayers).toLocaleString() : "—");
      body.appendChild(gridStats);

      var actions = el("div", "card-actions");
      var grp = el("div", "store-btn-group");
      if (it.steamUrl) {
        var a = el("a", "store-btn store-sm", "Steam");
        a.href = it.steamUrl;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.addEventListener("click", function (ev) { ev.stopPropagation(); });
        grp.appendChild(a);
      }
      if (it.port_notes) {
        grp.appendChild(el("span", "specs-hint", it.port_notes.slice(0, 42)));
      }
      actions.appendChild(grp);
      body.appendChild(actions);

      card.appendChild(body);
      card.addEventListener("click", function () { showAwardModal(it); });
      card.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          showAwardModal(it);
        }
      });
      grid.appendChild(card);
    });
    container.appendChild(grid);
  }

  function showAwardModal(item) {
    var modal = document.getElementById("detail");
    if (!modal) return;
    modal.replaceChildren();
    var inner = el("div", "modal-inner");
    var closeBtn = el("button", "modal-close", "\u00D7");
    closeBtn.type = "button";
    closeBtn.setAttribute("aria-label", "Close details");
    closeBtn.addEventListener("click", function () { modal.classList.remove("open"); });
    inner.appendChild(closeBtn);

    if (item.steam_app_id) {
      var banner = document.createElement("img");
      banner.className = "modal-hero-banner";
      banner.alt = item.game_title;
      banner.src = "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/" + item.steam_app_id + "/header.jpg";
      banner.addEventListener("error", function () { banner.remove(); });
      inner.appendChild(banner);
    }

    inner.appendChild(el("h2", "", item.game_title + " (" + item.event + " " + item.year + ")"));
    inner.appendChild(el("p", "muted", (item.studio ? item.studio + " \u00B7 " : "") + pcStatusLabel(item.pc_status)));

    var dgrid = el("div", "detail-grid");

    var awardsBlock = el("div", "block");
    awardsBlock.appendChild(el("strong", "", "Awards & Nominations"));
    var ul = el("ul");
    (item.wins || []).forEach(function (w) { ul.appendChild(el("li", "", "\uD83C\uDFC6 Winner: " + w)); });
    (item.nominations || []).forEach(function (n) { ul.appendChild(el("li", "", "Nominee: " + n)); });
    (item.featured_in || []).forEach(function (f) { ul.appendChild(el("li", "", "Featured: " + f)); });
    awardsBlock.appendChild(ul);
    dgrid.appendChild(awardsBlock);

    var compatBlock = el("div", "block");
    compatBlock.appendChild(el("strong", "", "PC Port & Hardware Compatibility"));
    var compat = computeAwardCompat(item);
    if (item.pc_status === "console_exclusive") {
      compatBlock.appendChild(el("p", "", "Currently marked Console Exclusive. Periodic Port Watch checks Steam, PCGamingWiki, and Web/Tavily for official or unofficial PC ports."));
    } else if (compat) {
      var activeLabel = awardsState.gpu !== "none" && window.UPGRADE_GPUS[awardsState.gpu]
        ? window.UPGRADE_GPUS[awardsState.gpu].name
        : "Vega 7 iGPU (Ryzen 5 5600GT)";
      compatBlock.appendChild(el("p", "gpu-active", activeLabel + ": " + compat.score + "/100 (" + compat.tier.toUpperCase() + ")"));
      var nUl = el("ul");
      compat.notes.forEach(function (nt) { nUl.appendChild(el("li", "", nt)); });
      compatBlock.appendChild(nUl);
    } else {
      compatBlock.appendChild(el("p", "", "PC release detected; Steam hardware specs not enriched yet (use Add to Wishlist or tga_ingest --enrich-steam)."));
    }
    if (item.port_notes) {
      compatBlock.appendChild(el("p", "", "Port Note: " + item.port_notes));
    }
    dgrid.appendChild(compatBlock);

    inner.appendChild(dgrid);

    if (item.catalog_game_id && window.GAME_BENCHMARKS_BY_ID && window.GAME_BENCHMARKS_BY_ID[item.catalog_game_id]) {
      var benches = window.GAME_BENCHMARKS_BY_ID[item.catalog_game_id];
      var tblTitle = el("h3", "", "Measured / Projected 8-GPU Ladder Benchmarks");
      inner.appendChild(tblTitle);
      var tbl = el("table", "specs-table");
      var thead = el("thead");
      var htr = el("tr");
      ["GPU", "Preset", "Avg FPS", "1% Low"].forEach(function (h) { htr.appendChild(el("th", "", h)); });
      thead.appendChild(htr);
      tbl.appendChild(thead);
      var tbody = el("tbody");
      benches.forEach(function (b) {
        var tr = el("tr");
        tr.appendChild(el("td", "", b.gpu_id));
        tr.appendChild(el("td", "", b.resolution + " " + b.preset));
        tr.appendChild(el("td", "", String(b.avg_fps)));
        tr.appendChild(el("td", "", String(b.low_1pct_fps)));
        tbody.appendChild(tr);
      });
      tbl.appendChild(tbody);
      inner.appendChild(tbl);
    }

    var actionBar = el("div", "card-actions");
    var btnRow = el("div", "store-btn-group");
    if (item.steamUrl) {
      var stLink = el("a", "store-btn", "Open Steam Page");
      stLink.href = item.steamUrl;
      stLink.target = "_blank";
      stLink.rel = "noopener noreferrer";
      btnRow.appendChild(stLink);
    }
    (item.port_sources || []).forEach(function (src) {
      if (src && src.url) {
        var pl = el("a", "store-btn store-alt", src.source || "Port Source");
        pl.href = src.url;
        pl.target = "_blank";
        pl.rel = "noopener noreferrer";
        btnRow.appendChild(pl);
      }
    });
    if (item.pc_status !== "console_exclusive" && !item.catalog_game_id) {
      var addBtn = el("button", "store-btn", "+ Add to Wishlist & GPU Catalog");
      addBtn.type = "button";
      addBtn.addEventListener("click", function () {
        addBtn.disabled = true;
        addBtn.textContent = "Adding...";
        fetch("/api/games/add-from-award", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ award_id: item.id })
        })
          .then(function (r) { return r.json(); })
          .then(function (res) {
            if (res && res.status === "ok" && res.game) {
              item.catalog_game_id = res.game.id;
              item.catalog_ownership = res.game.ownership;
              if (Array.isArray(window.GAMES)) {
                window.GAMES.push(res.game);
                if (typeof window.applyCompat === "function") window.applyCompat(window.GAMES);
              }
              addBtn.textContent = "Added to Wishlist!";
              renderAwardsList();
            } else {
              addBtn.disabled = false;
              addBtn.textContent = (res && res.error) ? res.error : "Add failed";
            }
          })
          .catch(function () {
            addBtn.disabled = false;
            addBtn.textContent = "Request failed";
          });
      });
      btnRow.appendChild(addBtn);
    }
    actionBar.appendChild(btnRow);
    inner.appendChild(actionBar);

    modal.appendChild(inner);
    modal.classList.add("open");
  }

  function resetAwardsFilters() {
    awardsState.search = "";
    awardsState.year = "all";
    awardsState.result = "all";
    awardsState.pcStatus = "all";
    awardsState.catalogLink = "all";
    var ids = { "awards-search": "", "awards-year": "all", "awards-result": "all", "awards-pc-status": "all", "awards-catalog-link": "all" };
    Object.keys(ids).forEach(function (id) {
      var node = document.getElementById(id);
      if (node) node.value = ids[id];
    });
    renderAwardsList();
  }

  function loadAwardsData() {
    fetch("/api/games/awards", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (rows) {
        awardsState.items = Array.isArray(rows) ? rows : [];
        awardsState.loaded = true;
        populateYears();
        populateGpuDropdown();
        renderAwardsList();
      })
      .catch(function () {
        renderAwardsList();
      });
  }

  function pollPortWatch() {
    var box = document.getElementById("awards-port-progress");
    var msgEl = document.getElementById("awards-port-msg");
    if (awardsState.portTimer) clearInterval(awardsState.portTimer);
    awardsState.portTimer = setInterval(function () {
      fetch("/api/games/awards/port-status", { cache: "no-store" })
        .then(function (r) { return r.json(); })
        .then(function (st) {
          if (msgEl) {
            msgEl.textContent = (st.done || 0) + "/" + (st.total || "?") + " \u00B7 " + (st.message || "");
          }
          if (!st.running) {
            clearInterval(awardsState.portTimer);
            awardsState.portTimer = null;
            if (box) setTimeout(function () { box.hidden = true; }, 2500);
            loadAwardsData();
          }
        })
        .catch(function () {
          clearInterval(awardsState.portTimer);
          awardsState.portTimer = null;
        });
    }, 900);
  }

  function switchMode(mode) {
    var libTab = document.getElementById("tab-library");
    var dealsTab = document.getElementById("tab-deals");
    var awTab = document.getElementById("tab-awards");
    var libControls = document.querySelector(".toolbar:not(#awards-toolbar):not(#deals-toolbar)");
    var libStats = document.getElementById("stats");
    var libAdv = document.getElementById("storage-advisor");
    var libMain = document.getElementById("results");
    var dealsSec = document.getElementById("deals-section");
    var awSec = document.getElementById("awards-section");

    var isAwards = mode === "awards";
    if (libTab) libTab.classList.toggle("active", mode === "library");
    if (dealsTab) dealsTab.classList.toggle("active", mode === "deals");
    if (awTab) awTab.classList.toggle("active", isAwards);
    if (libControls) libControls.hidden = mode !== "library";
    if (libStats) libStats.hidden = mode !== "library";
    if (libAdv) libAdv.hidden = mode !== "library";
    if (libMain) libMain.hidden = mode !== "library";
    if (dealsSec) dealsSec.hidden = mode !== "deals";
    if (awSec) awSec.hidden = !isAwards;

    if (isAwards) {
      var libGpu = document.getElementById("gpu");
      if (libGpu) awardsState.gpu = libGpu.value;
      if (!awardsState.loaded) loadAwardsData();
      else {
        populateGpuDropdown();
        renderAwardsList();
      }
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var libTab = document.getElementById("tab-library");
    var awTab = document.getElementById("tab-awards");
    if (libTab) libTab.addEventListener("click", function () { switchMode("library"); });
    if (awTab) awTab.addEventListener("click", function () { switchMode("awards"); });

    var sEl = document.getElementById("awards-search");
    if (sEl) sEl.addEventListener("input", function (e) { awardsState.search = e.target.value; renderAwardsList(); });

    [
      ["awards-year", "year"],
      ["awards-result", "result"],
      ["awards-pc-status", "pcStatus"],
      ["awards-catalog-link", "catalogLink"],
      ["awards-gpu", "gpu"]
    ].forEach(function (pair) {
      var node = document.getElementById(pair[0]);
      if (!node) return;
      node.addEventListener("change", function (e) {
        awardsState[pair[1]] = e.target.value;
        if (pair[1] === "gpu") {
          var libGpu = document.getElementById("gpu");
          if (libGpu && libGpu.value !== e.target.value) {
            libGpu.value = e.target.value;
            libGpu.dispatchEvent(new Event("change"));
          }
        }
        renderAwardsList();
      });
    });

    var resetBtn = document.getElementById("awards-reset");
    if (resetBtn) resetBtn.addEventListener("click", resetAwardsFilters);

    var checkBtn = document.getElementById("awards-check-ports");
    if (checkBtn) {
      checkBtn.addEventListener("click", function () {
        var box = document.getElementById("awards-port-progress");
        var msgEl = document.getElementById("awards-port-msg");
        if (box) box.hidden = false;
        if (msgEl) msgEl.textContent = "Starting PC port availability scan...";
        fetch("/api/games/awards/check-ports?async=true&limit=25", { method: "POST" })
          .then(function () { pollPortWatch(); })
          .catch(function () {
            if (msgEl) msgEl.textContent = "Failed to start port check.";
          });
      });
    }

    var cancelBtn = document.getElementById("awards-port-cancel");
    if (cancelBtn) {
      cancelBtn.addEventListener("click", function () {
        fetch("/api/games/awards/cancel", { method: "POST" }).catch(function () {});
      });
    }
  });
})();
