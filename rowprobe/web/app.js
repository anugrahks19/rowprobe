const labels = {
  healthy: "No anomaly in the observations",
  unlocalized: "Aggregate anomaly detected",
  branch_fault: "Branch anomalies located",
  filter_restriction: "Inspect the common filter",
  low_supply: "Check low supply pressure",
  uncertain: "Inconclusive readings",
};
const rowNames = ["A", "B", "C", "D"];
const form = document.querySelector("#controls");
const status = document.querySelector("#run-status");
const results = document.querySelector("#results");
const previous = document.querySelector("#previous");
const next = document.querySelector("#next");
let trace;
let index = 0;

function element(tag, text) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  return node;
}
function set(id, value) {
  document.querySelector(id).textContent = value;
}
function openRows(mask) {
  return rowNames.filter((_, i) => mask & (1 << i)).join(" + ");
}
function signed(value) {
  return (value < 0 ? "−" : "+") + Math.abs(value).toFixed(1);
}
function renderStep() {
  const steps = trace.results.adaptive.steps;
  const step = steps[index];
  const reading = step.reading;
  set("#counter", (index + 1) + " / " + steps.length);
  set("#flow", reading.flow_lph.toFixed(2));
  set("#head", reading.downstream_m.toFixed(2));
  const reason = index === 0 ? "Initial total and shared pressure checks" : step.information_bits === null ?
    "Individual row check after the grouped tests" :
    "Next valve group selected for information gain (" + step.information_bits.toFixed(2) + " bits)";
  set("#explanation", reason + ". Pressure-normalized residual " + signed(step.residual_lph) + " L/h.");
  document.querySelector("#branches").replaceChildren(...rowNames.map((row, i) => {
    const active = Boolean(reading.mask & (1 << i));
    const item = element("div");
    item.className = "branch" + (active ? " open" : "");
    item.append(element("b", row), element("span"), element("small", active ? "Open" : "Closed"));
    return item;
  }));
  document.querySelector("#steps").replaceChildren(...steps.map((entry, i) => {
    const li = element("li");
    const button = element("button");
    button.type = "button";
    button.append(element("span", "Open " + openRows(entry.reading.mask)),
      element("strong", signed(entry.residual_lph) + " L/h"));
    if (i === index) button.setAttribute("aria-current", "step");
    button.addEventListener("click", () => { index = i; renderStep(); });
    li.append(button);
    return li;
  }));
  previous.disabled = index === 0;
  next.disabled = index === steps.length - 1;
  const container = document.querySelector("#outcomes");
  container.hidden = index !== steps.length - 1;
  container.replaceChildren();
  if (container.hidden) return;
  for (const [key, title] of Object.entries({passive: "Total-flow baseline", sequential: "Scheduled scan", adaptive: "RowProbe"})) {
    const result = trace.results[key];
    const signs = result.signs.flatMap((sign, i) => sign === 0 ? [] : [rowNames[i] + (sign > 0 ? " excess" : " deficit")]);
    const entry = element("div");
    entry.className = "outcome";
    entry.append(element("strong", title), document.createTextNode(
      " · " + labels[result.status] + (signs.length ? " · " + signs.join(", ") : "") +
      " · " + result.seconds + " s modeled · " + result.liters.toFixed(3) + " L modeled"));
    container.append(entry);
  }
  for (const cycle of trace.repair_cycles) {
    const entry = element("div");
    entry.className = "outcome";
    entry.textContent = "Row " + rowNames[cycle.row] + " · " +
      (cycle.phase === "before_repair" ? "Before simulated repair" : "After simulated repair") +
      " · " + (cycle.verified ? "Verified" : "Outside band") + " · " +
      cycle.checks.map(x => signed(x.residual_lph)).join(" / ") + " L/h";
    container.append(entry);
  }
}
async function run(event) {
  event?.preventDefault();
  const runButton = document.querySelector("#run");
  runButton.disabled = true;
  status.textContent = "Solving the network in EPANET…";
  results.hidden = true;
  try {
    const input = new URLSearchParams(new FormData(form));
    const response = await fetch("/api/run?" + input);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    trace = data;
    index = 0;
    status.textContent = "Simulation complete · seed " + trace.seed + " · " + trace.engine;
    results.hidden = false;
    renderStep();
  } catch (error) {
    status.textContent = error.message;
  } finally {
    runButton.disabled = false;
  }
}
form.addEventListener("submit", run);
previous.addEventListener("click", () => { index--; renderStep(); });
next.addEventListener("click", () => { index++; renderStep(); });
run();
