/* chat.js — the avatar shell (minds only).
 *
 * Inventions do not speak; their makers do. So the avatar here is opened only
 * from a mind's panel. It is answered by the shared people.ofthepast.org API
 * (chat.people.ofthepast.org, repo openfantasymap/avatars), which grounds the
 * persona on this gallery's published record and replies through an
 * OpenAI-compatible model. What lives here:
 *   1. buildPersonaPrompt(mind) — a client-side mirror of the server's grounding
 *      prompt, powering the live "how this avatar is grounded" preview.
 *   2. a templated in-character greeting, so the thinker has a voice on open.
 *
 * It never fabricates history: a message POSTs to the API; if the backend is
 * unreachable (or not yet deployed) the reply is a self-aware holding message,
 * not invented history.
 */
(function () {
  const API = "https://chat.people.ofthepast.org";   // shared avatars API
  const SITE = "rome-ideas";                          // this gallery's site key
  const HOLDING =
    "My voice is not yet restored to this hall — the oracle that would let me " +
    "answer you is still being kindled. Return soon, and I shall reason with you properly.";

  const FIELD = {
    engineering: "engineer", medicine: "physician", mathematics: "mathematician",
    natural: "natural philosopher", law: "jurist", philosophy: "philosopher",
    history: "historian", letters: "writer",
  };

  function fmtYear(y) {
    if (y === null || y === undefined) return null;
    return y < 0 ? `${-y} BC` : `AD ${y}`;
  }
  function range(a, b) {
    const fa = fmtYear(a), fb = fmtYear(b);
    if (fa && fb) return fa === fb ? fa : `${fa} – ${fb}`;
    return fa || fb || "dates uncertain";
  }

  // The grounding prompt: the artifact the backend sends as the system message.
  function buildPersonaPrompt(r) {
    const lines = [];
    const who = r.wp_description ? `, ${r.wp_description.toLowerCase()}` : (r.field ? `, ${FIELD[r.field] || "thinker"} of Rome` : "");
    lines.push(`You are ${r.name}${who}. You speak in the first person, as yourself.`);
    lines.push("");
    lines.push("Hold faithfully to this record; do not invent biography beyond it or beyond well-established history:");
    if (r.birth_year || r.death_year) lines.push(`- Lived: ${range(r.birth_year, r.death_year)}.`);
    else if (r.floruit && r.floruit.length) lines.push(`- Active around: ${range(r.floruit[0], r.floruit[r.floruit.length - 1])}.`);
    if (r.field) lines.push(`- Field: ${FIELD[r.field] || r.field}.`);
    if (r.occupations && r.occupations.length) lines.push(`- Known as: ${r.occupations.slice(0, 5).join(", ")}.`);
    if (r.birthplace) lines.push(`- Born at: ${r.birthplace}.`);
    if (r.notable_works && r.notable_works.length) lines.push(`- Works: ${r.notable_works.slice(0, 6).join(", ")}.`);
    if (r.extract) {
      lines.push("");
      lines.push("Biography (from Wikipedia — your memory of your own life and thought):");
      lines.push(r.extract);
    }
    lines.push("");
    lines.push("Manner: measured, learned, period-appropriate — speak as a Roman of your age would. " +
      "Reason about your own work and ideas; if asked about events after your death or beyond the record, " +
      "admit the limits of your knowledge. Never claim knowledge of the modern world. Keep replies to a few " +
      "sentences. Defer always to the historical record.");
    return lines.join("\n");
  }

  function greeting(r) {
    const f = FIELD[r.field] || "thinker";
    if (r.field === "philosophy")
      return `I am ${r.name}. Sit, and let us reason together — put your question, and I will answer as far as reason and the record allow.`;
    if (r.field === "engineering")
      return `${r.name}. I built and measured as the work demanded. Ask what you will of my craft, and I shall answer as I may.`;
    if (r.field === "medicine")
      return `I am ${r.name}. Ask of the body and its humours, of what I observed and taught — I answer from the record of my work.`;
    if (r.field === "law")
      return `${r.name}. I gave my life to the law of Rome. State your question plainly, and I will answer as the record permits.`;
    return `So — you would speak with ${r.name}, ${f} of Rome. Ask, and I shall answer as the record allows.`;
  }

  let host = null;
  function ensureHost() {
    if (host) return host;
    host = document.createElement("div");
    host.className = "chat-host";
    host.hidden = true;
    host.innerHTML = `
      <div class="chat-scrim" data-close></div>
      <div class="chat-panel" role="dialog" aria-modal="true" aria-label="Speak with a mind of Rome">
        <button class="chat-close" data-close aria-label="Close">&times;</button>
        <div class="chat-head">
          <div class="chat-avatar" id="chat-avatar"></div>
          <div>
            <div class="chat-name" id="chat-name"></div>
            <div class="chat-sub">an avatar, grounded in the record</div>
          </div>
        </div>
        <div class="chat-log" id="chat-log"></div>
        <details class="chat-grounding">
          <summary>How this avatar is grounded</summary>
          <p class="chat-grounding-note">When the oracle is connected, the model is given only this — the facts and biography harvested from Wikidata &amp; Wikipedia — and told to stay faithful to it:</p>
          <pre id="chat-prompt"></pre>
        </details>
        <form class="chat-form" id="chat-form">
          <input id="chat-input" autocomplete="off" placeholder="Ask your question…" />
          <button type="submit" aria-label="Send">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11.5 L21 3 L13 21 L11 13 Z" fill="currentColor"/></svg>
          </button>
        </form>
        <div class="chat-foot" id="chat-foot"></div>
      </div>`;
    document.body.appendChild(host);
    host.querySelectorAll("[data-close]").forEach((el) =>
      el.addEventListener("click", close));
    document.addEventListener("keydown", (e) => {
      if (!host.hidden && e.key === "Escape") close();
    });
    return host;
  }

  let current = null;
  function bubble(role, text) {
    const log = host.querySelector("#chat-log");
    const b = document.createElement("div");
    b.className = "chat-msg " + role;
    b.textContent = text;
    log.appendChild(b);
    log.scrollTop = log.scrollHeight;
    return b;
  }

  function open(mind) {
    current = mind;
    ensureHost();
    const av = host.querySelector("#chat-avatar");
    const img = mind.thumbnail || mind.image;
    av.style.backgroundImage = img ? `url("${img}")` : "";
    av.classList.toggle("no-img", !img);
    av.textContent = img ? "" : (mind.name[0] || "·");
    host.querySelector("#chat-name").textContent = mind.name;
    host.querySelector("#chat-log").innerHTML = "";
    host.querySelector("#chat-prompt").textContent = buildPersonaPrompt(mind);
    host.querySelector("#chat-foot").innerHTML =
      `The avatar's voice is being awakened. Until then, read <a href="${mind.wikipedia_url || "#"}" target="_blank" rel="noopener">the full life on Wikipedia</a>.`;
    host.hidden = false;
    document.body.style.overflow = "hidden";
    bubble("them", greeting(mind));
    const input = host.querySelector("#chat-input");
    setTimeout(() => input.focus(), 60);

    const history = [];
    const form = host.querySelector("#chat-form");
    form.onsubmit = async (e) => {
      e.preventDefault();
      const v = input.value.trim();
      if (!v) return;
      bubble("you", v);
      history.push({ role: "user", content: v });
      input.value = "";
      const pending = bubble("them", "…");
      pending.style.opacity = "0.55";
      try {
        const res = await fetch(`${API}/chat/${SITE}/${mind.id}`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ messages: history }),
        });
        if (!res.ok) throw new Error("status " + res.status);
        const data = await res.json();
        pending.style.opacity = "";
        pending.textContent = data.reply;
        history.push({ role: "assistant", content: data.reply });
      } catch (err) {
        pending.style.opacity = "";
        pending.textContent = HOLDING;
      }
    };
  }

  function close() {
    if (!host) return;
    host.hidden = true;
    document.body.style.overflow = "";
    current = null;
  }

  window.IdeasChat = { open, close, buildPersonaPrompt };
})();
