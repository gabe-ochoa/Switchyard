"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const paths = {
  Sessions: "M4 5h16v14H4z M8 9l3 3-3 3m5 0h3",
  Work: "M3 4h18v16H3z M9 4v16m6-16v16M5 8h2m4 0h2m4 0h2",
  Pulls:
    "M6 8v8M4 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0M4 18a2 2 0 1 0 4 0 2 2 0 1 0-4 0M16 18a2 2 0 1 0 4 0 2 2 0 1 0-4 0M18 16v-6q0-4-4-4h-2m3-3-3 3 3 3",
  Usage: "M4 20h16M6 16v-5m6 5V4m6 12V8",
  ask: "M4 5h16v12H10l-6 4z M8 10h8m-8 3h4",
  search: "M15 15l5 5M4 10a6 6 0 1 0 12 0 6 6 0 1 0-12 0",
  filters:
    "M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  sync: "M20 6v5h-5M4 18v-5h5M4.8 8A8 8 0 0 1 20 11M4 13a8 8 0 0 0 15.2 3",
  folder: "M3 6h7l2 2h9v11H3z",
  branch:
    "M6 4v12m2 2c0-6 10-3 10-10M4 18a2 2 0 1 0 4 0 2 2 0 1 0-4 0M16 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  host: "M3 4h18v13H3zM8 21h8m-4-4v4",
  chev: "M9 5l7 7-7 7",
  close: "M6 6l12 12M6 18 18 6",
  external: "M6 18 18 6M7 6h11v11",
  Claude:
    "M2 12h20M12 2v20M5 5l14 14M5 19 19 5M3 8l18 8M8 3l8 18M3 16l18-8M8 21l8-18",
  Codex: "M12 2 21 7v10l-9 5-9-5V7z M8 9l3 3-3 3m5 0h3",
  Gemini: "M12 2Q13 11 22 12Q13 13 12 22Q11 13 2 12Q11 11 12 2Z",
  Cursor: "M12 2 22 8l-3 12-7 2-9-6V6z M3 6l16 14-4-10z",
  copy: "M8 8h12v13H8zM4 16V3h12",
};
const icon = (k) =>
  '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="' +
  paths[k] +
  '"/></svg>';
const logo = (s) =>
  '<span class="logo ' +
  esc(s.agent) +
  '" title="' +
  esc(s.agent) +
  '">' +
  icon(s.agent) +
  "</span>";
const states = {
  working: "Working",
  waiting: "Needs input",
  error: "Error",
  idle: "Idle",
  unknown: "Uncertain",
  offline: "Offline",
};
const state = (s) => (s.stale ? "offline" : s.status);
const pill = (s) =>
  '<span class="pill ' +
  esc(state(s)) +
  '"><i class="dot"></i>' +
  esc(states[state(s)]) +
  "</span>";
const fmt = (n) =>
  n == null
    ? "—"
    : new Intl.NumberFormat("en", {
        notation: "compact",
        maximumFractionDigits: 1,
      }).format(n);
const age = (t) => {
  let d = Math.max(0, Date.now() / 1000 - t);
  return d < 60
    ? "now"
    : d < 3600
      ? Math.floor(d / 60) + "m"
      : d < 86400
        ? Math.floor(d / 3600) + "h"
        : Math.floor(d / 86400) + "d";
};
const views = {
  Sessions: "Sessions",
  Work: "Work board",
  Pulls: "Pull requests",
  Usage: "Usage",
};
const lanes = ["Next", "Doing", "Review", "Done"];
const valid = (url) =>
  /^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/pull\/\d+$/.test(url);
const link = (url) =>
  '<a class="ext" target="_blank" rel="noopener noreferrer" href="' +
  esc(url) +
  '">' +
  icon("Pulls") +
  esc(url.slice(19).replace("/pull/", " #")) +
  icon("external") +
  "</a>";
let data = { sessions: [], hosts: [] },
  status = "",
  tab = "Sessions",
  visible = [],
  auto = false,
  online = false,
  busy = false,
  current = "",
  detailVersion = "",
  selection = 0,
  timer;
const detail = $("#detail"),
  modal = $("#modal");
function toast(text) {
  clearTimeout(timer);
  const box = $("#toast");
  (modal.open ? modal : detail.open ? detail : document.body).append(box);
  box.textContent = text;
  timer = setTimeout(() => (box.textContent = ""), 3500);
}
async function api(path, body) {
  const r = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Switchyard": "1" },
          body: JSON.stringify(body),
        }
      : { cache: "no-store" },
  );
  const x = await r.json();
  if (!r.ok)
    throw Object.assign(Error(x.error || "Request failed."), {
      rejected: x.rejected === true && [400, 409].includes(r.status),
    });
  return x;
}
const top = (title) =>
  '<div class="top split"><h3>' +
  title +
  '</h3><button class="close" aria-label="Close" data-close>' +
  icon("close") +
  "</button></div>";
// Safari can shrink the visual viewport without resizing the page when typing.
function fitSheet() {
  const v = window.visualViewport;
  if (!v || v.scale !== 1) {
    modal.style.removeProperty("--visible-height");
    modal.style.removeProperty("--visual-top");
    return;
  }
  modal.style.setProperty("--visible-height", v.height + "px");
  modal.style.setProperty("--visual-top", v.offsetTop + "px");
}
window.visualViewport?.addEventListener("resize", fitSheet);
window.visualViewport?.addEventListener("scroll", fitSheet);
function show(html) {
  fitSheet();
  if (modal.contains($("#toast"))) document.body.append($("#toast"));
  modal.innerHTML = html;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function row(s) {
  return (
    '<button class="row" data-open="' +
    s.id +
    '">' +
    logo(s) +
    '<span class="body"><span class="title">' +
    esc(s.title) +
    '</span><span class="meta"><span>' +
    icon("folder") +
    '<b class="clip">' +
    esc(s.project) +
    "</b></span>" +
    (s.branch
      ? '<i class="branch">·</i><span class="branch">' +
        icon("branch") +
        '<b class="clip">' +
        esc(s.branch) +
        "</b></span>"
      : "") +
    "<i>·</i><span>" +
    icon("host") +
    '<b class="clip">' +
    esc(s.host) +
    "</b></span>" +
    (s.automated ? "<i>·</i><span>Auto</span>" : "") +
    "</span></span>" +
    pill(s) +
    '<span class="value">' +
    (s.tokens == null ? "—" : fmt(s.tokens) + " tok") +
    '</span><span class="age">' +
    age(s.updated) +
    '</span><span class="chev">' +
    icon("chev") +
    "</span></button>"
  );
}
function board(rows) {
  return (
    '<div class="board">' +
    lanes
      .map((l) => {
        const group = rows.filter((s) => s.lane === l);
        return (
          '<section class="lane"><div class="split"><h3>' +
          l +
          '</h3><span class="num">' +
          group.length +
          "</span></div>" +
          group
            .map(
              (s) =>
                '<button class="tile" data-open="' +
                s.id +
                '"><span class="identity">' +
                logo(s) +
                pill(s) +
                '</span><span class="title">' +
                esc(s.title) +
                '</span><span class="meta"><b class="clip">' +
                esc(s.project) +
                "</b>" +
                age(s.updated) +
                "</span></button>",
            )
            .join("") +
          "</section>"
        );
      })
      .join("") +
    "</div>"
  );
}
function usage(rows) {
  const tokens = rows.filter((s) => s.tokens != null),
    cost = rows.filter((s) => s.cost != null);
  const money = (xs) => "$" + xs.reduce((sum, s) => sum + s.cost, 0).toFixed(2);
  const sum = (xs) => xs.reduce((n, s) => n + s.tokens, 0);
  const card = (title, value, n) =>
    '<section class="stat panel"><small>' +
    title +
    "</small><strong>" +
    value +
    "</strong><small>" +
    n +
    " of " +
    rows.length +
    " sessions</small></section>";
  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() + i - 6);
    return [
      d.toLocaleDateString("en", { weekday: "short" }),
      sum(
        tokens.filter(
          (s) => new Date(s.updated * 1000).toDateString() === d.toDateString(),
        ),
      ),
    ];
  });
  const max = Math.max(1, ...days.map((d) => d[1]));
  return (
    '<div class="grid">' +
    card(
      "Reported tokens",
      tokens.length ? fmt(sum(tokens)) : "—",
      tokens.length,
    ) +
    card("Reported cost", cost.length ? money(cost) : "—", cost.length) +
    card(
      "With pull requests",
      rows.filter((s) => s.prs.length).length,
      rows.filter((s) => s.prs.length).length,
    ) +
    "</div>" +
    '<section class="panel"><div class="line"><h3>Tokens by last active day</h3></div>' +
    days
      .map(
        ([day, n]) =>
          '<div class="line"><small>' +
          day +
          '</small><meter class="body" max="' +
          max +
          '" value="' +
          n +
          '"></meter><span class="value">' +
          fmt(n) +
          "</span></div>",
      )
      .join("") +
    '</section><p class="muted pad">Session totals are grouped by last activity. Costs are provider estimates where recorded. Missing values and sidechains are excluded.</p><h3>Most tokens</h3><div class="panel">' +
    tokens
      .sort((a, b) => b.tokens - a.tokens)
      .slice(0, 10)
      .map(row)
      .join("") +
    "</div>"
  );
}
function render() {
  const query = $("#search").value.toLowerCase().trim();
  const rows = data.sessions.filter(
    (s) =>
      (auto || !s.automated || !!s.lane) &&
      (!$("#source").value || s.agent === $("#source").value) &&
      (!$("#host").value || s.host === $("#host").value) &&
      [s.title, s.project, s.branch, s.model, s.host, s.agent, ...s.prs]
        .join(" ")
        .toLowerCase()
        .includes(query),
  );
  visible = rows;
  const empty =
    '<div class="panel empty">No matching sessions<button data-reset>Show all sessions</button></div>';
  let html = "";
  if (tab === "Sessions") {
    const groups = [
      ["", "All"],
      ["working", "Working"],
      ["waiting", "Needs input"],
      ["error", "Errors"],
      ["idle", "Idle"],
      ["unknown", "Uncertain"],
      ["offline", "Offline"],
    ];
    visible = rows.filter((s) => !status || state(s) === status);
    html =
      '<div class="tabs">' +
      groups
        .map(([key, label]) => {
          let n = rows.filter((s) => !key || state(s) === key).length;
          return !n && key && key !== status
            ? ""
            : '<button class="' +
                (status === key ? "on" : "") +
                '" data-state="' +
                key +
                '">' +
                label +
                " <b>" +
                n +
                "</b></button>";
        })
        .join("") +
      "</div>" +
      (visible.length
        ? '<div class="panel">' + visible.map(row).join("") + "</div>"
        : empty);
  } else if (tab === "Work") {
    visible = rows.filter((s) => s.lane);
    html = visible.length
      ? board(visible)
      : '<div class="panel empty">Open a session and choose a lane to track it here.<button data-reset>Find a session</button></div>';
  } else if (tab === "Pulls") {
    visible = rows.filter((s) => s.prs.some(valid));
    html =
      visible
        .flatMap((s) =>
          s.prs
            .filter(valid)
            .map(
              (url) =>
                '<div class="pr">' +
                icon("Pulls") +
                '<button data-open="' +
                s.id +
                '"><span class="title">' +
                esc(url.slice(19).replace("/pull/", " #")) +
                '</span><span class="meta"><b class="clip">Mentioned in ' +
                esc(s.title) +
                '</b></span></button><a aria-label="Open GitHub" href="' +
                esc(url) +
                '" target="_blank" rel="noopener noreferrer">' +
                icon("external") +
                "</a></div>",
            ),
        )
        .join("") ||
      '<div class="panel empty">No GitHub pull requests in these sessions.</div>';
  } else html = rows.length ? usage(rows) : empty;
  const box = $("#content");
  if (box.dataset.html !== html) {
    const focused = document.activeElement?.dataset.open;
    const x = $(".tabs")?.scrollLeft;
    box.innerHTML = html;
    box.dataset.html = html;
    if (x && $(".tabs")) $(".tabs").scrollLeft = x;
    if (focused)
      $('[data-open="' + focused + '"]')?.focus({ preventScroll: true });
  }
  markSelection();
  const active = [$("#source").value, $("#host").value, auto].filter(
    Boolean,
  ).length;
  $("#filterButton").innerHTML =
    icon("filters") + "Filters" + (active ? " · " + active : "");
  $("#filterButton").classList.toggle("applied", !!active);
  $("h1").textContent = views[tab];
  $("#count").textContent =
    tab === "Pulls"
      ? visible.reduce((n, s) => n + s.prs.filter(valid).length, 0)
      : visible.length;
  $("#auto").setAttribute("aria-pressed", auto);
  $("#ask").disabled = !visible.some((s) => !s.stale) || !online;
  $("#demo").hidden = !data.demo;
  $("#banner").textContent = [
    !online
      ? "Disconnected. Showing the last update."
      : data.hosts.some((h) => !h.online)
        ? "A host is offline. Its last update is read-only."
        : "",
  ]
    .filter(Boolean)
    .join(" · ");
  document
    .querySelectorAll("nav a")
    .forEach((a) =>
      a.classList.toggle("on", a.hash === "#" + tab.toLowerCase()),
    );
}
async function refresh() {
  if (busy) return;
  busy = true;
  try {
    data = await api("sessions");
    online = true;
    const host = $("#host"),
      last = host.value;
    const options =
      '<option value="">All hosts</option>' +
      data.hosts.map((h) => "<option>" + esc(h.host) + "</option>").join("");
    if (host.innerHTML !== options) {
      host.innerHTML = options;
      host.value = last;
    }
    if (!data.sessions.some((s) => !s.automated)) auto = true;
  } catch {
    online = false;
  }
  busy = false;
  $("#machines").innerHTML =
    '<i class="dot ' +
    (online && data.hosts.every((h) => h.online) ? "good" : "warn") +
    '"></i>' +
    '<span class="clip">' +
    (data.hosts.length === 1
      ? esc(data.hosts[0].host)
      : data.hosts.length + " hosts") +
    "</span>";
  render();
  if (detail.open && current) await openSession(current, true);
}
const wide = matchMedia("(min-width: 640px) and (max-width: 1100px)");
function markSelection() {
  for (const row of document.querySelectorAll(".row[data-open]")) {
    if (detail.open && current === row.dataset.open)
      row.setAttribute("aria-current", "true");
    else row.removeAttribute("aria-current");
  }
}
function layoutDetail() {
  if (modal.open) return;
  const split = wide.matches && tab === "Sessions";
  if (detail.open && split !== detail.matches(":modal")) return;
  const pos = detail.scrollTop;
  const atEnd = pos > 0 && detail.scrollHeight - pos - detail.clientHeight < 32;
  if (detail.open) detail.close();
  if (split) detail.show();
  else detail.showModal();
  markSelection();
  detail.scrollTop = atEnd ? detail.scrollHeight : pos;
  if (split) {
    const selected = $(".row[aria-current]");
    if (
      selected &&
      (selected.getBoundingClientRect().bottom > innerHeight ||
        selected.getBoundingClientRect().top <
          $("header").getBoundingClientRect().bottom)
    )
      selected.scrollIntoView({ block: "nearest" });
  }
}
wide.addEventListener("change", () => {
  if (detail.open) layoutDetail();
});
async function openSession(id, update = false) {
  const s = data.sessions.find((x) => x.id === id);
  if (!s) {
    detail.close();
    return;
  }
  const ticket = update ? selection : ++selection;
  const version = [
    id,
    s.revision,
    s.status,
    s.lane,
    s.rev,
    s.stale,
    online,
  ].join();
  if (
    update &&
    (version === detailVersion || detail.querySelector("select:focus"))
  )
    return;
  const x = await api("session/" + id);
  if (ticket !== selection || (update && (!detail.open || id !== current)))
    return;
  if (!update && modal.open) return;
  current = id;
  const pos = detail.scrollTop,
    near = detail.scrollHeight - pos - detail.clientHeight < 70;
  if (detail.contains($("#toast"))) document.body.append($("#toast"));
  detail.innerHTML =
    top(
      '<span class="identity">' +
        logo(s) +
        esc(s.agent) +
        " · " +
        esc(s.host) +
        "</span>",
    ) +
    '<div class="pad"><div class="info"><div class="split activity">' +
    pill(s) +
    "<small>" +
    age(s.updated) +
    "</small></div><h2>" +
    esc(s.title) +
    '</h2><p class="muted">' +
    esc([s.project, s.branch, s.model].filter(Boolean).join(" / ")) +
    '</p><p class="muted">' +
    esc(
      [
        s.tokens != null ? fmt(s.tokens) + " tokens" : "",
        s.cost != null ? "$" + s.cost.toFixed(2) : "",
        s.automated ? "Automated" : "",
      ]
        .filter(Boolean)
        .join(" · "),
    ) +
    "</p>" +
    '<div class="actions"><select id="lane" aria-label="Work lane" ' +
    (s.stale || !online ? "disabled" : "") +
    '><option value="">Untracked</option>' +
    lanes
      .map(
        (l) =>
          "<option " + (l === s.lane ? "selected" : "") + ">" + l + "</option>",
      )
      .join("") +
    "</select>" +
    (s.uid && ["Claude", "Codex"].includes(s.agent)
      ? '<button id="resume">' + icon("copy") + "Resume command</button>"
      : "") +
    (s.forkable && online ? '<button id="fork">Fork in Claude</button>' : "") +
    "</div>" +
    s.prs.filter(valid).map(link).join("") +
    "</div><div class=messages><h3>Conversation</h3>" +
    (s.partial ? "<small>Partial history</small>" : "") +
    x.messages
      .map(
        (m) =>
          '<div class="bubble ' +
          esc(m.role) +
          '"><strong>' +
          (m.role === "user" ? "You" : esc(s.agent)) +
          "</strong><p>" +
          esc(m.text) +
          "</p></div>",
      )
      .join("") +
    "</div></div>" +
    '<div class="foot split"><button id="latest">Latest message</button><button class="primary" id="question" ' +
    (s.stale || !online ? "disabled" : "") +
    ">" +
    icon("ask") +
    "Ask AI</button></div>";
  detailVersion = version;
  if (!detail.open) layoutDetail();
  else if (!update) markSelection();
  detail.scrollTop = update ? (near ? detail.scrollHeight : pos) : 0;
  $("#latest").onclick = () =>
    detail.scrollTo({ top: detail.scrollHeight, behavior: "smooth" });
  if ($("#fork")) $("#fork").onclick = () => ask([s], true);
  $("#question").onclick = () => ask([s]);
  $("#lane").onchange = async (e) => {
    e.target.disabled = true;
    try {
      await api("move", { id, lane: e.target.value, rev: s.rev });
      toast("Work board updated");
    } catch (err) {
      toast(err.message);
    }
    detailVersion = "";
    await refresh();
  };
  if ($("#resume"))
    $("#resume").onclick = async () => {
      const cmd =
        (s.agent === "Claude" ? "claude --resume " : "codex resume ") + s.uid;
      try {
        await navigator.clipboard.writeText(cmd);
        toast("Copied. Run in the project on " + s.host + ".");
      } catch {
        show(
          top("Resume on " + esc(s.host)) +
            '<div class="pad"><pre>' +
            esc(cmd) +
            "</pre></div>",
        );
      }
    };
}
function modelName(id) {
  const [provider, name] = id.split("/");
  return provider + " · " + (name === "default" ? "Default" : name);
}
async function ask(rows, fork = false) {
  const ids = rows
    .filter((s) => !s.stale)
    .slice(0, 8)
    .map((s) => s.id);
  const title = fork ? "Fork in Claude" : "Ask AI";
  show(
    top(title) +
      '<div class="pad" id="preparing">Loading available models…</div>',
  );
  const pending = $("#preparing");
  try {
    const preview = await api("preview", { ids });
    if (!pending.isConnected || !modal.open) return;
    const models = preview.models.filter(
      (m) => !fork || m === "Claude/default",
    );
    const families = ["Claude", "Codex", "Gemini"];
    const missing = Object.values(preview.unavailable || {})
      .map(esc)
      .join(" ");
    if (!models.length)
      throw Error(
        "No compatible models available. Check the clients on the hub. " +
          missing,
      );
    const chooser = fork
      ? ""
      : '<div class="providers">' +
        families
          .map(
            (f) =>
              '<button data-family="' +
              f +
              '" ' +
              (models.some((m) => m.startsWith(f + "/")) ? "" : "disabled") +
              ">" +
              icon(f) +
              f +
              "</button>",
          )
          .join("") +
        '</div><select id="model" aria-label="Answer model"></select>' +
        (missing ? '<p class="muted">' + missing + "</p>" : "");
    show(
      top(title) +
        '<div class="pad">' +
        chooser +
        "<details><summary>" +
        (fork
          ? esc(rows[0].title)
          : "Review excerpts from " +
            ids.length +
            " session" +
            (ids.length === 1 ? "" : "s")) +
        "</summary><pre>" +
        esc(preview.excerpt) +
        '</pre></details><p class="muted" id="disclosure"></p>' +
        '<textarea maxlength="1200" aria-label="Question" placeholder="What still needs my attention?"></textarea><p class="errorText" role="alert"></p><button class="primary" id="send"></button></div>',
    );
    const button = $("#send"),
      options = $("#model"),
      field = $("textarea"),
      err = $(".errorText");
    const choices = [...modal.querySelectorAll("[data-family]")];
    const enabled = choices.filter((b) => !b.disabled);
    const currentModel = () => (fork ? "Claude/default" : options.value);
    function select(f) {
      for (const b of choices)
        b.setAttribute("aria-pressed", b.dataset.family === f);
      if (!fork) {
        options.innerHTML = models
          .filter((m) => m.startsWith(f + "/"))
          .map(
            (m) =>
              '<option value="' +
              esc(m) +
              '">' +
              esc(m.split("/")[1].replace(/^default$/, "Default")) +
              "</option>",
          )
          .join("");
      }
      button.textContent = "Send to " + f;
      $("#disclosure").textContent = data.demo
        ? "Demo answers use sample data and stay on this device."
        : fork
          ? "Claude uses a separate copy of the full saved chat, including tool history beyond this preview. Tools are disabled."
          : f === "Gemini"
            ? "Google receives the excerpts and your question. Antigravity saves a local chat history on the hub."
            : (f === "Codex" ? "OpenAI" : "Anthropic") +
              " receives the excerpts and your question in a separate turn with tools disabled.";
    }
    choices.forEach((b) => (b.onclick = () => select(b.dataset.family)));
    select(models[0].split("/")[0]);
    button.onclick = async () => {
      const request = crypto.randomUUID();
      const question = field.value.trim();
      if (!question) return field.focus();
      const model = currentModel();
      button.disabled = true;
      field.readOnly = true;
      if (options) options.disabled = true;
      choices.forEach((b) => (b.disabled = true));
      const previous = sessionStorage.getItem("last");
      sessionStorage.setItem("last", request);
      try {
        await api("ask", {
          ids,
          version: preview.version,
          question,
          request,
          confirmed: true,
          model,
          fork: fork ? rows[0].uid : null,
        });
        if (button.isConnected && modal.open) receipt(request);
      } catch (error) {
        if (error.rejected) {
          if (sessionStorage.getItem("last") === request) {
            if (previous) sessionStorage.setItem("last", previous);
            else sessionStorage.removeItem("last");
          }
          button.disabled = false;
          field.readOnly = false;
          if (options) options.disabled = false;
          enabled.forEach((b) => (b.disabled = false));
          err.textContent = error.message;
          return;
        }
        err.textContent =
          error.message +
          " Check Last answer under Hosts before submitting again.";
      }
    };
  } catch (error) {
    if (pending.isConnected) pending.textContent = error.message;
  }
}
async function receipt(id) {
  show(top("Answer") + '<div class="pad" id="answer">Checking…</div>');
  const box = $("#answer");
  async function check() {
    if (!modal.open || !box.isConnected) return;
    try {
      const job = await api("job/" + id);
      box.innerHTML =
        '<div class="muted">' +
        esc(modelName(job.model)) +
        " · " +
        esc(job.status) +
        '</div><div class="bubble"><p>' +
        esc(job.answer || "Waiting for a response…") +
        "</p></div>";
      if (["running", "claimed"].includes(job.status)) setTimeout(check, 1500);
    } catch {
      box.textContent = "No confirmed answer. Check again before resending.";
    }
  }
  check();
}
function route() {
  selection++;
  if (detail.open) detail.close();
  tab =
    Object.keys(views).find((k) => location.hash === "#" + k.toLowerCase()) ||
    "Sessions";
  render();
}
$("nav").innerHTML = Object.keys(views)
  .map((k) => '<a href="#' + k.toLowerCase() + '">' + icon(k) + k + "</a>")
  .join("");
$(".search span").innerHTML = icon("search");
$("#sync").innerHTML = icon("sync");
$("#sync").onclick = async () => {
  await refresh();
  toast(online ? "Updated" : "Disconnected");
};
$("#ask").innerHTML = icon("ask") + "<span>Ask AI</span><span>Ask list</span>";
$("#ask").onclick = () => ask(visible);
$("#auto").onclick = () => {
  auto = !auto;
  render();
};
$("#filters").oninput = render;
$("#filterButton").onclick = (event) => {
  const b = event.currentTarget;
  b.setAttribute("aria-expanded", b.getAttribute("aria-expanded") !== "true");
};
$("#machines").onclick = () =>
  show(
    top("Hosts") +
      data.hosts
        .map(
          (h) =>
            '<div class="line"><div><strong>' +
            esc(h.host) +
            '</strong><p class="muted">' +
            h.count +
            " sessions · " +
            (h.updated ? age(h.updated) : "No scans") +
            "</p></div>" +
            (h.online ? "Online" : "Offline") +
            "</div>",
        )
        .join("") +
      (sessionStorage.getItem("last")
        ? '<div class="pad"><button id="last">Last answer</button></div>'
        : ""),
  );
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.hasAttribute("data-close")) b.closest("dialog").close();
  if (b.hasAttribute("data-state")) {
    status = b.dataset.state;
    render();
  }
  if (b.hasAttribute("data-reset")) {
    $("#search").value = $("#host").value = $("#source").value = status = "";
    auto = true;
    location.hash = "sessions";
    route();
  }
  if (b.dataset.open)
    openSession(b.dataset.open).catch(() =>
      toast("Refresh to open this session."),
    );
  if (b.id === "last") receipt(sessionStorage.getItem("last"));
});
for (const d of [detail, modal]) {
  d.onclose = () => {
    // A resize can close and reopen the same dialog before close is delivered.
    if (d.open) return;
    if (d === detail) {
      selection++;
      current = "";
      detailVersion = "";
      markSelection();
    } else if (detail.open) layoutDetail();
    if (d.contains($("#toast"))) document.body.append($("#toast"));
    d.replaceChildren();
  };
  d.onclick = (e) => {
    if (e.target === d && e.clientX < d.getBoundingClientRect().left) d.close();
  };
}
window.onhashchange = route;
document.onkeydown = (e) => {
  if (e.isComposing || e.defaultPrevented) return;
  if (
    e.key === "Escape" &&
    !modal.open &&
    detail.open &&
    !detail.matches(":modal")
  )
    detail.close();
  if (
    e.key === "/" &&
    !detail.open &&
    !modal.open &&
    document.activeElement !== $("#search")
  ) {
    e.preventDefault();
    $("#search").focus();
  }
};
document.onvisibilitychange = () => {
  if (!document.hidden) refresh();
};
route();
refresh();
setInterval(() => {
  if (!document.hidden) refresh().catch(() => {});
}, 8000);
