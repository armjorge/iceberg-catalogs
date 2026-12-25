const token = new URLSearchParams(location.search).get("token") || "";
const NAME = /^[a-z0-9_]+$/;
const state = {
  screen: "catalog",
  initiative: "all",
  renameInitiative: "",
  renameValue: "",
  catalog: { initiatives: [], databases: [], tables: [], tags: [] },
  savedInitiatives: [],
  search: "",
  selectedTags: [],
  tagMode: "all",
  dataset: "",
  uploadFiles: [],
  preview: null,
  loadResult: null,
  loadBusy: false,
  rule: null,
  inspect: null,
  descriptionTarget: "",
  newDraft: null,
  compare: [],
  warehouse: null,
};

function headers() {
  return { "X-Catalog-Token": token };
}

async function api(path, options = {}) {
  const opts = { ...options, headers: { ...headers(), ...(options.headers || {}) } };
  const response = await fetch(path, opts);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "the request failed");
  return data;
}

function $(id) { return document.getElementById(id); }

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function showBanner(text, ok) {
  const banner = $("banner");
  banner.textContent = text;
  banner.classList.toggle("hidden", !text);
  banner.classList.toggle("ok", !!ok);
}

function clearMessages() {
  showBanner("");
  document.querySelectorAll(".btn-msg").forEach((el) => { el.textContent = ""; el.className = "btn-msg"; });
}

function setScreen(name) {
  state.screen = name;
  clearMessages();
  document.querySelectorAll(".screen").forEach((el) => el.classList.add("hidden"));
  const screen = $("screen-" + name);
  if (screen) screen.classList.remove("hidden");
  document.querySelectorAll(".nav").forEach((el) => el.classList.toggle("active", el.dataset.screen === name || (name === "new" && el.dataset.screen === "catalog") || (name === "table" && el.dataset.screen === "catalog")));
}

function msgNear(button, text, kind) {
  let msg = button.parentElement && button.parentElement.querySelector(".btn-msg");
  if (!msg) {
    msg = document.createElement("span");
    msg.className = "btn-msg";
    button.insertAdjacentElement("afterend", msg);
  }
  msg.className = "btn-msg " + (kind || "");
  msg.textContent = text || "";
}

async function withButton(button, work) {
  if (!button || button.disabled) return;
  button.disabled = true;
  msgNear(button, "Working...", "working");
  try {
    const result = await work();
    msgNear(button, "Done", "done");
    return result;
  } catch (err) {
    msgNear(button, err.message || "Error", "error");
    throw err;
  } finally {
    button.disabled = false;
  }
}

function requireDataset() {
  if (state.dataset) return true;
  showBanner("Choose a dataset.");
  setScreen("catalog");
  renderCatalog();
  return false;
}

function nowStamp() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
}

function toPicker(value) {
  if (!value) return "";
  return value.replace(" ", "T").slice(0, 19);
}

function fromPicker(value) {
  if (!value) return "";
  const text = value.replace("T", " ");
  return text.length === 16 ? text + ":00" : text;
}

function nameProblem(value, label) {
  if (!value) return label + " is required";
  if (!NAME.test(value)) return label + " uses lowercase letters, numbers and underscores";
  return "";
}

async function refreshStatus() {
  const status = await api("/api/status");
  if (!status.ok) {
    showBanner(status.issues.map((item) => item.message + ". Fix: " + item.fix).join(" "));
  }
  return status;
}

async function refreshCatalog() {
  state.catalog = await api("/api/catalog");
  try { state.savedInitiatives = (await api("/api/initiatives")).initiatives || []; } catch (err) { state.savedInitiatives = []; }
  renderInitiatives();
  if (state.screen === "catalog") renderCatalog();
}

function renderInitiatives() {
  const list = $("initiative-list");
  list.innerHTML = "";
  document.querySelector(".initiative[data-initiative='all']").classList.toggle("active", state.initiative === "all");
  for (const name of state.catalog.initiatives) {
    const count = (state.catalog.databases || []).filter((row) => row.initiative === name).length
      || new Set((state.catalog.tables || []).filter((row) => row.initiative === name).map((row) => row.database)).size;
    const row = document.createElement("div");
    row.className = "initiative-row";
    const button = document.createElement("button");
    button.className = "initiative" + (state.initiative === name ? " active" : "");
    button.innerHTML = `${esc(name)}<br><small>${count} databases</small>`;
    button.onclick = () => { state.initiative = name; renderInitiatives(); renderCatalog(); };
    const rename = document.createElement("button");
    rename.type = "button";
    rename.className = "rename-initiative";
    rename.textContent = "Rename";
    rename.onclick = (event) => {
      event.stopPropagation();
      showRenameInitiative(name);
    };
    row.appendChild(button);
    row.appendChild(rename);
    list.appendChild(row);
    if (state.renameInitiative === name) {
      const form = document.createElement("div");
      form.className = "rename-form";
      form.innerHTML = `<input id="rename-initiative-name" value="${esc(state.renameValue || name)}"><button type="button" id="save-rename">Save</button><span class="field-error" id="err-rename"></span>`;
      list.appendChild(form);
      const input = form.querySelector("#rename-initiative-name");
      const error = form.querySelector("#err-rename");
      const paint = () => {
        error.textContent = initiativeNameProblem(input.value.trim(), name);
      };
      input.oninput = paint;
      paint();
      form.querySelector("#save-rename").onclick = (event) => saveRenameInitiative(name, input, error, event.target).catch(() => {});
      input.focus();
    }
  }
}

function initiativeNameProblem(value, current) {
  const problem = nameProblem(value, "Initiative");
  if (problem) return problem;
  const names = new Set([...(state.savedInitiatives || []).map((item) => item.name), ...(state.catalog.initiatives || [])]);
  if (value !== current && names.has(value)) return "that initiative name is already in use";
  return "";
}

function showRenameInitiative(name) {
  state.renameInitiative = name;
  state.renameValue = name;
  renderInitiatives();
}

async function saveRenameInitiative(oldName, input, error, button) {
  const next = input.value.trim();
  state.renameValue = next;
  const problem = initiativeNameProblem(next, oldName);
  error.textContent = problem;
  if (problem) throw new Error(problem);
  try {
    await withButton(button, async () => {
      await api("/api/initiatives/rename", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ old: oldName, new: next }) });
    });
  } catch (err) {
    error.textContent = err.message || "Error";
    throw err;
  }
  state.renameInitiative = "";
  state.renameValue = "";
  state.initiative = next;
  await refreshCatalog();
  if ($("new-initiative")) {
    const selected = $("new-initiative").value === oldName ? next : $("new-initiative").value;
    $("new-initiative").innerHTML = initiativeOptions(selected);
    $("new-database").innerHTML = databaseOptions(selected === "__new__" ? $("new-initiative-name").value : selected, $("new-database").value);
  }
  if (state.screen === "catalog") renderCatalog();
}

function schemaBadge(schema) {
  if (schema === "read") return '<span class="schema read">On read</span>';
  if (schema === "write") return '<span class="schema write">On write</span>';
  return "<span class='muted'>No rule yet</span>";
}

function visibleTables() {
  let rows = state.catalog.tables || [];
  if (state.initiative && state.initiative !== "all") {
    rows = rows.filter((row) => row.initiative === state.initiative);
  }
  if (state.search) {
    const needle = state.search.toLocaleLowerCase();
    rows = rows.filter((row) =>
      String(row.dataset || "").toLocaleLowerCase().includes(needle)
      || String(row.database || "").toLocaleLowerCase().includes(needle)
      || String(row.table || "").toLocaleLowerCase().includes(needle)
      || String(row.description || "").toLocaleLowerCase().includes(needle)
    );
  }
  if (state.selectedTags.length) {
    const wanted = state.selectedTags.map((tag) => tag.trim().toLocaleLowerCase());
    rows = rows.filter((row) => {
      const have = new Set((row.tags || []).map((tag) => String(tag).trim().toLocaleLowerCase()));
      return state.tagMode === "any" ? wanted.some((tag) => have.has(tag)) : wanted.every((tag) => have.has(tag));
    });
  }
  return rows;
}

function needsColumns(row) {
  return row.schema === "write" && !row.has_table && !(row.row_count > 0);
}

function renderCatalog() {
  const tags = (state.catalog.tags || []).map((tag) => `<button class="tag ${state.selectedTags.includes(tag) ? "on" : ""}" data-tag="${esc(tag)}">${esc(tag)}</button>`).join("");
  const byInitiative = {};
  visibleTables().forEach((row) => {
    const initiative = row.initiative || "";
    byInitiative[initiative] = byInitiative[initiative] || {};
    const grouped = byInitiative[initiative];
    grouped[row.database] = grouped[row.database] || { database: row.database, initiative, tags: row.database_tags || [], tables: [] };
    grouped[row.database].tables.push(row);
  });
  const sections = Object.keys(byInitiative).sort().map((initiative) => {
    const cards = Object.values(byInitiative[initiative]).map((group) => `
    <div class="card">
      <div class="spread"><h2>Database: ${esc(group.database)}</h2><div>${(group.tags || []).map((tag) => `<span class="tag">${esc(tag)}</span>`).join("")}</div></div>
      <table>
        <thead><tr><th>Table</th><th>Schema</th><th>Description</th><th>Row count</th><th>Latest file date</th><th></th></tr></thead>
        <tbody>${group.tables.map((row) => `
          <tr>
            <td><button class="link" data-open="${esc(row.dataset)}">${esc(row.table)}</button></td>
            <td>${schemaBadge(row.schema)}</td>
            <td>${esc(row.needs_columns ? "Needs columns" : (row.description || ""))}</td>
            <td>${esc(row.row_count ?? 0)}</td>
            <td>${esc(row.last_file_date || row.last_file || "—")}</td>
            <td><button class="link" data-upload="${esc(row.dataset)}">Upload</button></td>
          </tr>`).join("")}</tbody>
      </table>
    </div>`).join("");
    return `<section class="initiative-section"><h1>${esc(initiative)}</h1>${cards}</section>`;
  }).join("") || "<p>No tables yet.</p>";
  $("screen-catalog").innerHTML = `
    <div class="spread">
      <div>
        <p class="muted">Initiatives, databases and tables from the saved list and the catalog.</p>
      </div>
      <div class="row">
        <button id="refresh-catalog">Refresh</button>
        <button class="primary" id="new-dataset">New dataset</button>
      </div>
    </div>
    <div class="row">
      <input id="search" placeholder="Search" value="${esc(state.search)}">
      ${tags}
      <label><input type="radio" name="mode" value="all" ${state.tagMode === "all" ? "checked" : ""}> all</label>
      <label><input type="radio" name="mode" value="any" ${state.tagMode === "any" ? "checked" : ""}> any</label>
    </div>
    ${sections}`;
  $("search").oninput = (event) => {
    state.search = event.target.value;
    const pos = event.target.selectionStart;
    renderCatalog();
    $("search").focus();
    $("search").setSelectionRange(pos, pos);
  };
  $("refresh-catalog").onclick = (event) => withButton(event.target, () => refreshCatalog()).catch(() => {});
  $("new-dataset").onclick = () => { setScreen("new"); renderNew(); };
  $("screen-catalog").querySelectorAll("[data-tag]").forEach((el) => {
    el.onclick = () => {
      const tag = el.dataset.tag;
      state.selectedTags = state.selectedTags.includes(tag) ? state.selectedTags.filter((item) => item !== tag) : [...state.selectedTags, tag];
      renderCatalog();
    };
  });
  $("screen-catalog").querySelectorAll("input[name=mode]").forEach((el) => {
    el.onchange = () => { state.tagMode = el.value; renderCatalog(); };
  });
  $("screen-catalog").querySelectorAll("[data-open]").forEach((el) => {
    el.onclick = () => openTable(el.dataset.open);
  });
  $("screen-catalog").querySelectorAll("[data-upload]").forEach((el) => {
    el.onclick = () => openUpload(el.dataset.upload).catch((err) => showBanner(err.message));
  });
}

async function openTable(dataset) {
  const detail = await api("/api/table/" + encodeURIComponent(dataset));
  state.dataset = dataset;
  const columns = (detail.columns || []).map((name) => `<th>${esc(name)}</th>`).join("");
  const rows = (detail.rows || []).map((row) => `<tr>${(detail.columns || []).map((name) => `<td>${esc(row[name] ?? "")}</td>`).join("")}</tr>`).join("");
  const files = (detail.files || []).map((file) => `
    <tr>
      <td>${esc(file.file_name)}</td>
      <td><input type="datetime-local" step="1" data-file-id="${esc(file.file_id)}" value="${esc(toPicker(file.file_date))}"></td>
      <td>${esc(file.file_id)}</td>
      <td>${esc(file.left_out || "")}</td>
      <td><button data-correct="${esc(file.file_id)}">Save date</button></td>
    </tr>`).join("");
  $("screen-table").innerHTML = `
    <h1>${esc(dataset)}</h1>
    <p>${schemaBadge(detail.schema)} ${esc(detail.row_count)} rows</p>
    <p>Initiative <strong>${esc(detail.initiative)}</strong> · Database <strong>${esc(detail.database)}</strong> · Table <strong>${esc(detail.table)}</strong></p>
    ${detail.error ? `<p class="bad">${esc(detail.error)}</p>` : ""}
    <div class="row"><button class="primary" id="copy-query">Copy query</button><button id="back-catalog">Back to catalog</button></div>
    <div class="card"><h3>Columns</h3><p>${(detail.columns || []).map((name) => esc(name)).join(", ")}</p></div>
    <div class="card"><h3>Loaded files</h3><table><thead><tr><th>File</th><th>File date</th><th>File id</th><th>Left out</th><th></th></tr></thead><tbody>${files || "<tr><td colspan='5'>No files yet.</td></tr>"}</tbody></table></div>
    <div class="card"><h3>First 50 rows</h3><div class="grid-box"><table><thead><tr>${columns}</tr></thead><tbody>${rows}</tbody></table></div></div>`;
  setScreen("table");
  $("back-catalog").onclick = () => { setScreen("catalog"); renderCatalog(); };
  $("copy-query").onclick = (event) => withButton(event.target, async () => {
    const query = await api("/api/table/" + encodeURIComponent(dataset) + "/query");
    await navigator.clipboard.writeText(query.sql);
  }).catch(() => {});
  $("screen-table").querySelectorAll("[data-correct]").forEach((el) => {
    el.onclick = (event) => withButton(event.target, async () => {
      const input = $("screen-table").querySelector(`input[data-file-id="${el.dataset.correct}"]`);
      const fileDate = fromPicker(input.value);
      await api("/api/file-date", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dataset, file_id: el.dataset.correct, file_date: fileDate }) });
      await openTable(dataset);
    }).catch(() => {});
  });
}

function datasetChoices() {
  return (state.catalog.tables || []).map((row) => row.dataset);
}

function destinationOf(dataset) {
  const row = (state.catalog.tables || []).find((item) => item.dataset === dataset) || {};
  const database = (dataset || "").split(".")[0] || "";
  const table = (dataset || "").split(".")[1] || "";
  return {
    initiative: row.initiative || (state.savedInitiatives.find((item) => (item.databases || []).includes(database)) || {}).name || database.split("_")[0],
    database: row.database || database,
    table: row.table || table,
  };
}

function loadWhy() {
  if (!state.dataset) return "Choose a dataset";
  if (!state.uploadFiles.length) return "Add files first";
  if (!state.preview) return "Checking files...";
  const blocked = (state.preview.results || []).filter((item) => item.status === "needs_leave_out" || item.status === "rejected" || item.status === "Needs columns");
  if ((state.preview.results || []).some((item) => item.reason === "Needs columns" || item.status === "rejected" && item.reason === "Needs columns")) return "Needs columns";
  if ((state.preview.results || []).some((item, index) => (item.leftovers || []).length && !(state.uploadFiles[index] && state.uploadFiles[index].leaveOut))) return "Leave leftover cells out, or remove those files";
  if (state.uploadFiles.some((file) => !/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(file.fileDate || ""))) return "Each file needs a date and time";
  if (state.loadBusy) return "Loading";
  const ready = (state.preview.results || []).filter((item) => item.status === "previewed").length;
  if (!ready) return blocked.length ? (blocked[0].reason || "No file can be loaded") : "No file can be loaded";
  return "";
}

function renderUpload() {
  const dest = destinationOf(state.dataset);
  const options = datasetChoices().map((name) => `<option value="${esc(name)}" ${name === state.dataset ? "selected" : ""}>${esc(name)}</option>`).join("");
  const files = state.uploadFiles.map((file, index) => `
    <tr>
      <td>${esc(file.name)}${file.reason ? `<br><span class="bad">${esc(file.reason)}</span>` : ""}</td>
      <td><input type="datetime-local" step="1" data-date="${index}" value="${esc(toPicker(file.fileDate))}" ${state.loadBusy ? "disabled" : ""}></td>
      <td><input data-url="${index}" value="${esc(file.sourceUrl || "")}" ${state.loadBusy ? "disabled" : ""}></td>
      <td><input data-notes="${index}" value="${esc(file.notes || "")}" ${state.loadBusy ? "disabled" : ""}></td>
      <td><button data-remove="${index}" ${state.loadBusy ? "disabled" : ""}>Remove</button></td>
    </tr>`).join("");
  const previewItems = (state.preview && state.preview.results || []);
  const preview = previewItems.map((item, index) => `
    <tr>
      <td>${esc(item.file_name)}</td>
      <td>${esc(item.version || (item.sheets || []).map((sheet) => sheet.sheet + " " + sheet.row_count).join(", ") || "—")}</td>
      <td>${esc(item.row_count ?? "")}</td>
      <td>${esc((item.ignored_headers || []).join(", ") || "—")}</td>
      <td>${esc((item.unknown_headers || []).join(", "))}</td>
      <td>${esc((item.unmatched_conditions || []).join(", "))}</td>
      <td>${esc((item.unused_sheets || []).map((name) => name + " not loaded").join(", "))}</td>
      <td>${esc(item.reason || item.status)}${item.fix ? " · " + esc(item.fix) : ""}</td>
    </tr>
    ${item.leftovers && item.leftovers.length ? `<tr><td colspan="8">Notes outside the table: ${item.leftovers.map((cell) => esc(cell.cell) + " " + esc(cell.value)).join("; ")}
      ${state.uploadFiles[index] && state.uploadFiles[index].leaveOut ? "Left out for this file" : `<button data-leave="${index}">Leave these cells out</button>`}</td></tr>` : ""}
    ${item.matching_sheet ? `<tr><td colspan="8">Columns match, but the sheet name is different: ${esc(item.matching_sheet)}. Other sheets are not loaded.
      <button data-add-sheet="${esc(item.matching_sheet)}">Add a version for that sheet</button></td></tr>` : ""}
    ${(item.unknown_headers || []).length ? `<tr><td colspan="8">Unknown headers: ${(item.unknown_headers || []).map((header) => `
      <div>${esc(header)}
        <button data-add-col="${esc(header)}">Add as a new optional column</button>
        <select data-alias="${esc(header)}"><option value="">Use as another name for...</option>${columnNames().map((name) => `<option value="${esc(name)}">${esc(name)}</option>`).join("")}</select>
        <button data-ignore="${esc(header)}">Leave it out</button>
      </div>`).join("")}</td></tr>` : ""}`).join("");
  const results = (state.loadResult || []).map((item) => `
    <tr>
      <td>${esc(item.file_name)}</td>
      <td><span class="${item.status === "loaded" ? "ok" : "bad"}">${esc(String(item.status || "").replace("_", " "))}</span></td>
      <td>${esc(item.row_count ?? 0)}</td>
      <td>${esc(item.rows_loaded ?? 0)}</td>
      <td>${esc(item.table_rows ?? "")}</td>
      <td>${esc(item.reason || item.version || "")}${item.fix ? " · " + esc(item.fix) : ""}</td>
    </tr>`).join("");
  const why = loadWhy();
  const n = state.uploadFiles.length;
  const loadLabel = UploadState.loadButtonLabel(n);
  $("screen-upload").innerHTML = `
    <h1>Upload</h1>
    <p>Initiative <strong>${esc(dest.initiative || "—")}</strong> · database <strong>${esc(dest.database || "—")}</strong> · table <strong>${esc(dest.table || "—")}</strong></p>
    <label>Dataset <select id="upload-dataset" ${state.loadBusy ? "disabled" : ""}><option value="">Choose a dataset</option>${options}</select></label>
    <div class="drop${state.loadBusy ? " blocked" : ""}" id="drop">${state.loadBusy ? "Wait for the load to finish" : "Drop files here, or click to choose (xlsx, xlsb, csv)"}</div>
    <input id="file-input" type="file" multiple hidden ${state.loadBusy ? "disabled" : ""}>
    <div class="row">
      <span>File date for all files</span>
      <input id="other-date" type="datetime-local" step="1">
      <button id="apply-all">Use for all files</button>
    </div>
    <div class="card"><table><thead><tr><th>File</th><th>File date</th><th>Source URL (optional)</th><th>Notes (optional)</th><th></th></tr></thead><tbody>${files}</tbody></table>
      <button id="clear-files" ${!n || state.loadBusy ? "disabled" : ""}>Clear all</button>
    </div>
    <div class="row">
      <button id="preview-files">Check again</button>
      <button class="primary" id="confirm-load" ${why ? "disabled" : ""}>${esc(loadLabel)}</button>
      <span class="muted" id="load-why">${esc(why)}</span>
    </div>
    <div id="check-status" class="muted">${state.preview ? "" : (n ? "Checking files..." : "")}</div>
    <div id="load-progress" class="card hidden"></div>
    ${preview ? `<div class="card"><h3>Preview</h3><table><thead><tr><th>File</th><th>Matched version / sheets</th><th>Row count</th><th>Left out</th><th>Unknown headers</th><th>Values with no condition</th><th>Other sheets</th><th>Detail</th></tr></thead><tbody>${preview}</tbody></table></div>` : ""}
    ${results ? `<div class="card"><h3>Upload result</h3><table><thead><tr><th>File</th><th>Status</th><th>Rows in the file</th><th>Rows loaded</th><th>Total rows in the table</th><th>Detail</th></tr></thead><tbody>${results}</tbody></table>
      <button class="primary" id="open-table">Open table</button></div>` : ""}`;
  const drop = $("drop");
  const input = $("file-input");
  drop.onclick = () => {
    if (state.loadBusy) {
      showBanner("Wait for the load to finish");
      return;
    }
    input.click();
  };
  drop.ondragover = (event) => {
    event.preventDefault();
    if (!state.loadBusy) drop.classList.add("over");
  };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (event) => {
    event.preventDefault();
    drop.classList.remove("over");
    if (state.loadBusy) {
      showBanner("Wait for the load to finish");
      return;
    }
    addFiles(event.dataTransfer.files);
  };
  input.onchange = () => {
    const chosen = Array.from(input.files || []);
    input.value = "";
    if (state.loadBusy) {
      showBanner("Wait for the load to finish");
      return;
    }
    addFiles(chosen);
  };
  $("upload-dataset").onchange = (event) => changeUploadDataset(event.target.value).catch((err) => showBanner(err.message));
  $("screen-upload").querySelectorAll("[data-remove]").forEach((el) => {
    el.onclick = () => removeUploadFile(Number(el.dataset.remove)).catch((err) => showBanner(err.message));
  });
  if ($("clear-files")) $("clear-files").onclick = () => clearUploadFiles().catch((err) => showBanner(err.message));
  $("apply-all").onclick = () => {
    const value = fromPicker($("other-date").value) || nowStamp();
    state.uploadFiles.forEach((file) => file.fileDate = value);
    renderUpload();
  };
  $("screen-upload").querySelectorAll("[data-date]").forEach((el) => el.onchange = () => { state.uploadFiles[el.dataset.date].fileDate = fromPicker(el.value); renderUpload(); });
  $("screen-upload").querySelectorAll("[data-url]").forEach((el) => el.onchange = () => { state.uploadFiles[el.dataset.url].sourceUrl = el.value; });
  $("screen-upload").querySelectorAll("[data-notes]").forEach((el) => el.onchange = () => { state.uploadFiles[el.dataset.notes].notes = el.value; });
  $("preview-files").onclick = (event) => withButton(event.target, previewFiles).catch(() => {});
  $("confirm-load").onclick = confirmLoad;
  $("screen-upload").querySelectorAll("[data-leave]").forEach((el) => el.onclick = (event) => withButton(event.target, async () => {
    state.uploadFiles[el.dataset.leave].leaveOut = true;
    await previewFiles();
  }).catch(() => {}));
  $("screen-upload").querySelectorAll("[data-ignore]").forEach((el) => el.onclick = (event) => withButton(event.target, () => saveUnknownHeader(el.dataset.ignore, "ignore")).catch(() => {}));
  $("screen-upload").querySelectorAll("[data-add-col]").forEach((el) => el.onclick = (event) => withButton(event.target, () => saveUnknownHeader(el.dataset.addCol, "add")).catch(() => {}));
  $("screen-upload").querySelectorAll("[data-alias]").forEach((el) => el.onchange = () => { if (el.value) saveUnknownHeader(el.dataset.alias, "alias", el.value); });
  $("screen-upload").querySelectorAll("[data-add-sheet]").forEach((el) => el.onclick = (event) => withButton(event.target, () => addSheetVersion(el.dataset.addSheet)).catch(() => {}));
  if ($("open-table")) $("open-table").onclick = () => openTable(state.dataset);
  if (state.uploadFiles.length && !state.preview && !state.loadBusy) previewFiles();
}

function columnNames() {
  const rule = state.rule || {};
  const names = [];
  Object.values(rule.versions || {}).forEach((version) => (version.columns || []).forEach((column) => { if (column.name && !names.includes(column.name)) names.push(column.name); }));
  return names;
}

async function addFiles(fileList) {
  if (state.loadBusy) {
    showBanner("Wait for the load to finish");
    return;
  }
  clearMessages();
  for (const file of fileList) {
    if (state.loadBusy) {
      showBanner("Wait for the load to finish");
      return;
    }
    let suggested = nowStamp();
    try { suggested = (await api("/api/suggest-date?name=" + encodeURIComponent(file.name))).file_date; } catch (err) { suggested = nowStamp(); }
    if (state.loadBusy) {
      showBanner("Wait for the load to finish");
      return;
    }
    state.uploadFiles.push({ file, name: file.name, fileDate: suggested, sourceUrl: "", notes: "", leaveOut: false, reason: "" });
  }
  state.preview = null;
  state.loadResult = null;
  renderUpload();
}

async function openUpload(dataset) {
  await changeUploadDataset(dataset);
  setScreen("upload");
  renderUpload();
}

async function changeUploadDataset(next) {
  next = next || "";
  if (next === state.dataset) {
    state.dataset = next;
    return;
  }
  if (state.uploadFiles.length) {
    const keep = await askKeepFiles(state.uploadFiles.length, next || "the chosen dataset");
    if (!keep) {
      state.uploadFiles = [];
      state.preview = null;
    } else {
      state.preview = null;
    }
  }
  state.dataset = next;
  state.loadResult = null;
  renderUpload();
}

function askKeepFiles(count, dataset) {
  const box = $("keep-files");
  $("keep-files-text").textContent = UploadState.keepFilesQuestion(count, dataset);
  box.classList.remove("hidden");
  return new Promise((resolve) => {
    const finish = (keep) => {
      box.classList.add("hidden");
      $("keep-files-keep").onclick = null;
      $("keep-files-clear").onclick = null;
      resolve(keep);
    };
    $("keep-files-keep").onclick = () => finish(true);
    $("keep-files-clear").onclick = () => finish(false);
  });
}

async function removeUploadFile(index) {
  if (state.loadBusy) return;
  state.uploadFiles.splice(index, 1);
  state.preview = null;
  renderUpload();
}

async function clearUploadFiles() {
  if (state.loadBusy) return;
  state.uploadFiles = [];
  state.preview = null;
  renderUpload();
}

async function previewFiles() {
  if (!requireDataset()) return;
  const status = $("check-status");
  if (status) status.textContent = "Checking files...";
  const body = new FormData();
  body.append("dataset", state.dataset);
  body.append("leave_out", JSON.stringify(state.uploadFiles.map((item) => !!item.leaveOut)));
  state.uploadFiles.forEach((item) => body.append("files", item.file, item.name));
  try {
    state.preview = await api("/api/preview", { method: "POST", body });
    try { state.rule = (await api("/api/rule/" + encodeURIComponent(state.dataset))).rule; } catch (err) { /* no rule */ }
  } catch (err) {
    showBanner(err.message);
    return;
  }
  renderUpload();
}

async function saveUnknownHeader(header, action, alias) {
  const detail = await api("/api/rule/" + encodeURIComponent(state.dataset));
  const rule = detail.rule;
  rule.ignored_headers = rule.ignored_headers || [];
  const versionId = Object.keys(rule.versions || {})[0];
  const version = rule.versions[versionId];
  if (action === "ignore" && !rule.ignored_headers.includes(header)) rule.ignored_headers.push(header);
  if (action === "add") version.columns.push({ name: header.toLocaleLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "column", headers: [header], optional: true });
  if (action === "alias") {
    const column = version.columns.find((item) => item.name === alias);
    if (column && !column.headers.includes(header)) column.headers.push(header);
  }
  await api("/api/rule/" + encodeURIComponent(state.dataset), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rule, confirm: true }) });
  state.rule = rule;
  await previewFiles();
}

async function addSheetVersion(sheet) {
  const detail = await api("/api/rule/" + encodeURIComponent(state.dataset));
  const rule = detail.rule;
  const versions = Object.keys(rule.versions || {});
  const source = rule.versions[versions[0]];
  const next = "v" + (versions.length + 1);
  rule.versions[next] = JSON.parse(JSON.stringify(source));
  rule.versions[next].sheets = [sheet];
  await api("/api/rule/" + encodeURIComponent(state.dataset), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rule, confirm: true }) });
  await previewFiles();
}

function paintLoadProgress(index, name, step, started) {
  const progress = $("load-progress");
  if (!progress) return;
  progress.classList.remove("hidden");
  const elapsed = Math.round((Date.now() - started) / 1000);
  progress.textContent = `File ${index + 1} of ${state.uploadFiles.length}: ${name} · ${step} · ${elapsed}s`;
}

async function confirmLoad() {
  if (state.loadBusy || loadWhy()) return;
  const names = state.uploadFiles.map((item) => item.name);
  if (!window.confirm(UploadState.loadConfirmMessage(state.dataset, names))) return;
  const loading = state.uploadFiles.slice();
  state.loadBusy = true;
  state.loadResult = [];
  const started = Date.now();
  renderUpload();
  const timer = setInterval(() => {
    const current = loading[state.loadResult.length] || loading[loading.length - 1];
    if (current) paintLoadProgress(Math.min(state.loadResult.length, loading.length - 1), current.name, "loading", started);
  }, 500);
  for (let index = 0; index < loading.length; index += 1) {
    const item = loading[index];
    paintLoadProgress(index, item.name, "sending", started);
    const body = new FormData();
    body.append("dataset", state.dataset);
    body.append("confirm", "true");
    body.append("payload", JSON.stringify([{ file_date: item.fileDate, source_url: item.sourceUrl, notes: item.notes, leave_out: !!item.leaveOut }]));
    body.append("files", item.file, item.name);
    try {
      paintLoadProgress(index, item.name, "loading", started);
      const loaded = await api("/api/stage-load", { method: "POST", body });
      const result = (loaded.results || [])[0] || { file_name: item.name, status: "rejected", reason: "no result" };
      try {
        const detail = await api("/api/table/" + encodeURIComponent(state.dataset));
        result.table_rows = detail.row_count;
      } catch (err) { /* keep the file count */ }
      state.loadResult.push(result);
    } catch (err) {
      state.loadResult.push({ file_name: item.name, status: "rejected", reason: err.message, fix: "Fix the date, the rule, or the file, then check again" });
    }
    item.reason = state.loadResult[state.loadResult.length - 1].reason || "";
    renderUpload();
    paintLoadProgress(index, item.name, state.loadResult[state.loadResult.length - 1].status || "done", started);
  }
  clearInterval(timer);
  state.uploadFiles = UploadState.keptFilesAfterLoad(loading, state.loadResult);
  state.preview = null;
  state.loadBusy = false;
  renderUpload();
  refreshCatalog().catch((err) => showBanner(err.message));
}

function initiativeOptions(selected) {
  const names = [...new Set([...(state.savedInitiatives || []).map((item) => item.name), ...(state.catalog.initiatives || [])])];
  return `<option value="">Choose an initiative</option>`
    + names.map((name) => `<option value="${esc(name)}" ${name === selected ? "selected" : ""}>${esc(name)}</option>`).join("")
    + `<option value="__new__" ${selected === "__new__" ? "selected" : ""}>Create new initiative</option>`;
}

function databaseOptions(initiative, selected) {
  const saved = (state.savedInitiatives.find((item) => item.name === initiative) || {}).databases || [];
  const fromCatalog = (state.catalog.tables || []).filter((row) => row.initiative === initiative).map((row) => row.database);
  const names = [...new Set([...saved, ...fromCatalog])];
  return `<option value="">Choose a database</option>`
    + names.map((name) => `<option value="${esc(name)}" ${name === selected ? "selected" : ""}>${esc(name)}</option>`).join("")
    + `<option value="__new__" ${selected === "__new__" ? "selected" : ""}>Create new database</option>`;
}

function renderNew() {
  state.rule = null;
  state.newDraft = null;
  state.inspect = null;
  state.compare = [];
  $("screen-new").innerHTML = `
    <h1>New dataset</h1>
    <p class="muted">Choose the initiative, database, table, and schema. Sample files are optional.</p>
    <div class="card">
      <div class="row">
        <label>Initiative <select id="new-initiative">${initiativeOptions("")}</select></label>
        <label>New initiative <input id="new-initiative-name" value=""></label>
        <span class="field-error" id="err-initiative"></span>
      </div>
      <div class="row">
        <label>Database <select id="new-database">${databaseOptions("", "")}</select></label>
        <label>New database <input id="new-database-name" value=""></label>
        <span class="field-error" id="err-database"></span>
      </div>
      <div class="row">
        <label>Table <input id="new-table" value=""></label>
        <span class="field-error" id="err-table"></span>
      </div>
      <div class="row">
        <label class="choice on" id="choice-write"><input type="radio" name="schema" value="write" checked> Schema on write</label>
        <label class="choice read" id="choice-read"><input type="radio" name="schema" value="read"> Schema on read</label>
      </div>
      <div class="drop" id="new-drop">Drop sample files here, or click to choose. Samples are optional.</div>
      <input id="new-file" type="file" multiple hidden>
      <div id="draft-view"></div>
      <button class="primary" id="save-new">Save</button>
    </div>`;
  const refreshLists = () => {
    const initiative = $("new-initiative").value === "__new__" ? $("new-initiative-name").value : $("new-initiative").value;
    $("new-database").innerHTML = databaseOptions(initiative, $("new-database").value);
    $("err-initiative").textContent = $("new-initiative").value === "__new__" || !$("new-initiative").value ? nameProblem($("new-initiative").value === "__new__" ? $("new-initiative-name").value : $("new-initiative").value, "Initiative") : "";
    $("err-database").textContent = $("new-database").value === "__new__" || !$("new-database").value ? nameProblem($("new-database").value === "__new__" ? $("new-database-name").value : $("new-database").value, "Database") : "";
    $("err-table").textContent = $("new-table").value ? nameProblem($("new-table").value, "Table") : "";
  };
  $("new-initiative").onchange = refreshLists;
  $("new-initiative-name").oninput = refreshLists;
  $("new-database").onchange = refreshLists;
  $("new-database-name").oninput = refreshLists;
  $("new-table").oninput = refreshLists;
  document.querySelectorAll("input[name=schema]").forEach((el) => {
    el.onchange = () => {
      $("choice-write").classList.toggle("on", el.value === "write" && el.checked);
      $("choice-read").classList.toggle("on", el.value === "read" && el.checked);
    };
  });
  $("new-drop").onclick = () => $("new-file").click();
  $("new-file").onchange = (event) => withButton($("save-new"), draftNew).catch(() => {});
  $("save-new").onclick = (event) => withButton(event.target, saveNew).catch(() => {});
}

function chosenNewNames() {
  const initiative = $("new-initiative").value === "__new__" ? $("new-initiative-name").value.trim() : $("new-initiative").value;
  const database = $("new-database").value === "__new__" ? $("new-database-name").value.trim() : $("new-database").value;
  const table = $("new-table").value.trim();
  return { initiative, database, table, dataset: database + "." + table };
}

function draftSummary(drafted) {
  const draft = drafted.draft || drafted;
  const compare = drafted.compare || [];
  const versions = Object.entries(draft.versions || {}).map(([id, version]) => `
    <div class="card"><h3>${esc(id)}</h3>
      <p>Sheet ${esc((version.sheets || []).join(", "))} · header row ${esc(version.header_row)}</p>
      <table><thead><tr><th>Column</th><th>Header</th><th></th></tr></thead>
      <tbody>${(version.columns || []).map((column, index) => `<tr><td>${column.needs_name || !column.name ? "<span class='needs'>Needs a name</span> " : ""}<input data-draft-version="${esc(id)}" data-draft-col="${index}" value="${esc(column.name || "")}"></td><td>${esc((column.headers || []).join(", "))}</td><td><button data-leave-draft="${esc(id)}" data-leave-col="${index}">Leave out</button></td></tr>`).join("")}</tbody></table>
    </div>`).join("");
  const table = compare.length ? `<div class="card"><h3>Sample headers</h3><table><thead><tr><th>File</th><th>Sheet</th><th>Headers</th></tr></thead>
    <tbody>${compare.map((row) => `<tr><td>${esc(row.file)}</td><td>${esc(row.sheet)}</td><td>${esc((row.headers || []).join(", "))}</td></tr>`).join("")}</tbody></table></div>` : "<p>No sample file. You can add columns by hand or from a sample later.</p>";
  const leftOut = (draft.ignored_headers || []).length ? `<p>Left out: ${esc((draft.ignored_headers || []).join(", "))}</p>` : "";
  return table + leftOut + versions;
}

async function draftNew() {
  const names = chosenNewNames();
  const schema = document.querySelector("input[name=schema]:checked").value;
  const body = new FormData();
  body.append("dataset", names.dataset);
  body.append("schema_mode", schema);
  [...($("new-file").files || [])].forEach((file) => body.append("files", file, file.name));
  const drafted = await api("/api/draft", { method: "POST", body });
  state.rule = drafted.draft;
  state.newDraft = drafted;
  state.inspect = drafted.inspect;
  state.compare = drafted.compare || [];
  $("draft-view").innerHTML = draftSummary(drafted);
  bindDraftNames();
}

function mergeDraftVersions(rule) {
  const merged = [];
  Object.values(rule.versions || {}).forEach((version) => {
    const key = JSON.stringify([
      Number(version.header_row || 1),
      (version.columns || []).map((column) => (column.headers || []).map((header) => String(header).trim()).filter(Boolean)),
    ]);
    const found = merged.find((item) => item.key === key);
    if (!found) {
      merged.push({ key, version: { ...version, sheets: [...(version.sheets || [])] } });
      return;
    }
    (version.sheets || []).forEach((sheet) => {
      if (!found.version.sheets.includes(sheet)) found.version.sheets.push(sheet);
    });
  });
  rule.versions = {};
  merged.forEach((item, index) => { rule.versions["v" + (index + 1)] = item.version; });
}

function leaveOutDraftColumn(versionId, index) {
  const rule = state.rule;
  const version = rule.versions[versionId];
  const column = version.columns[Number(index)];
  rule.ignored_headers = rule.ignored_headers || [];
  (column.headers || []).forEach((header) => {
    if (header && !rule.ignored_headers.includes(header)) rule.ignored_headers.push(header);
  });
  version.columns.splice(Number(index), 1);
  mergeDraftVersions(rule);
  if (state.newDraft) state.newDraft.draft = rule;
  $("draft-view").innerHTML = draftSummary({ draft: rule, compare: state.compare || [] });
  bindDraftNames();
}

function bindDraftNames() {
  $("draft-view").querySelectorAll("[data-draft-col]").forEach((el) => {
    el.onchange = () => {
      const version = state.rule.versions[el.dataset.draftVersion];
      const column = version.columns[Number(el.dataset.draftCol)];
      column.name = el.value.trim();
      column.needs_name = !column.name;
    };
  });
  $("draft-view").querySelectorAll("[data-leave-draft]").forEach((el) => {
    el.onclick = (event) => withButton(event.target, () => leaveOutDraftColumn(el.dataset.leaveDraft, el.dataset.leaveCol)).catch(() => {});
  });
}

async function saveNew() {
  const names = chosenNewNames();
  $("err-initiative").textContent = nameProblem(names.initiative, "Initiative");
  $("err-database").textContent = nameProblem(names.database, "Database");
  $("err-table").textContent = nameProblem(names.table, "Table");
  if (nameProblem(names.initiative, "Initiative") || nameProblem(names.database, "Database") || nameProblem(names.table, "Table")) {
    throw new Error("Fix the names next to each field");
  }
  const schema = document.querySelector("input[name=schema]:checked").value;
  if (!state.rule || state.rule.dataset !== names.dataset || state.rule.schema !== schema) {
    const body = new FormData();
    body.append("dataset", names.dataset);
    body.append("schema_mode", schema);
    const drafted = await api("/api/draft", { method: "POST", body });
    state.rule = drafted.draft;
  }
  if (unnamed(state.rule || {})) throw new Error("Every column needs a name");
  let replace = false;
  try {
    const existing = await api("/api/rule/" + encodeURIComponent(names.dataset));
    if (existing.rule) {
      if (!window.confirm("This dataset already exists. Replace its rule?")) throw new Error("The existing rule was kept");
      replace = true;
    }
  } catch (err) {
    if (String(err.message).includes("kept")) throw err;
  }
  if (!window.confirm("Save this rule?")) throw new Error("Save cancelled");
  await api("/api/dataset", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dataset: names.dataset, rule: state.rule, confirm: true, replace, initiative: names.initiative, database: names.database }) });
  state.dataset = names.dataset;
  await refreshCatalog();
  setScreen("schema");
  renderSchema();
}

async function renderSchema() {
  if (!requireDataset()) return;
  let detail = { rule: state.rule, schema: state.rule && state.rule.schema };
  try { detail = await api("/api/rule/" + encodeURIComponent(state.dataset)); } catch (err) { /* new rule in memory */ }
  const rule = detail.rule || state.rule || { dataset: state.dataset, schema: "write", ignore_case_and_trim: true, versions: { v1: { sheets: ["Sheet1"], header_row: 1, columns: [] } } };
  state.rule = rule;
  if (rule.schema === "read") return renderSchemaRead(rule, detail);
  renderSchemaWrite(rule);
}

function unnamed(rule) {
  return Object.values(rule.versions || {}).some((version) => (version.columns || []).some((column) => !column.name || column.needs_name));
}

function renderSchemaWrite(rule) {
  const versions = Object.keys(rule.versions || {});
  const current = state.version || versions[0] || "v1";
  state.version = current;
  if (!rule.versions) rule.versions = {};
  if (!rule.versions[current]) rule.versions[current] = { sheets: ["Sheet1"], header_row: 1, columns: [] };
  const version = rule.versions[current];
  rule.conditions = rule.conditions || [];
  const columns = (version.columns || []).map((column, index) => `
    <tr>
      <td>${!column.name || column.needs_name ? "<span class='needs'>Needs a name</span>" : ""}<input data-col-name="${index}" value="${esc(column.name || "")}"></td>
      <td><input data-col-headers="${index}" value="${esc((column.headers || []).join(", "))}"></td>
      <td><label><input type="checkbox" data-col-optional="${index}" ${column.optional ? "checked" : ""} aria-label="Optional"></label></td>
      <td><label><input type="checkbox" data-col-date="${index}" ${column.date ? "checked" : ""} aria-label="Date"></label></td>
      <td><button data-remove="${index}">Remove column</button></td>
    </tr>`).join("");
  const conditions = rule.conditions.map((item, index) => `
    <tr>
      <td><input data-cond-col="${index}" value="${esc(item.column || "")}"></td>
      <td><input data-cond-when="${index}" value="${esc(item.when || "")}"></td>
      <td><input data-cond-write="${index}" value="${esc(item.write_column || "")}"></td>
      <td><input data-cond-value="${index}" value="${esc(item.write || "")}"></td>
      <td><select data-cond-scope="${index}"><option value="row" ${item.scope !== "file" ? "selected" : ""}>per row</option><option value="file" ${item.scope === "file" ? "selected" : ""}>whole file</option></select></td>
    </tr>`).join("");
  $("screen-schema").innerHTML = `
    <h1>${esc(state.dataset)}</h1>
    <p class="muted">When are the columns defined?</p>
    <div class="row">
      <button class="choice on" id="stay-write">Schema on write<br><small>Before loading. Files must match the columns.</small></button>
      <button class="choice read" id="switch-read">Schema on read<br><small>When querying. Every sheet is stored as it comes.</small></button>
    </div>
    <div class="row">${versions.map((id) => `<button data-version="${esc(id)}" class="${id === current ? "primary" : ""}">${esc(id)}</button>`).join("")}<button id="new-version">+ New version</button></div>
    <label><input type="checkbox" id="ignore-trim" ${rule.ignore_case_and_trim !== false ? "checked" : ""}> Ignore case and trim</label>
    <div class="row"><label>Sheets <input id="sheets" value="${esc((version.sheets || []).join(", "))}"></label>
    <label>Header row <input id="header-row" type="number" value="${esc(version.header_row || 1)}"></label>
    <button id="add-column">Add column</button></div>
    <p class="muted">Removing a column affects new files only.</p>
    <p>Left out: ${esc((rule.ignored_headers || []).join(", ") || "none")}</p>
    <div class="card"><table><thead><tr><th>Column</th><th>Header names in files</th><th>Optional</th><th>Date</th><th></th></tr></thead><tbody>${columns}</tbody></table></div>
    <div class="card"><h3>Conditions</h3>
      <p class="muted">When column X is A, write B. The original column stays.</p>
      <table><thead><tr><th>Column</th><th>When it is</th><th>Write column</th><th>Write</th><th>Scope</th></tr></thead><tbody>${conditions}</tbody></table>
      <button id="add-condition">Add condition</button>
    </div>
    <div class="row"><input id="test-file" type="file"><button id="test-rule">Test with a file</button><span id="test-result"></span></div>
    <div class="row"><button id="save-rule" class="primary" ${unnamed(rule) ? "disabled" : ""}>Save</button><span class="muted">${unnamed(rule) ? "Every column needs a name" : ""}</span></div>`;
  $("ignore-trim").onchange = () => { rule.ignore_case_and_trim = $("ignore-trim").checked; };
  $("sheets").onchange = () => { version.sheets = $("sheets").value.split(",").map((item) => item.trim()).filter(Boolean); };
  $("header-row").onchange = () => { version.header_row = Number($("header-row").value); };
  $("add-column").onclick = () => { version.columns.push({ name: "new_column", headers: ["new_column"], optional: false }); renderSchemaWrite(rule); };
  $("add-condition").onclick = () => { rule.conditions.push({ column: "", when: "", write_column: "", write: "", scope: "row" }); renderSchemaWrite(rule); };
  $("new-version").onclick = () => {
    const next = "v" + (versions.length + 1);
    rule.versions[next] = JSON.parse(JSON.stringify(version));
    state.version = next;
    renderSchemaWrite(rule);
  };
  $("switch-read").onclick = (event) => withButton(event.target, () => switchSchema("read")).catch(() => {});
  $("screen-schema").querySelectorAll("[data-version]").forEach((el) => el.onclick = () => { state.version = el.dataset.version; renderSchemaWrite(rule); });
  $("screen-schema").querySelectorAll("[data-remove]").forEach((el) => el.onclick = () => { version.columns.splice(Number(el.dataset.remove), 1); renderSchemaWrite(rule); });
  $("screen-schema").querySelectorAll("[data-col-name]").forEach((el) => el.onchange = () => { version.columns[el.dataset.colName].name = el.value; version.columns[el.dataset.colName].needs_name = !el.value; renderSchemaWrite(rule); });
  $("screen-schema").querySelectorAll("[data-col-headers]").forEach((el) => el.onchange = () => { version.columns[el.dataset.colHeaders].headers = el.value.split(",").map((item) => item.trim()).filter(Boolean); });
  $("screen-schema").querySelectorAll("[data-col-optional]").forEach((el) => el.onchange = () => { version.columns[el.dataset.colOptional].optional = el.checked; });
  $("screen-schema").querySelectorAll("[data-col-date]").forEach((el) => el.onchange = () => { version.columns[el.dataset.colDate].date = el.checked; });
  $("screen-schema").querySelectorAll("[data-cond-col]").forEach((el) => el.onchange = () => { rule.conditions[el.dataset.condCol].column = el.value; });
  $("screen-schema").querySelectorAll("[data-cond-when]").forEach((el) => el.onchange = () => { rule.conditions[el.dataset.condWhen].when = el.value; });
  $("screen-schema").querySelectorAll("[data-cond-write]").forEach((el) => el.onchange = () => { rule.conditions[el.dataset.condWrite].write_column = el.value; });
  $("screen-schema").querySelectorAll("[data-cond-value]").forEach((el) => el.onchange = () => { rule.conditions[el.dataset.condValue].write = el.value; });
  $("screen-schema").querySelectorAll("[data-cond-scope]").forEach((el) => el.onchange = () => { rule.conditions[el.dataset.condScope].scope = el.value; });
  $("test-rule").onclick = (event) => withButton(event.target, testRule).catch(() => {});
  $("save-rule").onclick = (event) => withButton(event.target, saveRule).catch(() => {});
}

function sampleGrid(sheet) {
  const letters = sheet.columns || [];
  const head = `<tr><th></th>${letters.map((letter) => `<th>${esc(letter)}</th>`).join("")}</tr>`;
  const body = (sheet.first_rows || []).map((row, index) => `<tr><th>${index + 1}</th>${letters.map((_, col) => `<td>${esc(row[col] ?? "")}</td>`).join("")}</tr>`).join("");
  return `<div class="grid-box"><table><thead>${head}</thead><tbody>${body}</tbody></table></div>`;
}

function renderSchemaRead(rule, detail) {
  const tables = rule.tables || [];
  const inspect = state.inspect && state.inspect.sheets || [];
  $("screen-schema").innerHTML = `
    <h1>${esc(state.dataset)}</h1>
    <div class="row">
      <button class="choice" id="switch-write">Schema on write<br><small>Before loading. Files must match the columns.</small></button>
      <button class="choice read on">Schema on read<br><small>When querying. Every sheet is stored as it comes.</small></button>
    </div>
    <p class="muted">Each sheet with its row count, first rows, and column letters.</p>
    <div class="row"><input id="read-file" type="file"><button id="inspect-file">Read sample file</button></div>
    ${inspect.map((sheet) => `<div class="card"><h3>${esc(sheet.sheet)}</h3><p>${esc(sheet.row_count)} rows</p>${sampleGrid(sheet)}</div>`).join("")}
    <div class="card"><h3>Table positions (optional)</h3>
      <p class="muted">Notes for whoever flattens this data later. They do not change what gets loaded.</p>
      <table><thead><tr><th>Sheet</th><th>Columns</th><th>Header rows</th><th>Data rows</th><th>Skip</th></tr></thead>
      <tbody>${tables.map((item, index) => `<tr>
        <td><input data-sheet="${index}" value="${esc(item.sheet || "")}"></td>
        <td><input data-columns="${index}" value="${esc(item.columns || "")}"></td>
        <td><input data-headers="${index}" value="${esc((item.header_rows || []).join("-"))}"></td>
        <td><input data-data="${index}" value="${esc((item.data_rows || []).join("-"))}"></td>
        <td><input data-skip="${index}" value="${esc(item.skip || "")}"></td>
      </tr>`).join("")}</tbody></table>
      <button id="add-range">Add table</button>
    </div>
    <button class="primary" id="save-rule">Save</button>`;
  $("inspect-file").onclick = (event) => withButton(event.target, inspectRead).catch(() => {});
  $("switch-write").onclick = (event) => withButton(event.target, () => switchSchema("write")).catch(() => {});
  $("add-range").onclick = () => { rule.tables = [...tables, { sheet: "", columns: "A:Z", header_rows: [1], data_rows: [2, ""], skip: "" }]; renderSchemaRead(rule, detail); };
  $("screen-schema").querySelectorAll("[data-sheet]").forEach((el) => el.onchange = () => { rule.tables[el.dataset.sheet].sheet = el.value; });
  $("screen-schema").querySelectorAll("[data-columns]").forEach((el) => el.onchange = () => { rule.tables[el.dataset.columns].columns = el.value; });
  $("screen-schema").querySelectorAll("[data-headers]").forEach((el) => el.onchange = () => { rule.tables[el.dataset.headers].header_rows = el.value.split("-").map(Number); });
  $("screen-schema").querySelectorAll("[data-data]").forEach((el) => el.onchange = () => {
    const parts = el.value.split("-");
    rule.tables[el.dataset.data].data_rows = [Number(parts[0]), parts[1] ? Number(parts[1]) : ""];
  });
  $("screen-schema").querySelectorAll("[data-skip]").forEach((el) => el.onchange = () => { rule.tables[el.dataset.skip].skip = el.value; });
  $("save-rule").onclick = (event) => withButton(event.target, saveRule).catch(() => {});
}

async function inspectRead() {
  const file = $("read-file").files[0];
  if (!file) throw new Error("Choose a sample file");
  const body = new FormData();
  body.append("file", file);
  state.inspect = await api("/api/inspect", { method: "POST", body });
  renderSchema();
}

async function testRule() {
  const file = $("test-file").files[0];
  if (!file) throw new Error("Choose a file");
  const body = new FormData();
  body.append("file", file);
  body.append("rule", JSON.stringify(state.rule));
  const result = await api("/api/rule/" + encodeURIComponent(state.dataset) + "/test", { method: "POST", body });
  $("test-result").textContent = result.version ? ("matches " + result.version) : (result.reason || "no version matched");
}

async function saveRule() {
  if (unnamed(state.rule || {})) throw new Error("Every column needs a name");
  if (!window.confirm("Save this rule?")) throw new Error("Save cancelled");
  await api("/api/rule/" + encodeURIComponent(state.dataset), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rule: state.rule, confirm: true }) });
}

async function switchSchema(schema) {
  const preview = await api("/api/schema-switch", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dataset: state.dataset, schema, confirm: false }) });
  const lines = (preview.counts || []).map((item) => `${item.file}: ${item.new_rows} rows (${item.status})`).join("\n");
  if (!window.confirm("Reload originals into " + preview.new_table + "?\n" + lines + "\nThe old table stays.")) throw new Error("Switch cancelled");
  await api("/api/schema-switch", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dataset: state.dataset, schema, confirm: true }) });
  await renderSchema();
}

async function renderDescriptions() {
  const target = state.descriptionTarget || state.dataset;
  if (!target) {
    $("screen-descriptions").innerHTML = `
      <h1>Descriptions and tags</h1>
      <p class="muted">Choose a dataset.</p>
      <label>Database or table <input id="desc-target" value=""></label>`;
    $("desc-target").onchange = () => { state.descriptionTarget = $("desc-target").value; renderDescriptions(); };
    showBanner("Choose a dataset.");
    return;
  }
  state.descriptionTarget = target;
  let doc = { markdown: "", html: "", dictionary: [], database_tags: [], table_tags: [], source_url: "", notes: "" };
  try { doc = await api("/api/description/" + encodeURIComponent(target)); } catch (err) { showBanner(err.message); }
  $("screen-descriptions").innerHTML = `
    <h1>Descriptions and tags</h1>
    <label>Database or table <input id="desc-target" value="${esc(target)}"></label>
    <div class="split">
      <div>
        <label>Description</label>
        <textarea id="desc-md">${esc(doc.markdown || "")}</textarea>
        <label>Source URL <input id="desc-url" value="${esc(doc.source_url || "")}"></label>
        <label>Notes <input id="desc-notes" value="${esc(doc.notes || "")}"></label>
        <label>Data dictionary (column: meaning, one per line)
        <textarea id="desc-dict">${esc((doc.dictionary || []).map((item) => (item.column || item.name || "") + ": " + (item.meaning || "")).join("\n"))}</textarea></label>
      </div>
      <div>
        <label>Live preview</label>
        <div class="preview" id="desc-preview">${doc.html || ""}</div>
      </div>
    </div>
    <div class="card">
      <h3>Tags</h3>
      <p>Database tags: ${esc((doc.database_tags || []).join(", ") || "none")}</p>
      <p>Table tags: ${esc((doc.table_tags || []).join(", ") || "none")}</p>
      <input id="tag-input" placeholder="Add a tag">
      <button id="save-tags">Save tags</button>
      <button id="rename-tag">Rename tag</button>
      <button id="delete-tag">Delete tag</button>
    </div>
    <div class="row">
      <button class="primary" id="save-desc">Save</button>
      <button id="save-github">Save to GitHub</button>
      <button id="publish-desc">Publish descriptions</button>
    </div>
    <div id="github-diff" class="card"></div>`;
  if (!(doc.database_tags || []).length) {
    showBanner("This database has no tags. Add a tag.");
  } else {
    showBanner("");
  }
  $("desc-target").onchange = () => { state.descriptionTarget = $("desc-target").value; renderDescriptions(); };
  $("desc-md").oninput = previewMarkdown;
  $("save-desc").onclick = (event) => withButton(event.target, saveDescription).catch(() => {});
  $("save-tags").onclick = (event) => withButton(event.target, saveTags).catch(() => {});
  $("rename-tag").onclick = (event) => withButton(event.target, renameTag).catch(() => {});
  $("delete-tag").onclick = (event) => withButton(event.target, deleteTag).catch(() => {});
  $("save-github").onclick = (event) => withButton(event.target, saveGithub).catch(() => {});
  $("publish-desc").onclick = (event) => withButton(event.target, publishDesc).catch(() => {});
}

async function previewMarkdown() {
  const rendered = await api("/api/markdown", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: $("desc-md").value }) });
  $("desc-preview").innerHTML = rendered.html;
}

async function saveDescription() {
  const dictionary = $("desc-dict").value.split("\n").filter(Boolean).map((line) => {
    const [column, ...rest] = line.split(":");
    return { column: column.trim(), meaning: rest.join(":").trim() };
  });
  await api("/api/description/" + encodeURIComponent(state.descriptionTarget), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ markdown: $("desc-md").value, dictionary, source_url: $("desc-url").value, notes: $("desc-notes").value }),
  });
}

async function saveTags() {
  let tag = $("tag-input").value.trim();
  const target = state.descriptionTarget;
  const current = await api("/api/description/" + encodeURIComponent(target));
  if (!(current.database_tags || []).length && !tag) {
    tag = (window.prompt("This database has no tags. Add a tag.") || "").trim();
  }
  if (!tag && !(current.database_tags || []).length) {
    throw new Error("This database has no tags. Add a tag.");
  }
  if (target.includes(".")) {
    const tags = [...(current.table_tags || [])];
    if (tag) tags.push(tag);
    const dbTags = current.database_tags && current.database_tags.length ? current.database_tags : [tag];
    await api("/api/tags/database/" + encodeURIComponent(target.split(".")[0]), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tags: dbTags }) });
    await api("/api/tags/table/" + encodeURIComponent(target), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tags }) });
  } else {
    await api("/api/tags/database/" + encodeURIComponent(target), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tags: tag ? [tag] : [] }) });
  }
  $("tag-input").value = "";
  await renderDescriptions();
}

async function renameTag() {
  const old = window.prompt("Current tag");
  if (!old) return;
  const usage = await api("/api/tags/" + encodeURIComponent(old) + "/usage");
  if (!window.confirm(usage.count + " tables use this tag. Rename it?")) return;
  const next = window.prompt("New tag");
  if (!next) return;
  await api("/api/tags/rename", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ old, new: next }) });
  renderDescriptions();
}

async function deleteTag() {
  const tag = window.prompt("Tag to delete");
  if (!tag) return;
  const usage = await api("/api/tags/" + encodeURIComponent(tag) + "/usage");
  if (!window.confirm(usage.count + " tables use this tag. Delete it?")) return;
  await api("/api/tags/delete", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tag }) });
  renderDescriptions();
}

async function saveGithub() {
  const preview = await api("/api/github");
  $("github-diff").innerHTML = (preview.diffs || []).map((item) => `<p><strong>${esc(item.path)}</strong></p><pre>${esc(item.diff)}</pre>`).join("") || "No changes.";
  if (!preview.files.length) return;
  if (!window.confirm("Open a pull request with these files?")) return;
  const saved = await api("/api/github", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ files: preview.files }) });
  showBanner(saved.dry_run ? "GitHub save is ready. Tests do not open a real pull request." : ("Pull request: " + saved.url), true);
}

async function publishDesc() {
  if (!window.confirm("Publish descriptions to Glue and catalog_docs?")) throw new Error("Publish cancelled");
  await api("/api/publish", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ target: state.descriptionTarget, confirm: true }) });
}

function renderWarehouse() {
  const databases = [...new Set((state.catalog.tables || []).map((row) => row.database))];
  $("screen-warehouse").innerHTML = `
    <h1>Connect a warehouse</h1>
    <p>MotherDuck only. Other warehouses come later.</p>
    <p>MotherDuck needs DuckDB 1.5.2 or later. Delete the cell with the key after running it.</p>
    <div class="card">
      <h3>Databases to share</h3>
      ${databases.map((name) => `<label class="choice"><input type="checkbox" data-share="${esc(name)}"> ${esc(name)}</label>`).join("") || "<p>No databases yet.</p>"}
      <div class="row">
        <button class="primary" id="share-db">Share after confirm</button>
        <button id="replace-key">Replace the key</button>
        <button id="copy-setup">Copy setup</button>
      </div>
    </div>`;
  $("screen-warehouse").querySelectorAll("[data-share]").forEach((el) => {
    el.onchange = () => el.parentElement.classList.toggle("on", el.checked);
  });
  $("share-db").onclick = (event) => withButton(event.target, () => connectWarehouse(false)).catch(() => {});
  $("replace-key").onclick = (event) => withButton(event.target, () => connectWarehouse(true)).catch(() => {});
  $("copy-setup").onclick = (event) => withButton(event.target, copySetup).catch(() => {});
}

async function connectWarehouse(replace) {
  const databases = [...$("screen-warehouse").querySelectorAll("[data-share]:checked")].map((el) => el.dataset.share);
  if (!window.confirm("Share these databases with MotherDuck?")) throw new Error("Share cancelled");
  state.warehouse = await api("/api/warehouse", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ databases, confirm: true, replace_key: replace }) });
}

async function copySetup() {
  const setup = await api("/api/warehouse/setup");
  await navigator.clipboard.writeText(setup.sql);
}

async function createInitiative() {
  const name = (window.prompt("Initiative name") || "").trim();
  const problem = nameProblem(name, "Initiative");
  if (problem) { showBanner(problem); return; }
  if ([...(state.savedInitiatives || []).map((item) => item.name), ...(state.catalog.initiatives || [])].includes(name)) {
    showBanner("that initiative name is already in use");
    return;
  }
  const items = [...state.savedInitiatives.map((item) => ({ ...item })), { name, databases: [] }];
  await api("/api/initiatives", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ initiatives: items }) });
  await refreshCatalog();
}

document.querySelectorAll(".nav").forEach((el) => {
  el.onclick = async () => {
    const name = el.dataset.screen;
    setScreen(name);
    if (name === "catalog") { await refreshCatalog(); renderCatalog(); }
    if (name === "upload") renderUpload();
    if (name === "schema") renderSchema();
    if (name === "descriptions") renderDescriptions();
    if (name === "warehouse") { await refreshCatalog(); renderWarehouse(); }
  };
});
document.querySelector(".initiative[data-initiative='all']").onclick = () => { state.initiative = "all"; renderInitiatives(); renderCatalog(); };
$("add-initiative").onclick = () => createInitiative().catch((err) => showBanner(err.message));

(async function start() {
  try {
    await refreshStatus();
    await refreshCatalog();
    renderCatalog();
  } catch (err) {
    showBanner(err.message);
  }
})();
