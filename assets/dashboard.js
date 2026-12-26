// Transport, Unicode matching, URL safety and DOM operations. The same MNCS
// sources supply the offline projection plan and the browser's scalar rules.
(async () => {
  const byId = id => document.getElementById(id);
  const load = async (path, type = "json") => {
    const response = await fetch(path, {cache: "no-store"});
    if (!response.ok) throw Error(path + " HTTP " + response.status);
    return response[type]();
  };
  const [documentData, plan, bytes] = await Promise.all([
    load("dashboard.json"), load("assets/projection-plan.json"),
    load("assets/projection-policy.wasm", "arrayBuffer")
  ]);
  const {instance} = await WebAssembly.instantiate(bytes, {});
  const rule = (name, ...args) => Number(
    instance.exports["mncs_mncs__atlas_projection__policy__" + name](...args.map(BigInt))
  );
  const {projection: data, envelope} = documentData;
  if (!data?.semantic_hash || data.semantic_hash !== documentData.semantic_hash)
    throw Error("projection identity mismatch");
  const fields = key => plan[key].split(" ");
  if (rule("pressure__limit") !== plan.pressure_limit) throw Error("projection policy mismatch");
  const states = fields("lifecycles");
  const state = value => rule("lifecycle", states.indexOf(value));
  const el = (tag, content, cls) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (content != null) node.append(String(content));
    return node;
  };
  const pill = value => {
    const key = String(value || "unknown").toLowerCase();
    const code = key === "fail" ? 8 : states.includes(key) ? state(key) : 9;
    return el("span", value, ["pill", "pill unknown", "pill retired", "pill active", "pill fail"][rule("badge", code)]);
  };
  const digest = text => typeof text === "string" ? text.split(":").pop().slice(0, 12) : "unknown";
  const metric = (label, count) => {
    const item = el("span", null, "metric");
    item.append(el("strong", count), " " + label);
    return item;
  };
  const labels = plan.labels.split("|");
  const counts = fields("counts");
  const metrics = fields("metrics").map((path, index) => {
    const [section, list] = path.split(".");
    const group = data[section];
    const count = group[counts[index]];
    if (!Array.isArray(group[list]) || !Number.isSafeInteger(count)) throw Error("invalid " + path);
    const result = rule("metric", count, group[list].length, Number(section === "pressures" && group.truncated === true));
    if (result < 0) throw Error("inconsistent " + path);
    return metric(labels[index], result);
  });
  const readable = data.sources.filter(source => source.status === "present").length;
  const availability = fields("availability")[rule("freshness", readable, data.sources.length)];
  if (availability !== data.freshness.status) throw Error("inconsistent source availability");

  const table = (id, rows, cells) => {
    const body = byId(id).tBodies[0];
    for (const row of rows) {
      const tr = body.insertRow();
      for (const value of cells(row)) tr.insertCell().textContent = value ?? "";
    }
  };
  const columns = key => row => fields(key).map(field => row[field]);
  const card = (title, tag = "div") => {
    const item = el(tag, null, "card");
    item.append(el("h3", title));
    return item;
  };
  const projectCard = project => {
    const item = card(project.name || project.id, "article");
    item.firstChild.append(" ", el("code", project.id));
    if (project.purpose && project.purpose !== "unknown") item.append(el("p", project.purpose));
    const meta = el("p", null, "meta");
    meta.append(pill(states[state(project.lifecycle)]), " · ", project.category || "unknown",
      " · ", project.authority_class || "unknown", " · maturity ", project.maturity || "unknown");
    const links = el("p", null, "meta");
    if (project.repository && /^https?:\/\//i.test(project.repository)) {
      const link = el("a", "repository");
      link.href = new URL(project.repository).href;
      links.append(link, " ");
    }
    const manifest = project.manifest;
    links.append(manifest?.status === "present" ? "manifest rev " + manifest.revision : "no manifest");
    if (project.participation?.state) links.append(" · participation " + project.participation.state);
    if (!project.observed_in_workspace) links.append(" · not in local workspace");
    item.append(meta, links);
    return item;
  };
  const grid = byId("dash-projects");
  const filter = byId("filter-projects");
  const lifecycle = byId("filter-lifecycle");
  const projects = data.ecosystem.projects.map(project => ({
    card: projectCard(project), state: state(project.lifecycle),
    text: columns("search")(project).join(" ").toLowerCase()
  }));
  for (const label of [...new Set(projects.map(p => states[p.state]))].sort())
    lifecycle.add(new Option(label, label));
  function draw() {
    const query = filter.value.toLowerCase();
    const wanted = states.indexOf(lifecycle.value);
    const cards = projects.filter(p => rule("visible", p.state, wanted, Number(p.text.includes(query))));
    grid.replaceChildren(...cards.map(p => p.card));
    if (!cards.length) grid.append(el("p", "No projects match this filter.", "meta"));
  }
  filter.addEventListener("input", draw);
  lifecycle.addEventListener("change", draw);
  draw();
  const extra = data.ecosystem.observed_but_uncatalogued;
  if (extra.length) grid.after(el("p", "Observed in workspace but not in the Atlas catalog: " + extra.join(", "), "meta"));

  const {relationships, implementation, pressures, verification, movement} = data;
  table("dash-edges", relationships.commons_edges, e =>
    [e.producer, e.consumer, e.contract + " rev " + e.contract_revision, e.provenance]);
  const registry = relationships.atlas_registry;
  byId("dash-edge-note").textContent = "Atlas registry revision " + (registry?.registry_revision ?? "unknown")
    + " · " + (registry?.edge_count ?? "unknown") + " registry edges. " + relationships.commons_limitations.join(" ");
  table("dash-capabilities", data.capabilities.capabilities, columns("capabilities"));
  const impl = byId("dash-implementation");
  for (const decl of implementation.declarations) {
    const item = card(decl.source + ": " + (decl.declared_status || decl.status));
    const meta = el("p", null, "meta");
    const code = rule("implementation", fields("implementations").indexOf(decl.classification?.state));
    meta.append(pill(fields("implementations")[code]), " " + (decl.classification?.reason || decl.reason || ""));
    item.append(meta);
    if (decl.canonical_entrypoint) item.append(el("p", "Entry: " + decl.canonical_entrypoint, "meta"));
    impl.append(item);
  }
  impl.append(el("p", "Per-project states: " + implementation.per_project_states + " — " + implementation.per_project_reason, "meta"));
  for (const repo of Object.keys(pressures.by_repository).sort())
    byId("dash-pressure-counts").append(metric(repo, pressures.by_repository[repo]));
  table("dash-pressure-table", pressures.listed, p => [
    p.id, p.repositories.join(", "), (p.capability || "") + (p.domain ? " / " + p.domain : "")
      + (p.title ? " — " + p.title : ""), p.status
  ]);
  byId("dash-pressure-note").textContent = (pressures.lifecycle_note || "") +
    (pressures.truncated ? " · list capped at " + pressures.listed.length + " of " + pressures.total + "." : "");
  const verdicts = fields("verdicts");
  table("dash-verification", verification.declared_checks, check => columns("checks")({
    ...check, state: verdicts[rule("verification", verdicts.indexOf(check.state))]
  }));
  byId("dash-verification-note").textContent = verification.banner;
  byId("dash-freshness").append(pill(availability), " " + data.freshness.reason);
  table("dash-sources", data.sources, source => columns("sources")({...source, content_sha256: digest(source.content_sha256)}));
  for (const [i, delta] of movement.deltas.entries()) {
    const item = card("Delta " + (i + 1) + ": " + digest(delta.current));
    const list = el("ul");
    for (const key of fields("movement"))
      if (delta[key]?.length) list.append(el("li", key + ": " + delta[key].join(", ")));
    for (const change of delta.ownership_changes || []) list.append(el("li", "ownership: " + JSON.stringify(change)));
    item.append(list);
    byId("dash-movement").append(item);
  }
  if (!movement.deltas.length) byId("dash-movement").append(el("p", "No recorded movement.", "meta"));
  byId("dash-hash").textContent = data.semantic_hash;
  byId("dash-provenance").textContent = "Projection " + data.semantic_hash +
    (envelope.source_epoch ? " · observed at " + envelope.source_epoch : " · observation time unknown") +
    " · projector " + envelope.projector + ".";
  byId("dash-metrics").replaceChildren(...metrics);
})().catch(error => {
  document.getElementById("dash-metrics").textContent =
    "Dashboard unavailable (" + error.message + "). Open the machine projection JSON below.";
  document.querySelectorAll("section").forEach(section => section.hidden = true);
});
