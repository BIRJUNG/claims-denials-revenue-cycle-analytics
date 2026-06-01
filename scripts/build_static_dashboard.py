from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from claims_denials_rcm.config import load_config


DEFAULT_CONFIG = "config/project.yml"


def _read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def _money(value: float) -> str:
    if value >= 1_000_000:
        return f"${value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"${value / 1_000:.1f}K"
    return f"${value:,.0f}"


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _records(df: pd.DataFrame, limit: int | None = None) -> list[dict[str, Any]]:
    if df.empty:
        return []
    clean = df.replace({float("inf"): None, float("-inf"): None}).where(pd.notnull(df), None)
    if limit:
        clean = clean.head(limit)
    return clean.to_dict(orient="records")


def build(config_path: str = DEFAULT_CONFIG, output_dir: str | Path = "dist") -> Path:
    cfg = load_config(config_path)
    exports = cfg.powerbi_exports_path
    output = Path(output_dir)
    if not output.is_absolute():
        output = cfg.root / output
    output.mkdir(parents=True, exist_ok=True)

    denial_rate = _read_csv(exports / "mart_mart_denial_rate.csv")
    work_queue = _read_csv(exports / "mart_mart_denial_work_queue.csv")
    payer_scorecard = _read_csv(exports / "mart_mart_payer_scorecard.csv")
    service_lines = _read_csv(exports / "mart_mart_service_line_denials.csv")
    underpayments = _read_csv(exports / "mart_mart_underpayment_opportunity.csv")
    quality = _read_csv(exports / "dq_quality_results.csv")
    model_metrics = _read_csv(exports / "ml_model_metrics.csv")

    total_claims = int(payer_scorecard["claim_count"].sum()) if "claim_count" in payer_scorecard else 0
    total_denials = int(payer_scorecard["denial_count"].sum()) if "denial_count" in payer_scorecard else 0
    expected_recovery = float(work_queue["expected_recovery_value"].sum()) if "expected_recovery_value" in work_queue else 0.0
    underpaid = float(underpayments["underpaid_amount"].sum()) if "underpaid_amount" in underpayments else 0.0
    denial_rate_value = total_denials / total_claims if total_claims else 0.0
    quality_passed = int(quality["passed"].sum()) if "passed" in quality else 0
    quality_total = int(len(quality))

    top_payers = payer_scorecard.sort_values("payer_friction_score", ascending=False).head(8) if "payer_friction_score" in payer_scorecard else payer_scorecard.head(8)
    top_queue = work_queue.sort_values("priority_score", ascending=False).head(40) if "priority_score" in work_queue else work_queue.head(40)
    top_underpayments = underpayments.sort_values("underpaid_amount", ascending=False).head(30) if "underpaid_amount" in underpayments else underpayments.head(30)
    if {"service_line", "denied_claim_count", "recoverable_amount"}.issubset(service_lines.columns):
        service_summary = (
            service_lines.groupby("service_line", as_index=False)
            .agg(denied_claim_count=("denied_claim_count", "sum"), recoverable_amount=("recoverable_amount", "sum"))
            .sort_values("denied_claim_count", ascending=False)
            .head(10)
        )
    else:
        service_summary = service_lines.head(10)

    payload = {
        "kpis": [
            {"label": "Synthetic Claims", "value": f"{total_claims:,}", "note": f"{total_denials:,} denied claims"},
            {"label": "Portfolio Denial Rate", "value": _pct(denial_rate_value), "note": "Simulated payer mix"},
            {"label": "Expected Recovery", "value": _money(expected_recovery), "note": "Open denial work queue"},
            {"label": "Underpayment Signal", "value": _money(underpaid), "note": "Contract review opportunities"},
            {"label": "Quality Checks", "value": f"{quality_passed}/{quality_total}", "note": "Passing governance tests"},
        ],
        "payerScorecard": _records(top_payers),
        "workQueue": _records(top_queue),
        "underpayments": _records(top_underpayments),
        "serviceLines": _records(service_summary),
        "denialRate": _records(denial_rate.head(36)),
        "quality": _records(quality),
        "modelMetrics": _records(model_metrics),
    }

    html = DASHBOARD_HTML.replace("__DASHBOARD_DATA__", json.dumps(payload, separators=(",", ":")))
    index_path = output / "index.html"
    index_path.write_text(html, encoding="utf-8")
    return index_path


DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Claims Denials Revenue Cycle Analytics</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f6f7f4;
      --ink: #17211b;
      --muted: #607067;
      --panel: #ffffff;
      --line: #dbe1dc;
      --accent: #0f766e;
      --accent-2: #b45309;
      --accent-3: #355f8d;
      --danger: #b42318;
      --shadow: 0 18px 45px rgba(30, 44, 36, 0.10);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--ink);
    }
    header {
      padding: 28px clamp(18px, 4vw, 56px) 18px;
      border-bottom: 1px solid var(--line);
      background: #fbfcfa;
      position: sticky;
      top: 0;
      z-index: 10;
    }
    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 20px;
      max-width: 1420px;
      margin: 0 auto;
    }
    h1 {
      font-size: clamp(1.35rem, 2.2vw, 2.2rem);
      line-height: 1.05;
      margin: 0 0 8px;
      letter-spacing: 0;
    }
    .subtitle { color: var(--muted); margin: 0; max-width: 820px; line-height: 1.45; }
    .badge {
      border: 1px solid var(--line);
      background: var(--panel);
      padding: 10px 12px;
      border-radius: 8px;
      color: var(--muted);
      white-space: nowrap;
      box-shadow: var(--shadow);
    }
    main { max-width: 1420px; margin: 0 auto; padding: 22px clamp(18px, 4vw, 56px) 56px; }
    .kpis {
      display: grid;
      grid-template-columns: repeat(5, minmax(150px, 1fr));
      gap: 14px;
      margin-bottom: 22px;
    }
    .card, .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      box-shadow: var(--shadow);
    }
    .card { padding: 16px; min-height: 116px; }
    .card span { color: var(--muted); font-size: 0.83rem; }
    .card strong { display: block; font-size: 1.85rem; margin: 10px 0 6px; letter-spacing: 0; }
    .card small { color: var(--muted); }
    .grid { display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 18px; align-items: start; }
    .panel { overflow: hidden; }
    .panel h2 {
      font-size: 1rem;
      margin: 0;
      padding: 16px 18px;
      border-bottom: 1px solid var(--line);
      background: #fbfcfa;
    }
    .chart { padding: 18px; display: grid; gap: 12px; }
    .bar {
      display: grid;
      grid-template-columns: minmax(130px, 220px) 1fr minmax(64px, auto);
      align-items: center;
      gap: 12px;
      min-height: 34px;
      color: var(--muted);
      font-size: 0.9rem;
    }
    .track { height: 12px; background: #e7ece8; border-radius: 999px; overflow: hidden; }
    .fill { height: 100%; border-radius: 999px; background: var(--accent); min-width: 2px; }
    .fill.warn { background: var(--accent-2); }
    .fill.info { background: var(--accent-3); }
    .toolbar {
      padding: 14px 18px;
      border-bottom: 1px solid var(--line);
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      background: #fbfcfa;
    }
    input, select, button {
      min-height: 38px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fff;
      color: var(--ink);
      padding: 0 12px;
      font: inherit;
    }
    button { cursor: pointer; background: var(--ink); color: white; border-color: var(--ink); }
    table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
    th, td { padding: 12px 14px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }
    th { color: var(--muted); font-weight: 650; background: #fbfcfa; position: sticky; top: 0; }
    tbody tr:hover { background: #f7faf8; }
    .table-wrap { max-height: 580px; overflow: auto; }
    .pill {
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      padding: 2px 8px;
      border-radius: 999px;
      background: #e8f3f1;
      color: #0f625d;
      font-size: 0.8rem;
      white-space: nowrap;
    }
    .pill.high { background: #fff1e5; color: #9a4b00; }
    .pill.danger { background: #feeceb; color: var(--danger); }
    .section { margin-top: 18px; }
    .footnote { color: var(--muted); margin-top: 18px; font-size: 0.9rem; line-height: 1.45; }
    @media (max-width: 1100px) {
      .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .grid { grid-template-columns: 1fr; }
      .badge { display: none; }
    }
    @media (max-width: 640px) {
      header { position: static; }
      .kpis { grid-template-columns: 1fr; }
      .bar { grid-template-columns: 1fr; gap: 6px; }
      th, td { padding: 10px; }
    }
  </style>
</head>
<body>
  <header>
    <div class="topbar">
      <div>
        <h1>Claims Denials, Appeals & Revenue Cycle Intelligence</h1>
        <p class="subtitle">A deployable analytics command center built from synthetic claims, payer benchmarks, denial simulations, recovery queues, and governance outputs.</p>
      </div>
      <div class="badge">Static GitHub Pages App</div>
    </div>
  </header>
  <main>
    <section class="kpis" id="kpis"></section>
    <section class="grid">
      <article class="panel">
        <h2>Payer Friction Scorecard</h2>
        <div class="chart" id="payerChart"></div>
      </article>
      <article class="panel">
        <h2>Service-Line Denial Mix</h2>
        <div class="chart" id="serviceChart"></div>
      </article>
    </section>
    <section class="panel section">
      <h2>Denial Recovery Work Queue</h2>
      <div class="toolbar">
        <input id="queueSearch" type="search" placeholder="Search claim, payer, service, reason">
        <select id="queuePayer"><option value="">All payers</option></select>
        <button id="downloadQueue">Export CSV</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Payer</th>
              <th>Service</th>
              <th>Reason</th>
              <th>Expected Recovery</th>
              <th>Priority</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody id="queueRows"></tbody>
        </table>
      </div>
    </section>
    <section class="grid section">
      <article class="panel">
        <h2>Underpayment Opportunities</h2>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Claim</th><th>Payer</th><th>Service</th><th>Underpaid</th><th>Confidence</th></tr></thead>
            <tbody id="underpaymentRows"></tbody>
          </table>
        </div>
      </article>
      <article class="panel">
        <h2>Governance & Model Signals</h2>
        <div class="chart" id="qualityList"></div>
      </article>
    </section>
    <p class="footnote">All claim-level records are synthetic and for portfolio demonstration only. Do not publish PHI, patient identifiers, or confidential payer/provider records in this project.</p>
  </main>
  <script>
    const DATA = __DASHBOARD_DATA__;
    const fmtMoney = value => Number(value || 0).toLocaleString(undefined, { style: "currency", currency: "USD", maximumFractionDigits: 0 });
    const fmtPct = value => `${(Number(value || 0) * 100).toFixed(1)}%`;
    const esc = value => String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[char]));

    document.getElementById("kpis").innerHTML = DATA.kpis.map(kpi => `
      <article class="card"><span>${esc(kpi.label)}</span><strong>${esc(kpi.value)}</strong><small>${esc(kpi.note)}</small></article>
    `).join("");

    function renderBars(id, rows, labelKey, valueKey, formatter, tone = "") {
      const max = Math.max(...rows.map(row => Number(row[valueKey] || 0)), 1);
      document.getElementById(id).innerHTML = rows.map(row => {
        const value = Number(row[valueKey] || 0);
        return `<div class="bar"><strong>${esc(row[labelKey])}</strong><div class="track"><div class="fill ${tone}" style="width:${Math.max(4, value / max * 100)}%"></div></div><span>${formatter(value)}</span></div>`;
      }).join("");
    }

    renderBars("payerChart", DATA.payerScorecard, "plan_name", "payer_friction_score", value => value.toFixed(1), "warn");
    renderBars("serviceChart", DATA.serviceLines, "service_line", "denied_claim_count", value => Number(value).toLocaleString(), "info");

    const queuePayer = document.getElementById("queuePayer");
    [...new Set(DATA.workQueue.map(row => row.issuer_name).filter(Boolean))].sort().forEach(name => {
      queuePayer.insertAdjacentHTML("beforeend", `<option value="${esc(name)}">${esc(name)}</option>`);
    });

    function renderQueue() {
      const search = document.getElementById("queueSearch").value.toLowerCase();
      const payer = queuePayer.value;
      const rows = DATA.workQueue.filter(row => {
        const haystack = [row.claim_id, row.issuer_name, row.plan_name, row.service_line, row.denial_reason_category, row.recommended_action].join(" ").toLowerCase();
        return (!payer || row.issuer_name === payer) && (!search || haystack.includes(search));
      });
      document.getElementById("queueRows").innerHTML = rows.map(row => `
        <tr>
          <td>${esc(row.claim_id)}</td>
          <td>${esc(row.issuer_name)}<br><small>${esc(row.plan_name)}</small></td>
          <td>${esc(row.service_line)}</td>
          <td><span class="pill ${Number(row.expected_recovery_value || 0) > 500 ? "high" : ""}">${esc(row.denial_reason_category)}</span></td>
          <td>${fmtMoney(row.expected_recovery_value)}</td>
          <td>${Number(row.priority_score || 0).toFixed(1)}</td>
          <td>${esc(row.recommended_action)}</td>
        </tr>
      `).join("");
    }
    document.getElementById("queueSearch").addEventListener("input", renderQueue);
    queuePayer.addEventListener("change", renderQueue);
    renderQueue();

    document.getElementById("underpaymentRows").innerHTML = DATA.underpayments.map(row => `
      <tr>
        <td>${esc(row.claim_id)}</td>
        <td>${esc(row.issuer_name)}</td>
        <td>${esc(row.service_line)}</td>
        <td>${fmtMoney(row.underpaid_amount)}</td>
        <td>${Number(row.rate_confidence_score || 0).toFixed(2)}</td>
      </tr>
    `).join("");

    const qualityRows = DATA.quality.map(row => `<div><span class="pill ${row.passed ? "" : "danger"}">${row.passed ? "Passed" : "Review"}</span> ${esc(row.check_name || row.quality_check || row.metric_name)}</div>`);
    const metricRows = DATA.modelMetrics.map(row => `<div><span class="pill">${esc(row.model_name)}</span> ${esc(row.metric_name)}: ${Number(row.metric_value || 0).toFixed(3)}</div>`);
    document.getElementById("qualityList").innerHTML = [...qualityRows, ...metricRows].join("");

    document.getElementById("downloadQueue").addEventListener("click", () => {
      const keys = ["claim_id", "issuer_name", "plan_name", "service_line", "denial_reason_category", "expected_recovery_value", "priority_score", "recommended_action"];
      const csv = [keys.join(","), ...DATA.workQueue.map(row => keys.map(key => `"${String(row[key] ?? "").replaceAll("\"", "\"\"")}"`).join(","))].join("\n");
      const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
      const link = Object.assign(document.createElement("a"), { href: url, download: "denial_work_queue.csv" });
      link.click();
      URL.revokeObjectURL(url);
    });
  </script>
</body>
</html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a static GitHub Pages dashboard from exported marts.")
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", default="dist")
    args = parser.parse_args()
    path = build(args.config, args.output_dir)
    print(f"Built dashboard: {path}")


if __name__ == "__main__":
    main()
