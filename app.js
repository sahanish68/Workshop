const toggles = document.querySelectorAll(".toggle");
const forms = document.querySelectorAll(".auth__form");
const page = document.querySelector('[data-screen="auth"]');
const home = document.querySelector('[data-screen="home"]');
const authMessage = document.querySelector("[data-auth-message]");
const signoutButton = document.querySelector('[data-action="signout"]');
const taskForm = document.querySelector('[data-form="task"]');
const lanes = document.querySelectorAll(".lane[data-lane]");
const importInput = document.querySelector("[data-import-input]");
let activeImportLane = null;
const importModal = document.querySelector('[data-modal="import"]');
const modalButtons = importModal.querySelectorAll("[data-action]");
const replaceButton = importModal.querySelector('[data-action="import-replace"]');
let pendingImportItems = null;
const profileModal = document.querySelector('[data-modal="profile"]');
const profileForm = document.querySelector('[data-form="profile"]');
const profileNameInput = profileForm.querySelector('input[name="name"]');
const profileEmailInput = profileForm.querySelector('input[name="email"]');
const profileName = document.querySelector("[data-profile-name]");
const profileEmail = document.querySelector("[data-profile-email]");
const profileAvatar = document.querySelector("[data-profile-avatar]");
const googleAuthButton = document.querySelector('[data-action="google-auth"]');
const facebookAuthButton = document.querySelector('[data-action="facebook-auth"]');
const backendBase =
  window.location.protocol === "http:" || window.location.protocol === "https:"
    ? window.location.origin
    : "http://localhost:5000";

const setActive = (target) => {
  toggles.forEach((button) => {
    const isActive = button.dataset.target === target;
    button.classList.toggle("is-active", isActive);
    button.setAttribute("aria-pressed", isActive.toString());
  });

  forms.forEach((form) => {
    form.classList.toggle("is-visible", form.dataset.form === target);
  });
};

toggles.forEach((button) => {
  button.addEventListener("click", () => {
    setActive(button.dataset.target);
  });
});

const showHome = () => {
  page.classList.add("hidden");
  home.classList.remove("hidden");
};

const showAuth = () => {
  home.classList.add("hidden");
  page.classList.remove("hidden");
};

const fetchJson = async (url, options = {}) => {
  const response = await fetch(url, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    const error = new Error(`Request failed: ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return response.json();
};

let pollTimer = null;
const startPolling = () => {
  stopPolling();
  pollTimer = setInterval(() => {
    loadTasks().catch(() => null);
  }, 4000);
};

const stopPolling = () => {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
};

forms.forEach((form) => {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const mode = form.dataset.form;
    const email = form.querySelector('input[name="email"]')?.value.trim();
    const password = form.querySelector('input[name="password"]')?.value || "";

    if (mode === "signup") {
      const name = form.querySelector('input[name="name"]')?.value.trim();
      if (!name || !email || !password) {
        authMessage.textContent = "Please fill out all fields to sign up.";
        return;
      }
      try {
        const payload = await fetchJson(`${backendBase}/auth/signup`, {
          method: "POST",
          body: JSON.stringify({ name, email, password }),
        });
        if (payload.user) {
          saveProfile(payload.user);
        }
        authMessage.textContent = "Account created. You're signed in.";
        showHome();
        loadTasks().catch(() => null);
        startPolling();
      } catch (error) {
        if (error.status === 409) {
          authMessage.textContent = "Account already exists. Please sign in.";
          setActive("signin");
        } else {
          authMessage.textContent = "Signup failed. Check the server and try again.";
        }
      }
      return;
    }

    if (!email || !password) {
      authMessage.textContent = "Enter your email and password to sign in.";
      return;
    }
    try {
      const payload = await fetchJson(`${backendBase}/auth/login`, {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      if (payload.user) {
        saveProfile(payload.user);
      }
      authMessage.textContent = "Welcome back.";
      showHome();
      loadTasks().catch(() => null);
      startPolling();
    } catch (error) {
      if (error.status === 401) {
        authMessage.textContent = "Invalid email or password.";
      } else {
        authMessage.textContent = "Sign-in failed. Check the server and try again.";
      }
    }
  });
});

signoutButton.addEventListener("click", () => {
  fetch(`${backendBase}/auth/logout`, { method: "POST", credentials: "include" })
    .catch(() => null)
    .finally(() => {
      stopPolling();
      showAuth();
    });
});

if (googleAuthButton) {
  googleAuthButton.addEventListener("click", () => {
    window.location.href = `${backendBase}/auth/google`;
  });
}

if (facebookAuthButton) {
  facebookAuthButton.addEventListener("click", () => {
    window.location.href = `${backendBase}/auth/facebook`;
  });
}

const laneMap = Array.from(lanes).reduce((acc, lane) => {
  acc[lane.dataset.lane] = lane.querySelector("ul");
  return acc;
}, {});

const updateCounts = () => {
  lanes.forEach((lane) => {
    const count = lane.querySelectorAll("li").length;
    lane.querySelector(".lane__count").textContent = count.toString();
  });
};

const loadTasks = async () => {
  try {
    const tasks = await fetchJson(`${backendBase}/api/tasks`);
    renderTasks(tasks);
  } catch (error) {
    if (error.status === 401) {
      stopPolling();
      showAuth();
    }
    throw error;
  }
};

const renderTasks = (tasks) => {
  lanes.forEach((lane) => {
    lane.querySelector("ul").innerHTML = "";
  });
  tasks.forEach((task) => {
    const list = laneMap[task.lane];
    if (list) {
      list.appendChild(buildTaskItem(task.text, task.priority, task.id));
    }
  });
  updateCounts();
};

const createTask = (payload) =>
  fetchJson(`${backendBase}/api/tasks`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

const updateTask = (taskId, payload) =>
  fetchJson(`${backendBase}/api/tasks/${taskId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

const deleteTask = (taskId) =>
  fetchJson(`${backendBase}/api/tasks/${taskId}`, {
    method: "DELETE",
  });

const replaceLane = (laneKey, items) =>
  fetchJson(`${backendBase}/api/lanes/${laneKey}/replace`, {
    method: "POST",
    body: JSON.stringify({ items }),
  });

const appendLane = (laneKey, items) =>
  fetchJson(`${backendBase}/api/lanes/${laneKey}/append`, {
    method: "POST",
    body: JSON.stringify({ items }),
  });

const setPriority = (item, priority) => {
  const badge = item.querySelector(".task__priority");
  item.dataset.priority = priority;
  badge.classList.remove("is-low", "is-medium", "is-high");
  badge.classList.add(`is-${priority}`);
  badge.textContent =
    priority === "high" ? "High" : priority === "low" ? "Low" : "Medium";
};

const startEdit = (item) => {
  const textSpan = item.querySelector(".task__text");
  if (!textSpan || item.querySelector(".task__edit")) {
    return;
  }
  const current = textSpan.textContent.trim();
  textSpan.classList.add("is-editing");
  const input = document.createElement("input");
  input.type = "text";
  input.value = current;
  input.className = "task__edit";
  const meta = item.querySelector(".task__meta");
  item.insertBefore(input, meta);
  input.focus();
  input.setSelectionRange(input.value.length, input.value.length);

  const commit = () => {
    const next = input.value.trim();
    input.remove();
    textSpan.classList.remove("is-editing");
    if (next && next !== current) {
      textSpan.textContent = next;
      updateTask(item.dataset.id, { text: next })
        .then(loadTasks)
        .catch(() => null);
      return;
    }
    textSpan.textContent = current;
  };

  input.addEventListener("blur", commit);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      commit();
    }
    if (event.key === "Escape") {
      input.value = current;
      commit();
    }
  });
};

const buildTaskItem = (text, priority, id) => {
  const item = document.createElement("li");
  let allowDrag = false;
  item.draggable = true;
  item.dataset.id = id;
  item.innerHTML = `<button class="task__drag" type="button" aria-label="Drag task">
      ::
    </button>
    <span class="task__text"></span>
    <div class="task__meta">
      <button class="task__priority" type="button"></button>
      <button class="task__delete" type="button" aria-label="Delete task">
        &times;
      </button>
    </div>`;
  item.querySelector(".task__text").textContent = text;
  setPriority(item, priority || "medium");
  item.querySelector(".task__drag").addEventListener("pointerdown", () => {
    allowDrag = true;
  });
  item.querySelector(".task__delete").addEventListener("click", () => {
    deleteTask(item.dataset.id)
      .then(loadTasks)
      .catch(() => null);
  });
  item.querySelector(".task__priority").addEventListener("click", () => {
    const next =
      item.dataset.priority === "low"
        ? "medium"
        : item.dataset.priority === "medium"
        ? "high"
        : "low";
    setPriority(item, next);
    updateTask(item.dataset.id, { priority: next })
      .then(loadTasks)
      .catch(() => null);
  });
  item.querySelector(".task__text").addEventListener("click", () => {
    startEdit(item);
  });
  item.addEventListener("dragstart", (event) => {
    if (!allowDrag) {
      event.preventDefault();
      return;
    }
    allowDrag = false;
    item.classList.add("dragging");
  });
  item.addEventListener("dragend", () => {
    item.classList.remove("dragging");
    updateCounts();
  });
  return item;
};

lanes.forEach((lane) => {
  lane.addEventListener("dragover", (event) => {
    event.preventDefault();
    lane.classList.add("is-over");
  });
  lane.addEventListener("dragleave", () => {
    lane.classList.remove("is-over");
  });
  lane.addEventListener("drop", () => {
    const dragging = document.querySelector(".lane li.dragging");
    if (dragging) {
      lane.querySelector("ul").appendChild(dragging);
      updateTask(dragging.dataset.id, { lane: lane.dataset.lane })
        .then(loadTasks)
        .catch(() => null);
    }
    lane.classList.remove("is-over");
    updateCounts();
  });
});

document.querySelectorAll("[data-action]").forEach((button) => {
  const action = button.dataset.action;
  const laneKey = button.dataset.lane;
  if (action === "export") {
    button.addEventListener("click", () => exportLane(laneKey));
  }
  if (action === "import") {
    button.addEventListener("click", () => {
      activeImportLane = laneKey;
      importInput.value = "";
      importInput.click();
    });
  }
  if (action === "open-profile") {
    button.addEventListener("click", openProfile);
  }
  if (action === "close-profile") {
    button.addEventListener("click", closeProfile);
  }
});

importInput.addEventListener("change", () => {
  const file = importInput.files && importInput.files[0];
  if (!file || !activeImportLane) {
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    try {
      pendingImportItems = JSON.parse(reader.result);
      openModal();
    } catch {
      // Ignore invalid JSON.
    }
  };
  reader.readAsText(file);
});

modalButtons.forEach((button) => {
  const action = button.dataset.action;
  if (action === "close-modal") {
    button.addEventListener("click", closeModal);
  }
  if (action === "import-replace") {
    button.addEventListener("click", () => {
      if (activeImportLane && pendingImportItems) {
        replaceLane(activeImportLane, pendingImportItems)
          .then(loadTasks)
          .catch(() => null);
      }
      closeModal();
    });
  }
  if (action === "import-append") {
    button.addEventListener("click", () => {
      if (activeImportLane && pendingImportItems) {
        appendLane(activeImportLane, pendingImportItems)
          .then(loadTasks)
          .catch(() => null);
      }
      closeModal();
    });
  }
});

document.addEventListener("keydown", (event) => {
  if (importModal.classList.contains("hidden")) {
    if (!profileModal.classList.contains("hidden") && event.key === "Escape") {
      closeProfile();
    }
    return;
  }
  if (event.key === "Escape") {
    closeModal();
  }
  if (event.key === "Enter") {
    if (replaceButton && document.activeElement !== importInput) {
      replaceButton.click();
    }
  }
});

taskForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const formData = new FormData(taskForm);
  const task = formData.get("task").toString().trim();
  const lane = formData.get("lane");
  const priority = formData.get("priority");
  if (!task || !laneMap[lane]) {
    return;
  }
  createTask({ text: task, lane, priority })
    .then(() => {
      taskForm.reset();
      return loadTasks();
    })
    .catch(() => null);
});

const exportLane = (laneKey) => {
  const list = laneMap[laneKey];
  if (!list) {
    return;
  }
  const payload = Array.from(list.querySelectorAll("li")).map((item) => ({
    text: item.querySelector(".task__text").textContent.trim(),
    priority: item.dataset.priority || "medium",
  }));
  const blob = new Blob([JSON.stringify(payload, null, 2)], {
    type: "application/json",
  });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `${laneKey}-tasks.json`;
  link.click();
  URL.revokeObjectURL(link.href);
};

const openModal = () => {
  importModal.classList.remove("hidden");
  importModal.classList.add("is-open");
  importModal.setAttribute("aria-hidden", "false");
  if (replaceButton) {
    replaceButton.focus();
  }
};

const closeModal = () => {
  importModal.classList.remove("is-open");
  importModal.classList.add("hidden");
  importModal.setAttribute("aria-hidden", "true");
  pendingImportItems = null;
  activeImportLane = null;
};

function openProfile() {
  const profile = loadProfile();
  profileNameInput.value = profile.name;
  profileEmailInput.value = profile.email;
  profileModal.classList.remove("hidden");
  profileModal.classList.add("is-open");
  profileModal.setAttribute("aria-hidden", "false");
  profileNameInput.focus();
}

function closeProfile() {
  profileModal.classList.remove("is-open");
  profileModal.classList.add("hidden");
  profileModal.setAttribute("aria-hidden", "true");
}

const saveProfile = (profile) => {
  localStorage.setItem("todo-profile", JSON.stringify(profile));
  profileName.textContent = profile.name;
  profileEmail.textContent = profile.email;
  profileAvatar.textContent = profile.name
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
};

const loadProfile = () => {
  const raw = localStorage.getItem("todo-profile");
  if (!raw) {
    return { name: "Avery Kumar", email: "avery@todo.app" };
  }
  try {
    const parsed = JSON.parse(raw);
    return {
      name: parsed.name || "Avery Kumar",
      email: parsed.email || "avery@todo.app",
    };
  } catch {
    return { name: "Avery Kumar", email: "avery@todo.app" };
  }
};

fetch(`${backendBase}/auth/me`, { credentials: "include" })
  .then((response) => (response.ok ? response.json() : null))
  .then((payload) => {
    if (!payload || !payload.authenticated) {
      showAuth();
      return;
    }
    if (payload.user) {
      saveProfile({
        name: payload.user.name || "Avery Kumar",
        email: payload.user.email || "avery@todo.app",
      });
    }
    showHome();
    loadTasks().catch(() => null);
    startPolling();
  })
  .catch(() => null);

profileForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const profile = {
    name: profileNameInput.value.trim() || "Avery Kumar",
    email: profileEmailInput.value.trim() || "avery@todo.app",
  };
  saveProfile(profile);
  closeProfile();
});
