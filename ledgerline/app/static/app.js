(function () {
  "use strict";
  var token = document.querySelector('meta[name="ledgerline-token"]').content;
  var workspace = document.querySelector(".workspace");
  var rid = workspace ? workspace.dataset.rid : null;

  function post(url, body) {
    return fetch(url, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Ledgerline-Token": token },
      body: JSON.stringify(body || {})
    }).then(function (r) {
      return r.json().then(function (data) {
        if (data.locked) { window.location = "/unlock"; }
        return data;
      });
    });
  }

  // ---- unlock
  var unlock = document.getElementById("unlock");
  if (unlock) {
    unlock.addEventListener("submit", function (e) {
      e.preventDefault();
      var body = { passphrase: unlock.passphrase.value };
      if (unlock.confirm) { body.confirm = unlock.confirm.value; }
      post("/api/unlock", body).then(function (data) {
        if (data.ok) { window.location = "/"; }
        else { document.getElementById("unlock-error").textContent = data.error; }
      });
    });
  }

  // ---- the preparer's own details
  var repForm = document.getElementById("representative");
  if (repForm) {
    repForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var body = {};
      repForm.querySelectorAll("input[name]").forEach(function (i) { body[i.name] = i.value; });
      post("/api/representative", body).then(function (data) {
        document.getElementById("representative-note").textContent = data.ok ? data.note : data.error;
      });
    });
  }

  // ---- reading a field's value from its controls
  function read(field) {
    var kind = field.dataset.kind, box = field.querySelector(".input");
    if (kind === "Boolean") {
      var on = box.querySelector("input:checked");
      return on ? on.value === "true" : null;
    }
    if (kind === "MultiEnum") {
      return Array.prototype.map.call(box.querySelectorAll("input:checked"), function (i) { return i.value; });
    }
    var group = box.querySelector(".group");
    if (group) {
      var out = {}, any = false;
      group.querySelectorAll("[data-key]").forEach(function (i) { out[i.dataset.key] = i.value.trim(); any = any || !!i.value.trim(); });
      return any ? out : null;
    }
    var input = box.querySelector("select, input");
    return input.value.trim() === "" ? null : input.value.trim();
  }

  function groupReady(field) {
    var group = field.querySelector(".group");
    if (!group) { return true; }
    var filled = 0, inputs = group.querySelectorAll("[data-key]");
    inputs.forEach(function (i) { if (i.value.trim()) { filled += 1; } });
    return filled === 0 || filled === inputs.length;   // wait until every part is in
  }

  function save(field, value) {
    var error = field.querySelector(".error");
    var enums = Array.prototype.map.call(
      document.querySelectorAll('.field[data-kind="Enum"]'), function (f) { return f.dataset.path; });
    post("/api/r/" + rid + "/set", { path: field.dataset.path, value: value, enums: enums }).then(function (data) {
      field.classList.toggle("saved", !!data.ok);
      field.classList.toggle("invalid", !data.ok);
      error.textContent = data.ok ? "" : data.error;
      if (data.ok) {
        document.getElementById("summary").innerHTML = data.summary;
        document.getElementById("client-label").textContent = data.label;
        refreshChoices(data.options || {});
        var note = document.getElementById("field-note");
        if (note && data.note) { note.textContent = data.note; note.hidden = false; }
        window.setTimeout(function () { field.classList.remove("saved"); }, 1500);
      }
    });
  }

  // Some choice lists depend on other answers (filing status on marital status, for one).
  function refreshChoices(options) {
    document.querySelectorAll('.field[data-kind="Enum"]').forEach(function (f) {
      var list = options[f.dataset.path], select = f.querySelector("select");
      if (!list || !select) { return; }
      var current = select.value, seen = false;
      select.textContent = "";
      select.appendChild(new Option("", ""));
      list.forEach(function (o) { select.appendChild(new Option(o[1], o[0])); seen = seen || o[0] === current; });
      if (current && !seen) { select.appendChild(new Option(current + " (no longer a choice)", current)); }
      select.value = current;
    });
  }

  document.addEventListener("change", function (e) {
    var field = e.target.closest(".field");
    if (!field || !rid || field.closest(".plainform")) { return; }
    if (!groupReady(field)) { return; }
    save(field, read(field));
  });

  // ---- Enter moves to the next entry, the way a ten-key operator expects
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Enter" || !e.target.matches(".field input:not([type=radio]):not([type=checkbox])")) { return; }
    e.preventDefault();
    var all = Array.prototype.filter.call(
      document.querySelectorAll(".field input, .field select"),
      function (el) { return el.offsetParent !== null && (el.type !== "radio" || el.checked || !el.form); });
    var next = all[all.indexOf(e.target) + 1];
    e.target.blur();
    if (next) { next.focus(); if (next.select) { next.select(); } }
  });

  // ---- roomy or compact rows, remembered on this computer
  var densityButton = document.querySelector('[data-action="density"]');
  function applyDensity(compact) {
    document.body.classList.toggle("compact", compact);
    if (densityButton) { densityButton.textContent = compact ? "Roomy" : "Compact"; }
  }
  var stored = null;
  try { stored = window.localStorage.getItem("ledgerline-density"); } catch (err) { stored = null; }
  applyDensity(stored === "compact");

  // ---- find a client in the list of returns
  var filter = document.getElementById("filter");
  if (filter) {
    filter.addEventListener("input", function () {
      var q = filter.value.trim().toLowerCase(), shown = 0;
      document.querySelectorAll("#returns tbody tr").forEach(function (row) {
        var hit = row.cells[0].textContent.toLowerCase().indexOf(q) !== -1;
        row.hidden = !hit; shown += hit ? 1 : 0;
      });
      document.getElementById("no-match").hidden = shown !== 0;
    });
  }

  // ---- buttons
  document.addEventListener("click", function (e) {
    var button = e.target.closest("[data-action]");
    if (!button) { return; }
    var action = button.dataset.action;
    if (action === "density") {
      var compact = !document.body.classList.contains("compact");
      applyDensity(compact);
      try { window.localStorage.setItem("ledgerline-density", compact ? "compact" : "roomy"); } catch (err) { /* private mode */ }
    } else if (action === "print") {
      window.print();
    } else if (action === "lock") {
      post("/api/lock").then(function () { window.location = "/unlock"; });
    } else if (action === "new-return") {
      post("/api/returns").then(function (data) { if (data.ok) { window.location = "/r/" + data.id; } });
    } else if (action === "clear") {
      var field = button.closest(".field");
      field.querySelectorAll("input:checked").forEach(function (i) { i.checked = false; });
      save(field, null);
    } else if (action === "add-item") {
      post("/api/r/" + rid + "/add", { collection: button.dataset.collection }).then(function () { window.location.reload(); });
    } else if (action === "remove-item") {
      if (button.dataset.armed !== "yes") { button.dataset.armed = "yes"; button.textContent = "Click again to remove"; return; }
      post("/api/r/" + rid + "/remove", { collection: button.dataset.collection, id: button.dataset.id }).then(function () { window.location.reload(); });
    } else if (action === "delete-return") {
      if (button.dataset.armed !== "yes") { button.dataset.armed = "yes"; button.textContent = "Click again to delete for good"; return; }
      post("/api/r/" + rid + "/delete").then(function () { window.location = "/"; });
    }
  });
})();
