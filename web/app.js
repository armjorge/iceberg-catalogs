const token = new URLSearchParams(location.search).get("token") || "";
const state = {
  screen: "catalog",
  initiative: "all",
  catalog: { initiatives: [], databases: [], tables: [], tags: [] },
  search: "",
  selectedTags: [],
  tagMode: "all",
  dataset: "",
  uploadFiles: [],
  preview: null,
  loadResult: null,
  rule: null,
  inspect: null,
  descriptionTarget: "",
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

function setScreen(name) {
  state.screen = name;
  document.querySelectorAll(".screen").forEach((el) => el.classList.add("hidden"));
  const screen = $("screen-" + name);
  if (screen) screen.classList.remove("hidden");
  document.querySelectorAll(".nav").forEach((el) => el.classList.toggle("active", el.dataset.screen === name || (name === "new" && el.dataset.screen === "catalog") || (name === "table" && el.dataset.screen === "catalog")));
}

function requireDataset() {
  if (state.dataset) return true;
  showBanner("Choose a dataset.");
  setScreen("catalog");
  renderCatalog();
  return false;
}

async function refreshStatus() {
  const status = await api("/api/status");
  if (!status.ok) {
    showBanner(status.issues.map((item) => item.message + ". Fix: " + item.fix).join(" "));
  } else {
    showBanner("");
  }
  return status;
}

async function refreshCatalog() {
  state.catalog = await api("/api/catalog");
  renderInitiatives();
  if (state.screen === "catalog") renderCatalog();
}

function renderInitiatives() {
  const list = $("initiative-list");
  list.innerHTML = "";
  document.querySelector(".initiative[data-initiative='all']").classList.toggle("active", state.initiative === "all");
  for (const name of state.catalog.initiatives) {
    const count = (state.catalog.tables || []).filter((row) => row.initiative === name).length;
    const button = document.createElement("button");
    button.className = "initiative" + (state.initiative === name ? " active" : "");
    button.innerHTML = `${esc(name)}<br><small>${count} tables</small>`;
    button.onclick = () => { state.initiative = name; renderInitiatives(); renderCatalog(); };
    list.appendChild(button);
  }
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

function renderCatalog() {
  const title = state.initiative === "all" ? "All initiatives" : state.initiative;
  const tags = (state.catalog.tags || []).map((tag) => `<button class="tag ${state.selectedTags.includes(tag) ? "on" : ""}" data-tag="${esc(tag)}">${esc(tag)}</button>`).join("");
  const rows = visibleTables().map((row) => `
    <tr>
      <td><button class="link" data-open="${esc(row.dataset)}">${esc(row.dataset)}</button></td>
      <td>${schemaBadge(row.schema)}</td>
      <td>${(row.tags || []).map((tag) => `<span class="tag">${esc(tag)}</span>`).join("")}</td>
      <td>${esc(row.row_count ?? 0)}</td>
      <td>${esc(row.last_file || "—")}</td>
      <td>${row.error ? esc(row.error) : (row.has_table ? "" : "rule only")}</td>
      <td><button class="link" data-upload="${esc(row.dataset)}">Upload</button></td>
    </tr>`).join("");
  $("screen-catalog").innerHTML = `
    <div class="spread">
      <div>
        <h1>${esc(title)}</h1>
        <p class="muted">Initiatives, databases and tables from the catalog, plus datasets that have a rule but no table yet.</p>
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
    <div class="card">
      <table>
        <thead><tr><th>Table</th><th>Schema</th><th>Tags</th><th>Row count</th><th>Last file loaded</th><th></th><th></th></tr></thead>
        <tbody>${rows || "<tr><td colspan='7'>No tables yet.</td></tr>"}</tbody>
      </table>
    </div>`;
  $("search").oninput = (event) => {
    state.search = event.target.value;
    const pos = event.target.selectionStart;
    renderCatalog();
    $("search").focus();
    $("search").setSelectionRange(pos, pos);
  };
  $("refresh-catalog").onclick = () => refreshCatalog().catch((err) => showBanner(err.message));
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
    el.onclick = () => { state.dataset = el.dataset.upload; setScreen("upload"); renderUpload(); };
  });
}

async function openTable(dataset) {
  const detail = await api("/api/table/" + encodeURIComponent(dataset));
  state.dataset = dataset;
  const columns = (detail.columns || []).map((name) => `<th>${esc(name)}</th>`).join("");
  const rows = (detail.rows || []).map((row) => `<tr>${(detail.columns || []).map((name) => `<td>${esc(row[name] ?? "")}</td>`).join("")}</tr>`).join("");
  const files = (detail.files || []).map((file) => `<tr><td>${esc(file.file_name)}</td><td>${esc(file.file_date)}</td><td>${esc(file.file_id)}</td></tr>`).join("");
  $("screen-table").innerHTML = `
    <h1>${esc(dataset)}</h1>
    <p>${schemaBadge(detail.schema)} ${esc(detail.row_count)} rows</p>
    ${detail.error ? `<p class="bad">${esc(detail.error)}</p>` : ""}
    <div class="card"><h3>Columns</h3><p>${(detail.columns || []).map((name) => esc(name)).join(", ")}</p></div>
    <div class="card"><h3>Loaded files</h3><table><thead><tr><th>File</th><th>File date</th><th>File id</th></tr></thead><tbody>${files}</tbody></table></div>
    <div class="card"><h3>First 50 rows</h3><table><thead><tr>${columns}</tr></thead><tbody>${rows}</tbody></table></div>
    <button id="back-catalog">Back to catalog</button>`;
  setScreen("table");
  $("back-catalog").onclick = () => { setScreen("catalog"); renderCatalog(); };
}

function currentInitiative() {
  if (!state.dataset) return "";
  return state.dataset.split(".")[0].split("_")[0];
}

function renderUpload() {
  if (!requireDataset()) return;
  const initiative = currentInitiative();
  const files = state.uploadFiles.map((file, index) => `
    <tr>
      <td>${esc(file.name)}</td>
      <td><input data-date="${index}" value="${esc(file.fileDate || "now")}"></td>
      <td><input data-url="${index}" value="${esc(file.sourceUrl || "")}"></td>
      <td><input data-notes="${index}" value="${esc(file.notes || "")}"></td>
    </tr>`).join("");
  const preview = (state.preview && state.preview.results || []).map((item) => `
    <tr>
      <td>${esc(item.file_name)}</td>
      <td>${esc(item.version || (item.sheets || []).map((sheet) => sheet.sheet + " " + sheet.row_count).join(", ") || "—")}</td>
      <td>${esc(item.row_count ?? "")}</td>
      <td>${esc((item.unknown_headers || []).join(", "))}</td>
      <td>${esc((item.missing_required || []).join(", "))}</td>
      <td>${esc(item.reason || item.status)}</td>
    </tr>`).join("");
  const results = (state.loadResult && state.loadResult.results || []).map((item) => `
    <tr>
      <td>${esc(item.file_name)}</td>
      <td><span class="${item.status === "loaded" ? "ok" : "bad"}">${esc(String(item.status || "").replace("_", " "))}</span></td>
      <td>${esc(item.row_count ?? 0)}</td>
      <td>${esc(item.reason || item.version || "")}</td>
    </tr>`).join("");
  $("screen-upload").innerHTML = `
    <h1>Upload</h1>
    <p class="muted">Initiative <strong>${esc(initiative)}</strong> and dataset <strong>${esc(state.dataset)}</strong> receive these files.</p>
    <label>Dataset <input id="upload-dataset" value="${esc(state.dataset)}"></label>
    <div class="drop" id="drop">Drop files here, or click to choose (xlsx, xlsb, csv)</div>
    <input id="file-input" type="file" multiple hidden>
    <div class="row">
      <span>File date</span>
      <button id="today-now">Today, now</button>
      <input id="other-date" type="datetime-local">
      <button id="apply-all">Use for all files</button>
    </div>
    <div class="card"><table><thead><tr><th>File</th><th>File date</th><th>Source URL (optional)</th><th>Notes (optional)</th></tr></thead><tbody>${files}</tbody></table></div>
    <div class="row"><button id="preview-files">Preview</button><button class="primary" id="confirm-load" ${state.preview ? "" : "disabled"}>Load after confirm</button></div>
    <div id="progress" class="progress hidden"><span style="width:0%"></span></div>
    ${preview ? `<div class="card"><h3>Preview</h3><table><thead><tr><th>File</th><th>Matched version / sheets</th><th>Row count</th><th>Unknown headers</th><th>Missing headers</th><th>Detail</th></tr></thead><tbody>${preview}</tbody></table></div>` : ""}
    ${results ? `<div class="card"><h3>Upload result</h3><table><thead><tr><th>File</th><th>Status</th><th>Rows loaded</th><th>Detail</th></tr></thead><tbody>${results}</tbody></table></div>` : ""}`;
  const drop = $("drop");
  const input = $("file-input");
  drop.onclick = () => input.click();
  drop.ondragover = (event) => { event.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (event) => { event.preventDefault(); drop.classList.remove("over"); addFiles(event.dataTransfer.files); };
  input.onchange = () => addFiles(input.files);
  $("upload-dataset").onchange = (event) => { state.dataset = event.target.value; renderUpload(); };
  $("today-now").onclick = () => { state.uploadFiles.forEach((file) => file.fileDate = "now"); renderUpload(); };
  $("apply-all").onclick = () => {
    const value = $("other-date").value ? $("other-date").value.replace("T", " ") : "now";
    state.uploadFiles.forEach((file) => file.fileDate = value);
    renderUpload();
  };
  $("screen-upload").querySelectorAll("[data-date]").forEach((el) => el.onchange = () => { state.uploadFiles[el.dataset.date].fileDate = el.value; });
  $("screen-upload").querySelectorAll("[data-url]").forEach((el) => el.onchange = () => { state.uploadFiles[el.dataset.url].sourceUrl = el.value; });
  $("screen-upload").querySelectorAll("[data-notes]").forEach((el) => el.onchange = () => { state.uploadFiles[el.dataset.notes].notes = el.value; });
  $("preview-files").onclick = previewFiles;
  $("confirm-load").onclick = confirmLoad;
}

function addFiles(fileList) {
  for (const file of fileList) state.uploadFiles.push({ file, name: file.name, fileDate: "now", sourceUrl: "", notes: "" });
  state.preview = null;
  state.loadResult = null;
  renderUpload();
}

async function previewFiles() {
  if (!requireDataset()) return;
  const body = new FormData();
  body.append("dataset", state.dataset);
  state.uploadFiles.forEach((item) => body.append("files", item.file, item.name));
  try {
    state.preview = await api("/api/preview", { method: "POST", body });
  } catch (err) {
    showBanner(err.message);
    return;
  }
  renderUpload();
}

async function confirmLoad() {
  if (!state.preview || !requireDataset()) return;
  if (!window.confirm("Load these files into " + state.dataset + "?")) return;
  $("progress").classList.remove("hidden");
  const body = new FormData();
  body.append("dataset", state.dataset);
  body.append("confirm", "true");
  body.append("payload", JSON.stringify(state.uploadFiles.map((item) => ({ file_date: item.fileDate || "now", source_url: item.sourceUrl, notes: item.notes }))));
  state.uploadFiles.forEach((item) => body.append("files", item.file, item.name));
  try {
    state.loadResult = await api("/api/stage-load", { method: "POST", body });
  } catch (err) {
    $("progress").classList.add("hidden");
    showBanner(err.message);
    return;
  }
  $("progress").classList.add("hidden");
  renderUpload();
  refreshCatalog().catch((err) => showBanner(err.message));
}

function renderNew() {
  $("screen-new").innerHTML = `
    <h1>New dataset</h1>
    <p class="muted">Choose the initiative, database, table, and schema, then draft the rule from a sample file. Save only after you confirm.</p>
    <div class="card">
      <div class="row"><label>Initiative <input id="new-initiative" value="retail"></label>
      <label>Database <input id="new-database" value="retail_logistics"></label>
      <label>Table <input id="new-table" value="returns"></label></div>
      <div class="row">
        <label class="choice on" id="choice-write"><input type="radio" name="schema" value="write" checked> Schema on write</label>
        <label class="choice read" id="choice-read"><input type="radio" name="schema" value="read"> Schema on read</label>
      </div>
      <div class="drop" id="new-drop">Drop a sample file here, or click to choose</div>
      <input id="new-file" type="file" hidden>
      <pre id="draft-view"></pre>
      <button class="primary" id="save-new" disabled>Save after confirm</button>
    </div>`;
  $("new-drop").onclick = () => $("new-file").click();
  $("new-file").onchange = draftNew;
  $("save-new").onclick = saveNew;
}

async function draftNew() {
  const file = $("new-file").files[0];
  if (!file) return;
  const schema = document.querySelector("input[name=schema]:checked").value;
  const dataset = $("new-database").value + "." + $("new-table").value;
  const body = new FormData();
  body.append("dataset", dataset);
  body.append("schema_mode", schema);
  body.append("file", file);
  try {
    const drafted = await api("/api/draft", { method: "POST", body });
    state.rule = drafted.draft;
    state.inspect = drafted.inspect;
    $("draft-view").textContent = JSON.stringify(drafted, null, 2);
    $("save-new").disabled = false;
  } catch (err) {
    showBanner(err.message);
  }
}

async function saveNew() {
  if (!window.confirm("Save this rule?")) return;
  const dataset = $("new-database").value + "." + $("new-table").value;
  await api("/api/dataset", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dataset, rule: state.rule, confirm: true }) });
  state.dataset = dataset;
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

function renderSchemaWrite(rule) {
  const versions = Object.keys(rule.versions || {});
  const current = state.version || versions[0] || "v1";
  state.version = current;
  const version = (rule.versions || {})[current] || { sheets: [], header_row: 1, columns: [] };
  const columns = (version.columns || []).map((column, index) => `
    <tr>
      <td><input data-col-name="${index}" value="${esc(column.name)}"></td>
      <td><input data-col-headers="${index}" value="${esc((column.headers || []).join(", "))}"></td>
      <td><label><input type="checkbox" data-col-optional="${index}" ${column.optional ? "checked" : ""}> optional</label></td>
      <td><label><input type="checkbox" data-col-date="${index}" ${column.date ? "checked" : ""}> date</label></td>
      <td><button data-remove="${index}">Remove column</button></td>
    </tr>`).join("");
  $("screen-schema").innerHTML = `
    <h1>${esc(state.dataset)}</h1>
    <p class="muted">When are the columns defined?</p>
    <div class="row">
      <div class="choice on">Schema on write<br><small>Before loading. Files must match the columns.</small></div>
      <div class="choice read">Schema on read<br><small>When querying. Every sheet is stored as it comes.</small></div>
    </div>
    <div class="row">${versions.map((id) => `<button data-version="${esc(id)}" class="${id === current ? "primary" : ""}">${esc(id)}</button>`).join("")}<button id="new-version">+ New version</button></div>
    <label><input type="checkbox" id="ignore-trim" ${rule.ignore_case_and_trim !== false ? "checked" : ""}> Ignore case and trim</label>
    <div class="row"><label>Sheets <input id="sheets" value="${esc((version.sheets || []).join(", "))}"></label>
    <label>Header row <input id="header-row" type="number" value="${esc(version.header_row || 1)}"></label>
    <button id="add-column">Add column</button></div>
    <p class="muted">Removing a column affects new files only.</p>
    <div class="card"><table><thead><tr><th>Column</th><th>Header names in files</th><th></th><th></th><th></th></tr></thead><tbody>${columns}</tbody></table></div>
    <div class="row"><input id="test-file" type="file"><button id="test-rule">Test with a file</button><span id="test-result"></span></div>
    <div class="row"><button id="save-rule" class="primary">Save after confirm</button></div>`;
  $("ignore-trim").onchange = () => { rule.ignore_case_and_trim = $("ignore-trim").checked; };
  $("sheets").onchange = () => { version.sheets = $("sheets").value.split(",").map((item) => item.trim()).filter(Boolean); };
  $("header-row").onchange = () => { version.header_row = Number($("header-row").value); };
  $("add-column").onclick = () => { version.columns.push({ name: "new_column", headers: ["new_column"], optional: false }); renderSchemaWrite(rule); };
  $("new-version").onclick = () => {
    const next = "v" + (versions.length + 1);
    rule.versions[next] = JSON.parse(JSON.stringify(version));
    state.version = next;
    renderSchemaWrite(rule);
  };
  $("screen-schema").querySelectorAll("[data-version]").forEach((el) => el.onclick = () => { state.version = el.dataset.version; renderSchemaWrite(rule); });
  $("screen-schema").querySelectorAll("[data-remove]").forEach((el) => el.onclick = () => { version.columns.splice(Number(el.dataset.remove), 1); renderSchemaWrite(rule); });
  $("screen-schema").querySelectorAll("[data-col-name]").forEach((el) => el.onchange = () => { version.columns[el.dataset.colName].name = el.value; });
  $("screen-schema").querySelectorAll("[data-col-headers]").forEach((el) => el.onchange = () => { version.columns[el.dataset.colHeaders].headers = el.value.split(",").map((item) => item.trim()).filter(Boolean); });
  $("screen-schema").querySelectorAll("[data-col-optional]").forEach((el) => el.onchange = () => { version.columns[el.dataset.colOptional].optional = el.checked; });
  $("screen-schema").querySelectorAll("[data-col-date]").forEach((el) => el.onchange = () => { version.columns[el.dataset.colDate].date = el.checked; });
  $("test-rule").onclick = testRule;
  $("save-rule").onclick = saveRule;
}

function renderSchemaRead(rule, detail) {
  const tables = rule.tables || [];
  const inspect = state.inspect && state.inspect.sheets || [];
  $("screen-schema").innerHTML = `
    <h1>${esc(state.dataset)}</h1>
    <div class="row">
      <div class="choice">Schema on write<br><small>Before loading. Files must match the columns.</small></div>
      <div class="choice read on">Schema on read<br><small>When querying. Every sheet is stored as it comes.</small></div>
    </div>
    <p class="muted">Each sheet with its row count, first rows, and column letters. Record table ranges, header rows, data rows, and skipped rows or columns.</p>
    <div class="row"><input id="read-file" type="file"><button id="inspect-file">Read sample file</button></div>
    ${inspect.map((sheet) => `<div class="card"><h3>${esc(sheet.sheet)}</h3><p>${esc(sheet.row_count)} rows. Columns: ${esc((sheet.columns || []).join(", "))}</p><pre>${esc((sheet.first_rows || []).map((row) => row.join(" | ")).join("\n"))}</pre></div>`).join("")}
    <div class="card"><h3>Where each table sits in its sheet</h3>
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
    <button class="primary" id="save-rule">Save after confirm</button>`;
  $("inspect-file").onclick = inspectRead;
  $("add-range").onclick = () => { rule.tables = [...tables, { sheet: "", columns: "A:Z", header_rows: [1], data_rows: [2, 2], skip: "" }]; renderSchemaRead(rule, detail); };
  $("screen-schema").querySelectorAll("[data-sheet]").forEach((el) => el.onchange = () => { rule.tables[el.dataset.sheet].sheet = el.value; });
  $("screen-schema").querySelectorAll("[data-columns]").forEach((el) => el.onchange = () => { rule.tables[el.dataset.columns].columns = el.value; });
  $("screen-schema").querySelectorAll("[data-headers]").forEach((el) => el.onchange = () => { rule.tables[el.dataset.headers].header_rows = el.value.split("-").map(Number); });
  $("screen-schema").querySelectorAll("[data-data]").forEach((el) => el.onchange = () => { rule.tables[el.dataset.data].data_rows = el.value.split("-").map(Number); });
  $("screen-schema").querySelectorAll("[data-skip]").forEach((el) => el.onchange = () => { rule.tables[el.dataset.skip].skip = el.value; });
  $("save-rule").onclick = saveRule;
}

async function inspectRead() {
  const file = $("read-file").files[0];
  if (!file) return;
  const body = new FormData();
  body.append("file", file);
  state.inspect = await api("/api/inspect", { method: "POST", body });
  renderSchema();
}

async function testRule() {
  const file = $("test-file").files[0];
  if (!file) return;
  const body = new FormData();
  body.append("file", file);
  body.append("rule", JSON.stringify(state.rule));
  const result = await api("/api/rule/" + encodeURIComponent(state.dataset) + "/test", { method: "POST", body });
  $("test-result").textContent = result.version ? ("matches " + result.version) : (result.reason || "no version matched");
}

async function saveRule() {
  if (!window.confirm("Save this rule?")) return;
  await api("/api/rule/" + encodeURIComponent(state.dataset), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rule: state.rule, confirm: true }) });
  showBanner("Rule saved.", true);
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
      <button class="primary" id="save-desc">Save description</button>
      <button id="save-github">Save to GitHub</button>
      <button id="publish-desc">Publish descriptions</button>
    </div>
    <pre id="github-diff"></pre>`;
  if (!(doc.database_tags || []).length) {
    showBanner("This database has no tags. Add a tag.");
  }
  $("desc-target").onchange = () => { state.descriptionTarget = $("desc-target").value; renderDescriptions(); };
  $("desc-md").oninput = previewMarkdown;
  $("save-desc").onclick = saveDescription;
  $("save-tags").onclick = saveTags;
  $("rename-tag").onclick = renameTag;
  $("delete-tag").onclick = deleteTag;
  $("save-github").onclick = saveGithub;
  $("publish-desc").onclick = publishDesc;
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
  showBanner("Description saved.", true);
  renderDescriptions();
}

async function saveTags() {
  let tag = $("tag-input").value.trim();
  const target = state.descriptionTarget;
  const current = await api("/api/description/" + encodeURIComponent(target));
  if (!(current.database_tags || []).length && !tag) {
    tag = (window.prompt("This database has no tags. Add a tag.") || "").trim();
  }
  if (!tag && !(current.database_tags || []).length) {
    showBanner("This database has no tags. Add a tag.");
    return;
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
  const saved = await api("/api/description/" + encodeURIComponent(target));
  const lines = document.querySelectorAll("#screen-descriptions .card p");
  if (lines[0]) lines[0].textContent = "Database tags: " + ((saved.database_tags || []).join(", ") || "none");
  if (lines[1]) lines[1].textContent = "Table tags: " + ((saved.table_tags || []).join(", ") || "none");
  $("tag-input").value = "";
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
  try {
    const preview = await api("/api/github");
    $("github-diff").textContent = (preview.diffs || []).map((item) => item.path + "\n" + item.diff).join("\n\n") || "No changes.";
    if (!preview.files.length) return;
    if (!window.confirm("Open a pull request with these files?")) return;
    const saved = await api("/api/github", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ files: preview.files }) });
    showBanner(saved.dry_run ? "GitHub save is ready. Tests do not open a real pull request." : ("Pull request: " + saved.url), true);
  } catch (err) {
    showBanner(err.message);
  }
}

async function publishDesc() {
  if (!window.confirm("Publish descriptions to Glue and catalog_docs?")) return;
  try {
    await api("/api/publish", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ target: state.descriptionTarget, confirm: true }) });
    showBanner("Descriptions published.", true);
  } catch (err) {
    showBanner(err.message);
  }
}

document.querySelectorAll(".nav").forEach((el) => {
  el.onclick = async () => {
    const name = el.dataset.screen;
    setScreen(name);
    if (name === "catalog") { await refreshCatalog(); renderCatalog(); }
    if (name === "upload") renderUpload();
    if (name === "schema") renderSchema();
    if (name === "descriptions") renderDescriptions();
  };
});
document.querySelector(".initiative[data-initiative='all']").onclick = () => { state.initiative = "all"; renderInitiatives(); renderCatalog(); };

(async function start() {
  try {
    await refreshStatus();
    await refreshCatalog();
    renderCatalog();
  } catch (err) {
    showBanner(err.message);
  }
})();
