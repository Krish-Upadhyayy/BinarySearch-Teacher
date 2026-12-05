const PRACTICE_ARRAY = [3, 8, 12, 17, 23, 31, 38, 42, 56];

const SOLUTION_ITERATION_META = [
  { key: "Iteration 1", low: 0, high: 8, mid: 4 },
  { key: "Iteration 2", low: 5, high: 8, mid: 6 },
  { key: "Iteration 3", low: 5, high: 5, mid: 5 },
];

const state = {
  runId: null,
  run: null,
  busy: false,
  practiceArray: PRACTICE_ARRAY,
};

const coverPageEl = document.getElementById("cover-page");
const startPracticeBtnEl = document.getElementById("start-practice-btn");
const practiceWorkspaceEl = document.getElementById("practice-workspace");
const themeToggleBtnEl = document.getElementById("theme-toggle-btn");
const arrayStripEl = document.getElementById("array-strip");
const targetValueEl = document.getElementById("target-value");
const turnChipEl = document.getElementById("turn-chip");
const hintChipEl = document.getElementById("hint-chip");
const clarifyChipEl = document.getElementById("clarify-chip");
const fallbackBadgeEl = document.getElementById("fallback-badge");
const runStatusPillEl = document.getElementById("run-status-pill");
const errorBannerEl = document.getElementById("error-banner");
const messagesListEl = document.getElementById("messages-list");
const summaryCardEl = document.getElementById("summary-card");
const understandingBadgeEl = document.getElementById("understanding-badge");
const understandingExplanationEl = document.getElementById("understanding-explanation");
const nextStepTextEl = document.getElementById("next-step-text");
const turnFormEl = document.getElementById("turn-form");
const composerStatusEl = document.getElementById("composer-status");
const learnerInputEl = document.getElementById("learner-input");
const sendBtnEl = document.getElementById("send-btn");
const showSolutionBtnEl = document.getElementById("show-solution-btn");
const newRunBtnEl = document.getElementById("new-run-btn");
const summaryNewRunBtnEl = document.getElementById("summary-new-run-btn");

function initTheme() {
  const saved = localStorage.getItem("bs_socratic_theme");
  const theme = saved === "dark" ? "dark" : "light";
  applyTheme(theme);
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("bs_socratic_theme", theme);
  themeToggleBtnEl.textContent = theme === "dark" ? "Light Mode" : "Dark Mode";
}

function toggleTheme() {
  const current = document.documentElement.getAttribute("data-theme") || "light";
  applyTheme(current === "dark" ? "light" : "dark");
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatMessage(text) {
  let safe = escapeHtml(text);
  safe = safe.replace(/`([^`]+)`/g, "<code>$1</code>");
  safe = safe.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  safe = safe.replace(/\n/g, "<br>");
  return safe;
}

function formatTime(isoStr) {
  if (!isoStr) return "";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function showError(msg) {
  if (!msg) {
    errorBannerEl.textContent = "";
    errorBannerEl.classList.add("hidden");
    return;
  }
  errorBannerEl.textContent = msg;
  errorBannerEl.classList.remove("hidden");
}

function renderRangeStrip(low, high, mid) {
  const cells = state.practiceArray.map((val, idx) => {
    const inRange = idx >= low && idx <= high;
    const classes = ["range-cell"];
    const tags = [];
    if (!inRange) classes.push("is-discarded");
    if (idx === low) {
      classes.push("is-low");
      tags.push("low");
    }
    if (idx === high) {
      classes.push("is-high");
      tags.push("high");
    }
    if (idx === mid) {
      classes.push("is-mid");
      tags.push("mid");
    }
    const tagHtml = tags.length
      ? `<span class="range-cell-tag">${tags.map((t) => `<span>${escapeHtml(t)}</span>`).join("")}</span>`
      : "";
    return `
      <div class="${classes.join(" ")}">
        <span class="range-cell-val">${escapeHtml(val)}</span>
        <span class="range-cell-idx">idx ${idx}</span>
        ${tagHtml}
      </div>
    `;
  });
  return `<div class="range-strip" aria-label="Search range low=${low}, high=${high}, mid=${mid}">${cells.join("")}</div>`;
}

function renderSolutionSheet(content) {
  const blocks = content
    .split(/\n\n+/)
    .map((b) => b.trim())
    .filter(Boolean);

  let leadHtml = "";
  let introHtml = "";
  const stepCards = [];
  let hasFinal = false;

  blocks.forEach((block) => {
    let working = block;
    const turn3Prefix = "That was your 3rd and final turn for this run.";
    if (working.startsWith(turn3Prefix)) {
      leadHtml = `<p class="solution-lead">${escapeHtml(turn3Prefix)}</p>`;
      working = working.slice(turn3Prefix.length).trim();
    }

    const iterMatch = working.match(/^\*\*(Iteration\s+\d+):\*\*\s*([\s\S]+)$/);
    const finalMatch = working.match(/^\*\*(Final Result):\*\*\s*([\s\S]+)$/);

    if (iterMatch) {
      const title = iterMatch[1];
      const meta = SOLUTION_ITERATION_META.find((m) => m.key === title);
      const stripHtml = meta ? renderRangeStrip(meta.low, meta.high, meta.mid) : "";
      const pointerLabel = meta ? `low = ${meta.low} | high = ${meta.high} | mid = ${meta.mid}` : "";
      stepCards.push(`
        <div class="solution-step-card">
          <div class="solution-step-header">
            <span class="solution-step-title">${escapeHtml(title)}</span>
            <span class="solution-step-pointers">${escapeHtml(pointerLabel)}</span>
          </div>
          ${stripHtml}
          <div class="solution-step-body">${formatMessage(iterMatch[2])}</div>
        </div>
      `);
    } else if (finalMatch) {
      hasFinal = true;
    } else if (working) {
      introHtml += `<div class="solution-intro">${formatMessage(working)}</div>`;
    }
  });

  if (stepCards.length === 0 && !hasFinal) {
    return formatMessage(content);
  }

  const finalSummaryHtml = `
    <div class="solution-final-box">
      <div class="solution-final-title">Final Summary</div>
      <div class="summary-grid">
        <div class="summary-grid-item">
          <span class="summary-grid-label">Target</span>
          <span class="summary-grid-value">31</span>
        </div>
        <div class="summary-grid-item">
          <span class="summary-grid-label">Found at Index</span>
          <span class="summary-grid-value">5</span>
        </div>
        <div class="summary-grid-item">
          <span class="summary-grid-label">Mid Sequence</span>
          <span class="summary-grid-value">4, 6, 5</span>
        </div>
        <div class="summary-grid-item">
          <span class="summary-grid-label">Inspected</span>
          <span class="summary-grid-value">3 middle elements</span>
        </div>
      </div>
    </div>
  `;

  return `
    <div class="solution-sheet">
      ${leadHtml}
      ${introHtml}
      <div class="solution-steps">${stepCards.join("")}</div>
      ${finalSummaryHtml}
    </div>
  `;
}

function renderArray(arr, target) {
  state.practiceArray = arr;
  targetValueEl.textContent = String(target);
  arrayStripEl.innerHTML = "";
  arr.forEach((val, idx) => {
    const cell = document.createElement("div");
    cell.className = "array-cell";
    cell.innerHTML = `<span class="cell-value">${escapeHtml(val)}</span><span class="cell-index">idx ${idx}</span>`;
    arrayStripEl.appendChild(cell);
  });
}

function renderMessages(messages) {
  messagesListEl.innerHTML = "";
  let hintCounter = 0;

  messages.forEach((msg) => {
    const row = document.createElement("div");
    row.className = `message-row ${msg.role}`;

    const bubble = document.createElement("div");
    const isSolution = msg.message_type === "solution";
    bubble.className = `message-bubble ${msg.role}${isSolution ? " is-solution" : ""}`;

    let roleBadge = "Tutor";
    if (msg.role === "learner") {
      roleBadge = `Turn ${msg.turn_number}/3`;
    } else if (msg.message_type === "clarification") {
      roleBadge = "Clarification";
    } else if (msg.message_type === "hint") {
      hintCounter += 1;
      roleBadge = `Hint ${hintCounter}/2`;
    } else if (msg.message_type === "redirect") {
      roleBadge = "Redirect";
    } else if (msg.message_type === "solution") {
      roleBadge = "Worked Solution";
    } else if (msg.message_type === "evaluation") {
      roleBadge = "Evaluation";
    }

    const fallbackTag = msg.is_fallback ? " (Fallback)" : "";
    const timeStr = formatTime(msg.created_at);
    const bodyHtml = isSolution ? renderSolutionSheet(msg.content) : formatMessage(msg.content);

    bubble.innerHTML = `
      <div class="message-meta">
        <span class="role-badge">${escapeHtml(roleBadge + fallbackTag)}</span>
        ${timeStr ? `<span class="msg-time">${escapeHtml(timeStr)}</span>` : ""}
      </div>
      <div class="message-body">${bodyHtml}</div>
    `;
    row.appendChild(bubble);
    messagesListEl.appendChild(row);
  });

  messagesListEl.scrollTo({ top: messagesListEl.scrollHeight, behavior: "smooth" });
}

function renderRunState(run) {
  state.run = run;
  if (!run) {
    sendBtnEl.disabled = state.busy;
    showSolutionBtnEl.disabled = state.busy;
    learnerInputEl.disabled = state.busy;
    sendBtnEl.textContent = state.busy ? "Sending..." : "Send";
    return;
  }

  const maxHints = run.clarification_used > 0 ? 1 : run.max_hints;
  turnChipEl.textContent = `Turns: ${run.turn_count} / ${run.max_turns}`;
  hintChipEl.textContent =
    run.clarification_used > 0
      ? `Hints: ${run.hint_count} / 1 (capped after clarification)`
      : `Hints: ${run.hint_count} / ${maxHints}`;
  clarifyChipEl.textContent = `Clarification: ${run.clarification_used} / ${run.max_clarifications}`;

  if (run.is_fallback) {
    fallbackBadgeEl.classList.remove("hidden");
  } else {
    fallbackBadgeEl.classList.add("hidden");
  }

  const completed = run.status === "completed" || run.turn_count >= run.max_turns;
  runStatusPillEl.textContent = completed ? "Completed" : "Active";
  runStatusPillEl.className = `status-pill ${completed ? "completed" : "active"}`;

  composerStatusEl.textContent = completed
    ? "Run completed (3/3 max turns)"
    : `Turn ${run.turn_count + 1} of ${run.max_turns}`;

  learnerInputEl.disabled = completed || state.busy;
  learnerInputEl.placeholder = completed
    ? "This run is completed. Click 'Start New Run' to begin a fresh attempt."
    : "Explain your Binary Search steps (initial low/high, mid calculation, comparisons, updates, final index, and middle elements inspected)...";

  sendBtnEl.disabled = completed || state.busy;
  sendBtnEl.textContent = state.busy ? "Sending..." : "Send";
  showSolutionBtnEl.disabled = completed || state.busy;

  if (completed && run.understanding_label) {
    summaryCardEl.classList.remove("hidden");
    understandingBadgeEl.textContent = run.understanding_label;
    const cls =
      run.understanding_label === "Demonstrated Understanding"
        ? "demonstrated"
        : run.understanding_label === "Developing"
        ? "developing"
        : "getting-started";
    understandingBadgeEl.className = `understanding-badge ${cls}`;
    understandingExplanationEl.textContent = run.understanding_explanation || "";
    nextStepTextEl.innerHTML = formatMessage(run.next_step || "");
  } else {
    summaryCardEl.classList.add("hidden");
  }
}

async function startNewRun() {
  if (state.busy) return;
  state.busy = true;
  showError("");
  renderRunState(state.run);

  try {
    const res = await fetch("/api/runs", { method: "POST" });
    if (!res.ok) {
      throw new Error("Failed to start a new run. Please try again.");
    }
    const data = await res.json();
    state.runId = data.run.id;
    sessionStorage.setItem("bs_socratic_run_id", state.runId);
    renderArray(data.practice_array, data.practice_target);
    renderMessages(data.messages);
    renderRunState(data.run);
    learnerInputEl.value = "";
    learnerInputEl.focus();
  } catch (err) {
    showError(err.message || "Unable to connect to the server.");
  } finally {
    state.busy = false;
    renderRunState(state.run);
  }
}

async function loadExistingOrNewRun() {
  const savedId = sessionStorage.getItem("bs_socratic_run_id");
  if (savedId) {
    try {
      const res = await fetch(`/api/runs/${encodeURIComponent(savedId)}`);
      if (res.ok) {
        const data = await res.json();
        state.runId = data.run.id;
        renderArray(data.practice_array, data.practice_target);
        renderMessages(data.messages);
        renderRunState(data.run);
        return;
      }
    } catch (_err) {
      // Fall through to startNewRun
    }
  }
  await startNewRun();
}

async function submitTurn(message, action = "message") {
  if (state.busy) return;
  if (!state.runId) {
    await startNewRun();
    if (!state.runId) return;
  }
  if (state.run && (state.run.status === "completed" || state.run.turn_count >= state.run.max_turns)) {
    return;
  }

  state.busy = true;
  showError("");
  renderRunState(state.run);

  // Optimistic instant UI feedback: show learner message + typing indicator right away
  let learnerRow = null;
  if (action === "message") {
    const turnNum = state.run ? state.run.turn_count + 1 : 1;
    learnerRow = document.createElement("div");
    learnerRow.className = "message-row learner";
    learnerRow.innerHTML = `
      <div class="message-bubble learner">
        <div class="message-meta"><span class="role-badge">Turn ${turnNum}/3</span></div>
        <div class="message-body">${formatMessage(message.trim() || "[Empty message]")}</div>
      </div>
    `;
    messagesListEl.appendChild(learnerRow);
  }
  const typingRow = document.createElement("div");
  typingRow.className = "message-row tutor";
  typingRow.innerHTML = `
    <div class="message-bubble tutor typing-bubble">
      <div class="message-meta"><span class="role-badge">Tutor</span></div>
      <div class="message-body">Reviewing your trace...</div>
    </div>
  `;
  messagesListEl.appendChild(typingRow);
  messagesListEl.scrollTo({ top: messagesListEl.scrollHeight, behavior: "smooth" });

  try {
    const res = await fetch(`/api/runs/${encodeURIComponent(state.runId)}/turn`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, action }),
    });
    if (!res.ok) {
      typingRow.remove();
      if (learnerRow) learnerRow.remove();
      const err = await res.json().catch(() => ({ detail: "Request failed" }));
      showError(err.detail || "Unable to submit turn.");
      return;
    }
    const data = await res.json();
    learnerInputEl.value = "";
    renderMessages(data.messages);
    renderRunState(data.run);
  } catch (_err) {
    typingRow.remove();
    if (learnerRow) learnerRow.remove();
    showError("Network error while sending your message. Please try again.");
  } finally {
    state.busy = false;
    renderRunState(state.run);
    if (state.run && state.run.status === "active") {
      learnerInputEl.focus();
    }
  }
}

function enterPracticeWorkspace() {
  if (coverPageEl) {
    coverPageEl.classList.add("hidden");
    coverPageEl.style.display = "none";
  }
  if (practiceWorkspaceEl) {
    practiceWorkspaceEl.classList.remove("hidden");
    practiceWorkspaceEl.style.display = "";
  }
  if (learnerInputEl) {
    learnerInputEl.focus();
  }
}

startPracticeBtnEl.addEventListener("click", async () => {
  enterPracticeWorkspace();
  if (!state.runId) {
    await loadExistingOrNewRun();
  }
});

themeToggleBtnEl.addEventListener("click", toggleTheme);

turnFormEl.addEventListener("submit", (e) => {
  e.preventDefault();
  submitTurn(learnerInputEl.value, "message");
});

learnerInputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    submitTurn(learnerInputEl.value, "message");
  }
});

showSolutionBtnEl.addEventListener("click", () => {
  submitTurn("Show me the answer", "show_solution");
});

newRunBtnEl.addEventListener("click", () => {
  enterPracticeWorkspace();
  startNewRun();
});

summaryNewRunBtnEl.addEventListener("click", () => {
  startNewRun();
});

initTheme();
loadExistingOrNewRun();
