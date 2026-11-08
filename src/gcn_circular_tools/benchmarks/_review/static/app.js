"use strict";
const $ = id => document.getElementById(id);
const pretty = value => JSON.stringify(value, null, 2);
const sourcePrefixes = {authors: "A", table: "T", other: "S"};
const sourceMarker = segment => `[${sourcePrefixes[segment.kind]}${String(segment.id).padStart(2, "0")}]`;
const token = document.querySelector('meta[name="review-token"]').content;
const state = {
  summaries: [], record: null, items: [], comparison: null,
  selectedId: null, predictionIndex: -1, version: 0, validatedVersion: -1,
  busy: false, loadVersion: 0, originalDraft: "[]",
  comparisonVersion: -1, sourceSide: "label", view: "raw",
  collapsedRows: new Set(),
};


function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function outlineIcon(pathData) {
  const namespace = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(namespace, "svg");
  svg.setAttribute("fill", "none");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("stroke-width", "1.5");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(namespace, "path");
  path.setAttribute("stroke-linecap", "round");
  path.setAttribute("stroke-linejoin", "round");
  path.setAttribute("d", pathData);
  svg.append(path);
  return svg;
}

function message(text, error = false) {
  $("message").textContent = text;
  $("message").className = error ? "error" : "";
}

async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST",
    headers: {"Content-Type": "application/json", "X-Review-Token": token},
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) {
    const error = new Error(result.error || "Request failed.");
    error.details = result.details;
    throw error;
  }
  return result;
}

function draft() {
  // Retain invalid JSON text in individual editors until the user repairs it.
  return "[\n" + state.items.map(item => item.text).join(",\n") + "\n]";
}

function isDirty() {
  return Boolean(state.record?.editable) && draft() !== state.originalDraft;
}

function selected() {
  return state.items.find(item => item.id === state.selectedId);
}

function labelIndex() {
  return state.items.findIndex(item => item.id === state.selectedId);
}

function rawItem(item) {
  try {
    return JSON.parse(item.text);
  } catch {
    return undefined;
  }
}

function updateState() {
  $("dirty").textContent = isDirty() ? "unsaved" : "";
  $("draft").textContent = draft();
  $("save").disabled = state.busy || !state.record?.editable || !isDirty() || state.validatedVersion !== state.version;
  $("validate").disabled = state.busy || !state.record?.editable;
  $("reload").disabled = state.busy || !state.record;
  for (const id of ["add", "duplicate", "delete", "copy", "revert", "discard"]) {
    $(id).disabled = state.busy || !state.record?.editable;
  }
  for (const id of ["duplicate", "delete", "revert"]) $(id).disabled ||= !selected();
  $("copy").disabled ||= state.predictionIndex < 0;
  $("editor").disabled = state.busy || !state.record?.editable || !selected();
}

function changed() {
  state.version++;
  state.validatedVersion = -1;
  $("validation").replaceChildren(node("p", "Draft changed. Validate again before saving."));
  $("changes").replaceChildren();
  updateState();
}

function filtered() {
  return state.summaries.filter(item => !$("differences-only").checked || item.different);
}

function summaryText(item) {
  const counts = item.counts;
  const parts = [];
  if (counts.central) parts.push("central match");
  const optional = [
    ["failed normalization", (counts["label unavailable"] || 0) + (counts["prediction unavailable"] || 0)],
    ["orphan", (counts["label only"] || 0) + (counts["prediction only"] || 0)],
    ["ambiguous", counts.ambiguous || 0],
  ];
  for (const [label, present] of optional) {
    if (present) parts.push(label);
  }
  if (!Object.values(counts).some(Boolean)) parts.push("empty");
  return [item.id, ...parts].join(" · ");
}

function renderNavigation() {
  $("circulars").replaceChildren(...filtered().map(item => {
    const option = node("option", summaryText(item));
    option.value = item.id;
    return option;
  }));
  $("circulars").value = state.record?.id ?? "";
}

function adopt(value) {
  state.record = value;
  const quantities = Array.isArray(state.record.label?.quantities) ? state.record.label.quantities : [];
  state.items = quantities.map((raw, index) => {
    const text = state.record.comparison.label.items[index].text;
    return {id: crypto.randomUUID(), text, original: text};
  });
  state.selectedId = state.items[0]?.id ?? null;
  state.predictionIndex = state.record.comparison.prediction.items.length ? 0 : -1;
  state.comparison = state.record.comparison;
  state.originalDraft = Array.isArray(state.record.label?.quantities) ? draft() : pretty(state.record.label?.quantities);
  state.version++;
  state.comparisonVersion = state.version;
  state.validatedVersion = -1;
  state.collapsedRows.clear();
  $("circular-id").value = state.record.id;
  $("validation").replaceChildren();
  $("changes").replaceChildren();
  $("record-note").textContent = [
    state.record.label === null ? "Missing label record." : state.record.label.quantities === null ? "Label quantities are null; add quantities or validate an empty list." : "",
    state.record.prediction === null ? "Missing prediction record." : state.record.prediction.quantities === null ? "Prediction extraction returned null." : "",
    !state.record.editable ? "Label source is unavailable or invalid; this record is read-only." : "",
  ].filter(Boolean).join(" ");
  renderMetadata();
  renderAll();
}

async function openCircular(id) {
  if (state.busy || (isDirty() && !confirm("Discard unsaved changes and open another circular?"))) {
    renderNavigation();
    return;
  }
  const currentLoad = ++state.loadVersion;
  state.busy = true;
  updateState();
  try {
    const result = await api("/api/circulars/" + id);
    if (currentLoad !== state.loadVersion) return;
    adopt(result);
    history.replaceState(null, "", "?circular=" + id);
    message("");
  } catch (error) {
    message(error.message, true);
    renderNavigation();
  } finally {
    state.busy = false;
    updateState();
  }
}

function rowItems(row) {
  const result = [];
  for (const [key, side, prefix] of [["labels", "Label", "L"], ["predictions", "Prediction", "P"]]) {
    for (const index of row[key]) {
      const item = key === "labels"
        ? state.comparison.label.items[index]
        : state.comparison.prediction.items[index];
      if (item) result.push({key, side, prefix, index, item});
    }
  }
  return result;
}

function renderComparisonDiagnostics() {
  const assigned = new Set([
    ...state.comparison.label.items,
    ...state.comparison.prediction.items,
  ].flatMap(item => item.diagnostics.map(pretty)));
  const diagnostics = [];
  for (const [side, inspection] of [["label", state.comparison.label], ["prediction", state.comparison.prediction]]) {
    for (const item of inspection.diagnostics) {
      if (!assigned.has(pretty(item))) diagnostics.push({
        ...item,
        path: side + "." + item.path
      });
    }
  }
  renderDiagnostics($("comparison-diagnostics"), diagnostics, false);
}

function renderRows() {
  $("rows").replaceChildren();
  if (state.comparisonVersion !== state.version) {
    $("rows").append(node("p", "Draft changed. Validate to refresh matching."));
    $("comparison-diagnostics").replaceChildren();
    return;
  }
  const view = state.view;
  renderComparisonDiagnostics();
  for (const [rowIndex, row] of state.comparison.rows.entries()) {
    const block = node("div", undefined, "row");
    const collapsed = state.collapsedRows.has(rowIndex);
    block.classList.toggle("collapsed", collapsed);
    const entries = rowItems(row);
    const item = entries[0]?.item;
    const quantityType = item?.type ? item.type.replaceAll("_", " ") : "unknown quantity";
    const headingBar = node("div", undefined, "quantity-heading");
    const heading = node("button", quantityType, "quantity-type");
    heading.type = "button";
    if (item?.color) heading.dataset.color = item.color;

    const selectedLabel = labelIndex();
    const active = (!row.labels.length || row.labels.includes(selectedLabel))
      && (!row.predictions.length || row.predictions.includes(state.predictionIndex));

    block.classList.toggle("selected", active);
    heading.classList.toggle("active", active);
    heading.setAttribute("aria-pressed", String(active));

    heading.onclick = () => {
      state.selectedId = state.items[row.labels[0]]?.id ?? null;
      state.predictionIndex = row.predictions[0] ?? -1;
      renderSelection();
      renderRows();
    };

    headingBar.append(heading);
    const headerActions = node("div", undefined, "quantity-header-actions");

    if (active) {
      for (const [side, text] of [["label", "L"], ["prediction", "P"]]) {
        const badge = node("button", text, "quantity-header-button source-side-badge");
        badge.type = "button";

        const sideActive = state.sourceSide === side;
        badge.classList.toggle("active", sideActive);
        badge.setAttribute("aria-pressed", String(sideActive));

        badge.onclick = event => {
          state.sourceSide = side;
          renderSource();
          renderRows();
        };

        headerActions.append(badge);
      }
    }

    const collapse = node("button", undefined, "quantity-header-button quantity-collapse");
    collapse.type = "button";
    collapse.setAttribute("aria-expanded", String(!collapsed));
    collapse.setAttribute("aria-label", `${collapsed ? "Expand" : "Collapse"} ${quantityType} card`);
    collapse.title = collapsed ? "Expand card" : "Collapse card";
    collapse.append(outlineIcon(collapsed ? "M12 4.5v15m7.5-7.5h-15" : "M5 12h14"));
    collapse.onclick = () => {
      if (collapsed) state.collapsedRows.delete(rowIndex);
      else state.collapsedRows.add(rowIndex);
      renderRows();
    };
    headerActions.append(collapse);
    headingBar.append(headerActions);

    block.append(headingBar);
    const stateLabel = {
      exact: "Exact match",
      central: "Central-value match",
      ambiguous: "Ambiguous match",
      "label only": "Label only",
      "prediction only": "Prediction only",
      "label unavailable": "Failed label normalization",
      "prediction unavailable": "Failed prediction normalization",
    }[row.state] || row.state;
    const summary = node("div", undefined, "match-summary");
    const stateBadge = node("span", stateLabel, "match-state");
    stateBadge.dataset.state = row.state;
    summary.append(stateBadge);
    const changes = row[view === "raw" ? "reported_differences" : "normalized_differences"];
    if (changes?.length) {
      const message = view === "raw" ? "Reported fields differ" : "Normalized fields differ";
      summary.append(node("span", message, "difference-indicator"));
    }
    block.append(summary);
    if (row.state === "ambiguous") {
      block.append(node(
        "p",
        "Candidates share a central value. Select a label and prediction to inspect.",
        "row-note",
      ));
    }
    if (row.labels.length === 1 && row.predictions.length === 1) {
      const differenceBlock = node("div", undefined, "card-differences");
      differenceBlock.append(node(
        "strong",
        view === "raw" ? "Reported differences" : "Normalized differences",
        "card-subheading",
      ));
      const content = node("div");
      if (changes === null) content.append(node("p", "Normalized comparison unavailable.", "warning"));
      else renderDiff(content, changes);
      differenceBlock.append(content);
      block.append(differenceBlock);
    }
    const values = node("details", undefined, "quantity-values");
    values.append(node("summary", (view === "raw" ? "Reported" : "Normalized") + " values"));
    for (const entry of entries) {
      const name = entry.side + " " + entry.prefix + (entry.index + 1);
      const candidates = row[entry.key];
      if (candidates.length > 1) {
        const choice = node("button", name, "value-choice");
        choice.type = "button";
        const active = entry.key === "labels"
          ? state.items[entry.index]?.id === state.selectedId
          : entry.index === state.predictionIndex;
        choice.classList.toggle("active", active);
        choice.setAttribute("aria-pressed", String(active));
        choice.onclick = () => {
          if (entry.key === "labels") state.selectedId = state.items[entry.index]?.id ?? null;
          else state.predictionIndex = entry.index;
          renderSelection();
          renderRows();
        };
        values.append(choice);
      } else {
        values.append(node("h4", name));
      }
      const text = view === "raw"
        ? entry.item.text
        : entry.item.normalized === null ? "Normalization unavailable." : pretty(entry.item.normalized);
      values.append(node("pre", text));
    }
    block.append(values);
    const diagnostics = entries.flatMap(entry => entry.item.diagnostics.map(item => ({
      ...item,
      path: entry.side + " " + entry.prefix + (entry.index + 1) + "." + item.path,
    })));
    if (diagnostics.length) {
      const diagnosticBlock = node("div", undefined, "card-diagnostics");
      diagnosticBlock.append(node("strong", "Diagnostics", "card-subheading"));
      for (const diagnostic of diagnostics) {
        diagnosticBlock.append(node("p", diagnostic.path + ": " + diagnostic.message, diagnostic.level));
      }
      block.append(diagnosticBlock);
    }
    $("rows").append(block);
  }
}

function renderDiff(target, changes) {
  target.replaceChildren();
  if (!changes.length) target.append(node("p", "No differences."));
  for (const change of changes) {
    const block = node("div", undefined, "diff " + change.kind);
    block.append(node("strong", change.kind + " " + change.path));
    if (Object.hasOwn(change, "before_text")) block.append(node("pre", "− " + change.before_text));
    if (Object.hasOwn(change, "after_text")) block.append(node("pre", "+ " + change.after_text));
    target.append(block);
  }
}

function renderDiagnostics(target, diagnostics, showEmpty = true) {
  target.replaceChildren(...diagnostics.map(item => node("p", item.path + ": " + item.message, item.level)));
  if (showEmpty && !diagnostics.length) target.append(node("p", "No diagnostics."));
}

function renderSelection() {
  $("editor").value = selected()?.text ?? "";
  renderSource();
  updateState();
}

function collectTokens(value, result = []) {
  if (value && typeof value === "object") {
    if (typeof value.text === "string" && Number.isInteger(value.segment_id)) result.push(value);
    Object.values(value).forEach(item => collectTokens(item, result));
  }
  return result;
}

function renderMetadata() {
  const metadata = state.record.metadata;
  $("source-subject").textContent = metadata.subject || "Subject unavailable";
  const submitted = typeof metadata.createdOn === "number" ? new Date(metadata.createdOn) : null;
  const submittedText = submitted && !Number.isNaN(submitted.getTime())
    ? submitted.toISOString().replace("T", " ").replace(/\.\d{3}Z$/, " UTC") : null;
  const fields = [
    ["Circular", state.record.id],
    ["Event", metadata.eventId],
    ["Submitted", submittedText],
    ["Submitter", metadata.submitter],
    ["Collection", metadata.is_curated === true ? "Curated" : metadata.is_curated === false ? "Randomized" : null],
  ];
  $("source-metadata").replaceChildren(...fields.map(([label, value]) => {
    const row = node("div");
    row.append(node("dt", label), node("dd", value === null || value === undefined || value === "" ? "—" : value));
    return row;
  }));
}

function renderSource() {
  const side = state.sourceSide;
  const source = state.record[side]?.segments;
  $("copy-source").disabled = !Array.isArray(source) || !source.length;
  const raw = side === "label" ? rawItem(selected() || {text: ""}) : state.comparison.prediction.items[state.predictionIndex]?.raw;
  const references = collectTokens(raw);
  $("source-note").textContent = pretty(state.record.label?.segments) !== pretty(state.record.prediction?.segments)
    ? "Label and prediction sources differ or one is unavailable. References use the selected side." : "";
  $("source").replaceChildren();
  if (!Array.isArray(source)) {
    $("source").append(node("p", "Source segments unavailable."));
    return;
  }
  for (const segment of source) {
    if (!segment || typeof segment !== "object") {
      $("source").append(node("pre", pretty(segment)));
      continue;
    }
    const relevant = references.filter(item => item.segment_id === segment.id && item.text);
    const block = node("div", undefined, "segment" + (relevant.length ? " selected" : ""));
    const marker = Number.isInteger(segment.id) && segment.id >= 0 && Object.hasOwn(sourcePrefixes, segment.kind)
      ? sourceMarker(segment) : "[" + segment.id + "] " + (segment.kind || "");
    block.append(node("span", marker + " ", "segment-id"));
    const text = typeof segment.value === "string" ? segment.value : pretty(segment.value) || "";
    const ranges = [];
    for (const item of relevant) {
      for (let start = text.indexOf(item.text); start !== -1; start = text.indexOf(item.text, start + 1)) {
        ranges.push([start, start + item.text.length]);
      }
    }
    ranges.sort((a, b) => a[0] - b[0]);
    const merged = [];
    for (const range of ranges) {
      const last = merged.at(-1);
      if (last && range[0] <= last[1]) last[1] = Math.max(last[1], range[1]);
      else merged.push([...range]);
    }
    let offset = 0;
    for (const [start, end] of merged) {
      block.append(document.createTextNode(text.slice(offset, start)), node("mark", text.slice(start, end)));
      offset = end;
    }
    block.append(document.createTextNode(text.slice(offset)));
    $("source").append(block);
  }
}

$("copy-source").onclick = async () => {
  const source = state.record?.[state.sourceSide]?.segments;
  if (!Array.isArray(source) || !source.length) return;
  if (!source.every(segment => segment && Number.isInteger(segment.id) && segment.id >= 0
    && typeof segment.value === "string" && Object.hasOwn(sourcePrefixes, segment.kind))) {
    message("Could not format source segments for copying.", true);
    return;
  }
  const text = source.map(segment => `${sourceMarker(segment)} ${segment.value}`).join("\n\n");
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    message("Could not copy source to clipboard.", true);
  }
};

function renderAll() {
  renderNavigation();
  renderRows();
  renderSelection();
}

function mutate(action) {
  if (state.busy || !state.record?.editable) return;
  action();
  changed();
  renderAll();
}

$("editor").addEventListener("input", () => {
  if (!selected()) return;
  selected().text = $("editor").value;
  changed();
  renderRows();
  renderSource();
});
for (const button of $("view").querySelectorAll("button")) {
  button.onclick = () => {
    state.view = button.dataset.view;
    for (const option of $("view").querySelectorAll("button")) {
      option.setAttribute("aria-pressed", String(option.dataset.view === state.view));
    }
    renderRows();
  };
}
$("add").onclick = () => mutate(() => {
  const item = {id: crypto.randomUUID(), text: "{}", original: null};
  state.items.push(item);
  state.selectedId = item.id;
});
$("duplicate").onclick = () => mutate(() => {
  if (!selected()) return;
  const item = {
    id: crypto.randomUUID(),
    text: selected().text,
    original: null
  };
  state.items.push(item);
  state.selectedId = item.id;
});
$("delete").onclick = () => mutate(() => {
  const index = labelIndex();
  if (index < 0) return;
  state.items.splice(index, 1);
  state.selectedId = state.items[Math.min(index, state.items.length - 1)]?.id ?? null;
});
$("copy").onclick = () => mutate(() => {
  const prediction = state.comparison.prediction.items[state.predictionIndex];
  if (!prediction) return;
  const item = {
    id: crypto.randomUUID(),
    text: prediction.text,
    original: null
  };
  state.items.push(item);
  state.selectedId = item.id;
});
$("revert").onclick = () => mutate(() => {
  const item = selected();
  if (!item) return;
  if (item.original !== null) item.text = item.original;
  else {
    state.items = state.items.filter(candidate => candidate !== item);
    state.selectedId = state.items[0]?.id ?? null;
  }
});
$("discard").onclick = () => {
  if (!isDirty() || confirm("Discard all unsaved changes?")) {
    adopt(state.record);
    message("Draft discarded.");
  }
};
$("reload").onclick = () => state.record && openCircular(state.record.id);
$("validate").onclick = async () => {
  const requestedVersion = state.version, requestedId = state.record.id;
  state.busy = true;
  updateState();
  try {
    const result = await api("/api/circulars/" + requestedId + "/validate", {
      draft: draft(),
      revision: state.record.revision
    });
    if (state.version !== requestedVersion || state.record.id !== requestedId) return;
    state.validatedVersion = result.valid ? state.version : -1;
    if (result.comparison) {
      state.comparison = result.comparison;
      state.comparisonVersion = state.version;
    }
    renderDiagnostics($("validation"), result.diagnostics);
    renderDiff($("changes"), result.changes || []);
    renderRows();
    renderSelection();
    message(result.valid ? "Validation passed. Review changes and source text before saving." : "Validation failed. Repair the reported fields.", !result.valid);
  } catch (error) {
    message(error.message, true);
  } finally {
    state.busy = false;
    updateState();
  }
};
$("save").onclick = async () => {
  state.busy = true;
  updateState();
  try {
    const result = await api("/api/circulars/" + state.record.id + "/save", {
      draft: draft(),
      revision: state.record.revision
    });
    adopt(result);
    message("Label saved and reloaded.");
    state.summaries = await api("/api/circulars");
    renderNavigation();
  } catch (error) {
    if (error.details?.diagnostics) renderDiagnostics($("validation"), error.details.diagnostics);
    message(error.message, true);
    state.validatedVersion = -1;
  } finally {
    state.busy = false;
    updateState();
  }
};
$("lookup").onsubmit = event => {
  event.preventDefault();
  const id = $("circular-id").value.trim();
  if (!/^\d+$/.test(id)) {
    message("Enter a circular ID.", true);
    return;
  }
  openCircular(id);
};
$("circulars").onchange = () => $("circulars").value && openCircular($("circulars").value);
$("differences-only").onchange = renderNavigation;
for (const [id, step] of [["previous", -1], ["next", 1]]) $(id).onclick = () => {
  const options = filtered(),
    index = options.findIndex(item => item.id === state.record?.id);
  const target = options[index < 0 ? 0 : index + step];
  if (target) openCircular(target.id);
};
$("schema-details").ontoggle = async () => {
  if ($("schema-details").open && !$("schema").textContent) {
    try {
      $("schema").textContent = pretty(await api("/api/schema"));
    } catch (error) {
      message(error.message, true);
    }
  }
};
window.addEventListener("beforeunload", event => {
  if (isDirty()) {
    event.preventDefault();
    event.returnValue = "";
  }
});
(async () => {
  try {
    state.summaries = await api("/api/circulars");
    renderNavigation();
    const id = new URLSearchParams(location.search).get("circular") || state.summaries[0]?.id;
    if (id !== undefined && id !== null) await openCircular(id);
    else message("The manifest is empty.");
  } catch (error) {
    message(error.message, true);
  }
})();
