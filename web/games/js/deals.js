"use strict";
/* ==========================================================================
   GameRank — js/deals.js
   Deals Radar (BD/USD), Friend Ownership Tagging, Declarative Profile Editor,
   and Coherent Vega 7 / Upgrade-GPU Compatibility Scoring.
   Strictly safe DOM construction (createElement + textContent, zero innerHTML).
   ========================================================================== */

(function () {
  var dealsState = {
    loaded: false,
    updatedAt: null,
    deals: [],
    config: null,
    search: "",
    profile: "all",
    mode: "all",
    maxPrice: "",
    gpu: "none",
    hideFriendSolo: true,
    hideOwnedMe: true,
    atlOnly: false,
    awardsOnly: false,
    timer: null
  };

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function computeDealCompat(d) {
    if (!d || d.gpuMinTier === null || d.gpuMinTier === undefined) return null;
    var synthetic = {
      id: d.catalog_game_id || String(d.appid),
      name: d.title,
      gpuMinTier: Number(d.gpuMinTier),
      gpuRecTier: Number(d.gpuRecTier !== undefined && d.gpuRecTier !== null ? d.gpuRecTier : d.gpuMinTier),
      cpuDemand: d.cpuDemand || "medium",
      installGB: Number(d.installGB || 15),
      size: d.installGB ? { install: "~" + Math.round(Number(d.installGB)) + " GB" } : null,
      specs: d.specs || {
        min: { gpu: "Tier " + d.gpuMinTier, ram: "8 GB" },
        rec: { gpu: "Tier " + (d.gpuRecTier || d.gpuMinTier), ram: "16 GB" }
      }
    };
    if (dealsState.gpu !== "none" && typeof window.computeUpgradedCompat === "function") {
      return window.computeUpgradedCompat(synthetic, dealsState.gpu);
    }
    if (typeof window.computeCompat === "function") {
      return window.computeCompat(synthetic);
    }
    return null;
  }

  function syncGpuOptions() {
    var libGpu = document.getElementById("gpu");
    var dGpu = document.getElementById("deals-gpu");
    if (!libGpu || !dGpu) return;
    dGpu.replaceChildren();
    Array.prototype.forEach.call(libGpu.options, function (opt) {
      var o = document.createElement("option");
      o.value = opt.value;
      o.textContent = opt.textContent;
      dGpu.appendChild(o);
    });
    dGpu.value = dealsState.gpu;
  }

  function syncProfileDropdown() {
    var sel = document.getElementById("deals-profile");
    if (!sel) return;
    sel.replaceChildren();
    var allOpt = el("option", "", "All Rule Profiles");
    allOpt.value = "all";
    sel.appendChild(allOpt);
    var wlOpt = el("option", "", "Personal Wishlist");
    wlOpt.value = "wishlist";
    sel.appendChild(wlOpt);
    var ftOpt = el("option", "", "Free-to-Keep");
    ftOpt.value = "free_to_keep";
    sel.appendChild(ftOpt);
    if (dealsState.config && Array.isArray(dealsState.config.profiles)) {
      dealsState.config.profiles.forEach(function (p) {
        var o = el("option", "", p.label || p.id);
        o.value = p.id;
        sel.appendChild(o);
      });
    }
    sel.value = dealsState.profile;
  }

  function filteredDeals() {
    var q = dealsState.search.trim().toLowerCase();
    return dealsState.deals.filter(function (d) {
      if (dealsState.profile !== "all") {
        var matched = (d.matched_profiles || []).map(function (x) { return String(x).toLowerCase(); });
        if (matched.indexOf(dealsState.profile.toLowerCase()) < 0) return false;
      }
      if (dealsState.mode !== "all") {
        var modes = (d.play_modes || []).map(function (x) { return String(x).toLowerCase(); });
        if (!modes.some(function (m) { return m.indexOf(dealsState.mode) >= 0; })) return false;
      }
      if (dealsState.maxPrice) {
        var mp = parseFloat(dealsState.maxPrice);
        if (!isNaN(mp) && Number(d.price_usd || 0) > mp) return false;
      }
      if (dealsState.hideFriendSolo && d.friend_owned_solo) return false;
      if (dealsState.hideOwnedMe && (d.owned_by || []).indexOf("You") >= 0) return false;
      if (dealsState.atlOnly && !d.is_historical_low && !d.is_free_to_keep) return false;
      if (dealsState.awardsOnly && !(d.award_badges && d.award_badges.length)) return false;
      if (q) {
        var hay = [
          d.title || "",
          (d.tags || []).join(" "),
          (d.owned_by || []).join(" "),
          (d.matched_profiles || []).join(" ")
        ].join(" ").toLowerCase();
        if (hay.indexOf(q) < 0) return false;
      }
      return true;
    });
  }

  function renderDealsStats(list) {
    var box = document.getElementById("deals-stats");
    if (!box) return;
    box.replaceChildren();
    function addStat(val, label) {
      var sp = el("span");
      sp.appendChild(el("strong", "", val));
      sp.appendChild(document.createTextNode(" " + label));
      box.appendChild(sp);
    }
    var atl = list.filter(function (d) { return d.is_historical_low; }).length;
    var friendTagged = list.filter(function (d) { return (d.owned_by || []).some(function (o) { return o !== "You"; }); }).length;
    var awardHits = list.filter(function (d) { return d.award_badges && d.award_badges.length; }).length;
    addStat(list.length + " / " + dealsState.deals.length, "active deals");
    addStat(atl, "historical lows");
    addStat(friendTagged, "friend-owned");
    addStat(awardHits, "TGA/VGA honored");
    addStat(dealsState.updatedAt ? dealsState.updatedAt.replace("T", " ").replace("Z", " UTC") : "Not scanned yet", "last refresh");
  }

  function buildDealCover(d) {
    var wrap = el("div", "card-cover");
    var img = document.createElement("img");
    img.loading = "lazy";
    img.alt = d.title;
    img.src = "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/" + d.appid + "/header.jpg";
    img.addEventListener("error", function () { img.remove(); });
    wrap.appendChild(img);
    wrap.appendChild(el("div", "cover-scrim-top"));
    wrap.appendChild(el("div", "cover-scrim-bot"));

    var tl = el("div", "cover-pill-tl");
    var discTxt = d.is_free_to_keep ? "FREE" : ("-" + (d.discount_pct || 0) + "% · $" + Number(d.price_usd || 0).toFixed(2));
    tl.appendChild(el("span", "badge deal-badge-discount", discTxt));
    if (d.is_historical_low) {
      tl.appendChild(el("span", "badge deal-badge-atl", "ATL"));
    }
    wrap.appendChild(tl);

    var tr = el("div", "cover-pill-tr");
    if (d.owned_by && d.owned_by.length) {
      tr.appendChild(el("span", "badge deal-badge-friend", "Owned: " + d.owned_by.join(", ")));
    } else if (d.award_badges && d.award_badges.length) {
      tr.appendChild(el("span", "badge badge-goty", d.award_badges[0]));
    }
    wrap.appendChild(tr);

    var compat = computeDealCompat(d);
    if (compat) {
      var br = el("div", "cover-pill-br");
      br.appendChild(el("span", "badge compat-" + compat.tier, compat.score + " " + (compat.tier === "great" ? "Great" : compat.tier === "ok" ? "OK" : "Struggles")));
      wrap.appendChild(br);
    }
    return wrap;
  }

  function renderDealsList() {
    var box = document.getElementById("deals-results");
    var countEl = document.getElementById("deals-count");
    if (!box) return;
    var list = filteredDeals();
    renderDealsStats(list);
    if (countEl) countEl.textContent = list.length + " / " + dealsState.deals.length + " deals";

    box.replaceChildren();
    if (!list.length) {
      var empty = el("div", "empty-state");
      empty.appendChild(el("p", "", dealsState.deals.length ? "No deals match your current filters." : "No cached deals yet. Click 'Refresh Live Deals' to scan BD/USD Steam discounts."));
      var btn = el("button", "", dealsState.deals.length ? "Reset Deals filters" : "Refresh Live Deals Now");
      btn.type = "button";
      btn.addEventListener("click", function () {
        if (dealsState.deals.length) resetDealsFilters();
        else document.getElementById("deals-refresh").click();
      });
      empty.appendChild(btn);
      box.appendChild(empty);
      return;
    }

    var grid = el("div", "cards");
    list.forEach(function (d) {
      var card = el("article", "card row");
      card.tabIndex = 0;
      card.setAttribute("role", "button");
      card.appendChild(buildDealCover(d));

      var body = el("div", "card-body");
      var head = el("div", "card-h");
      head.appendChild(el("h3", "", d.title));
      var sub = el("div", "card-subtags");
      sub.appendChild(el("span", "", (d.matched_profiles || []).join(", ") || "Matched"));
      if (d.play_modes && d.play_modes.length) {
        sub.appendChild(el("span", "dot-sep", "\u00B7"));
        sub.appendChild(el("span", "", d.play_modes.slice(0, 3).join(", ")));
      }
      head.appendChild(sub);
      body.appendChild(head);

      var bar = el("div", "hero-metrics-bar");
      var retPct = (d.retention_ratio !== null && d.retention_ratio !== undefined) ? (" (" + Math.round(d.retention_ratio * 100) + "% peak)") : "";
      bar.appendChild(el("span", "hero-fps", Number(d.ccu || 0).toLocaleString() + " CCU" + retPct));
      bar.appendChild(el("span", "hero-disk", d.installGB ? "~" + Math.round(d.installGB) + " GB" : "PC"));
      body.appendChild(bar);

      var sg = el("div", "card-stats-grid");
      function cell(k, v) {
        var c = el("div", "cs-cell");
        c.appendChild(el("span", "cs-k", k));
        c.appendChild(el("span", "cs-v", v));
        sg.appendChild(c);
      }
      cell("Overall", (d.overall_review_pct || 0) + "% (" + Number(d.review_count || 0).toLocaleString() + ")");
      cell("Recent", (d.recent_review_pct || 0) + "%");
      cell("Playtime", d.median_playtime_hours ? d.median_playtime_hours + "h med." : "—");
      cell("Owners", (d.owned_by && d.owned_by.length) ? d.owned_by.join(", ") : "None");
      body.appendChild(sg);

      var actions = el("div", "card-actions");
      var grp = el("div", "store-btn-group");
      var a = el("a", "store-btn store-sm", "Steam");
      a.href = d.steam_url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.addEventListener("click", function (ev) { ev.stopPropagation(); });
      grp.appendChild(a);
      actions.appendChild(grp);
      body.appendChild(actions);

      card.appendChild(body);
      card.addEventListener("click", function () { showDealModal(d); });
      card.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          showDealModal(d);
        }
      });
      grid.appendChild(card);
    });
    box.appendChild(grid);
  }

  function showDealModal(d) {
    var modal = document.getElementById("detail");
    if (!modal) return;
    modal.replaceChildren();
    var inner = el("div", "modal-inner");
    var closeBtn = el("button", "modal-close", "\u00D7");
    closeBtn.type = "button";
    closeBtn.addEventListener("click", function () { modal.classList.remove("open"); });
    inner.appendChild(closeBtn);

    inner.appendChild(el("h2", "", d.title));
    inner.appendChild(el("p", "muted", "BD/USD Price: $" + Number(d.price_usd || 0).toFixed(2) + " (-" + (d.discount_pct || 0) + "%)" + (d.is_historical_low ? " · Historical Low" : "")));

    var dg = el("div", "detail-grid");
    var b1 = el("div", "block");
    b1.appendChild(el("strong", "", "Health, Reviews & Friend Ownership"));
    var ul1 = el("ul");
    ul1.appendChild(el("li", "", "Matched Profiles: " + ((d.matched_profiles || []).join(", ") || "None")));
    ul1.appendChild(el("li", "", "Play Modes: " + ((d.play_modes || []).join(", ") || "Unknown")));
    ul1.appendChild(el("li", "", "Live CCU: " + Number(d.ccu || 0).toLocaleString() + (d.players_peak ? " (Peak: " + Number(d.players_peak).toLocaleString() + ")" : "")));
    ul1.appendChild(el("li", "", "Reviews: " + (d.overall_review_pct || 0) + "% overall / " + (d.recent_review_pct || 0) + "% recent (" + Number(d.review_count || 0).toLocaleString() + ")"));
    ul1.appendChild(el("li", "", "Median Reviewer Playtime: " + (d.median_playtime_hours ? d.median_playtime_hours + " hrs" : "N/A")));
    ul1.appendChild(el("li", "", "Owned By: " + ((d.owned_by && d.owned_by.length) ? d.owned_by.join(", ") : "Neither you nor tracked friends")));
    b1.appendChild(ul1);
    dg.appendChild(b1);

    var b2 = el("div", "block");
    b2.appendChild(el("strong", "", "My PC & Upgrade GPU Compatibility"));
    var compat = computeDealCompat(d);
    if (compat) {
      var activeLabel = dealsState.gpu !== "none" && window.UPGRADE_GPUS[dealsState.gpu]
        ? window.UPGRADE_GPUS[dealsState.gpu].name
        : "Vega 7 iGPU (Ryzen 5 5600GT)";
      b2.appendChild(el("p", "gpu-active", activeLabel + ": " + compat.score + "/100 (" + compat.tier.toUpperCase() + ")"));
      var ul2 = el("ul");
      compat.notes.forEach(function (n) { ul2.appendChild(el("li", "", n)); });
      b2.appendChild(ul2);
    }
    b2.appendChild(el("p", "", "Tags: " + ((d.tags || []).join(", ") || "—")));
    dg.appendChild(b2);
    inner.appendChild(dg);

    var bar = el("div", "card-actions");
    var grp = el("div", "store-btn-group");
    var st = el("a", "store-btn", "Open Steam Store");
    st.href = d.steam_url;
    st.target = "_blank";
    st.rel = "noopener noreferrer";
    grp.appendChild(st);

    if (!d.catalog_game_id) {
      var addBtn = el("button", "store-btn", "+ Add to Wishlist & GPU Catalog");
      addBtn.type = "button";
      addBtn.addEventListener("click", function () {
        addBtn.disabled = true;
        addBtn.textContent = "Adding...";
        fetch("/api/games/add-from-deal", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ appid: d.appid, title: d.title })
        })
          .then(function (r) { return r.json(); })
          .then(function (res) {
            if (res && res.status === "ok" && res.game) {
              d.catalog_game_id = res.game.id;
              if (Array.isArray(window.GAMES)) {
                window.GAMES.push(res.game);
                if (typeof window.applyCompat === "function") window.applyCompat(window.GAMES);
              }
              addBtn.textContent = "Added to Wishlist!";
            } else {
              addBtn.disabled = false;
              addBtn.textContent = "Add failed";
            }
          })
          .catch(function () {
            addBtn.disabled = false;
            addBtn.textContent = "Request failed";
          });
      });
      grp.appendChild(addBtn);
    }
    bar.appendChild(grp);
    inner.appendChild(bar);

    modal.appendChild(inner);
    modal.classList.add("open");
  }

  function openProfileEditorModal() {
    var cfg = dealsState.config;
    if (!cfg) return;
    var draft = JSON.parse(JSON.stringify(cfg));
    var modal = document.getElementById("detail");
    if (!modal) return;
    modal.replaceChildren();
    var inner = el("div", "modal-inner");
    var closeBtn = el("button", "modal-close", "\u00D7");
    closeBtn.type = "button";
    closeBtn.addEventListener("click", function () { modal.classList.remove("open"); });
    inner.appendChild(closeBtn);

    inner.appendChild(el("h2", "", "Edit Deal Radar Filter Profiles"));
    inner.appendChild(el("p", "muted", "Changes validate and persist directly to data/games/deal_profiles.json."));

    var gBlock = el("div", "profile-editor-card");
    gBlock.appendChild(el("strong", "", "Global Gates"));
    var gGrid = el("div", "profile-editor-grid");

    function numField(label, obj, key, step) {
      var wrap = el("label", "profile-editor-field", label);
      var inp = document.createElement("input");
      inp.type = "number";
      if (step) inp.step = step;
      inp.value = obj[key] !== undefined ? obj[key] : 0;
      inp.addEventListener("change", function () { obj[key] = Number(inp.value); });
      wrap.appendChild(inp);
      return wrap;
    }

    function txtField(label, obj, key, isCsv) {
      var wrap = el("label", "profile-editor-field", label);
      var inp = document.createElement("input");
      inp.type = "text";
      inp.value = isCsv ? (obj[key] || []).join(", ") : (obj[key] || "");
      inp.addEventListener("change", function () {
        obj[key] = isCsv
          ? inp.value.split(",").map(function (s) { return s.trim(); }).filter(Boolean)
          : inp.value.trim();
      });
      wrap.appendChild(inp);
      return wrap;
    }

    gGrid.appendChild(txtField("Country", draft.globals, "country", false));
    gGrid.appendChild(numField("Max Price ($)", draft.globals, "max_price_usd", "0.5"));
    gGrid.appendChild(numField("Min Discount %", draft.globals, "min_discount_pct", "5"));
    gGrid.appendChild(txtField("Blocked Tags (CSV)", draft.globals, "blocked_tags", true));
    gBlock.appendChild(gGrid);
    inner.appendChild(gBlock);

    var listBox = el("div", "profile-editor-list");
    function renderEditorProfiles() {
      listBox.replaceChildren();
      draft.profiles.forEach(function (p) {
        var card = el("div", "profile-editor-card");
        var top = el("div", "card-actions");
        var chkWrap = el("label", "deal-toggle", "");
        var chk = document.createElement("input");
        chk.type = "checkbox";
        chk.checked = p.enabled !== false;
        chk.addEventListener("change", function () { p.enabled = chk.checked; });
        chkWrap.appendChild(chk);
        chkWrap.appendChild(document.createTextNode(" " + (p.label || p.id)));
        top.appendChild(chkWrap);
        card.appendChild(top);

        var pGrid = el("div", "profile-editor-grid");
        pGrid.appendChild(txtField("Label", p, "label", false));
        pGrid.appendChild(txtField("Match Tags (CSV)", p.match, "any_tags", true));
        pGrid.appendChild(txtField("Match Modes (CSV)", p.match, "any_modes", true));
        pGrid.appendChild(numField("Min CCU", p.rules, "min_ccu", "10"));
        pGrid.appendChild(numField("Min Retention (0-1)", p.rules, "min_retention_ratio", "0.05"));
        pGrid.appendChild(numField("Min Overall %", p.rules, "min_overall_review_pct", "1"));
        pGrid.appendChild(numField("Min Recent %", p.rules, "min_recent_review_pct", "1"));
        pGrid.appendChild(numField("Min Reviews", p.rules, "min_review_count", "10"));
        card.appendChild(pGrid);

        var spWrap = el("label", "deal-toggle", "");
        var spChk = document.createElement("input");
        spChk.type = "checkbox";
        spChk.checked = Boolean(p.rules.ignore_ccu_decay);
        spChk.addEventListener("change", function () { p.rules.ignore_ccu_decay = spChk.checked; });
        spWrap.appendChild(spChk);
        spWrap.appendChild(document.createTextNode(" Ignore CCU drop-off (Single-Player / Story safe)"));
        card.appendChild(spWrap);
        listBox.appendChild(card);
      });
    }
    renderEditorProfiles();
    inner.appendChild(listBox);

    var msgEl = el("p", "muted", "");
    inner.appendChild(msgEl);

    var footer = el("div", "card-actions");
    var addProfBtn = el("button", "store-btn store-alt", "+ Add Custom Profile");
    addProfBtn.type = "button";
    addProfBtn.addEventListener("click", function () {
      var n = draft.profiles.length + 1;
      draft.profiles.push({
        id: "custom_profile_" + n,
        label: "Custom Profile " + n,
        enabled: true,
        match: { any_tags: ["Indie"], any_modes: [], any_genres: [] },
        rules: {
          ignore_ccu_decay: true,
          min_ccu: 0,
          min_retention_ratio: 0.0,
          min_overall_review_pct: 80,
          min_recent_review_pct: 75,
          min_review_count: 100,
          min_median_playtime_hours: 0
        }
      });
      renderEditorProfiles();
    });

    var saveBtn = el("button", "store-btn", "Save Filter Profiles");
    saveBtn.type = "button";
    saveBtn.addEventListener("click", function () {
      saveBtn.disabled = true;
      msgEl.textContent = "Saving...";
      fetch("/api/games/deal-profiles", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(draft)
      })
        .then(function (r) { return r.json(); })
        .then(function (res) {
          saveBtn.disabled = false;
          if (res && res.status === "ok" && res.config) {
            dealsState.config = res.config;
            syncProfileDropdown();
            msgEl.textContent = "Saved deal_profiles.json! Click 'Refresh Live Deals' to re-score.";
          } else {
            msgEl.textContent = (res && res.error) ? res.error : "Save failed";
          }
        })
        .catch(function () {
          saveBtn.disabled = false;
          msgEl.textContent = "Save request failed";
        });
    });

    var grp = el("div", "store-btn-group");
    grp.appendChild(addProfBtn);
    grp.appendChild(saveBtn);
    footer.appendChild(grp);
    inner.appendChild(footer);

    modal.appendChild(inner);
    modal.classList.add("open");
  }

  function resetDealsFilters() {
    dealsState.search = "";
    dealsState.profile = "all";
    dealsState.mode = "all";
    dealsState.maxPrice = "";
    dealsState.hideFriendSolo = true;
    dealsState.hideOwnedMe = true;
    dealsState.atlOnly = false;
    dealsState.awardsOnly = false;
    document.getElementById("deals-search").value = "";
    document.getElementById("deals-profile").value = "all";
    document.getElementById("deals-mode").value = "all";
    document.getElementById("deals-max-price").value = "";
    document.getElementById("deals-hide-friend-solo").checked = true;
    document.getElementById("deals-hide-me").checked = true;
    document.getElementById("deals-atl-only").checked = false;
    document.getElementById("deals-awards-only").checked = false;
    renderDealsList();
  }

  function loadDealsAndConfig() {
    Promise.all([
      fetch("/api/games/deals", { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : {}; }),
      fetch("/api/games/deal-profiles", { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; })
    ])
      .then(function (pair) {
        var dRes = pair[0] || {};
        dealsState.deals = Array.isArray(dRes.deals) ? dRes.deals : [];
        dealsState.updatedAt = dRes.updated_at || null;
        dealsState.config = pair[1] || dealsState.config;
        dealsState.loaded = true;
        syncGpuOptions();
        syncProfileDropdown();
        renderDealsList();
      })
      .catch(function () {
        renderDealsList();
      });
  }

  function pollDealsRefresh() {
    var box = document.getElementById("deals-progress");
    var msgEl = document.getElementById("deals-progress-msg");
    if (dealsState.timer) clearInterval(dealsState.timer);
    dealsState.timer = setInterval(function () {
      fetch("/api/games/deals/status", { cache: "no-store" })
        .then(function (r) { return r.json(); })
        .then(function (st) {
          if (msgEl) msgEl.textContent = (st.done || 0) + "/" + (st.total || "?") + " \u00B7 " + (st.message || "");
          if (!st.running) {
            clearInterval(dealsState.timer);
            dealsState.timer = null;
            if (box) setTimeout(function () { box.hidden = true; }, 2500);
            loadDealsAndConfig();
          }
        })
        .catch(function () {
          clearInterval(dealsState.timer);
          dealsState.timer = null;
        });
    }, 900);
  }

  function activateDealsTab() {
    var libTab = document.getElementById("tab-library");
    var dealsTab = document.getElementById("tab-deals");
    var awTab = document.getElementById("tab-awards");
    var libControls = document.querySelector(".toolbar:not(#awards-toolbar):not(#deals-toolbar)");
    var libStats = document.getElementById("stats");
    var libAdv = document.getElementById("storage-advisor");
    var libMain = document.getElementById("results");
    var awSec = document.getElementById("awards-section");
    var dealsSec = document.getElementById("deals-section");

    if (libTab) libTab.classList.remove("active");
    if (awTab) awTab.classList.remove("active");
    if (dealsTab) dealsTab.classList.add("active");
    if (libControls) libControls.hidden = true;
    if (libStats) libStats.hidden = true;
    if (libAdv) libAdv.hidden = true;
    if (libMain) libMain.hidden = true;
    if (awSec) awSec.hidden = true;
    if (dealsSec) dealsSec.hidden = false;

    var libGpu = document.getElementById("gpu");
    if (libGpu) dealsState.gpu = libGpu.value;
    if (!dealsState.loaded) loadDealsAndConfig();
    else {
      syncGpuOptions();
      renderDealsList();
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var tab = document.getElementById("tab-deals");
    if (tab) tab.addEventListener("click", activateDealsTab);

    var sEl = document.getElementById("deals-search");
    if (sEl) sEl.addEventListener("input", function (e) { dealsState.search = e.target.value; renderDealsList(); });

    [
      ["deals-profile", "profile"],
      ["deals-mode", "mode"],
      ["deals-max-price", "maxPrice"],
      ["deals-gpu", "gpu"]
    ].forEach(function (pair) {
      var node = document.getElementById(pair[0]);
      if (!node) return;
      node.addEventListener("change", function (e) {
        dealsState[pair[1]] = e.target.value;
        if (pair[1] === "gpu") {
          var libGpu = document.getElementById("gpu");
          if (libGpu && libGpu.value !== e.target.value) {
            libGpu.value = e.target.value;
            libGpu.dispatchEvent(new Event("change"));
          }
        }
        renderDealsList();
      });
    });

    [
      ["deals-hide-friend-solo", "hideFriendSolo"],
      ["deals-hide-me", "hideOwnedMe"],
      ["deals-atl-only", "atlOnly"],
      ["deals-awards-only", "awardsOnly"]
    ].forEach(function (pair) {
      var node = document.getElementById(pair[0]);
      if (!node) return;
      node.addEventListener("change", function (e) {
        dealsState[pair[1]] = Boolean(e.target.checked);
        renderDealsList();
      });
    });

    var resetBtn = document.getElementById("deals-reset");
    if (resetBtn) resetBtn.addEventListener("click", resetDealsFilters);

    var editBtn = document.getElementById("deals-edit-profiles");
    if (editBtn) editBtn.addEventListener("click", openProfileEditorModal);

    var refBtn = document.getElementById("deals-refresh");
    if (refBtn) {
      refBtn.addEventListener("click", function () {
        var box = document.getElementById("deals-progress");
        var msgEl = document.getElementById("deals-progress-msg");
        if (box) box.hidden = false;
        if (msgEl) msgEl.textContent = "Fetching CheapShark / ITAD / Steam BD deals...";
        fetch("/api/games/deals/refresh?async=true&limit=35", { method: "POST" })
          .then(function () { pollDealsRefresh(); })
          .catch(function () {
            if (msgEl) msgEl.textContent = "Failed to start deals refresh.";
          });
      });
    }

    var cancelBtn = document.getElementById("deals-cancel");
    if (cancelBtn) {
      cancelBtn.addEventListener("click", function () {
        fetch("/api/games/deals/cancel", { method: "POST" }).catch(function () {});
      });
    }
  });
})();
