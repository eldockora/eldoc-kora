/* Mahmoud Sayed Kora — الواجهة
 * 1) تنقّل (الشريط بيفضل شغّال مع السكرول)
 * 2) تحديث مباشر من API لو الإعدادات مفعّلة (config.js)
 * 3) إعادة تحميل تلقائي لملف البيانات الثابت لو autoRefreshSeconds > 0
 */
(function () {
  "use strict";

  var cfg = window.ELDOC_CONFIG || {};
  var live = cfg.live || {};

  /* ---------- التنقّل ---------- */
  var chips = Array.prototype.slice.call(document.querySelectorAll(".chip"));
  var sections = chips
    .map(function (c) {
      return document.getElementById(c.getAttribute("href").slice(1));
    })
    .filter(Boolean);

  function setActive(id) {
    chips.forEach(function (c) {
      c.classList.toggle("active", c.getAttribute("href") === "#" + id);
    });
  }

  var ticking = false;

  function syncActive() {
    var threshold = 130;
    var current = sections.length ? sections[0].id : null;
    for (var i = 0; i < sections.length; i++) {
      if (sections[i].getBoundingClientRect().top <= threshold) current = sections[i].id;
    }
    if (current) setActive(current);
    ticking = false;
  }

  window.addEventListener(
    "scroll",
    function () {
      if (!ticking) {
        ticking = true;
        window.requestAnimationFrame(syncActive);
      }
    },
    { passive: true }
  );
  syncActive();

  /* ---------- أدوات ---------- */
  function norm(name) {
    return String(name || "")
      .replace(/[\u064B-\u0652\u0640]/g, "")
      .replace(/[أإآ]/g, "ا")
      .replace(/ى/g, "ي")
      .replace(/ة/g, "ه")
      .replace(/\s+/g, " ")
      .trim()
      .toLowerCase();
  }

  function arName(providerName) {
    var map = live.teamMap || {};
    if (map[providerName]) return map[providerName];
    var target = norm(providerName);
    for (var k in map) {
      if (norm(k) === target) return map[k];
    }
    return providerName;
  }

  function paintMatch(li, sh, sa, status, badge) {
    var mid = li.querySelector(".mid");
    if (!mid) return;
    var scored = status === "live" || status === "ft";
    ["home", "away"].forEach(function (side) {
      var cell = li.querySelector(".team." + side);
      if (!cell) return;
      var sc = cell.querySelector(".sc");
      var val = side === "home" ? sh : sa;
      if (!scored) {
        if (sc) sc.remove();
        return;
      }
      if (!sc) {
        sc = document.createElement("span");
        sc.className = "sc";
        if (side === "home") cell.appendChild(sc);
        else cell.insertBefore(sc, cell.firstChild);
      }
      sc.textContent = val === null || val === undefined ? "" : String(val);
    });
    var b = mid.querySelector(".badge");
    if (b) {
      b.className = "badge " + status;
      b.innerHTML = status === "live" ? "<i></i>" + (badge || "مباشر") : badge || "انتهت";
    }
    li.classList.remove("ns", "live", "ft");
    li.classList.add(status);
  }

  function patchFixtures(fixtures) {
    if (!fixtures || !fixtures.length) return 0;
    var touched = 0;
    var byKey = {};
    fixtures.forEach(function (f) {
      var home = arName(f.home);
      var away = arName(f.away);
      byKey[norm(home) + "|" + norm(away)] = f;
    });
    Array.prototype.forEach.call(document.querySelectorAll(".match[data-home]"), function (li) {
      var key = norm(li.getAttribute("data-home")) + "|" + norm(li.getAttribute("data-away"));
      var f = byKey[key];
      if (!f) return;
      paintMatch(li, f.sh, f.sa, f.status, f.badge);
      touched++;
    });
    return touched;
  }

  /* ---------- API-Football ---------- */
  function apiFootballUrl(path) {
    var base = live.proxyUrl || live.endpoint;
    if (live.proxyUrl) return live.proxyUrl + (live.proxyUrl.indexOf("?") > -1 ? "&" : "?") + "path=" + encodeURIComponent(path);
    return base.replace(/\/$/, "") + path;
  }

  function apiFootball(path) {
    var headers = {};
    if (!live.proxyUrl && live.key) headers["x-apisports-key"] = live.key;
    return fetch(apiFootballUrl(path), { headers: headers, cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  function ymd(offsetDays) {
    var d = new Date();
    d.setDate(d.getDate() + offsetDays);
    return d.toISOString().slice(0, 10);
  }

  function fromApiFootball(json) {
    var out = [];
    (json.response || []).forEach(function (it) {
      var f = it.fixture || {};
      var st = (f.status || {}).short || "NS";
      var liveStates = ["1H", "2H", "HT", "ET", "P", "BT", "LIVE"];
      var status = st === "FT" || st === "AET" || st === "PEN" ? "ft" : liveStates.indexOf(st) > -1 ? "live" : "ns";
      out.push({
        home: (it.teams && it.teams.home && it.teams.home.name) || "",
        away: (it.teams && it.teams.away && it.teams.away.name) || "",
        sh: it.goals ? it.goals.home : null,
        sa: it.goals ? it.goals.away : null,
        status: status,
        badge: status === "live" ? String((f.status || {}).elapsed || "") + "'" : "انتهت"
      });
    });
    return out;
  }

  function fromSportsDb(json) {
    var out = [];
    (json.events || []).forEach(function (e) {
      var done = e.strStatus === "FT" || (e.intHomeScore !== null && e.intHomeScore !== "");
      out.push({
        home: e.strHomeTeam,
        away: e.strAwayTeam,
        sh: e.intHomeScore === null || e.intHomeScore === "" ? null : Number(e.intHomeScore),
        sa: e.intAwayScore === null || e.intAwayScore === "" ? null : Number(e.intAwayScore),
        status: done ? "ft" : "ns",
        badge: "انتهت"
      });
    });
    return out;
  }

  function refreshLive() {
    if (!live.enabled) return;
    if (live.provider === "apifootball") {
      var season = live.season || new Date().getFullYear();
      var egypt = (live.leagues || {}).egypt || 233;
      var today = apiFootball("/fixtures?league=" + egypt + "&season=" + season + "&date=" + ymd(0) + "&timezone=Africa/Cairo");
      var tomorrow = apiFootball("/fixtures?league=" + egypt + "&season=" + season + "&date=" + ymd(1) + "&timezone=Africa/Cairo");
      Promise.all([today, tomorrow])
        .then(function (res) {
          var fixtures = fromApiFootball(res[0]).concat(fromApiFootball(res[1]));
          var n = patchFixtures(fixtures);
          console.info("[Mahmoud Sayed Kora] live: " + n + " مباراة اتحدثت من API-Football");
        })
        .catch(function (err) {
          console.warn("[Mahmoud Sayed Kora] فشل التحديث المباشر، البيانات الثابتة شغالة:", err.message);
        });
    } else if (live.provider === "thesportsdb") {
      var id = (live.leagues || {}).egypt || 4829;
      Promise.all([
        fetch("https://www.thesportsdb.com/api/v1/json/123/eventspastleague.php?id=" + id).then(function (r) { return r.json(); }),
        fetch("https://www.thesportsdb.com/api/v1/json/123/eventsnextleague.php?id=" + id).then(function (r) { return r.json(); })
      ])
        .then(function (res) {
          patchFixtures(fromSportsDb(res[0]).concat(fromSportsDb(res[1])));
        })
        .catch(function (err) {
          console.warn("[Mahmoud Sayed Kora] فشل تحديث TheSportsDB:", err.message);
        });
    }
  }

  /* ---------- إعادة تحميل الملف الثابت ---------- */
  if (cfg.autoRefreshSeconds > 0 && cfg.snapshotUrl) {
    var firstStamp = null;
    setInterval(function () {
      fetch(cfg.snapshotUrl, { cache: "no-store" })
        .then(function (r) { return r.json(); })
        .then(function (s) {
          var stamp = (s.meta || {}).updated_at || null;
          if (!firstStamp) firstStamp = stamp;
          else if (stamp && stamp !== firstStamp) location.reload();
        })
        .catch(function () {});
    }, cfg.autoRefreshSeconds * 1000);
  }

  refreshLive();
  if (live.enabled && live.pollSeconds) setInterval(refreshLive, live.pollSeconds * 1000);
})();

/* PWA: تسجيل الـservice worker عشان التطبيق يفتح offline ويتثبت على الشاشة */
if ("serviceWorker" in navigator) {
  window.addEventListener("load", function () {
    navigator.serviceWorker.register("sw.js").catch(function (e) {
      console.warn("[Mahmoud Sayed Kora] service worker مش اشتغل:", e && e.message);
    });
  });
}
