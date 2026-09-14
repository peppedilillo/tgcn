"use strict";
const $ = id => document.getElementById(id);
const pretty = value => JSON.stringify(value, null, 2);
const token = document.querySelector('meta[name="review-token"]').content;
const state = {
  summaries: [], record: null, items: [], comparison: null,
  selectedId: null, predictionIndex: -1, version: 0, validatedVersion: -1,
  busy: false, loadVersion: 0, originalDraft: "[]",
  comparisonVersion: -1, selectionRequest: 0,
};


function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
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
function isDirty() { return Boolean(state.record?.editable) && draft() !== state.originalDraft; }
function selected() { return state.items.find(item => item.id === state.selectedId); }
function labelIndex() { return state.items.findIndex(item => item.id === state.selectedId); }
function rawItem(item) {
  try { return JSON.parse(item.text); } catch { return undefined; }
}
function title(value, index, prefix) {
  return prefix + (index + 1) + " · " + (value?.type || "quantity");
}
function updateState() {
  $("dirty").textContent = isDirty() ? "unsaved" : "";
  $("draft").textContent = draft();
  $("save").disabled = state.busy || !state.record?.editable || !isDirty() || state.validatedVersion !== state.version;
  $("validate").disabled = state.busy || !state.record?.editable;
  for (const id of ["add", "duplicate", "delete", "copy", "revert", "discard"]) {
    $(id).disabled = state.busy || !state.record?.editable;
  }
  for (const id of ["duplicate", "delete", "revert"]) $(id).disabled ||= !selected();
  $("copy").disabled ||= state.predictionIndex < 0;
  $("editor").disabled = state.busy || !state.record?.editable || !selected();
}
function changed() {
  state.version++;
  state.selectionRequest++;
  state.validatedVersion = -1;
  $("validation").replaceChildren(node("p", "Draft changed. Validate again before saving."));
  $("changes").replaceChildren();
  updateState();
}
function filtered() {
  return state.summaries.filter(item => (!$("dataset").value || item.dataset === $("dataset").value)
    && (!$("differences-only").checked || item.different));
}
function renderNavigation() {
  $("circulars").replaceChildren(...filtered().map(item => {
    const counts = Object.entries(item.counts).map(([key, value]) => key + ": " + value).join(", ");
    const option = node("option", item.id + " · " + item.dataset + " · " + (counts || "no quantities")
      + (item.diagnostics ? " · diagnostics: " + item.diagnostics : ""));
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
  $("identity").textContent = state.record.id + " · " + state.record.dataset + " · year " + state.record.reference_year;
  $("circular-id").value = state.record.id;
  $("validation").replaceChildren();
  $("changes").replaceChildren();
  $("record-note").textContent = [
    state.record.label === null ? "Missing label record." : state.record.label.quantities === null ? "Label quantities are null; add quantities or validate an empty list." : "",
    state.record.prediction === null ? "Missing prediction record." : state.record.prediction.quantities === null ? "Prediction extraction returned null." : "",
    !state.record.editable ? "Label source is unavailable or invalid; this record is read-only." : "",
  ].filter(Boolean).join(" ");
  renderAll();
}
async function openCircular(id) {
  if (state.busy || (isDirty() && !confirm("Discard unsaved changes and open another circular?"))) {
    renderNavigation();
    return;
  }
  const currentLoad = ++state.loadVersion;
  state.busy = true; updateState();
  try {
    const result = await api("/api/circulars/" + id);
    if (currentLoad !== state.loadVersion) return;
    adopt(result);
    history.replaceState(null, "", "?circular=" + id);
    message("Loaded circular " + id + ".");
  } catch (error) { message(error.message, true); renderNavigation(); }
  finally { state.busy = false; updateState(); }
}
function renderSelections() {
  $("label-selection").replaceChildren(node("option", "None"));
  $("label-selection").firstChild.value = "";
  state.items.forEach((item, index) => {
    const option = node("option", title(rawItem(item), index, "L"));
    option.value = item.id;
    $("label-selection").append(option);
  });
  $("label-selection").value = state.selectedId ?? "";
  $("prediction-selection").replaceChildren(node("option", "None"));
  $("prediction-selection").firstChild.value = "-1";
  state.comparison.prediction.items.forEach((item, index) => {
    const option = node("option", title(item.raw, index, "P"));
    option.value = index;
    $("prediction-selection").append(option);
  });
  $("prediction-selection").value = state.predictionIndex;
}
function renderRows() {
  $("rows").replaceChildren();
  if (state.comparisonVersion !== state.version) {
    $("rows").append(node("p", "Draft changed. Validate to refresh matching."));
    $("comparison-diagnostics").replaceChildren();
    return;
  }
  for (const row of state.comparison.rows) {
    const block = node("div", undefined, "row");
    block.append(node("div", row.state + (row.differences.length ? " · reported differences" : ""), "badge"));
    if (row.state === "ambiguous") block.append(node("p", "Candidates share a central value. Select a label and prediction to inspect."));
    for (const [key, prefix] of [["labels", "L"], ["predictions", "P"]]) {
      for (const index of row[key]) {
        const button = node("button", prefix + (index + 1));
        button.onclick = () => {
          if (key === "labels") state.selectedId = state.items[index]?.id ?? null;
          else state.predictionIndex = index;
          $("source-side").value = key === "labels" ? "label" : "prediction";
          if (row.state !== "ambiguous") {
            state.selectedId = state.items[row.labels[0]]?.id ?? null;
            state.predictionIndex = row.predictions[0] ?? -1;
          }
          renderSelection();
        };
        block.append(button);
      }
    }
    $("rows").append(block);
  }
  renderDiagnostics($("comparison-diagnostics"), [
    ...state.comparison.label.diagnostics.map(item => ({...item, path: "label." + item.path})),
    ...state.comparison.prediction.diagnostics.map(item => ({...item, path: "prediction." + item.path})),
  ]);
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
function renderDiagnostics(target, diagnostics) {
  target.replaceChildren(...diagnostics.map(item => node("p", item.path + ": " + item.message, item.level)));
  if (!diagnostics.length) target.append(node("p", "No diagnostics."));
}
function renderSelection() {
  renderSelections();
  $("editor").value = selected()?.text ?? "";
  refreshSelectedComparison();
  renderSource();
  updateState();
}
async function refreshSelectedComparison() {
  const request = ++state.selectionRequest;
  const version = state.version;
  const identifier = state.record.id;
  const label = selected();
  const prediction = state.comparison.prediction.items[state.predictionIndex];
  $("label-value").textContent = label?.text ?? "No quantity selected.";
  $("prediction-value").textContent = prediction?.text ?? "No quantity selected.";
  if (!label || !prediction) {
    $("field-diff").replaceChildren(node("p", "Select a quantity on each side."));
    return;
  }
  $("field-diff").replaceChildren(node("p", "Comparing…"));
  try {
    const result = await api("/api/circulars/" + identifier + "/compare", {
      label_text: label.text, prediction_index: state.predictionIndex,
      view: $("view").value, revision: state.record.revision,
    });
    if (request !== state.selectionRequest || version !== state.version || identifier !== state.record.id) return;
    $("label-value").textContent = result.left_text;
    $("prediction-value").textContent = result.right_text;
    if (result.available) renderDiff($("field-diff"), result.differences);
    else {
      $("field-diff").replaceChildren(node("p", "Normalization unavailable."));
      for (const diagnostic of result.diagnostics) {
        $("field-diff").append(node("p", diagnostic.path + ": " + diagnostic.message, diagnostic.level));
      }
    }
  } catch (error) {
    if (request !== state.selectionRequest || version !== state.version || identifier !== state.record.id) return;
    $("field-diff").replaceChildren(node("p", error.message, "error"));
  }
}
function collectTokens(value, result = []) {
  if (value && typeof value === "object") {
    if (typeof value.text === "string" && Number.isInteger(value.segment_id)) result.push(value);
    Object.values(value).forEach(item => collectTokens(item, result));
  }
  return result;
}
function renderSource() {
  const side = $("source-side").value;
  const source = state.record[side]?.segments;
  const raw = side === "label" ? rawItem(selected() || {text: ""}) : state.comparison.prediction.items[state.predictionIndex]?.raw;
  const references = collectTokens(raw);
  $("source-note").textContent = pretty(state.record.label?.segments) !== pretty(state.record.prediction?.segments)
    ? "Label and prediction sources differ or one is unavailable. References use the selected side." : "";
  $("source").replaceChildren();
  if (!Array.isArray(source)) { $("source").append(node("p", "Source segments unavailable.")); return; }
  for (const segment of source) {
    if (!segment || typeof segment !== "object") { $("source").append(node("pre", pretty(segment))); continue; }
    const relevant = references.filter(item => item.segment_id === segment.id && item.text);
    const block = node("div", undefined, "segment" + (relevant.length ? " selected" : ""));
    block.append(node("span", "[" + segment.id + "] " + (segment.kind || ""), "segment-id"));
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
function renderAll() { renderNavigation(); renderRows(); renderSelection(); }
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
  renderSelections();
  renderRows();
  renderSource();
  $("field-diff").replaceChildren(node("p", "Draft changed. Validate to refresh comparison."));
});
$("label-selection").onchange = () => { state.selectedId = $("label-selection").value || null; renderSelection(); };
$("prediction-selection").onchange = () => { state.predictionIndex = Number($("prediction-selection").value); renderSelection(); };
$("view").onchange = renderSelection;
$("source-side").onchange = renderSource;
$("add").onclick = () => mutate(() => {
  const item = {id: crypto.randomUUID(), text: "{}", original: null};
  state.items.push(item); state.selectedId = item.id;
});
$("duplicate").onclick = () => mutate(() => {
  if (!selected()) return;
  const item = {id: crypto.randomUUID(), text: selected().text, original: null};
  state.items.push(item); state.selectedId = item.id;
});
$("delete").onclick = () => mutate(() => {
  const index = labelIndex();
  if (index < 0) return;
  state.items.splice(index, 1); state.selectedId = state.items[Math.min(index, state.items.length - 1)]?.id ?? null;
});
$("copy").onclick = () => mutate(() => {
  const prediction = state.comparison.prediction.items[state.predictionIndex];
  if (!prediction) return;
  const item = {id: crypto.randomUUID(), text: prediction.text, original: null};
  state.items.push(item); state.selectedId = item.id;
});
$("revert").onclick = () => mutate(() => {
  const item = selected();
  if (!item) return;
  if (item.original !== null) item.text = item.original;
  else { state.items = state.items.filter(candidate => candidate !== item); state.selectedId = state.items[0]?.id ?? null; }
});
$("discard").onclick = () => {
  if (!isDirty() || confirm("Discard all unsaved changes?")) { adopt(state.record); message("Draft discarded."); }
};
$("reload").onclick = () => state.record && openCircular(state.record.id);
$("validate").onclick = async () => {
  const requestedVersion = state.version, requestedId = state.record.id;
  state.busy = true; updateState();
  try {
    const result = await api("/api/circulars/" + requestedId + "/validate", {draft: draft(), revision: state.record.revision});
    if (state.version !== requestedVersion || state.record.id !== requestedId) return;
    state.validatedVersion = result.valid ? state.version : -1;
    if (result.comparison) {
      state.comparison = result.comparison;
      state.comparisonVersion = state.version;
    }
    renderDiagnostics($("validation"), result.diagnostics);
    renderDiff($("changes"), result.changes || []);
    renderRows(); renderSelection();
    message(result.valid ? "Validation passed. Review changes and source text before saving." : "Validation failed. Repair the reported fields.", !result.valid);
  } catch (error) { message(error.message, true); }
  finally { state.busy = false; updateState(); }
};
$("save").onclick = async () => {
  state.busy = true; updateState();
  try {
    const result = await api("/api/circulars/" + state.record.id + "/save", {draft: draft(), revision: state.record.revision});
    adopt(result);
    message("Label saved and reloaded.");
    state.summaries = await api("/api/circulars"); renderNavigation();
  } catch (error) {
    if (error.details?.diagnostics) renderDiagnostics($("validation"), error.details.diagnostics);
    message(error.message, true);
    state.validatedVersion = -1;
  } finally { state.busy = false; updateState(); }
};
$("lookup").onsubmit = event => {
  event.preventDefault();
  const id = $("circular-id").value.trim();
  if (!/^\d+$/.test(id)) { message("Enter a circular ID.", true); return; }
  openCircular(id);
};
$("circulars").onchange = () => $("circulars").value && openCircular($("circulars").value);
$("dataset").onchange = renderNavigation;
$("differences-only").onchange = renderNavigation;
for (const [id, step] of [["previous", -1], ["next", 1]]) $(id).onclick = () => {
  const options = filtered(), index = options.findIndex(item => item.id === state.record?.id);
  const target = options[index < 0 ? 0 : index + step];
  if (target) openCircular(target.id);
};
$("schema-details").ontoggle = async () => {
  if ($("schema-details").open && !$("schema").textContent) {
    try { $("schema").textContent = pretty(await api("/api/schema")); }
    catch (error) { message(error.message, true); }
  }
};
window.addEventListener("beforeunload", event => {
  if (isDirty()) { event.preventDefault(); event.returnValue = ""; }
});
(async () => {
  try {
    state.summaries = await api("/api/circulars");
    renderNavigation();
    const id = new URLSearchParams(location.search).get("circular") || state.summaries[0]?.id;
    if (id !== undefined && id !== null) await openCircular(id);
    else message("The manifest is empty.");
  } catch (error) { message(error.message, true); }
})();
