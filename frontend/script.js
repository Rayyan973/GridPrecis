const DEFAULT_API = "http://localhost:8000";
const app = document.getElementById("app");
const pick = document.getElementById("digestPick");
const input = document.getElementById("apiBase");
const page = new URL(location.href);
let base;
let request;

function add(parent, tag, text, className="") {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    parent.append(node);
    return node;
}

function section(title, text) {
    const block = add(app, "section", "");
    add(block, "h3", title);
    if(text) add(block, "p", text);
    return block;
}

function render(digest) {
    const sections = digest.sections;
    const note = digest.critic_note;
    app.replaceChildren();

    const weekend = digest.is_sprint_weekend ? " · Sprint" : "";
    add(app, "p", digest.season + " / R" + digest.round + weekend, "round");
    add(app, "h2", digest.race_name);
    add(app, "p", digest.circuit + " · " + digest.date, "meta");
    add(app, "p", digest.summary, "summary");

    section("Qualifying", sections.qualifying_recap);
    if(sections.sprint_recap) section("Sprint", sections.sprint_recap);
    section("Race", sections.race_recap);
    section("Standings impact", sections.standings_impact);

    const stories = section("Key storylines");
    for(const story of sections.key_storylines) {
        add(stories, "p", story);
    }

    const check = section("Grounding check");
    add(check, "span", "Confidence: " + note.confidence, "badge " + note.confidence);
    if(note.revision_applied) add(check, "p", "The writer revised the draft once.");
    for(const claim of note.ungrounded_claims) {
        const flag = add(check, "blockquote", claim.quote);
        add(flag, "small", claim.reason);
    }

    const sources = section("Sources", note.sources_note);
    for(const url of digest.sources) {
        if(!/^https?:\/\//i.test(url)) continue;
        const link = add(sources, "a", url);
        link.href = url;
    }
    add(app, "p", "Generated " + digest.generated_at_utc, "meta");
    pick.value = digest.season + "/" + digest.round;
}

async function getJSON(path, signal) {
    const response = await fetch(base + path, {signal});
    if(!response.ok) throw new Error("HTTP " + response.status + " on " + path);
    return response.json();
}

async function load(round="latest") {
    //a slow response from the old API shouldn't replace the new round
    if(request) request.abort();
    request = new AbortController();
    const signal = request.signal;
    app.textContent = "Loading digest…";
    try {
        if(round=="latest") {
            pick.hidden = true;
            pick.replaceChildren();
            const rounds = await getJSON("/digests", signal).catch(() => []);
            if(signal.aborted) return;
            for(const item of rounds) {
                const label = item.season + " R" + item.round;
                pick.add(new Option(label, item.season + "/" + item.round));
            }
            pick.hidden = !pick.length;
        }
        const digest = await getJSON("/digest/" + round, signal);
        if(!signal.aborted) render(digest);
    }
    catch(error) {
        if(signal.aborted) return;
        app.textContent = "Failed to load digest: " + error.message + ". Check the API below or try another round.";
    }
}

function boot(url) {
    base = url.trim().replace(/\/+$/, "");
    input.value = base;
    try {
        localStorage.setItem("gp_api", base);
    }
    catch {
        //still allow a one-off URL if browser storage is disabled
    }
    load();
}

document.getElementById("controls").onsubmit = (event) => {
    event.preventDefault();
    page.searchParams.delete("api");
    history.replaceState(null, "", page);
    boot(input.value);
};
pick.onchange = () => load(pick.value);

let saved;
try {
    saved = localStorage.getItem("gp_api");
}
catch {
    saved = null;
}
boot(page.searchParams.get("api") || saved || DEFAULT_API);
