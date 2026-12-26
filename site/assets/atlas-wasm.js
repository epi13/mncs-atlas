// Typed MNCS/WASM browser host for the production Atlas.
//
// This module owns browser capabilities only: fetching bytes, copying bounded
// chunks into linear memory, decoding borrowed text spans, and constructing
// DOM nodes from the typed render plan. Atlas data semantics stay in MNCS.

const CHUNK_BYTES = 64;
const MAX_MODEL_BYTES = 64 * 1024;

const PLAN = {
  complete: 0,
  maturityCounts: 8,
  nodeCount: 16,
  nodes: 24,
  projectCount: 32,
  relationshipCount: 40,
  valid: 48,
};

const NODE = {
  operation: 0,
  primary: 8,
  quaternary: 16,
  secondary: 24,
  slot: 32,
  target: 40,
  tertiary: 48,
  value: 56,
  valueAux: 64,
  valueText: 72,
  valueTextAux: 80,
};

const TEXT = { encoded: 0, length: 8, start: 16, utf8Valid: 24 };

const atlasUrl = (path) => new URL("../" + path, import.meta.url);

async function fetchBytes(url) {
  const response = await fetch(url, { cache: "no-cache" });
  if (!response.ok) throw new Error("Could not fetch " + url + ": HTTP " + response.status);
  return new Uint8Array(await response.arrayBuffer());
}

async function instantiateWasm(path) {
  const bytes = await fetchBytes(new URL(path, import.meta.url));
  return WebAssembly.instantiate(bytes, {});
}

function prepareMemory(memory) {
  if (!(memory instanceof WebAssembly.Memory)) {
    throw new Error("The MNCS/WASM artifact did not export linear memory");
  }
  return memory;
}

// Current mncs-lang exports module-qualified symbols so independently named
// functions cannot collide when modules are linked together. Keep Atlas's
// stable logical ABI names at this host boundary while accepting both the
// legacy short spelling and the qualified 0.16 spelling.
function functionExport(exports, logicalName) {
  if (typeof exports[logicalName] === "function") return exports[logicalName];
  const escaped = logicalName.replaceAll("_", "__");
  const suffix = "__" + escaped;
  const matches = Object.keys(exports).filter(
    (name) => name.endsWith(suffix) && typeof exports[name] === "function",
  );
  if (matches.length !== 1) {
    throw new Error(
      "The MNCS/WASM artifact does not expose a unique " + logicalName + " function",
    );
  }
  return exports[matches[0]];
}

function hostBuffer(exports, memory, capacity) {
  if (typeof exports.mncs_host_buffer !== "function") {
    throw new Error("The MNCS/WASM artifact did not export the host-buffer ABI");
  }
  const packed = exports.mncs_host_buffer(capacity);
  const offset = Number(packed & 0xffffffffn);
  const allocated = Number((packed >> 32n) & 0xffffffffn);
  if (allocated < capacity || offset + allocated > memory.buffer.byteLength) {
    throw new Error("The MNCS/WASM host-buffer ABI returned an invalid region");
  }
  return { offset, capacity: allocated };
}

function descriptor(offset, length) {
  return (BigInt(length) << 32n) | BigInt(offset);
}

function forEachChunk(bytes, callback) {
  for (let offset = 0; offset < bytes.length; offset += CHUNK_BYTES) {
    callback(bytes.subarray(offset, Math.min(offset + CHUNK_BYTES, bytes.length)));
  }
}

function scanAtlas(instance, atlasBytes) {
  const exports = instance.exports;
  const memory = prepareMemory(exports.memory);
  const host = hostBuffer(exports, memory, CHUNK_BYTES);
  const init = functionExport(exports, "atlas_scan_init");
  const feed = functionExport(exports, "atlas_scan_chunk");
  const finish = functionExport(exports, "atlas_scan_finish");
  let state = init();
  forEachChunk(atlasBytes, (chunkBytes) => {
    new Uint8Array(memory.buffer).set(chunkBytes, host.offset);
    state = feed(state, descriptor(host.offset, chunkBytes.length));
    exports.mncs_host_buffer_reset();
  });
  return Number(finish(state));
}

function modelAtlas(instance, atlasBytes) {
  if (atlasBytes.length > MAX_MODEL_BYTES) {
    throw new Error("Atlas model input exceeds bounded " + MAX_MODEL_BYTES + "-byte artifact budget");
  }
  const exports = instance.exports;
  const memory = prepareMemory(exports.memory);
  const host = hostBuffer(exports, memory, CHUNK_BYTES);
  const init = functionExport(exports, "atlas_model_init");
  const feed = functionExport(exports, "atlas_model_chunk");
  const finish = functionExport(exports, "atlas_model_finish");
  const render = functionExport(exports, "atlas_render");
  let state = init();
  forEachChunk(atlasBytes, (chunkBytes) => {
    new Uint8Array(memory.buffer).set(chunkBytes, host.offset);
    state = feed(state, descriptor(host.offset, chunkBytes.length));
  });
  return {
    exports,
    memory,
    state,
    model: finish(state),
    plan: render(state),
  };
}

function words(memory) {
  return new DataView(memory.buffer);
}

function readU32(view, address) {
  return view.getUint32(address, true);
}

function readU64(view, address) {
  return Number(view.getBigUint64(address, true));
}

function decodeEscaped(bytes) {
  const decoder = new TextDecoder("utf-8", { fatal: true });
  const decodeCodeUnit = (start) => {
    if (start + 4 > bytes.length) throw new Error("Truncated JSON Unicode escape");
    const digits = String.fromCharCode(...bytes.subarray(start, start + 4));
    const code = Number.parseInt(digits, 16);
    if (Number.isNaN(code)) throw new Error("Invalid JSON Unicode escape");
    return code;
  };
  let result = "";
  let segmentStart = 0;

  for (let index = 0; index < bytes.length; index += 1) {
    if (bytes[index] !== 92) continue;

    result += decoder.decode(bytes.subarray(segmentStart, index));
    const escaped = bytes[index + 1];
    const replacements = {
      34: '"',
      47: "/",
      92: "\\",
      98: "\b",
      102: "\f",
      110: "\n",
      114: "\r",
      116: "\t",
    };

    if (escaped !== 117) {
      if (!(escaped in replacements)) throw new Error("Invalid JSON escape in borrowed text");
      result += replacements[escaped];
      index += 1;
      segmentStart = index + 1;
      continue;
    }

    const code = decodeCodeUnit(index + 2);
    index += 5;

    if (code >= 0xdc00 && code <= 0xdfff) {
      throw new Error("Lone low surrogate in JSON Unicode escape");
    }
    if (code >= 0xd800 && code <= 0xdbff) {
      if (index + 6 >= bytes.length || bytes[index + 1] !== 92 || bytes[index + 2] !== 117) {
        throw new Error("High surrogate is not followed by a low surrogate");
      }
      const low = decodeCodeUnit(index + 3);
      if (low < 0xdc00 || low > 0xdfff) {
        throw new Error("High surrogate is not followed by a low surrogate");
      }
      result += String.fromCodePoint(0x10000 + ((code - 0xd800) << 10) + low - 0xdc00);
      index += 6;
      segmentStart = index + 1;
      continue;
    }

    result += String.fromCodePoint(code);
    segmentStart = index + 1;
  }

  return result + decoder.decode(bytes.subarray(segmentStart));
}

function readText(view, pointer, atlasBytes) {
  if (!pointer) return "";
  if (pointer + TEXT.utf8Valid + 4 > view.byteLength) throw new Error("Invalid MNCS text view pointer");
  const length = readU64(view, pointer + TEXT.length);
  const start = readU64(view, pointer + TEXT.start);
  if (start > atlasBytes.length || length > atlasBytes.length - start) {
    throw new Error("MNCS text view escaped the supplied Atlas byte stream");
  }
  const bytes = atlasBytes.subarray(start, start + length);
  if (readU32(view, pointer + TEXT.utf8Valid) === 0) {
    throw new Error("MNCS text view contains invalid UTF-8");
  }
  return readU32(view, pointer + TEXT.encoded) === 0
    ? new TextDecoder("utf-8", { fatal: true }).decode(bytes)
    : decodeEscaped(bytes);
}

function runtimeElements() {
  const production = Boolean(document.querySelector("#atlas-runtime-status"));
  return {
    production,
    status: document.querySelector("#atlas-runtime-status, #atlas-wasm-status"),
    error: document.querySelector("#atlas-runtime-error, #atlas-wasm-error"),
    fallback: document.querySelector("#atlas-wasm-fallback"),
    output: document.querySelector("#atlas-wasm-output"),
    metrics: document.querySelector("#atlas-runtime-metrics, #atlas-wasm-metrics"),
    projects: document.querySelector("#atlas-runtime-project-grid, #atlas-wasm-project-grid, #projects .project-grid"),
    statuses: document.querySelector("#atlas-runtime-status-grid, #atlas-wasm-status-grid, #status .status-grid"),
    maturity: document.querySelector("#atlas-runtime-maturity, #atlas-wasm-maturity-model"),
    contract: document.querySelector("#atlas-runtime-contract, #atlas-wasm-consumer-contract"),
    institutional: document.querySelector("#atlas-runtime-institutional, #atlas-wasm-institutional-layer"),
  };
}

function safeRepository(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : "";
  } catch {
    return "";
  }
}

function repoName(value) {
  try {
    const path = new URL(value).pathname.split("/").filter(Boolean);
    return path[path.length - 1] || value;
  } catch {
    return value;
  }
}

function element(tag, cls, ...content) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...content);
  return node;
}

function appendProject(projects, statuses, node, view, atlasBytes) {
  const text = field => readText(view, readU32(view, node + NODE[field]), atlasBytes);
  const name = text("primary"), role = text("secondary"), responsibility = text("tertiary");
  const repository = safeRepository(text("quaternary"));
  const maturity = text("valueText"), authority = text("valueTextAux");
  const count = readU64(view, node + NODE.value);
  const footer = repoName(repository) + " · " + maturity + " · " + count +
    " mapped relation" + (count === 1 ? "" : "s") + " ↗";
  const project = element(repository ? "a" : "article", "project-card",
    element("span", "project-type", role), element("h3", "", name),
    element("p", "", responsibility), element("span", "repo-link", footer));
  if (repository) project.href = repository;
  const badge = element("span", "status-badge", maturity);
  badge.dataset.maturityCode = String(readU64(view, node + NODE.valueAux));
  projects.append(project);
  statuses.append(element("article", "status-card", badge,
    element("h3", "", name), element("p", "", authority + ". " + responsibility)));
}

function metric(label, value, detail, wide = false) {
  return element("article", wide ? "wasm-metric wasm-metric-wide" : "wasm-metric",
    element("span", "wasm-metric-label", label), element("strong", "", String(value)),
    element("small", "", detail));
}

function renderSummary(metrics, summary, plan, view, atlasBytes, scanResult) {
  if (!metrics || !summary) return;
  metrics.replaceChildren();
  const bytes = atlasBytes.length;
  const chunks = Math.ceil(bytes / CHUNK_BYTES);
  metrics.append(metric("Structural stream", scanResult === 1 ? "Complete" : "Code " + scanResult, bytes + " bytes · " + chunks + " bounded chunks", true));
  metrics.append(metric("Projects", readU64(view, plan + PLAN.projectCount), "typed records in the Atlas model"));
  metrics.append(metric("Relationships", readU64(view, plan + PLAN.relationshipCount), "explicit relationship records"));
  metrics.append(metric("Operator components", readU64(view, summary + NODE.valueAux), "typed operator topology"));
}

function article(kicker, title, body) {
  return element("article", "", element("p", "card-kicker", kicker),
    element("h3", "", title), element("p", "", body));
}

function renderDetails(elements, groups, view, bytes) {
  const text = (node, key = "primary") => readText(view, readU32(view, node + NODE[key]), bytes);
  elements.maturity?.replaceChildren(...groups[4].map(node =>
    article(text(node), text(node, "secondary"), text(node, "tertiary"))));
  elements.contract?.replaceChildren(
    article("Machine consumer contract", "Contract " + text(groups[5][0]),
      groups[6].map(node => text(node)).join(" → ")),
    article("Consumption rules", "Orientation remains evidence-bounded.",
      groups[7].map(node => text(node)).join(" ")),
    article("Current family state", "Operator topology is explicit in the typed model.",
      "The page consumes stable relationship records and preserves owning-project authority when orientation data is incomplete or stale."));
  const card = (key, cls, detail) => element("div", cls,
    element("strong", "", text(groups[8][0], key)), element("small", "", detail));
  const layer = element("div", "arch-layer",
    element("span", "layer-label", "Incubating / institutional"),
    card("primary", "arch-card featured", "origin · lineage · rights basis · authorship uncertainty · artifact licensing"),
    card("secondary", "arch-card", "family orientation · machine discovery · no conformance authority"));
  layer.dataset.atlasLayer = "institutional";
  elements.institutional?.replaceChildren(layer);
}

function validatePlan(model, elements, accept) {
  const view = words(model.memory);
  const plan = model.plan;
  const valid = readU32(view, plan + PLAN.valid) !== 0;
  const complete = readU32(view, plan + PLAN.complete) !== 0;
  if (!valid || !complete) throw new Error("MNCS typed Atlas model is invalid or incomplete; static HTML retained");

  const nodeCount = readU64(view, plan + PLAN.nodeCount);
  if (nodeCount < 3 || nodeCount > 64) throw new Error("MNCS render plan has an invalid bounded node count");
  const nodes = readU32(view, plan + PLAN.nodes);
  if (nodes + nodeCount * 8 > view.byteLength) throw new Error("MNCS render plan escaped linear memory");

  const groups = Array.from({length: 9}, () => []);
  for (let index = 0; index < nodeCount; index += 1) {
    const node = readU32(view, nodes + index * 8);
    if (node + NODE.valueTextAux + 8 > view.byteLength) throw new Error("MNCS render node escaped linear memory");
    const operation = readU32(view, node + NODE.operation);
    const target = readU32(view, node + NODE.target);
    if (operation === 0) continue;
    if (accept(BigInt(operation), BigInt(target)) !== 1n)
      throw new Error("MNCS render plan contains an unsupported command");
    groups[operation].push(operation === 2 ? target : node);
  }
  if (!elements.projects || !elements.statuses || !groups[2].includes(1) || !groups[2].includes(2) ||
      [3, 5, 8].some(op => groups[op].length !== 1))
    throw new Error("MNCS render plan did not provide all production view targets");
  return {view, plan, groups, elements};
}

function applyPlan({view, plan, groups, elements}, atlasBytes, scanResult) {
  const projects = document.createDocumentFragment();
  const statuses = document.createDocumentFragment();
  for (const node of groups[1]) appendProject(projects, statuses, node, view, atlasBytes);
  renderDetails(elements, groups, view, atlasBytes);
  renderSummary(elements.metrics, groups[3][0], plan, view, atlasBytes, scanResult);
  elements.projects.replaceChildren(projects);
  elements.statuses.replaceChildren(statuses);

  if (elements.status) {
    elements.status.textContent = "MNCS/WASM active · typed Atlas model complete · " +
      readU64(view, plan + PLAN.nodeCount) + " render commands applied";
  }
  if (elements.output) elements.output.hidden = false;
  if (elements.fallback) elements.fallback.hidden = true;
}

export async function runAtlasWasm() {
  const elements = runtimeElements();
  if (!elements.status) return;

  try {
    if (new URL(window.location.href).searchParams.get("mncs-wasm") === "off") {
      throw new Error("MNCS/WASM enhancement intentionally disabled for fallback verification");
    }
    const [atlasBytes, scan, model, policy] = await Promise.all([
      fetchBytes(atlasUrl("atlas.json")),
      instantiateWasm("atlas-json-scan.wasm"),
      instantiateWasm("atlas-model.wasm"),
      instantiateWasm("projection-policy.wasm"),
    ]);
    const scanResult = scanAtlas(scan.instance, atlasBytes);
    if (scanResult !== 1) throw new Error("Structural MNCS stream rejected the Atlas byte stream (code " + scanResult + ")");
    const typedModel = modelAtlas(model.instance, atlasBytes);
    const validated = validatePlan(typedModel, elements, functionExport(policy.instance.exports, "render_valid"));
    applyPlan(validated, atlasBytes, scanResult);
  } catch (caught) {
    const message = caught instanceof Error ? caught.message : String(caught);
    elements.status.textContent = "Static HTML fallback active · MNCS/WASM enhancement unavailable";
    if (elements.error) elements.error.textContent = message;
    if (elements.fallback) elements.fallback.hidden = false;
  }
}

if (document.querySelector("#atlas-wasm-output")) runAtlasWasm();
