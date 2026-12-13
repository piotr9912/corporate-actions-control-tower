const $ = (id) => document.getElementById(id);
let data,
  selected = "CA-4101",
  seq = 0;
function add(box, tag, text = "", cls = "") {
  let el = document.createElement(tag);
  el.className = cls;
  el.textContent = text;
  box.append(el);
  return el;
}
async function api(path, body) {
  let res = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  let j = await res.json();
  if (!res.ok)
    throw Error(
      typeof j.detail === "string"
        ? j.detail
        : j.detail.map((x) => x.loc.join(".") + " " + x.msg).join(" / "),
    );
  return j;
}
function fail(e) {
  $("message").textContent = e.message;
}
function date(x) {
  return new Date(x).toISOString().slice(0, 16).replace("T", " ") + " UTC";
}
function showList() {
  let box = $("list");
  box.replaceChildren();
  for (let r of data.items) {
    let f = $("filter").value,
      n = r.notice;
    if (f !== "All events" && (f === "Blocked" ? !r.blocked : r.state !== f))
      continue;
    let b = add(
      box,
      "button",
      "",
      selected === n.event ? "item active" : "item",
    );
    let a = add(b, "div", "", "row");
    add(a, "b", n.issuer);
    add(a, "span", r.priority, r.priority + " pill");
    let line = add(b, "div", "", "row");
    add(line, "span", n.event + " · " + date(n.cutoff).slice(11, 16) + " UTC");
    add(line, "span", r.state);
    b.onclick = () => {
      selected = n.event;
      $("message").textContent = "";
      detail().catch(fail);
      if (innerWidth < 820) $("panel").scrollIntoView();
    };
  }
  if (!box.children.length) add(box, "p", "No events match this filter.");
}
async function load() {
  data = await api("cases");
  $("db").textContent = "●  " + data.database + "  /  LOCAL";
  $("model").disabled = !data.model;
  let stats = $("stats");
  stats.replaceChildren();
  for (let [k, test] of [
    ["Total events", () => true],
    ["Pending review", (r) => r.state === "Pending"],
    ["Blocked by controls", (r) => r.blocked],
    ["Escalated", (r) => r.state === "Escalated"],
  ]) {
    let s = add(stats, "div");
    add(s, "small", k);
    add(s, "strong", data.items.filter(test).length);
  }
  await detail();
}
async function detail() {
  let id = ++seq;
  showList();
  let box = $("panel");
  box.replaceChildren();
  let history = await api("cases/" + selected);
  if (id !== seq) return;
  let r = history[0],
    n = r.notice,
    e = n.election;
  let row = add(box, "div", "", "row");
  add(row, "small", n.event + "   /   REV " + n.revision);
  add(row, "span", r.state, "pill " + r.state);
  add(box, "h2", n.issuer, "title");
  let old = history.find((x) => x.notice.revision < n.revision)?.notice;
  if (old) {
    let diffs = ["cutoff", "eligible", "options", "election"]
      .filter((k) => JSON.stringify(old[k]) !== JSON.stringify(n[k]))
      .map((k) =>
        k === "cutoff"
          ? date(old.cutoff) + " → " + date(n.cutoff)
          : k + " changed",
      );
    add(
      box,
      "p",
      "Updated from rev " +
        old.revision +
        " · " +
        (diffs.join(" · ") || "New revision"),
      "change",
    );
  }
  let facts = add(box, "div", "", "facts");
  for (let [label, val] of [
    ["Eligible units", n.eligible.toLocaleString("en-US")],
    [
      "Election",
      e
        ? e.units.toLocaleString("en-US") +
          " " +
          e.option +
          " · rev " +
          e.revision
        : "Missing",
    ],
    ["Cutoff", date(n.cutoff)],
    ["Options", n.options.join(" / ")],
  ]) {
    let field = add(facts, "div");
    add(field, "small", label);
    add(field, "b", val);
  }
  row = add(box, "div", "", "row");
  add(row, "h3", "Control findings");
  add(row, "small", r.source);
  r.controls.forEach(([code, action], i) => {
    let item = add(box, "div", "", r.blocked ? "warn" : "ok");
    add(item, "b", code + " · " + r.flags[i].replaceAll("_", " "));
    add(item, "p", action);
  });
  add(box, "p", "Follow-up (" + r.origin + ") · " + r.followup);
  if (r.state === "Pending") {
    add(box, "h3", "Reviewer decision");
    let note = add(box, "textarea");
    note.id = "note";
    note.maxLength = 400;
    note.placeholder = "Add your rationale (5–400 characters)";
    note.setAttribute("aria-label", "Reviewer rationale");
    let buttons = add(box, "div", "", "row");
    for (let state of ["Escalated", "Ready"]) {
      let btn = add(
        buttons,
        "button",
        state === "Ready" ? "Mark ready" : "Escalate",
        state === "Ready" ? "primary" : "",
      );
      btn.disabled = r.blocked && state === "Ready";
      btn.onclick = async () => {
        if (note.value.trim().length < 5) {
          note.focus();
          note.placeholder = "Enter at least five characters";
          $("reason").textContent = "Enter at least five characters.";
          return;
        }
        buttons.inert = true;
        try {
          await api("cases/" + n.event + "/review", {
            state,
            note: note.value.trim(),
            version: r.version,
          });
          $("message").textContent = n.event + " · " + state + " recorded";
          await load();
        } catch (e) {
          $("reason").textContent = e.message;
        } finally {
          buttons.inert = false;
        }
      };
    }
    add(
      box,
      "p",
      r.blocked
        ? "Readiness blocked. Escalate or import a new revision."
        : "Internal review only. No external instruction.",
      "hint",
    ).id = "reason";
  }
  row = add(box, "div", "", "row");
  add(row, "h3", "Review history");
  let a = add(row, "a", "Export JSON");
  a.href = "/api/cases/" + n.event;
  a.download = n.event + ".json";
  for (let x of history) {
    let d = add(box, "details");
    add(
      d,
      "summary",
      "v" +
        x.version +
        " · " +
        x.actor +
        " · " +
        x.state +
        " · rev " +
        x.notice.revision,
    );
    add(d, "p", x.note);
    add(d, "small", "Recorded " + date(x.recorded));
    add(d, "pre", JSON.stringify(x.notice, null, 2));
  }
}
$("filter").onchange = showList;
$("refresh").onclick = () => {
  $("message").textContent = "";
  load().catch(fail);
};
let samples;
function sample(name) {
  $("input").value = JSON.stringify(samples[name], null, 2);
}
$("open").onclick = async () => {
  try {
    samples ??= {
      amendment: await api("example/amendment"),
      corrected: await api("example/corrected"),
    };
    sample("amendment");
    $("model").checked = false;
    $("error").textContent = "";
    $("modal").showModal();
  } catch (e) {
    fail(e);
  }
};
$("close").onclick = () => $("modal").close();
$("amend").onclick = () => sample("amendment");
$("correct").onclick = () => sample("corrected");
$("send").onclick = async () => {
  $("send").disabled = true;
  $("error").textContent = "Checking notice…";
  try {
    let result = await api("notices", {
      notice: JSON.parse($("input").value),
      use_model: $("model").checked,
    });
    selected = result.notice.event;
    $("filter").selectedIndex = 0;
    $("modal").close();
    $("message").textContent =
      selected + " · Current revision " + result.notice.revision;
    await load();
  } catch (e) {
    if ($("modal").open) $("error").textContent = e.message;
    else fail(e);
  } finally {
    $("send").disabled = false;
  }
};
load().catch(fail);
