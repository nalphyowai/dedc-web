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
    label: "ဝန်ကြီးဌာန",
    organization: "ဝန်ကြီးဌာနများ",
    title: "ဝန်ကြီးဌာန ဖြေဆိုနှုန်း",
    description:
      "ထုတ်ဝေထားသော ဝန်ကြီးဌာန စစ်တမ်းမေးခွန်းတစ်ခုချင်းစီ၏ ဖြေဆိုနှုန်း။",
  },
  university: {
    label: "တက္ကသိုလ်",
    organization: "တက္ကသိုလ်များ",
    title: "တက္ကသိုလ် ဖြေဆိုနှုန်း",
    description:
      "ထုတ်ဝေထားသော တက္ကသိုလ် စစ်တမ်းမေးခွန်းတစ်ခုချင်းစီ၏ ဖြေဆိုနှုန်း။",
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
  return period?.label || "ထုတ်ဝေထားသော စစ်တမ်းကာလ မရှိပါ";
}

function setHeading() {
  const heading = document.querySelector(".page-heading");
  if (heading) heading.style.display = "none";
}

function showError(error) {
  setHeading();
  document.querySelector("#page-actions").innerHTML = "";
  document.querySelector("#content").innerHTML = `
    <div class="db-dashboard">
      <div class="notice error" role="alert">${e(
        error?.message || "ထိန်းချုပ်မှုမျက်နှာပြင်ကို ဖွင့်မရပါ။",
      )}</div>
      <div><button class="button" id="db-retry" type="button">ထပ်စမ်းကြည့်ရန်</button></div>
    </div>`;
  document.querySelector("#db-retry").onclick = () => loadDashboardPage();
}

function renderActions() {
  document.querySelector("#page-actions").innerHTML = "";
}

function metricCard({ tone, icon, label, value, hint, href, action }) {
  const accessibleName = `${label}: ${value}။ ${hint}။ ${action}`;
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
    ? `ဖြေဆိုနိုင်သော မေးခွန်းအဖြေ ${number(
        summary.selected_expected,
      )} ခုအနက် ${number(summary.selected_answered)} ခု ဖြေဆိုထားသည်`
    : "ဤကာလတွင် ဖြေဆိုနိုင်သော အဖြေ မရှိပါ";
  return `<section class="db-summary" aria-label="စစ်တမ်း အကျဉ်းချုပ်">
    ${metricCard({
      tone: "universities",
      icon: ICONS.university,
      label: "တက္ကသိုလ်များ",
      value: number(summary.universities),
      hint: "မှတ်ပုံတင်ထားသော တက္ကသိုလ်များ",
      href: "/dashboard/departments",
      action: "တက္ကသိုလ် စာရင်းကို ဖွင့်ရန်။",
    })}
    ${metricCard({
      tone: "ministries",
      icon: ICONS.ministry,
      label: "ဝန်ကြီးဌာနများ",
      value: number(summary.ministries),
      hint: "မှတ်ပုံတင်ထားသော ဝန်ကြီးဌာနများ",
      href: "/dashboard/ministries",
      action: "ဝန်ကြီးဌာန စာရင်းကို ဖွင့်ရန်။",
    })}
    ${metricCard({
      tone: "questions",
      icon: ICONS.questions,
      label: "မေးခွန်း စုစုပေါင်း",
      value: number(summary.total_questions),
      hint: `တက္ကသိုလ် ${number(summary.university_questions)} ခု · ဝန်ကြီးဌာန ${number(
        summary.ministry_questions,
      )} ခု`,
      href: "/dashboard/forms",
      action: "စစ်တမ်း စီမံခန့်ခွဲမှုကို ဖွင့်ရန်။",
    })}
    ${metricCard({
      tone: "response",
      icon: ICONS.rate,
      label: "ခြုံငုံ ဖြေဆိုနှုန်း",
      value: rateText(summary.overall_response_rate),
      hint: responseHint,
      href: "/dashboard/reports",
      action: "အစီရင်ခံစာများကို ဖွင့်ရန်။",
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

function chartMarkup(graph) {
  const years = graph.years || [];
  if (!graph.eligible_organizations) {
    return emptyPanel(
      "ဖြေဆိုနိုင်သော အဖွဲ့အစည်း မရှိပါ",
      "ဖြေဆိုနှုန်း တွက်ချက်နိုင်ရန် ဤအမျိုးအစားအတွက် အဖွဲ့အစည်းများကို ဦးစွာ မှတ်ပုံတင်ပါ။",
    );
  }
  if (!years.length) {
    return emptyPanel(
      "ထုတ်ဝေထားသော စစ်တမ်း မရှိပါ",
      "ဤအမျိုးအစားအတွက် စစ်တမ်းကာလကို ထုတ်ဝေပြီး မေးခွန်းများ ထည့်သွင်းပါ။",
    );
  }

  const bars = years
    .map((year) => {
      const value = year.overall_rate === null ? 0 : Number(year.overall_rate);
      const label = year.label || "မသိ ကာလ";
      const rate = rateText(year.overall_rate);
      const aria = `${label}။ ဖြေဆိုနှုန်း ${rate}။ ဖြေဆိုနိုင်သော အဖြေ ${number(
        year.expected_total,
      )} ခုအနက် ${number(year.answered_total)} ခု ဖြေဆိုထားသည်။ မေးခွန်း ${number(
        year.question_count,
      )} ခု။`;
      return `<button type="button" class="db-bar" style="--rate:${value}"
        data-question="${e(label)}"
        data-section="စစ်တမ်းကာလ"
        data-answered="${year.answered_total}"
        data-eligible="${year.expected_total}"
        data-rate="${year.overall_rate === null ? "" : year.overall_rate}"
        aria-label="${e(aria)}">
        <span class="db-bar__track">
          <span class="db-bar__value" aria-hidden="true">${rate}</span>
          <span class="db-bar__fill" aria-hidden="true"></span>
        </span>
        <span class="db-bar__label" aria-hidden="true">${e(label)}</span>
      </button>`;
    })
    .join("");

  return `<div class="db-chart" role="group" aria-label="စစ်တမ်းကာလအလိုက် ဖြေဆိုနှုန်းများ">
    <div class="db-chart__axis" aria-hidden="true">
      <span>100%</span><span>75%</span><span>50%</span><span>25%</span><span>0%</span>
    </div>
    <div class="db-chart__viewport" tabindex="0" role="region" aria-label="ရွှေ့ကြည့်နိုင်သော စစ်တမ်းကာလ ဇယား">
      <div class="db-chart__plot" style="--bars:${years.length}">
        <div class="db-chart__grid" aria-hidden="true">
          <span></span><span></span><span></span><span></span><span></span>
        </div>
        <div class="db-bars">${bars}</div>
      </div>
    </div>
  </div>`;
}

function chartCard(side, graph) {
  const meta = SIDES[side];
  const years = graph.years || [];
  const latest = years.length ? years[years.length - 1] : null;

  return `<article class="db-chart-card db-chart-card--${side}" data-chart-card="${side}">
    <header class="db-chart-card__head">
      <div class="db-chart-card__intro">
        <span class="db-eyebrow"><span class="db-eyebrow__dot" aria-hidden="true"></span>${meta.label}</span>
        <h2>${meta.title}</h2>
        <p>${meta.description}</p>
      </div>
      <div class="db-chart-card__tools">
        <span class="db-rate-chip"><span>နောက်ဆုံး ဖြေဆိုနှုန်း</span><strong data-chart-rate="${side}">${rateText(
          graph.overall_rate,
        )}</strong></span>
      </div>
    </header>
    <div class="db-chart-card__meta">
      <span>ထုတ်ဝေထားသော စစ်တမ်းကာလ <strong data-chart-count="${side}">${number(
        years.length,
      )}</strong> ခု</span>
      <span>ဖြေဆိုနိုင်သော အဖြေ <strong data-chart-expected="${side}">${number(
        graph.expected_total,
      )}</strong> ခုအနက် <strong data-chart-answered="${side}">${number(
        graph.answered_total,
      )}</strong> ခု</span>
      <span>ဖြေဆိုနိုင်သော ${meta.organization} <strong>${number(
        graph.eligible_organizations,
      )}</strong> ခု</span>
    </div>
    <div class="db-chart-card__body" data-chart-body="${side}">${chartMarkup(
      graph,
    )}</div>
    <footer class="db-chart-card__foot">
      <span class="db-chart-hint">${ICONS.info} စစ်တမ်းကာလတစ်ခုချင်းစီ၏ ဖြေဆိုနှုန်းနှင့် အရေအတွက်ကို ကြည့်ရန် ဘားတစ်ခုကို ညွှန်ပြပါ သို့မဟုတ် ဖိုကပ်လုပ်ပါ။</span>
      ${latest ? `<span class="db-period-chip">${ICONS.calendar}${e(latest.label)}</span>` : ""}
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
  return `<section class="db-quick" aria-label="အမြန် လုပ်ဆောင်ချက်များ">
    <div class="db-quick-grid">
      ${quickLinkCard({
        tone: "blue",
        icon: ICONS.upload,
        title: "Excel တင်သွင်းရန်",
        copy: "မေးခွန်းဖိုင် တင်သွင်းပါ",
        href: "/dashboard/forms?import=1",
      })}
      ${quickLinkCard({
        tone: "green",
        icon: ICONS.reports,
        title: "အစီရင်ခံစာများ ကြည့်ရန်",
        copy: "စစ်တမ်း လုပ်ဆောင်ချက်များကို စစ်ဆေးပါ",
        href: "/dashboard/reports",
      })}
      ${quickLinkCard({
        tone: "purple",
        icon: ICONS.clipboard,
        title: "စစ်တမ်း စီမံရန်",
        copy: "စစ်တမ်းကာလများကို ဖွင့်ပါ",
        href: "/dashboard/forms",
      })}
      ${quickLinkCard({
        tone: "teal",
        icon: ICONS.download,
        title: "နမူနာဖိုင် ဒေါင်းလုဒ်",
        copy: "Excel တင်သွင်းမှု နမူနာကို ရယူပါ",
        href: TEMPLATE_URL,
        download: true,
      })}
      ${quickLinkCard({
        tone: "rose",
        icon: ICONS.support,
        title: "အကူအညီ ရယူရန်",
        copy: "စီမံခန့်ခွဲသူထံ ပြဿနာ တင်ပြရန် ပြင်ဆင်ပါ",
        help: "support",
      })}
    </div>
  </section>`;
}

function renderDashboard(data) {
  charts = { ministry: data.ministry, university: data.university };
  setHeading();
  renderActions();
  document.querySelector("#content").innerHTML = `<div class="db-dashboard">
    ${summaryMarkup(data)}
    <div class="db-chart-stack">
      ${chartCard("ministry", data.ministry)}
      ${chartCard("university", data.university)}
    </div>
    ${quickLinksMarkup()}
  </div>`;

  document.querySelectorAll("[data-help]").forEach((button) => {
    button.addEventListener("click", () => openHelp(button.dataset.help));
  });
  hideTooltip();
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
  if (kind !== "support") return;
  modal(
    "အကူအညီ ရယူရန်",
    `<div class="db-help">
      <p class="db-help__lead">အကူအညီကို သင့် DEDC စနစ် စီမံခန့်ခွဲသူနှင့် University of Computer Studies Taungoo အဖွဲ့မှ ပံ့ပိုးပေးပါသည်။</p>
      <div class="db-help__note">
        <strong>အကူအညီ မတောင်းမီ စုဆောင်းထားသင့်သည်များ:</strong>
        <ul>
          <li>ဆက်စပ်နေသော စစ်တမ်းကာလနှင့် ဝန်ကြီးဌာန သို့မဟုတ် တက္ကသိုလ် အပိုင်း။</li>
          <li>တင်သွင်းမှု ပြဿနာများအတွက် Excel ဖိုင်အမည်၊ အတန်းနံပါတ် သို့မဟုတ် အမှားစာတို။</li>
          <li>အဖြေ သို့မဟုတ် အစီရင်ခံစာ မှားယွင်းနေသည်ဟု ထင်ပါက အဖွဲ့အစည်းအမည်။</li>
        </ul>
      </div>
      <p class="db-help__lead">ဤအချက်အလက်များကို သင့် DEDC စီမံခန့်ခွဲသူထံ သင့်အသုံးပြုနေကျ ဆက်သွယ်နည်းဖြင့် ပေးပို့ပါ။ ဤဝင်းဒိုးသည် အကူအညီဆိုင်ရာ အချက်အလက်များကို သိမ်းဆည်းမထားပါ။</p>
      <div class="db-help__actions">
        <a class="button" href="/dashboard/settings">ဆက်တင်များ ဖွင့်ပါ</a>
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
  const question = bar.dataset.question || "ခေါင်းစဉ်မရှိ မေးခွန်း";
  const section = bar.dataset.section || "အခြား မေးခွန်းများ";
  const answered = bar.dataset.answered;
  const eligible = bar.dataset.eligible;
  node.innerHTML = `<span class="db-tooltip__section">${e(
    section,
  )}</span><strong>${e(question)}</strong>
    <dl>
      <div><dt>ဖြေဆိုပြီး</dt><dd>${number(answered)}</dd></div>
      <div><dt>စုစုပေါင်း</dt><dd>${number(eligible)}</dd></div>
      <div><dt>နှုန်း</dt><dd>${rateText(bar.dataset.rate)}</dd></div>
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
