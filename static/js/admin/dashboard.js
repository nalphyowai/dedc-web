/**
 * DEDC survey overview dashboard.
 *
 * The server owns the question-level response-rate calculation. This module
 * only renders the result, filters the already-loaded questions by section and
 * exposes the full question text in an accessible tooltip.
 */
import { api } from "./api.js";
import { escape as e, modal, toast } from "./ui.js";

const TEMPLATE_URL = "/api/admin/survey/questions/import/template";

const ICONS = {
  university:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 9l9-5 9 5-9 5-9-5z"/><path d="M7 11v5c0 1 2.2 3 5 3s5-2 5-3v-5"/><path d="M21 9v5"/></svg>',
  ministry:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 21h18M4 9h16M6 9V6l6-3 6 3v3M7 9v9M12 9v9M17 9v9"/></svg>',
  questions:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 4h16v13H9l-5 4zM9 8a3 3 0 0 1 6 0c0 2-3 2-3 4m0 2h.01"/></svg>',
  rate:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 19V5M4 19h16"/><path d="m7 15 4-4 3 2 5-6"/></svg>',
  upload:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 16V4m0 0L7 9m5-5 5 5"/><path d="M5 14v5h14v-5"/></svg>',
  reports:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 3v18h17M8 16v-5m5 5V7m5 9v-3"/></svg>',
  clipboard:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4.5V3h6v1.5M9 10h6M9 14h6M9 18h3"/></svg>',
  book:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21.5z"/><path d="M4 18.5A2.5 2.5 0 0 1 6.5 16H20M8 7h8M8 11h6"/></svg>',
  download:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v12m0 0 5-5m-5 5-5-5"/><path d="M5 19h14"/></svg>',
  support:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 4.3 1.8c-.8.8-1.8 1.2-1.8 2.7m0 2h.01"/></svg>',
  arrow:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 17 17 5M8 5h9v9"/></svg>',
  calendar:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M8 3v4m8-4v4M3 10h18"/></svg>',
  info:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/></svg>',
  chart:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 19V5M4 19h16"/><path d="M8 16v-4m4 4V8m4 8v-6"/></svg>',
};

const SIDES = {
  ministry: {
    label: "Ministry",
    organization: "ministries",
    title: "Ministry Response Rate",
    description:
      "Responses to each published Ministry question in the selected period.",
  },
  university: {
    label: "University",
    organization: "universities",
    title: "University Response Rate",
    description:
      "Responses to each published University question in the selected period.",
  },
};

let charts = {};
let tooltip = null;

const number = (value) =>
  Number(value || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });

function rateText(value) {
  if (
    value === null ||
    value === undefined ||
    value === "" ||
    Number.isNaN(Number(value))
  ) {
    return "—";
  }
  return `${Number(value).toFixed(1).replace(/\.0$/, "")}%`;
}

function periodText(period) {
  return period?.label || "No published period";
}

function setHeading() {
  document.querySelector(".page-heading h1").textContent =
    "DEDC Survey Dashboard";
  document.querySelector("#page-description").textContent =
    "Survey Data Overview and Analytics";
}

function showError(error) {
  setHeading();
  document.querySelector("#page-actions").innerHTML = "";
  document.querySelector("#content").innerHTML = `
    <div class="db-dashboard">
      <div class="notice error" role="alert">${e(
        error?.message || "The dashboard could not be loaded.",
      )}</div>
      <div><button class="button" id="db-retry" type="button">Try again</button></div>
    </div>`;
  document.querySelector("#db-retry").onclick = () => loadDashboardPage();
}

function periodOptions(data) {
  if (!data.periods.length) {
    return '<option value="">No published survey periods</option>';
  }
  return data.periods
    .map(
      (period) =>
        `<option value="${period.year_id}" ${
          period.year_id === data.selected_year_id ? "selected" : ""
        }>${e(periodText(period))}</option>`,
    )
    .join("");
}

function renderActions(data) {
  const username = document.body.dataset.username || "Administrator";
  document.querySelector("#page-actions").innerHTML = `
    <div class="db-head-tools">
      <span class="db-signed-in">
        <span class="db-signed-in__dot" aria-hidden="true"></span>
        Signed in as <strong>${e(username)}</strong>
      </span>
      <label class="db-period-filter">
        <span>Survey period</span>
        <select id="db-period-select" ${
          data.periods.length ? "" : "disabled"
        } aria-label="Survey period">${periodOptions(data)}</select>
      </label>
    </div>`;

  const select = document.querySelector("#db-period-select");
  if (select && data.periods.length) {
    select.addEventListener("change", () => loadPeriod(select.value));
  }
}

function metricCard({ tone, icon, label, value, hint, href, action }) {
  const accessibleName = `${label}: ${value}. ${hint}. ${action}`;
  return `<a class="db-metric db-metric--${tone}" href="${href}" aria-label="${e(
    accessibleName,
  )}">
    <span class="db-metric__icon" aria-hidden="true">${icon}</span>
    <span class="db-metric__body">
      <span class="db-metric__label">${e(label)}</span>
      <strong class="db-metric__value">${e(value)}</strong>
      <span class="db-metric__hint">${e(hint)}</span>
    </span>
    <span class="db-metric__arrow" aria-hidden="true">${ICONS.arrow}</span>
  </a>`;
}

function summaryMarkup(data) {
  const summary = data.summary;
  const responseHint = summary.selected_expected
    ? `${number(summary.selected_answered)} of ${number(
        summary.selected_expected,
      )} eligible question responses`
    : "No eligible answers in this period";
  return `<section class="db-summary" aria-label="Survey summary">
    ${metricCard({
      tone: "universities",
      icon: ICONS.university,
      label: "Universities",
      value: number(summary.universities),
      hint: "Registered institutions",
      href: "/dashboard/departments",
      action: "Open the university directory.",
    })}
    ${metricCard({
      tone: "ministries",
      icon: ICONS.ministry,
      label: "Ministries",
      value: number(summary.ministries),
      hint: "Registered ministries",
      href: "/dashboard/ministries",
      action: "Open the ministry directory.",
    })}
    ${metricCard({
      tone: "questions",
      icon: ICONS.questions,
      label: "Total Questions",
      value: number(summary.total_questions),
      hint: `${number(summary.university_questions)} university · ${number(
        summary.ministry_questions,
      )} ministry`,
      href: "/dashboard/forms",
      action: "Open survey management.",
    })}
    ${metricCard({
      tone: "response",
      icon: ICONS.rate,
      label: "Overall Response Rate",
      value: rateText(summary.overall_response_rate),
      hint: responseHint,
      href: "/dashboard/reports",
      action: "Open reports.",
    })}
  </section>`;
}

function emptyPanel(title, copy) {
  return `<div class="db-empty">
    <span class="db-empty__icon" aria-hidden="true">${ICONS.chart}</span>
    <strong>${e(title)}</strong>
    <p>${e(copy)}</p>
  </div>`;
}

function chartMarkup(questions, graph) {
  if (!graph.eligible_organizations) {
    return emptyPanel(
      "No eligible organizations",
      "Register organizations of this type before response rates can be calculated.",
    );
  }
  if (!questions.length) {
    return emptyPanel(
      "No questions in this view",
      "Publish questions for this survey period or choose another section.",
    );
  }

  const bars = questions
    .map((question, index) => {
      const value = question.rate === null ? 0 : Number(question.rate);
      const fullQuestion = question.text || "Untitled question";
      const label = `Q${index + 1}`;
      const rate = rateText(question.rate);
      const aria = `${rate} ${label}: ${fullQuestion} Response rate ${rate}. ${number(
        question.answered,
      )} of ${number(
        question.eligible,
      )} eligible organizations answered. Section: ${question.section_title}`;
      return `<button type="button" class="db-bar" style="--rate:${value}"
        data-question="${e(fullQuestion)}"
        data-section="${e(question.section_title)}"
        data-answered="${question.answered}"
        data-eligible="${question.eligible}"
        data-rate="${question.rate === null ? "" : question.rate}"
        aria-label="${e(aria)}">
        <span class="db-bar__track">
          <span class="db-bar__value" aria-hidden="true">${rateText(
            question.rate,
          )}</span>
          <span class="db-bar__fill" aria-hidden="true"></span>
        </span>
        <span class="db-bar__label" aria-hidden="true">${label}</span>
      </button>`;
    })
    .join("");

  return `<div class="db-chart" role="group" aria-label="Question response rates">
    <div class="db-chart__axis" aria-hidden="true">
      <span>100%</span><span>75%</span><span>50%</span><span>25%</span><span>0%</span>
    </div>
    <div class="db-chart__viewport" tabindex="0" role="region" aria-label="Scrollable question chart">
      <div class="db-chart__plot" style="--bars:${questions.length}">
        <div class="db-chart__grid" aria-hidden="true">
          <span></span><span></span><span></span><span></span><span></span>
        </div>
        <div class="db-bars">${bars}</div>
      </div>
    </div>
  </div>`;
}

function chartCard(side, graph, period) {
  const meta = SIDES[side];
  const sectionOptions = [
    `<option value="all">All Sections (${graph.sections.length})</option>`,
    ...graph.sections.map(
      (section) =>
        `<option value="${e(section.key)}">${e(section.title)}</option>`,
    ),
  ].join("");

  return `<article class="db-chart-card db-chart-card--${side}" data-chart-card="${side}">
    <header class="db-chart-card__head">
      <div class="db-chart-card__intro">
        <span class="db-eyebrow"><span class="db-eyebrow__dot" aria-hidden="true"></span>${meta.label}</span>
        <h2>${meta.title}</h2>
        <p>${meta.description}</p>
      </div>
      <div class="db-chart-card__tools">
        <span class="db-rate-chip"><span>View rate</span><strong data-chart-rate="${side}">${rateText(
          graph.overall_rate,
        )}</strong></span>
        <label class="db-section-filter">
          <span>Section</span>
          <select data-section-filter="${side}" aria-label="${
            meta.title
          } section filter">${sectionOptions}</select>
        </label>
      </div>
    </header>
    <div class="db-chart-card__meta">
      <span><strong data-chart-count="${side}">${number(
        graph.question_count,
      )}</strong> questions</span>
      <span><strong data-chart-answered="${side}">${number(
        graph.answered_total,
      )}</strong> of <strong data-chart-expected="${side}">${number(
        graph.expected_total,
      )}</strong> eligible answers</span>
      <span><strong>${number(
        graph.eligible_organizations,
      )}</strong> eligible ${meta.organization}</span>
    </div>
    <div class="db-chart-card__body" data-chart-body="${side}">${chartMarkup(
      graph.questions,
      graph,
    )}</div>
    <footer class="db-chart-card__foot">
      <span class="db-chart-hint">${ICONS.info} Hover or focus a bar for the full question and counts.</span>
      <span class="db-period-chip">${ICONS.calendar}${e(
        periodText(period),
      )}</span>
    </footer>
  </article>`;
}

function quickLinkCard({
  tone,
  icon,
  title,
  copy,
  href,
  help,
  download = false,
}) {
  const inner = `<span class="db-quick-card__icon" aria-hidden="true">${icon}</span>
    <span class="db-quick-card__body"><strong>${e(
      title,
    )}</strong><small>${e(copy)}</small></span>
    <span class="db-quick-card__arrow" aria-hidden="true">${ICONS.arrow}</span>`;
  if (help) {
    return `<button type="button" class="db-quick-card db-quick-card--${tone}" data-help="${help}" aria-haspopup="dialog">${inner}</button>`;
  }
  return `<a class="db-quick-card db-quick-card--${tone}" href="${href}"${
    download ? " download" : ""
  }>${inner}</a>`;
}

function quickLinksMarkup() {
  return `<section class="db-quick" aria-labelledby="db-quick-title">
    <div class="db-section-title">
      <div>
        <span class="db-eyebrow">Shortcuts</span>
        <h2 id="db-quick-title">Quick Links</h2>
        <p>Everyday survey administration tasks.</p>
      </div>
    </div>
    <div class="db-quick-grid">
      ${quickLinkCard({
        tone: "blue",
        icon: ICONS.upload,
        title: "Excel Import",
        copy: "Upload a question workbook",
        href: "/dashboard/forms?import=1",
      })}
      ${quickLinkCard({
        tone: "green",
        icon: ICONS.reports,
        title: "View Reports",
        copy: "Review survey activity",
        href: "/dashboard/reports",
      })}
      ${quickLinkCard({
        tone: "purple",
        icon: ICONS.clipboard,
        title: "Manage Survey",
        copy: "Open survey periods",
        href: "/dashboard/forms",
      })}
      ${quickLinkCard({
        tone: "amber",
        icon: ICONS.book,
        title: "User Guide",
        copy: "How the workspace fits together",
        help: "guide",
      })}
      ${quickLinkCard({
        tone: "teal",
        icon: ICONS.download,
        title: "Download Template",
        copy: "Get the Excel import layout",
        href: TEMPLATE_URL,
        download: true,
      })}
      ${quickLinkCard({
        tone: "rose",
        icon: ICONS.support,
        title: "Get Support",
        copy: "Prepare an issue for your administrator",
        help: "support",
      })}
    </div>
  </section>`;
}

function renderDashboard(data) {
  charts = { ministry: data.ministry, university: data.university };
  setHeading();
  renderActions(data);
  document.querySelector("#content").innerHTML = `<div class="db-dashboard">
    ${summaryMarkup(data)}
    <div class="db-chart-stack">
      ${chartCard("ministry", data.ministry, data.selected_period)}
      ${chartCard("university", data.university, data.selected_period)}
    </div>
    ${quickLinksMarkup()}
  </div>`;

  document.querySelectorAll("[data-section-filter]").forEach((select) => {
    select.addEventListener("change", () =>
      filterChart(select.dataset.sectionFilter, select.value),
    );
  });
  document.querySelectorAll("[data-help]").forEach((button) => {
    button.addEventListener("click", () => openHelp(button.dataset.help));
  });
  hideTooltip();
}

function filterChart(side, sectionKey) {
  const graph = charts[side];
  if (!graph) return;
  const questions =
    sectionKey === "all"
      ? graph.questions
      : graph.questions.filter(
          (question) => question.section_key === sectionKey,
        );
  const answered = questions.reduce(
    (total, question) => total + question.answered,
    0,
  );
  const expected = questions.reduce(
    (total, question) => total + question.eligible,
    0,
  );
  const rate = expected
    ? Math.round((answered * 1000) / expected) / 10
    : null;

  document.querySelector(`[data-chart-body="${side}"]`).innerHTML =
    chartMarkup(questions, graph);
  document.querySelector(`[data-chart-rate="${side}"]`).textContent =
    rateText(rate);
  document.querySelector(`[data-chart-count="${side}"]`).textContent =
    number(questions.length);
  document.querySelector(`[data-chart-answered="${side}"]`).textContent =
    number(answered);
  document.querySelector(`[data-chart-expected="${side}"]`).textContent =
    number(expected);
  hideTooltip();
}

async function loadPeriod(yearId) {
  const content = document.querySelector("#content");
  const select = document.querySelector("#db-period-select");
  if (select) select.disabled = true;
  content.setAttribute("aria-busy", "true");
  try {
    const query = yearId ? `?year_id=${encodeURIComponent(yearId)}` : "";
    const data = await api(`/dashboard${query}`);
    renderDashboard(data);
    document.querySelector("#db-period-select")?.focus();
  } catch (error) {
    toast(error.message);
    if (select) select.disabled = false;
  } finally {
    content.removeAttribute("aria-busy");
  }
}

export async function loadDashboardPage() {
  const content = document.querySelector("#content");
  setHeading();
  content.setAttribute("aria-busy", "true");
  try {
    const data = await api("/dashboard");
    renderDashboard(data);
  } catch (error) {
    showError(error);
  } finally {
    content.removeAttribute("aria-busy");
  }
}

function openHelp(kind) {
  if (kind === "guide") {
    modal(
      "User Guide",
      `<div class="db-help">
        <p class="db-help__lead">This dashboard uses the live DEDC survey database. Choose a period to compare the Ministry and University question response rates for that published survey period.</p>
        <ol class="db-help__steps">
          <li><strong>Pick a survey period.</strong><span>The period filter near the page title updates the overall response rate and both charts. Organization counts stay constant.</span></li>
          <li><strong>Filter each chart.</strong><span>Use the section dropdown inside a chart to inspect one question title at a time. Hover or focus a bar for the full question and counts.</span></li>
          <li><strong>Import or manage questions.</strong><span>Open Excel Import to upload a workbook, or Manage Survey to create a period and publish its questions.</span></li>
          <li><strong>Review reports.</strong><span>Use Reports for organization rosters, submitted answers and detailed question response rates.</span></li>
        </ol>
        <div class="db-help__actions">
          <a class="button primary" href="/dashboard/forms?import=1">Open Excel Import</a>
          <a class="button" href="/dashboard/reports">Open Reports</a>
        </div>
      </div>`,
    );
    return;
  }
  modal(
    "Get Support",
    `<div class="db-help">
      <p class="db-help__lead">Support is provided by your DEDC system administrator and the University of Computer Studies Taungoo team.</p>
      <div class="db-help__note">
        <strong>Before you ask for help, collect:</strong>
        <ul>
          <li>The survey period and the Ministry or University section involved.</li>
          <li>The Excel file name, row number or error message for import problems.</li>
          <li>The organization name if a response or report looks incorrect.</li>
        </ul>
      </div>
      <p class="db-help__lead">Send these details to your DEDC administrator through your usual support channel. No support details are stored by this dialog.</p>
      <div class="db-help__actions">
        <a class="button" href="/dashboard/settings">Open Settings</a>
      </div>
    </div>`,
  );
}

function tooltipNode() {
  if (tooltip) return tooltip;
  tooltip = document.createElement("div");
  tooltip.className = "db-tooltip";
  tooltip.hidden = true;
  document.body.append(tooltip);
  return tooltip;
}

function hideTooltip() {
  if (tooltip) tooltip.hidden = true;
}

function showTooltip(bar) {
  const node = tooltipNode();
  const question = bar.dataset.question || "Untitled question";
  const section = bar.dataset.section || "Other questions";
  const answered = bar.dataset.answered;
  const eligible = bar.dataset.eligible;
  node.innerHTML = `<span class="db-tooltip__section">${e(
    section,
  )}</span><strong>${e(question)}</strong>
    <dl>
      <div><dt>Answered</dt><dd>${number(answered)}</dd></div>
      <div><dt>Eligible</dt><dd>${number(eligible)}</dd></div>
      <div><dt>Rate</dt><dd>${rateText(bar.dataset.rate)}</dd></div>
    </dl>`;
  node.hidden = false;

  const barRect = bar.getBoundingClientRect();
  const tipRect = node.getBoundingClientRect();
  let left = barRect.left + barRect.width / 2 - tipRect.width / 2;
  left = Math.max(12, Math.min(left, window.innerWidth - tipRect.width - 12));
  let top = barRect.top - tipRect.height - 12;
  if (top < 12) top = barRect.bottom + 12;
  top = Math.min(top, window.innerHeight - tipRect.height - 12);
  node.style.left = `${left}px`;
  node.style.top = `${top}px`;
}

document.addEventListener("pointerover", (event) => {
  const bar = event.target.closest?.(".db-bar");
  if (bar) showTooltip(bar);
});
document.addEventListener("pointerout", (event) => {
  const bar = event.target.closest?.(".db-bar");
  if (bar && !bar.contains(event.relatedTarget)) hideTooltip();
});
document.addEventListener("focusin", (event) => {
  const bar = event.target.closest?.(".db-bar");
  if (bar) showTooltip(bar);
});
document.addEventListener("focusout", (event) => {
  if (event.target.closest?.(".db-bar")) hideTooltip();
});
window.addEventListener("scroll", hideTooltip, true);
window.addEventListener("resize", hideTooltip);
