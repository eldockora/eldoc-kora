/* Mahmoud Sayed Kora — صفحة التوقعات (Supabase: auth + predictions + leaderboard)
 *
 * المفاتيح اللي هنا: الـanon key بس (آمن في المتصفح مع RLS).
 * كل القواعد الحقيقية (قفل التوقع قبل بداية الماتش، مين يشوف توقعات مين) متطبق في قاعدة البيانات،
 * والكود ده مجرد واجهة — أي حد يعبث في الجافاسكريبت مش هيقدر يكتب توقع بعد بداية الماتش.
 */
import { createClient } from "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2/+esm";

const cfg = (window.ELDOC_CONFIG || {}).supabase || {};
const $ = (s, r) => (r || document).querySelector(s);
const el = (id) => document.getElementById(id);
const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const bdi = (v) => `<bdi>${esc(v)}</bdi>`;

const AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
  "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
const AR_DAYS = ["الأحد", "الاتنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"];

function fmtKick(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return "";
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${AR_DAYS[d.getDay()]} ${d.getDate()} ${AR_MONTHS[d.getMonth()]} · ${hh}:${mm}`;
}

function toast(msg, kind) {
  const box = el("auth-msg");
  if (!box) return;
  box.textContent = msg || "";
  box.className = "auth-msg " + (kind || "");
}

function arabicError(err) {
  const m = (err && (err.message || err.error_description || err.msg)) || "";
  const low = m.toLowerCase();
  if (low.includes("invalid login")) return "الإيميل أو الباسورد غلط.";
  if (low.includes("email not confirmed")) return "لازم تأكد الإيميل الأول — شوف الرسالة اللي وصلتك.";
  if (low.includes("already registered") || low.includes("already been registered")) return "الإيميل ده متسجل قبل كده — جرّب تدخل.";
  if (low.includes("password")) return "الباسورد ضعيف أو أقل من 6 حروف.";
  if (low.includes("rate limit") || low.includes("too many")) return "محاولات كتير — استنى شوية وجرّب تاني.";
  if (low.includes("row-level security") || low.includes("violates row-level")) return "التوقع مقفول: الماتش بدأ أو مش متاح.";
  if (low.includes("check constraint")) return "اكتب نتيجة من 0 لـ20 في الخانتين.";
  return m || "حصلت مشكلة، جرّب تاني.";
}

let sb = null;
let state = { user: null, profile: null, fixtures: [], preds: new Map(), board: [], rank: null };

async function boot() {
  if (!cfg.url || !cfg.anonKey) {
    toast("إعدادات Supabase ناقصة في assets/config.js", "err");
    return;
  }
  sb = createClient(cfg.url, cfg.anonKey, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
  });

  el("login-form").addEventListener("submit", onLogin);
  el("signup-form").addEventListener("submit", onSignup);
  el("logout").addEventListener("click", onLogout);
  document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => switchTab(t.dataset.tab)));

  const { data } = await sb.auth.getSession();
  await render(data.session);
  sb.auth.onAuthStateChange(async (_evt, session) => { await render(session); });
}

function switchTab(which) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === which));
  el("login-form").classList.toggle("hide", which !== "login");
  el("signup-form").classList.toggle("hide", which !== "signup");
  toast("");
}

async function onLogin(e) {
  e.preventDefault();
  const f = e.target;
  toast("بندخل…", "wait");
  const { error } = await sb.auth.signInWithPassword({
    email: f.email.value.trim(),
    password: f.password.value,
  });
  if (error) { toast(arabicError(error), "err"); return; }
  toast("أهلاً بيك 👋", "ok");
  f.reset();
}

async function onSignup(e) {
  e.preventDefault();
  const f = e.target;
  const name = f.display_name.value.trim();
  if (name.length < 2) { toast("اكتب اسم يظهر في الترتيب (حرفين على الأقل).", "err"); return; }
  toast("بنعمل الحساب…", "wait");
  const { data, error } = await sb.auth.signUp({
    email: f.email.value.trim(),
    password: f.password.value,
    options: {
      data: { display_name: name },
      emailRedirectTo: location.origin + location.pathname,
    },
  });
  if (error) { toast(arabicError(error), "err"); return; }
  if (data.session) {
    toast("تمام، الحساب اتعمل. اختار توقعاتك تحت.", "ok");
    f.reset();
  } else {
    toast("بعتنالك لينك تأكيد على الإيميل — افتحه وبعدين ارجع هنا ودخل.", "ok");
    f.reset();
  }
}

async function onLogout() {
  await sb.auth.signOut();
  state = { user: null, profile: null, fixtures: [], preds: new Map(), board: [], rank: null };
  toast("خرجت.", "ok");
}

async function render(session) {
  const signedIn = !!(session && session.user);
  el("auth").classList.toggle("hide", signedIn);
  el("app").classList.toggle("hide", !signedIn);
  if (!signedIn) {
    state.user = null;
    return;
  }
  state.user = session.user;
  await loadAll();
  paint();
}

async function loadAll() {
  const uid = state.user.id;
  const nowIso = new Date().toISOString();

  // الترتيب العام: اسم العرض + النقط بس (الـview نفسها مافهاش user_id ولا أي حاجة من الـauth).
  // ترتيبي أنا بيتجاب من الدالة my_rank() اللي بتشوف الجلسة على السيرفر.
  const [prof, fx, pr, lb, rk] = await Promise.all([
    sb.from("profiles").select("display_name").eq("id", uid).maybeSingle(),
    sb.from("fixtures").select("*").gt("kickoff", nowIso).order("kickoff", { ascending: true }).limit(60),
    sb.from("predictions").select("*").eq("user_id", uid),
    sb.from("leaderboard").select("display_name,total_points").order("total_points", { ascending: false }).limit(100),
    sb.rpc("my_rank"),
  ]);

  state.profile = prof.data || null;
  state.fixtures = fx.data || [];
  state.preds = new Map((pr.data || []).map((p) => [String(p.fixture_id), p]));
  state.board = lb.data || [];
  state.rank = (rk && rk.data) || null;
}

function paint() {
  const name = (state.profile && state.profile.display_name) || "لاعب";
  el("who").innerHTML = bdi(name);

  const mine = [...state.preds.values()];
  const total = mine.reduce((s, p) => s + (p.points || 0), 0);
  const exact = mine.filter((p) => p.points === 7).length;
  const right = mine.filter((p) => p.points === 3).length;
  const rank = state.rank && state.rank.rank ? state.rank.rank : "—";

  el("my-stats").innerHTML = `
    <div class="ms-grid">
      <div class="ms-item"><b>${bdi(total)}</b><span>إجمالي النقط</span></div>
      <div class="ms-item"><b>${bdi(rank)}</b><span>ترتيبك</span></div>
      <div class="ms-item"><b>${bdi(exact)}</b><span>نتيجة بالظبط</span></div>
      <div class="ms-item"><b>${bdi(right)}</b><span>نتيجة صح</span></div>
    </div>`;

  paintUpcoming();
  paintMine();
  paintBoard();
}

function paintUpcoming() {
  const open = state.fixtures.filter((f) => f.status === "NS");
  el("upcoming-count").textContent = open.length ? `${open.length} ماتش` : "";
  if (!open.length) {
    el("upcoming").innerHTML = '<div class="card"><p class="muted-note">مفيش ماتشات متاحة للتوقع دلوقتي — الماتشات بتتفتح تلقائيًا قبل موعدها.</p></div>';
    return;
  }
  el("upcoming").innerHTML = open.map((f) => {
    const p = state.preds.get(String(f.fixture_id));
    const hg = p ? p.home_goals : "";
    const ag = p ? p.away_goals : "";
    const locked = new Date(f.kickoff) <= new Date();
    return `
    <div class="pred-row" data-fixture="${esc(f.fixture_id)}">
      <div class="pred-meta">
        <div class="pred-kick">${bdi(fmtKick(f.kickoff))}</div>
        <div class="pred-league">${esc(f.league || "")}</div>
      </div>
      <div class="pred-teams">
        <span class="tn">${esc(f.home_name)}</span>
        <span class="pred-inputs">
          <input class="pg" type="number" inputmode="numeric" min="0" max="20" value="${esc(hg)}" aria-label="توقع ${esc(f.home_name)}" ${locked ? "disabled" : ""}>
          <i>-</i>
          <input class="pg" type="number" inputmode="numeric" min="0" max="20" value="${esc(ag)}" aria-label="توقع ${esc(f.away_name)}" ${locked ? "disabled" : ""}>
        </span>
        <span class="tn">${esc(f.away_name)}</span>
      </div>
      <div class="pred-act">
        <button class="btn primary save" ${locked ? "disabled" : ""}>${p ? "تعديل" : "توقع"}</button>
        <span class="pred-state">${p ? (p.points == null ? "محفوظ" : `نقطتك ${bdi(p.points)}`) : ""}</span>
      </div>
    </div>`;
  }).join("");

  el("upcoming").querySelectorAll(".pred-row").forEach((row) => {
    const btn = row.querySelector(".save");
    if (!btn || btn.disabled) return;
    btn.addEventListener("click", async () => {
      const fid = row.dataset.fixture;
      const inputs = row.querySelectorAll("input.pg");
      const hg = inputs[0].value.trim();
      const ag = inputs[1].value.trim();
      if (hg === "" || ag === "") { btn.textContent = "اكتب النتيجة"; return; }
      btn.disabled = true;
      btn.textContent = "بنحفظ…";
      const { error } = await sb.from("predictions").upsert({
        user_id: state.user.id,
        fixture_id: Number(fid),
        home_goals: Number(hg),
        away_goals: Number(ag),
      }, { onConflict: "user_id,fixture_id" });
      if (error) {
        btn.disabled = false;
        btn.textContent = "توقع";
        row.querySelector(".pred-state").textContent = arabicError(error);
        return;
      }
      await loadAll();
      paint();
    });
  });
}

function paintMine() {
  const mine = [...state.preds.values()];
  el("mine-count").textContent = mine.length ? `${mine.length} توقع` : "";
  if (!mine.length) {
    el("mine").innerHTML = '<div class="card"><p class="muted-note">لسه مفيش توقعات — اختار نتيجة من اللي فوق.</p></div>';
    return;
  }
  const byId = new Map(state.fixtures.map((f) => [String(f.fixture_id), f]));
  const rows = mine.slice().sort((a, b) => String(b.fixture_id).localeCompare(String(a.fixture_id)));
  el("mine").innerHTML = `<div class="card"><table class="lb-table"><tbody>${rows.map((p) => {
    const f = byId.get(String(p.fixture_id));
    const name = f ? `${esc(f.home_name)} × ${esc(f.away_name)}` : `ماتش ${bdi(p.fixture_id)}`;
    const pts = p.points == null
      ? '<span class="pt wait">لسه</span>'
      : `<span class="pt ${p.points === 7 ? "exact" : p.points === 3 ? "ok" : "zero"}">${bdi(p.points)}</span>`;
    return `<tr><td class="lb-name">${name}</td><td class="lb-pred">${bdi(p.home_goals)} - ${bdi(p.away_goals)}</td><td class="lb-pts">${pts}</td></tr>`;
  }).join("")}</tbody></table></div>`;
}

function paintBoard() {
  if (!state.board.length) {
    el("board").innerHTML = '<div class="card"><p class="muted-note">الترتيب هيتفتح أول ما يبقى فيه توقعات محسوبة.</p></div>';
    return;
  }
  const top = state.board.slice(0, 20);
  const me = ((state.profile && state.profile.display_name) || "").trim();
  el("board").innerHTML = `<div class="card"><table class="lb-table lb-top">
    <thead><tr><th>#</th><th>اللاعب</th><th>النقط</th></tr></thead>
    <tbody>${top.map((r, i) => `<tr class="${me && r.display_name === me ? "me" : ""}">
      <td class="lb-rank">${bdi(i + 1)}</td>
      <td class="lb-name">${esc(r.display_name)}</td>
      <td class="lb-pts"><b>${bdi(r.total_points)}</b></td>
    </tr>`).join("")}</tbody></table></div>`;
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot);
} else {
  boot();
}
