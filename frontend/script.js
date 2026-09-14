/* GridPrécis static frontend — vanilla JS, no build step.
   API base resolution: ?api= query param > saved localStorage > default placeholder. */
const DEFAULT_API = "http://localhost:8000";

const $ = (id) => document.getElementById(id);

function apiBase() {
  const q = new URLSearchParams(location.search).get("api");
  if (q) { localStorage.setItem("gp_api", q); return q.replace(/\/$/, ""); }
  return (localStorage.getItem("gp_api") || DEFAULT_API).replace(/\/$/, "");
}

async function getJSON(path) {
  const r = await fetch(apiBase() + path);
  if (!r.ok) throw new Error(`HTTP ${r.status} on ${path}`);
  return r.json();
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
}

function render(d) {
  const s = d.sections || {};
  const conf = (d.critic_note && d.critic_note.confidence) || "n/a";
  const stories = (s.key_storylines || []).map((x) => `<li>${esc(x)}</li>`).join("");
  const sources = (d.sources || []).map((u) => `<li><a href="${esc(u)}">${esc(u)}</a></li>`).join("");
  $("app").innerHTML = `
    <h2>${esc(d.race_name)} <small>(${esc(d.season)} R${esc(d.round)}${d.is_sprint_weekend ? " · Sprint" : ""})</small></h2>
    <p>${esc(d.summary)}</p>
    <p><span class="badge ${esc(conf)}">confidence: ${esc(conf)}</span>
       <small> · generated ${esc(d.generated_at_utc)}</small></p>
    <div class="card"><h3>Qualifying</h3><p>${esc(s.qualifying_recap)}</p></div>
    <div class="card"><h3>Race</h3><p>${esc(s.race_recap)}</p></div>
    ${s.sprint_recap ? `<div class="card"><h3>Sprint</h3><p>${esc(s.sprint_recap)}</p></div>` : ""}
    <div class="card"><h3>Standings impact</h3><p>${esc(s.standings_impact)}</p></div>
    <div class="card"><h3>Key storylines</h3><ul>${stories}</ul></div>
    <div class="card"><h3>Sources</h3><ul>${sources}</ul>
      <p><small>${esc((d.critic_note || {}).sources_note || "")}</small></p></div>`;
}

async function boot() {
  $("apiBase").value = apiBase();
  try {
    const list = await getJSON("/digests").catch(() => []);
    if (Array.isArray(list) && list.length) {
      const pick = $("digestPick");
      pick.hidden = false;
      pick.innerHTML = list.map((x) => `<option value="${x.season}/${x.round}">${x.season} R${x.round}</option>`).join("");
      pick.onchange = async () => render(await getJSON(`/digest/${pick.value}`));
    }
    render(await getJSON("/digest/latest"));
    $("status") || null;
  } catch (e) {
    $("app").innerHTML = `<p id="status">Failed to load digest: ${esc(e.message)}. Check the API base above.</p>`;
    console.error(e);
  }
}

$("reload").onclick = () => {
  localStorage.setItem("gp_api", $("apiBase").value.trim());
  boot();
};

boot();
