const statusText = document.getElementById("status-text");
const statusDot = document.getElementById("status-dot");
const summaryText = document.getElementById("summary-text");
const planList = document.getElementById("plan-list");
const screenshotImg = document.getElementById("screenshot-img");
const actionsTable = document.getElementById("actions-table");
const tasksTable = document.getElementById("tasks-table");
const eventsTable = document.getElementById("events-table");
const form = document.getElementById("instruction-form");
const input = document.getElementById("instruction-input");
const autoExecute = document.getElementById("auto-execute");
const formMessage = document.getElementById("form-message");

const statusClasses = {
  completed: "success",
  planned: "warning",
  failed: "danger",
  error: "danger",
};

function setStatus(running) {
  statusText.textContent = running ? "Running" : "Idle";
  statusDot.style.background = running ? "#38d39f" : "#f6c76d";
}

function renderPlan(plan) {
  planList.innerHTML = "";
  if (!plan || plan.length === 0) {
    const empty = document.createElement("li");
    empty.textContent = "No plan yet.";
    planList.appendChild(empty);
    return;
  }
  plan.forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    planList.appendChild(li);
  });
}

function renderRows(target, rows, builder) {
  target.innerHTML = "";
  rows.slice(0, 20).forEach((row) => {
    const div = document.createElement("div");
    div.className = "table-row";
    div.innerHTML = builder(row);
    target.appendChild(div);
  });
}

async function refreshStatus() {
  const res = await fetch("/api/status");
  const status = await res.json();
  setStatus(status.running);
  summaryText.textContent = status.last_summary || "No summary yet.";
  renderPlan(status.last_plan || []);

  if (status.last_screenshot) {
    screenshotImg.src = `/api/screenshot?ts=${Date.now()}`;
  }
}

async function refreshActions() {
  const res = await fetch("/api/actions");
  const actions = await res.json();
  renderRows(actionsTable, actions, (action) => {
    const label = action.status || "planned";
    const badge = statusClasses[label] ? `pill ${statusClasses[label]}` : "pill";
    return `
      <div><strong>${action.action_type}</strong> <span class="${badge}">${label}</span></div>
      <small>${action.created_at}</small>
      <small>${action.details_json || ""}</small>
    `;
  });
}

async function refreshTasks() {
  const res = await fetch("/api/tasks");
  const tasks = await res.json();
  renderRows(tasksTable, tasks, (task) => {
    const label = task.status || "started";
    const badge = statusClasses[label] ? `pill ${statusClasses[label]}` : "pill";
    return `
      <div><strong>Task #${task.id}</strong> <span class="${badge}">${label}</span></div>
      <small>${task.created_at}</small>
      <small>${task.instruction}</small>
    `;
  });
}

async function refreshEvents() {
  const res = await fetch("/api/events");
  const events = await res.json();
  renderRows(eventsTable, events, (event) => {
    return `
      <div><strong>${event.level.toUpperCase()}</strong></div>
      <small>${event.created_at}</small>
      <small>${event.message}</small>
    `;
  });
}

async function refreshAll() {
  try {
    await Promise.all([refreshStatus(), refreshActions(), refreshTasks(), refreshEvents()]);
  } catch (error) {
    console.error("Refresh failed", error);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const instruction = input.value.trim();
  if (!instruction) {
    formMessage.textContent = "Please enter an instruction.";
    return;
  }

  formMessage.textContent = "Sending instruction...";
  const response = await fetch("/api/trigger", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      instruction,
      auto_execute: autoExecute.checked,
    }),
  });

  const payload = await response.json();
  formMessage.textContent = payload.message;
  if (payload.ok) {
    input.value = "";
  }
});

refreshAll();
setInterval(refreshAll, REFRESH_MS);
