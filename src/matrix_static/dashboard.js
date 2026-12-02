const byId = (id) => document.getElementById(id);
const editor = byId("editor");
const filters = byId("filters");
const settingsKey = "matrix-history-filters";
let editingId = null;
let historyRequest = 0;

async function request(path, method = "GET", data) {
  const options = { method };
  if (data !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
  if (response.status === 204) return;
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Запрос не выполнен.");
  return result;
}

function status(message, error = false) {
  byId("status").textContent = message;
  byId("status").classList.toggle("error", error);
}

function showResult(entry) {
  const { min_value, max_value, min_row, max_row, matrix } = entry.result;
  byId("extremes").textContent =
    `Минимум ${min_value} (строка ${min_row + 1}), максимум ${max_value} (строка ${max_row + 1}).`;
  byId("result-matrix").textContent = matrix.map((row) => row.join("   ")).join("\n");
  byId("result").hidden = false;
}

function setEditor(entry = null) {
  editingId = entry?.id ?? null;
  byId("editor-title").textContent = entry ? "Изменение операции" : "Новая операция";
  byId("submit").textContent = entry ? "Сохранить изменения" : "Выполнить и сохранить";
  byId("cancel").hidden = !entry;
  byId("title").value = entry?.title ?? "";
  byId("matrix").value =
    entry?.input_matrix.map((row) => row.join(" ")).join("\n") ?? "";
  byId("result").hidden = !entry;
  if (entry) {
    showResult(entry);
    byId("title").focus();
  }
}

function button(label, action) {
  const element = document.createElement("button");
  element.type = "button";
  element.className = "secondary";
  element.textContent = label;
  element.addEventListener("click", async () => {
    element.disabled = true;
    try {
      await action();
    } catch (error) {
      status(error.message, true);
    } finally {
      element.disabled = false;
    }
  });
  return element;
}

function renderHistory(entries) {
  const history = byId("history");
  history.replaceChildren();
  for (const entry of entries) {
    const row = history.insertRow();
    const date = new Date(entry.created_at).toLocaleString("ru-RU");
    for (const value of [entry.id, entry.title, `${entry.row_count} × ${entry.column_count}`, date]) {
      row.insertCell().textContent = value;
    }
    const path = `/api/operations/${entry.id}`;
    row.insertCell().append(
      button("Открыть", async () => {
        setEditor(await request(path));
        status("");
      }),
      button("Удалить", async () => {
        if (!confirm(`Удалить операцию «${entry.title}»?`)) return;
        await request(path, "DELETE");
        if (editingId === entry.id) setEditor();
        status("Операция удалена.");
        await loadHistory();
      })
    );
  }
  byId("history-status").textContent =
    entries.length ? `Операций найдено: ${entries.length}` : "Операций по этому запросу нет.";
}

async function loadHistory() {
  const currentRequest = ++historyRequest;
  const query = new URLSearchParams({
    q: byId("search").value,
    rows: byId("rows").value,
    sort: byId("sort").value,
  });
  try {
    const entries = await request(`/api/operations?${query}`);
    if (currentRequest === historyRequest) renderHistory(entries);
  } catch (error) {
    if (currentRequest !== historyRequest) return;
    byId("history").replaceChildren();
    byId("history-status").textContent = error.message;
  }
}

editor.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = byId("submit");
  submit.disabled = true;
  try {
    const matrix = byId("matrix").value.trim().split(/\r?\n/).map((line) =>
      line.trim() ? line.trim().split(/\s+/).map(Number) : []
    );
    const path = editingId === null ? "/api/operations" : `/api/operations/${editingId}`;
    const entry = await request(path, editingId === null ? "POST" : "PUT", {
      title: byId("title").value, matrix,
    });
    setEditor();
    showResult(entry);
    status(`Операция №${entry.id} сохранена.`);
    await loadHistory();
  } catch (error) {
    status(error.message, true);
  } finally {
    submit.disabled = false;
  }
});

byId("cancel").addEventListener("click", () => {
  setEditor();
  status("");
});

function saveFilters() {
  localStorage.setItem(settingsKey, JSON.stringify(
    ["search", "rows", "sort"].map((id) => byId(id).value)
  ));
}

filters.addEventListener("submit", (event) => {
  event.preventDefault();
  saveFilters();
  loadHistory();
});

byId("reset-filters").addEventListener("click", () => {
  filters.reset();
  saveFilters();
  loadHistory();
});

try {
  const saved = JSON.parse(localStorage.getItem(settingsKey));
  if (Array.isArray(saved) && saved.length === 3) {
    ["search", "rows", "sort"].forEach((id, index) => {
      byId(id).value = saved[index];
    });
    if (!byId("sort").value) byId("sort").value = "newest";
  }
} catch (error) {
  status("Не удалось восстановить настройки фильтра.");
}

loadHistory();
