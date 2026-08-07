"""
Bet History Dashboard
=====================
Run: python dashboard.py
Open: http://localhost:8082
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

app = FastAPI(title="Bet History", docs_url=None, redoc_url=None)

DB_DIR = Path(__file__).parent / "db"
DB_DIR.mkdir(exist_ok=True)
ORDERS_FILE = DB_DIR / "orders.jsonl"

logging.basicConfig(level=logging.INFO)
_log = logging.getLogger("bet-history")

# ---------------------------------------------------------------------------
# Sport / market mapping tables
# ---------------------------------------------------------------------------

LEAGUE_KEY: dict[str, str] = {
    "premier league": "soccer_epl",
    "epl": "soccer_epl",
    "championship": "soccer_efl_champ",
    "bundesliga": "soccer_germany_bundesliga",
    "bundesliga 2": "soccer_germany_bundesliga2",
    "la liga": "soccer_spain_la_liga",
    "la liga 2": "soccer_spain_segunda_division",
    "serie a": "soccer_italy_serie_a",
    "serie b": "soccer_italy_serie_b",
    "ligue 1": "soccer_france_ligue_one",
    "ligue 2": "soccer_france_ligue_two",
    "champions league": "soccer_uefa_champs_league",
    "ucl": "soccer_uefa_champs_league",
    "europa league": "soccer_uefa_europa_league",
    "uel": "soccer_uefa_europa_league",
    "conference league": "soccer_uefa_europa_conference_league",
    "uecl": "soccer_uefa_europa_conference_league",
    "eredivisie": "soccer_netherlands_eredivisie",
    "primeira liga": "soccer_portugal_primeira_liga",
    "super lig": "soccer_turkey_super_league",
    "eliteserien": "soccer_norway_eliteserien",
    "norsk fotball": "soccer_norway_eliteserien",
    "allsvenskan": "soccer_sweden_allsvenskan",
    "superettan": "soccer_sweden_superettan",
    "mls": "soccer_usa_mls",
    "ekstraklasa": "soccer_poland_ekstraklasa",
    "europa": "soccer_uefa_europa_league",
    "landslag": "soccer_international",
    "cup": "soccer_cup",
    "em": "soccer_uefa_euro",
    "vm": "soccer_fifa_world_cup",
    "nba": "basketball_nba",
    "nfl": "americanfootball_nfl",
    "nhl": "icehockey_nhl",
    "ufc": "mma_mixed_martial_arts",
    "mma": "mma_mixed_martial_arts",
    "cs": "esports_cs2",
    "cs2": "esports_cs2",
    "mlb": "baseball_mlb",
}

SPORT_FALLBACK: dict[str, str] = {
    "fotball": "soccer",
    "football": "soccer",
    "soccer": "soccer",
    "basketball": "basketball_nba",
    "nba": "basketball_nba",
    "nfl": "americanfootball_nfl",
    "nhl": "icehockey_nhl",
    "ufc": "mma_mixed_martial_arts",
    "mma": "mma_mixed_martial_arts",
    "cs": "esports_cs2",
    "cs2": "esports_cs2",
    "diverse": "other",
    "other": "other",
    "sport": "other",
}

MARKET_KEY: dict[str, str] = {
    "hub": "h2h",
    "h2h": "h2h",
    "hc": "spreads",
    "handikap": "spreads",
    "handicap": "spreads",
    "asian hc": "spreads",
    "o/u": "totals",
    "ov/un": "totals",
    "over/under": "totals",
    "over": "totals",
    "under": "totals",
    "ou": "totals",
    "cornere": "corners",
    "kort": "cards",
    "målscorer": "goalscorer",
    "spillere": "player_props",
    "metode": "method",
    "maps": "maps",
    "kills": "kills",
}


def parse_sport_key(sport_league: str) -> str:
    parts = [p.strip() for p in sport_league.split("-", 1)]
    sport = parts[0].strip().lower()
    league = parts[1].strip().lower() if len(parts) > 1 else sport

    if league in LEAGUE_KEY:
        return LEAGUE_KEY[league]
    if sport in LEAGUE_KEY:
        return LEAGUE_KEY[sport]

    fb = SPORT_FALLBACK.get(sport)
    if fb and fb != "soccer":
        return fb
    if fb == "soccer" or sport in ("fotball", "football", "soccer"):
        safe = league.replace(" ", "_").replace("-", "_").replace("/", "_")
        return f"soccer_{safe}"

    safe = sport_league.lower().replace(" ", "_").replace("-", "_").replace("/", "_")
    return safe


def parse_market_type(sport_market: str) -> str:
    parts = [p.strip() for p in sport_market.split("-", 1)]
    market = parts[-1].strip().lower()
    return MARKET_KEY.get(market, "h2h")



# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Bet History</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{
  --bg:#0b0e1a;--bg-card:#111827;--bg-input:#1a2235;
  --border:#1e2d45;--text:#e2e8f0;--muted:#64748b;
  --accent:#3b82f6;--green:#10b981;--red:#ef4444;--yellow:#f59e0b;
}
body{background:var(--bg);color:var(--text);font-family:'Inter',-apple-system,sans-serif;font-size:14px}

.nav{display:flex;align-items:center;background:var(--bg-card);border-bottom:1px solid var(--border);
  padding:0 24px;height:56px;gap:16px;position:sticky;top:0;z-index:100}
.nav-brand{font-weight:700;font-size:16px;color:var(--accent);letter-spacing:-.5px;white-space:nowrap}
.nav-brand span{color:var(--text)}
.nav-tabs{display:flex;gap:4px}
.tab-btn{padding:8px 16px;border-radius:6px;border:none;background:transparent;color:var(--muted);
  cursor:pointer;font-size:13px;font-weight:500;transition:all .15s}
.tab-btn:hover{background:var(--bg-input);color:var(--text)}
.tab-btn.active{background:var(--accent);color:#fff}
.nav-right{margin-left:auto;display:flex;align-items:center;gap:10px;font-size:12px;color:var(--muted)}
.btn-refresh{padding:5px 12px;border-radius:6px;border:1px solid var(--border);background:var(--bg-input);
  color:var(--text);cursor:pointer;font-size:12px;transition:border-color .15s}
.btn-refresh:hover{border-color:var(--accent)}

.page{display:none;padding:24px;max-width:1440px;margin:0 auto}
.page.active{display:block}

.summary-bar{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:20px}
.chip{background:var(--bg-card);border:1px solid var(--border);border-radius:8px;
  padding:10px 16px;display:flex;flex-direction:column;gap:3px;min-width:130px}
.chip .lbl{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px}
.chip .val{font-size:20px;font-weight:700}
.chip .val.g{color:var(--green)}.chip .val.r{color:var(--red)}
.chip .val.b{color:var(--accent)}.chip .val.y{color:var(--yellow)}
.chip .val.sm{font-size:13px}
.chip.active{background:rgba(59,130,246,.18);border-color:var(--accent)}

.card{background:var(--bg-card);border:1px solid var(--border);border-radius:10px;overflow:hidden}
.card-header{display:flex;align-items:center;justify-content:space-between;
  padding:14px 20px;border-bottom:1px solid var(--border)}
.card-title{font-weight:600;font-size:14px}
.card-sub{font-size:12px;color:var(--muted);margin-top:2px}
.tbl{width:100%;border-collapse:collapse}
.tbl th{text-align:left;padding:9px 14px;font-size:11px;font-weight:600;color:var(--muted);
  text-transform:uppercase;letter-spacing:.5px;border-bottom:1px solid var(--border);white-space:nowrap}
.tbl td{padding:11px 14px;border-bottom:1px solid rgba(30,45,69,.5);vertical-align:middle}
.tbl tr:last-child td{border-bottom:none}
.tbl tr:hover td{background:rgba(59,130,246,.04)}
.tbl .mono{font-family:'Menlo','Monaco',monospace;font-size:12px}

.badge{display:inline-block;padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600}
.b-buy{background:rgba(16,185,129,.15);color:var(--green)}
.b-sell{background:rgba(239,68,68,.15);color:var(--red)}
.b-sport{background:rgba(59,130,246,.12);color:var(--accent)}
.b-win{background:rgba(16,185,129,.15);color:var(--green)}
.b-loss{background:rgba(239,68,68,.15);color:var(--red)}
.b-pending{background:rgba(245,158,11,.15);color:var(--yellow)}
.b-dry{background:rgba(100,116,139,.15);color:var(--muted)}
.b-void{background:rgba(100,116,139,.08);color:var(--muted);border:1px dashed rgba(100,116,139,.4)}
.b-acc{background:rgba(139,92,246,.12);color:#a78bfa;font-size:10px}
.b-singel{background:rgba(16,185,129,.12);color:#34d399;font-size:10px}
.b-dobbel{background:rgba(59,130,246,.12);color:#60a5fa;font-size:10px}
.b-trippel{background:rgba(139,92,246,.12);color:#a78bfa;font-size:10px}
.b-system{background:rgba(245,158,11,.12);color:#fbbf24;font-size:10px}
.b-betbuilder{background:rgba(236,72,153,.12);color:#f472b6;font-size:10px}

.filter-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:20px;flex-wrap:wrap}
.filter-btn{padding:6px 16px;border-radius:6px;border:1px solid var(--border);background:var(--bg-input);
  color:var(--muted);cursor:pointer;font-size:12px;font-weight:500;transition:all .15s}
.filter-btn:hover{border-color:var(--accent);color:var(--text)}
.filter-btn.active{background:var(--accent);border-color:var(--accent);color:#fff}
.date-filter-btn,.status-filter-btn{padding:5px 12px;border-radius:6px;border:1px solid var(--border);background:var(--bg-input);
  color:var(--muted);cursor:pointer;font-size:12px;font-weight:500;transition:all .15s}
.date-filter-btn:hover,.status-filter-btn:hover{border-color:var(--accent);color:var(--text)}
.date-filter-btn.active,.status-filter-btn.active{background:var(--accent);border-color:var(--accent);color:#fff}

.charts-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:16px}
@media(max-width:700px){.charts-grid{grid-template-columns:1fr}}
.tbl-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}

.stats-subtab{padding:6px 18px;border-radius:6px;border:none;background:transparent;color:var(--muted);cursor:pointer;font-size:13px;font-weight:500;transition:all .15s}
.stats-subtab:hover{background:var(--bg-input);color:var(--text)}
.stats-subtab.active{background:var(--accent);color:#fff}

.dg-row{display:flex;align-items:center;gap:10px;padding:11px 16px;cursor:pointer;user-select:none;border-bottom:1px solid rgba(30,45,69,.5);transition:background .1s}
.dg-row:hover{background:rgba(59,130,246,.04)}
.dg-date{font-weight:600;font-size:13px;min-width:120px}
.dg-meta{display:flex;gap:12px;flex:1;align-items:center;flex-wrap:wrap}
.dg-pnl{font-weight:700;font-size:13px;font-family:'Menlo','Monaco',monospace}
.dg-body{display:none;border-bottom:1px solid var(--border)}
.dg-body.open{display:block}
.dg-chevron{font-size:11px;color:var(--muted);margin-left:auto;transition:transform .2s;flex-shrink:0}
.dg-row.open .dg-chevron{transform:rotate(90deg)}

.chart-card{background:var(--bg-card);border:1px solid var(--border);border-radius:10px;padding:20px;margin-bottom:20px}
.chart-card h3{font-size:14px;font-weight:600;margin-bottom:16px}
.chart-wrap{height:240px;position:relative}

.empty{text-align:center;padding:52px;color:var(--muted)}
.loading{text-align:center;padding:40px;color:var(--muted);font-size:13px}
.mb16{margin-bottom:16px}

/* Import page */
.import-hint{font-size:12px;color:var(--muted);font-family:'Menlo','Monaco',monospace;background:var(--bg-input);
  border:1px solid var(--border);border-radius:6px;padding:10px 14px;margin-bottom:16px;line-height:1.8}
textarea.paste-area{width:100%;height:180px;background:var(--bg-input);border:1px solid var(--border);
  border-radius:8px;color:var(--text);font-family:'Menlo','Monaco',monospace;font-size:12px;
  padding:12px;resize:vertical;outline:none}
textarea.paste-area:focus{border-color:var(--accent)}

@media(max-width:600px){
  .nav{padding:0 12px;height:48px;gap:8px}
  .nav-brand{font-size:13px}
  .tab-btn{padding:6px 10px;font-size:11px}
  .page{padding:10px}
  .summary-bar{gap:6px;margin-bottom:12px}
  .chip{min-width:calc(50% - 3px);padding:8px 10px}
  .chip .val{font-size:16px}
}
</style>
</head>
<body>

<nav class="nav">
  <div class="nav-brand">Bet<span>History</span></div>
  <div class="nav-tabs">
    <button class="tab-btn active" onclick="switchTab('stats',this)">Stats</button>
    <button class="tab-btn" onclick="switchTab('import',this)">Import</button>
    <button class="tab-btn" onclick="switchTab('acca',this)">Accumulator</button>
  </div>
  <div class="nav-right">
    <button class="btn-refresh" onclick="loadStats()">&#8635; Refresh</button>
  </div>
</nav>

<!-- STATS PAGE -->
<div id="page-stats" class="page active">
  <div class="filter-bar">
    <div id="sport-filter-btns" style="display:flex;gap:6px;flex-wrap:wrap">
      <button class="filter-btn active" onclick="setStatsFilter('all',this)">All</button>
    </div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end">
      <button class="date-filter-btn" onclick="setStatsPeriod('today',this)">Today</button>
      <button class="date-filter-btn" onclick="setStatsPeriod('yesterday',this)">Yesterday</button>
      <button class="date-filter-btn" onclick="setStatsPeriod('week',this)">This Week</button>
      <button class="date-filter-btn" onclick="setStatsPeriod('month',this)">This Month</button>
      <button class="date-filter-btn active" onclick="setStatsPeriod('all',this)">All</button>
    </div>
    <div style="display:flex;align-items:center;gap:6px;width:100%;flex-wrap:wrap;padding-top:4px">
      <span style="font-size:11px;color:var(--muted);font-weight:600;letter-spacing:.5px;white-space:nowrap;min-width:52px">Market</span>
      <div id="market-type-btns" style="display:flex;gap:6px;flex-wrap:wrap"></div>
    </div>
  </div>

  <div class="summary-bar">
    <div class="chip"><span class="lbl">Total Bets</span><span class="val b" id="st-total">—</span></div>
    <div class="chip"><span class="lbl">W-L</span><span class="val g" id="st-wl">—</span></div>
    <div class="chip"><span class="lbl">Win Rate</span><span class="val g" id="st-winrate">—</span></div>
    <div class="chip"><span class="lbl">Total Wagered</span><span class="val" id="st-wagered">—</span></div>
    <div class="chip"><span class="lbl">ROI</span><span class="val" id="st-roi">—</span></div>
    <div class="chip"><span class="lbl">Total P&amp;L</span><span class="val" id="st-pnl">—</span></div>
  </div>
  <div class="summary-bar" style="margin-top:-8px;margin-bottom:20px">
    <div class="chip" style="padding:7px 14px;min-width:110px"><span class="lbl">Open Bets</span><span class="val b" style="font-size:15px" id="st-open">—</span></div>
    <div class="chip" style="padding:7px 14px;min-width:110px"><span class="lbl">Void Bets</span><span class="val sm" style="font-size:15px" id="st-void">—</span></div>
    <div class="chip" id="st-win-streak-bets-chip" style="padding:7px 14px;min-width:110px;cursor:pointer" onclick="filterStreakBets('win')" title="Click to filter"><span class="lbl">Win Streak</span><span class="val g" style="font-size:15px" id="st-win-streak-bets">—</span></div>
    <div class="chip" id="st-loss-streak-bets-chip" style="padding:7px 14px;min-width:110px;cursor:pointer" onclick="filterStreakBets('loss')" title="Click to filter"><span class="lbl">Loss Streak</span><span class="val r" style="font-size:15px" id="st-loss-streak-bets">—</span></div>
    <div class="chip" style="padding:7px 14px;min-width:110px"><span class="lbl">Best Day</span><span class="val g" style="font-size:15px" id="st-best-day">—</span></div>
    <div class="chip" style="padding:7px 14px;min-width:110px"><span class="lbl">Worst Day</span><span class="val r" style="font-size:15px" id="st-worst-day">—</span></div>
  </div>

  <div style="display:flex;gap:4px;margin-bottom:16px">
    <button class="stats-subtab active" id="subtab-overview" onclick="setStatsSubtab('overview',this)">Overview</button>
    <button class="stats-subtab" id="subtab-bydate" onclick="setStatsSubtab('bydate',this)">By Date</button>
  </div>

  <div id="stats-ov">
    <div class="charts-grid">
      <div class="chart-card" style="margin-bottom:0">
        <h3 id="sport-chart-title">Profit by Sport</h3>
        <div class="chart-wrap"><canvas id="sport-chart"></canvas></div>
      </div>
      <div class="chart-card" style="margin-bottom:0">
        <h3>Profit Over Time</h3>
        <div class="chart-wrap"><canvas id="profit-chart"></canvas></div>
      </div>
    </div>

    <div class="card">
      <div class="card-header" style="user-select:none">
        <div onclick="toggleLeague()" style="display:flex;align-items:center;gap:8px;flex:1;min-width:0;cursor:pointer">
          <div class="card-title" id="league-card-title">Sports Breakdown</div>
          <span id="league-chevron" style="color:var(--muted);font-size:12px">&#9658; show</span>
        </div>
        <div id="league-mode-toggle" style="display:flex;gap:4px;flex-shrink:0">
          <button id="lmt-sports" class="status-filter-btn active" onclick="event.stopPropagation();setLeagueMode('sports')">Sports</button>
          <button id="lmt-league" class="status-filter-btn" onclick="event.stopPropagation();setLeagueMode('league')">League</button>
          <button id="lmt-type" class="status-filter-btn" onclick="event.stopPropagation();setLeagueMode('type')">Type</button>
        </div>
      </div>
      <div id="league-container" style="display:none"><div class="loading">Loading...</div></div>
    </div>

    <div class="card" style="margin-top:16px">
      <div class="card-header">
        <div>
          <div class="card-title">Bet Record</div>
          <div class="card-sub" id="st-bets-sub">All bets</div>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <select id="bet-record-sport-select" onchange="setBetRecordSport(this.value)"
            style="padding:5px 10px;border-radius:6px;border:1px solid var(--border);background:var(--bg-input);color:var(--muted);font-size:12px;cursor:pointer">
            <option value="all">All Sports</option>
            <option value="soccer">Soccer</option>
            <option value="basketball">Basketball</option>
            <option value="baseball">MLB</option>
            <option value="tennis">Tennis</option>
            <option value="hockey">NHL</option>
            <option value="nfl">NFL</option>
            <option value="mma">MMA</option>
            <option value="esports">CS2</option>
            <option value="manual">Manual</option>
          </select>
          <select id="bet-record-sub-select" onchange="setBetRecordSub(this.value)"
            style="padding:5px 10px;border-radius:6px;border:1px solid var(--border);background:var(--bg-input);color:var(--muted);font-size:12px;cursor:pointer">
            <option value="all">All Leagues</option>
          </select>
          <button class="status-filter-btn active" onclick="setStatsBetFilter('all',this)">All</button>
          <button class="status-filter-btn" onclick="setStatsBetFilter('open',this)">Open</button>
          <button class="status-filter-btn" onclick="setStatsBetFilter('settled',this)">Settled</button>
          <button id="bet-sort-reset-btn" class="status-filter-btn" onclick="resetBetSort()" title="Reset sort">&#8635; Sort</button>
        </div>
      </div>
      <div id="st-bets-container"><div class="loading">Loading...</div></div>
    </div>
  </div><!-- /stats-ov -->

  <div id="stats-bd" style="display:none">
    <div class="chart-card" style="margin-bottom:16px">
      <h3>Daily P&amp;L</h3>
      <div class="chart-wrap"><canvas id="daily-pnl-chart"></canvas></div>
    </div>
    <div class="card">
      <div class="card-header">
        <div class="card-title">Bets by Date</div>
        <select id="month-filter" onchange="setMonthFilter(this.value)" style="background:#1a2744;color:var(--text);border:1px solid var(--border);border-radius:6px;padding:3px 10px;font-size:12px;cursor:pointer;margin-left:8px">
          <option value="all">All months</option>
        </select>
        <div class="card-sub" id="date-groups-sub" style="margin-left:auto">—</div>
      </div>
      <div id="date-groups-container"><div class="loading">Loading...</div></div>
    </div>
  </div>
</div>

<!-- IMPORT PAGE -->
<div id="page-import" class="page">
  <div class="card">
    <div class="card-header">
      <div>
        <div class="card-title">Import from Google Sheets</div>
        <div class="card-sub">Paste rows directly — tab-separated, 7 columns</div>
      </div>
    </div>
    <div style="padding:20px">
      <div class="import-hint">
        Col 1: Bet type &nbsp;|&nbsp; Col 2: Sport - League &nbsp;|&nbsp; Col 3: Sport - MarketType &nbsp;|&nbsp;
        Col 4: Description &nbsp;|&nbsp; Col 5: Odds &nbsp;|&nbsp; Col 6: Stake (kr) &nbsp;|&nbsp; Col 7: P&amp;L (kr)
        <br>
        Example: <span style="color:var(--text)">Singel&nbsp;&nbsp;Fotball - Premier League&nbsp;&nbsp;Fotball - HUB&nbsp;&nbsp;haaland goal&nbsp;&nbsp;3.20&nbsp;&nbsp;500&nbsp;&nbsp;1120</span>
      </div>
      <div id="import-last5" style="margin-bottom:14px"></div>
      <textarea id="import-input" class="paste-area" placeholder="Paste rows from Google Sheets here..."></textarea>
      <div style="display:flex;gap:8px;margin-top:12px;align-items:center;flex-wrap:wrap">
        <button onclick="previewImport()" class="filter-btn active">Preview</button>
        <button onclick="clearImport()" class="filter-btn">Clear</button>
        <span id="import-status" style="font-size:13px;color:var(--muted)"></span>
      </div>
      <div id="import-preview"></div>
    </div>
  </div>
</div>

<!-- ACCUMULATOR PAGE -->
<div id="page-acca" class="page">
  <div style="display:grid;grid-template-columns:1fr 360px;gap:20px;align-items:start">

    <!-- Left: selections + stakes -->
    <div>
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">System / Round Robin Calculator</div>
            <div class="card-sub">Singles, doubles, triples and beyond</div>
          </div>
          <div style="display:flex;align-items:center;gap:8px">
            <label style="font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;white-space:nowrap">Selections</label>
            <select id="sys-count" onchange="sysSetCount(+this.value)"
              style="padding:6px 10px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px;cursor:pointer"></select>
            <button onclick="sysReset()" class="filter-btn" style="font-size:12px;padding:5px 10px">Reset</button>
          </div>
        </div>
        <div style="padding:20px">

          <div style="display:grid;grid-template-columns:28px 1fr 100px 36px;gap:8px;margin-bottom:6px">
            <div></div>
            <div style="font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px">Selection</div>
            <div style="font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;text-align:right">Odds (dec)</div>
            <div style="font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;text-align:center">W/L</div>
          </div>

          <div id="sys-legs"></div>

          <div style="margin-top:18px;padding-top:16px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:8px" id="sys-stakes-wrap">
            <div id="sys-stake-row-1" style="display:none;align-items:center;gap:10px;flex-wrap:wrap">
              <label style="font-size:12px;color:var(--muted);width:110px;flex-shrink:0;white-space:nowrap">Stake / Single:</label>
              <div style="position:relative;flex-shrink:0"><span style="position:absolute;left:9px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:12px">kr</span>
                <input id="sys-stake-1" type="number" min="0" step="1" oninput="sysCalc()" style="width:100px;padding:7px 8px 7px 26px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px"></div>
              <div id="sys-stake-info-1" style="font-size:12px;color:var(--muted)"></div>
            </div>
            <div id="sys-stake-row-2" style="display:none;align-items:center;gap:10px;flex-wrap:wrap">
              <label style="font-size:12px;color:var(--muted);width:110px;flex-shrink:0;white-space:nowrap">Stake / Double:</label>
              <div style="position:relative;flex-shrink:0"><span style="position:absolute;left:9px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:12px">kr</span>
                <input id="sys-stake-2" type="number" min="0" step="1" oninput="sysCalc()" style="width:100px;padding:7px 8px 7px 26px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px"></div>
              <div id="sys-stake-info-2" style="font-size:12px;color:var(--muted)"></div>
            </div>
            <div id="sys-stake-row-3" style="display:none;align-items:center;gap:10px;flex-wrap:wrap">
              <label style="font-size:12px;color:var(--muted);width:110px;flex-shrink:0;white-space:nowrap">Stake / Triple:</label>
              <div style="position:relative;flex-shrink:0"><span style="position:absolute;left:9px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:12px">kr</span>
                <input id="sys-stake-3" type="number" min="0" step="1" oninput="sysCalc()" style="width:100px;padding:7px 8px 7px 26px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px"></div>
              <div id="sys-stake-info-3" style="font-size:12px;color:var(--muted)"></div>
            </div>
            <div id="sys-stake-row-4" style="display:none;align-items:center;gap:10px;flex-wrap:wrap">
              <label style="font-size:12px;color:var(--muted);width:110px;flex-shrink:0;white-space:nowrap">Stake / 4-Fold:</label>
              <div style="position:relative;flex-shrink:0"><span style="position:absolute;left:9px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:12px">kr</span>
                <input id="sys-stake-4" type="number" min="0" step="1" oninput="sysCalc()" style="width:100px;padding:7px 8px 7px 26px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px"></div>
              <div id="sys-stake-info-4" style="font-size:12px;color:var(--muted)"></div>
            </div>
            <div id="sys-stake-row-5" style="display:none;align-items:center;gap:10px;flex-wrap:wrap">
              <label style="font-size:12px;color:var(--muted);width:110px;flex-shrink:0;white-space:nowrap">Stake / 5-Fold:</label>
              <div style="position:relative;flex-shrink:0"><span style="position:absolute;left:9px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:12px">kr</span>
                <input id="sys-stake-5" type="number" min="0" step="1" oninput="sysCalc()" style="width:100px;padding:7px 8px 7px 26px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px"></div>
              <div id="sys-stake-info-5" style="font-size:12px;color:var(--muted)"></div>
            </div>
            <div id="sys-stake-row-6" style="display:none;align-items:center;gap:10px;flex-wrap:wrap">
              <label style="font-size:12px;color:var(--muted);width:110px;flex-shrink:0;white-space:nowrap">Stake / 6-Fold:</label>
              <div style="position:relative;flex-shrink:0"><span style="position:absolute;left:9px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:12px">kr</span>
                <input id="sys-stake-6" type="number" min="0" step="1" oninput="sysCalc()" style="width:100px;padding:7px 8px 7px 26px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px"></div>
              <div id="sys-stake-info-6" style="font-size:12px;color:var(--muted)"></div>
            </div>
            <div id="sys-stake-row-7" style="display:none;align-items:center;gap:10px;flex-wrap:wrap">
              <label style="font-size:12px;color:var(--muted);width:110px;flex-shrink:0;white-space:nowrap">Stake / 7-Fold:</label>
              <div style="position:relative;flex-shrink:0"><span style="position:absolute;left:9px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:12px">kr</span>
                <input id="sys-stake-7" type="number" min="0" step="1" oninput="sysCalc()" style="width:100px;padding:7px 8px 7px 26px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px"></div>
              <div id="sys-stake-info-7" style="font-size:12px;color:var(--muted)"></div>
            </div>
            <div id="sys-stake-row-8" style="display:none;align-items:center;gap:10px;flex-wrap:wrap">
              <label style="font-size:12px;color:var(--muted);width:110px;flex-shrink:0;white-space:nowrap">Stake / 8-Fold:</label>
              <div style="position:relative;flex-shrink:0"><span style="position:absolute;left:9px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:12px">kr</span>
                <input id="sys-stake-8" type="number" min="0" step="1" oninput="sysCalc()" style="width:100px;padding:7px 8px 7px 26px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px"></div>
              <div id="sys-stake-info-8" style="font-size:12px;color:var(--muted)"></div>
            </div>
            <div id="sys-stake-row-9" style="display:none;align-items:center;gap:10px;flex-wrap:wrap">
              <label style="font-size:12px;color:var(--muted);width:110px;flex-shrink:0;white-space:nowrap">Stake / 9-Fold:</label>
              <div style="position:relative;flex-shrink:0"><span style="position:absolute;left:9px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:12px">kr</span>
                <input id="sys-stake-9" type="number" min="0" step="1" oninput="sysCalc()" style="width:100px;padding:7px 8px 7px 26px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px"></div>
              <div id="sys-stake-info-9" style="font-size:12px;color:var(--muted)"></div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Right: results (sticky) -->
    <div style="position:sticky;top:72px;display:flex;flex-direction:column;gap:16px">

      <div class="card">
        <div class="card-header"><div class="card-title">Summary</div></div>
        <div style="padding:14px 16px;display:grid;grid-template-columns:1fr 1fr;gap:10px">
          <div class="chip" style="min-width:0">
            <div class="lbl">Total bets</div>
            <div class="val b" id="sys-res-total-bets">—</div>
          </div>
          <div class="chip" style="min-width:0">
            <div class="lbl">Total stake</div>
            <div class="val sm" id="sys-res-total-stake">—</div>
          </div>
        </div>
        <div style="padding:12px 16px 14px;border-top:1px solid var(--border)">
          <div style="font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;margin-bottom:8px">If all win (potential)</div>
          <div id="sys-fold-breakdown" style="margin-bottom:10px"></div>
          <div style="display:grid;gap:10px">
            <div class="chip" style="min-width:0">
              <div class="lbl">Total return</div>
              <div class="val g" id="sys-res-ret-total">—</div>
            </div>
            <div class="chip" style="min-width:0">
              <div class="lbl">Total profit</div>
              <div class="val g" id="sys-res-profit">—</div>
            </div>
          </div>
        </div>
        <div id="sys-settled-section" style="display:none;padding:12px 16px 14px;border-top:1px solid var(--border)">
          <div style="font-size:10px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;margin-bottom:10px">Settled</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
            <div class="chip" style="min-width:0">
              <div class="lbl">Won bets</div>
              <div class="val g" id="sys-res-won-bets">0</div>
            </div>
            <div class="chip" style="min-width:0">
              <div class="lbl">Live bets</div>
              <div class="val b" id="sys-res-live-bets">0</div>
            </div>
            <div class="chip" style="min-width:0;grid-column:1/-1">
              <div class="lbl">Settled return</div>
              <div class="val" id="sys-res-settled-ret">—</div>
            </div>
            <div class="chip" style="min-width:0;grid-column:1/-1">
              <div class="lbl">Net P&amp;L</div>
              <div class="val" id="sys-res-net-pnl">—</div>
            </div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header" onclick="sysToggleBreakdown()" style="cursor:pointer;user-select:none">
          <div class="card-title">Combinations breakdown</div>
          <div id="sys-breakdown-toggle" style="color:var(--muted);font-size:12px">&#9660; show</div>
        </div>
        <div id="sys-breakdown-panel" style="display:none;max-height:420px;overflow-y:auto">
          <div id="sys-breakdown"></div>
        </div>
      </div>

    </div>
  </div>
</div>

<script>
// ---- NAV ----
function switchTab(name, btn) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => {
    const isMatch = btn ? b === btn : b.getAttribute('onclick').indexOf("'" + name + "'") !== -1;
    b.classList.toggle('active', isMatch);
  });
  const page = document.getElementById('page-' + name);
  if (page) page.classList.add('active');
  history.replaceState(null, '', '#' + name);
  if (name==='import') renderImportLastBets();
}

// Allows an embedding page (e.g. a dashboard hub) to drive tab selection
// via the iframe's URL hash, without a full reload.
window.addEventListener('hashchange', () => {
  const name = location.hash.replace('#', '');
  if (name) switchTab(name);
});

// When embedded in an iframe (e.g. the dashboard hub), the hub's own sidebar
// handles tab switching, so hide this page's own nav bar to avoid duplicate controls.
if (window.self !== window.top) {
  const tabsEl = document.querySelector('.nav-tabs');
  if (tabsEl) tabsEl.style.display = 'none';
}

// ---- SYSTEM BET CALCULATOR ----
let sysLegs = [];
let sysBreakdownOpen = false;
let sysCalcTimer = null;
const FOLD_NAMES = ['','Single','Double','Triple','4-Fold','5-Fold','6-Fold','7-Fold','8-Fold','9-Fold'];

function sysInit() {
  const sel = document.getElementById('sys-count');
  for (let i = 2; i <= 12; i++) {
    const opt = document.createElement('option');
    opt.value = i;
    opt.textContent = i + ' selections';
    if (i === 4) opt.selected = true;
    sel.appendChild(opt);
  }
  sysSetCount(4);
}

function sysSetCount(n) {
  while (sysLegs.length < n) sysLegs.push({desc:'', odds:'', status:'pending'});
  sysLegs = sysLegs.slice(0, n);
  sysRenderLegs();
  sysCalc();
}

function sysStatusStyle(s) {
  if (s === 'won')  return 'color:var(--green);border-color:var(--green);background:rgba(16,185,129,.12);font-weight:700';
  if (s === 'lost') return 'color:var(--red);border-color:var(--red);background:rgba(239,68,68,.12);font-weight:700';
  return 'color:var(--muted);border-color:var(--border);background:var(--bg-input)';
}
function sysStatusLabel(s) {
  if (s === 'won')  return 'W';
  if (s === 'lost') return 'L';
  return '?';
}
function sysCycleStatus(i) {
  const s = sysLegs[i].status;
  sysLegs[i].status = s === 'pending' ? 'won' : s === 'won' ? 'lost' : 'pending';
  sysRenderLegs();
  sysCalc();
}

function sysRenderLegs() {
  const cont = document.getElementById('sys-legs');
  cont.innerHTML = sysLegs.map((leg, i) => `
    <div style="display:grid;grid-template-columns:28px 1fr 100px 36px;gap:8px;margin-bottom:7px;align-items:center">
      <div style="width:24px;height:24px;border-radius:50%;background:var(--bg-input);border:1px solid var(--border);
                  display:flex;align-items:center;justify-content:center;font-size:10px;color:var(--muted);font-weight:700;flex-shrink:0">${i+1}</div>
      <input type="text" placeholder="Selection name (optional)" tabindex="-1"
        value="${(leg.desc||'').replace(/"/g,'&quot;')}"
        oninput="sysLegs[${i}].desc=this.value;sysDeferCalc()"
        style="padding:7px 10px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px">
      <input type="text" placeholder="e.g. 2.50" id="sys-odds-${i}"
        value="${leg.odds}"
        oninput="sysLegs[${i}].odds=this.value;sysDeferCalc()"
        style="padding:7px 10px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px;text-align:right">
      <button onclick="sysCycleStatus(${i})" title="Click to cycle: ? → W → L" tabindex="-1"
        style="width:32px;height:32px;border-radius:6px;border:1px solid;cursor:pointer;font-size:12px;flex-shrink:0;${sysStatusStyle(leg.status)}">
        ${sysStatusLabel(leg.status)}</button>
    </div>`).join('');
}

function sysDeferCalc() {
  clearTimeout(sysCalcTimer);
  sysCalcTimer = setTimeout(sysCalc, 80);
}

function sysComb(n, k) {
  if (k > n || k < 0) return 0;
  if (k === 0 || k === n) return 1;
  let r = 1;
  for (let i = 0; i < k; i++) r = r * (n - i) / (i + 1);
  return Math.round(r);
}

function sysGetCombos(arr, k) {
  if (k === 0) return [[]];
  if (arr.length < k) return [];
  const [h, ...t] = arr;
  return [...sysGetCombos(t, k-1).map(c => [h,...c]), ...sysGetCombos(t, k)];
}

function sysParseOdds(str) {
  if (!str || !str.trim()) return null;
  const v = parseFloat(str.replace(',', '.'));
  return (isFinite(v) && v >= 1.01) ? v : null;
}

function sysFmt(v) {
  return 'kr ' + v.toLocaleString('nb-NO', {minimumFractionDigits:2, maximumFractionDigits:2});
}

function sysCalc() {
  const n = sysLegs.length;

  for (let k = 1; k <= 9; k++) {
    const row = document.getElementById('sys-stake-row-' + k);
    if (row) row.style.display = k <= n ? 'flex' : 'none';
  }

  let totalStake = 0, totalBets = 0;
  for (let k = 1; k <= Math.min(n, 9); k++) {
    const stakeK = parseFloat(document.getElementById('sys-stake-' + k).value) || 0;
    const nc = sysComb(n, k);
    totalBets += nc;
    const rowStake = nc * stakeK;
    totalStake += rowStake;
    const plural = FOLD_NAMES[k].toLowerCase() + (nc !== 1 ? 's' : '');
    document.getElementById('sys-stake-info-' + k).textContent =
      '\u00d7 ' + nc + ' ' + plural + ' = kr ' + rowStake.toLocaleString('nb-NO');
  }

  document.getElementById('sys-res-total-bets').textContent = totalBets;
  document.getElementById('sys-res-total-stake').textContent = sysFmt(totalStake);

  const odds = sysLegs.map(l => sysParseOdds(l.odds));
  const vi = odds.reduce((a,o,i) => (o!==null ? [...a,i] : a), []);

  if (vi.length < 1) {
    document.getElementById('sys-fold-breakdown').innerHTML = '';
    document.getElementById('sys-res-ret-total').textContent = '\u2014';
    document.getElementById('sys-res-profit').textContent = '\u2014';
    document.getElementById('sys-settled-section').style.display = 'none';
    if (sysBreakdownOpen) document.getElementById('sys-breakdown').innerHTML =
      '<div style="padding:20px;text-align:center;color:var(--muted);font-size:13px">Enter odds to see combinations</div>';
    return;
  }

  const foldData = {};
  let grandTotalRet = 0;
  for (let k = 1; k <= Math.min(n, 9); k++) {
    const stakeK = parseFloat(document.getElementById('sys-stake-' + k).value) || 0;
    if (vi.length < k) { foldData[k] = {combos:[], rets:[], totalRet:0, stakeK}; continue; }
    const combos = sysGetCombos(vi, k);
    const rets = combos.map(c => stakeK * c.reduce((p,i) => p*odds[i], 1));
    const totalRet = rets.reduce((a,b) => a+b, 0);
    foldData[k] = {combos, rets, totalRet, stakeK};
    grandTotalRet += totalRet;
  }

  const grandProfit = grandTotalRet - totalStake;

  let fdHtml = '';
  for (let k = 1; k <= Math.min(n, 9); k++) {
    const {totalRet, stakeK, combos} = foldData[k];
    if (stakeK > 0 && combos.length > 0) {
      fdHtml += '<div style="display:flex;justify-content:space-between;padding:3px 0;border-bottom:1px solid rgba(30,45,69,.5)">'
        + '<span style="font-size:12px;color:var(--muted)">' + FOLD_NAMES[k] + 's</span>'
        + '<span class="mono" style="font-size:12px;color:var(--green)">' + sysFmt(totalRet) + '</span></div>';
    }
  }
  document.getElementById('sys-fold-breakdown').innerHTML = fdHtml;

  document.getElementById('sys-res-ret-total').textContent = sysFmt(grandTotalRet);
  const profEl = document.getElementById('sys-res-profit');
  profEl.textContent = sysFmt(grandProfit);
  profEl.className = 'val ' + (grandProfit >= 0 ? 'g' : 'r');

  const anySettled = sysLegs.some(l => l.status !== 'pending');
  document.getElementById('sys-settled-section').style.display = anySettled ? 'block' : 'none';

  if (anySettled) {
    const comboSt = c => {
      if (c.some(i => sysLegs[i].status === 'lost')) return 'lost';
      if (c.every(i => sysLegs[i].status === 'won')) return 'won';
      return 'live';
    };
    let wonRet=0, wonBets=0, liveBets=0;
    for (let k = 1; k <= Math.min(n, 9); k++) {
      const {combos, rets} = foldData[k];
      combos.forEach((c,i) => {
        const st = comboSt(c);
        if (st === 'won') { wonRet += rets[i]; wonBets++; }
        else if (st === 'live') liveBets++;
      });
    }
    const netPnL = wonRet - totalStake;
    document.getElementById('sys-res-won-bets').textContent = wonBets;
    document.getElementById('sys-res-live-bets').textContent = liveBets;
    document.getElementById('sys-res-settled-ret').textContent = sysFmt(wonRet);
    const pnlEl = document.getElementById('sys-res-net-pnl');
    pnlEl.textContent = sysFmt(netPnL);
    pnlEl.className = 'val ' + (netPnL >= 0 ? 'g' : 'r');
  }

  if (sysBreakdownOpen) sysRenderBreakdown(foldData, odds);
}

function sysReset() {
  sysLegs.forEach(l => { l.desc=''; l.odds=''; l.status='pending'; });
  for (let k = 1; k <= 9; k++) {
    const el = document.getElementById('sys-stake-' + k);
    if (el) el.value = '';
  }
  sysRenderLegs();
  sysCalc();
}

function sysToggleBreakdown() {
  sysBreakdownOpen = !sysBreakdownOpen;
  document.getElementById('sys-breakdown-panel').style.display = sysBreakdownOpen ? 'block' : 'none';
  document.getElementById('sys-breakdown-toggle').innerHTML = sysBreakdownOpen ? '&#9650; hide' : '&#9660; show';
  if (sysBreakdownOpen) sysCalc();
}

function sysRenderBreakdown(foldData, odds) {
  const name = i => (sysLegs[i] && sysLegs[i].desc) ? sysLegs[i].desc : 'Sel '+(i+1);
  const sep = '<span style="color:var(--muted);font-size:11px"> \u00d7 </span>';
  const anySettled = sysLegs.some(l => l.status !== 'pending');
  const comboSt = c => {
    if (!anySettled) return 'live';
    if (c.some(i => sysLegs[i].status === 'lost')) return 'lost';
    if (c.every(i => sysLegs[i].status === 'won')) return 'won';
    return 'live';
  };
  const rowBg = s => s==='won' ? 'background:rgba(16,185,129,.07)' : s==='lost' ? 'opacity:.35' : '';
  const retCol = s => s==='won' ? 'color:var(--green)' : s==='lost' ? 'color:var(--muted);text-decoration:line-through' : 'color:var(--accent)';

  let html = '';
  const n = sysLegs.length;
  for (let k = 1; k <= Math.min(n, 9); k++) {
    if (!foldData[k] || !foldData[k].combos.length) continue;
    const {combos, rets} = foldData[k];
    const label = FOLD_NAMES[k] + 's';
    const bt = k > 1 ? 'border-top:1px solid var(--border);' : '';
    html += '<div style="padding:10px 14px 4px;' + bt + 'font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;font-weight:600">'
      + label + ' (' + combos.length + ')</div>'
      + '<table class="tbl"><thead><tr><th>Combination</th><th style="text-align:right">Odds</th><th style="text-align:right">Return</th></tr></thead><tbody>';
    combos.forEach((combo, i) => {
      const co = combo.reduce((p,j) => p*odds[j], 1);
      const st = comboSt(combo);
      html += '<tr style="' + rowBg(st) + '"><td style="font-size:13px">'
        + combo.map(j => '<b>' + name(j) + '</b>').join(sep) + '</td>'
        + '<td class="mono" style="text-align:right">' + co.toFixed(2) + '</td>'
        + '<td class="mono" style="text-align:right;' + retCol(st) + '">' + (st==='lost' ? '\u2014' : sysFmt(rets[i])) + '</td></tr>';
    });
    html += '</tbody></table>';
  }

  if (!html) html = '<div style="padding:20px;text-align:center;color:var(--muted);font-size:13px">Enter odds to see combinations</div>';
  document.getElementById('sys-breakdown').innerHTML = html;
}

sysInit();

// ---- HELPERS ----
function fmtTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d)) return '—';
  return d.toLocaleString('en-GB',{month:'short',day:'2-digit',hour:'2-digit',minute:'2-digit',timeZone:'Europe/Oslo'});
}

function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d)) return '—';
  return d.toLocaleDateString('en-GB',{weekday:'short',month:'short',day:'numeric'});
}

const _MON = {JAN:0,FEB:1,MAR:2,APR:3,MAY:4,JUN:5,JUL:6,AUG:7,SEP:8,OCT:9,NOV:10,DEC:11};
function parseTickerDate(ticker) {
  if (!ticker) return null;
  const seg = ticker.split('-')[1] || '';
  const m = seg.match(/^(\d{2})([A-Z]{3})(\d{2})(\d{4})?/);
  if (!m || _MON[m[2]] === undefined) return null;
  const h = m[4] ? parseInt(m[4].slice(0,2)) : 0;
  const min = m[4] ? parseInt(m[4].slice(2,4)) : 0;
  return new Date(Date.UTC(2000+parseInt(m[1]), _MON[m[2]], parseInt(m[3]), h, min));
}

function betTypeBadgeClass(bt) {
  switch((bt||'').toLowerCase()){
    case 'singel':     return 'b-singel';
    case 'dobbel':     return 'b-dobbel';
    case 'trippel':    return 'b-trippel';
    case 'system':     return 'b-system';
    case 'betbuilder': return 'b-betbuilder';
    default:           return 'b-acc';
  }
}

function sportLabel(key) {
  const map = {
    soccer_epl:'EPL',soccer_efl_champ:'Championship',
    soccer_england_league1:'League One',soccer_england_league2:'League Two',
    soccer_fa_cup:'FA Cup',
    soccer_uefa_champs_league:'UCL',soccer_uefa_europa_league:'UEL',
    soccer_uefa_europa_conference_league:'UECL',
    soccer_spain_la_liga:'La Liga',soccer_spain_segunda_division:'La Liga 2',
    soccer_spain_copa_del_rey:'Copa del Rey',
    soccer_germany_bundesliga:'Bundesliga',soccer_germany_bundesliga2:'Bundesliga 2',
    soccer_italy_serie_a:'Serie A',soccer_italy_serie_b:'Serie B',
    soccer_france_ligue_one:'Ligue 1',soccer_france_ligue_two:'Ligue 2',
    soccer_netherlands_eredivisie:'Eredivisie',
    soccer_portugal_primeira_liga:'Primeira Liga',
    soccer_turkey_super_league:'Süper Lig',
    soccer_belgium_first_div:'Jupiler Pro',
    soccer_norway_eliteserien:'Eliteserien / Norsk',
    soccer_sweden_allsvenskan:'Allsvenskan',soccer_sweden_superettan:'Superettan',
    soccer_poland_ekstraklasa:'Ekstraklasa',
    soccer_usa_mls:'MLS',
    soccer_international:'Landslag',
    soccer_cup:'Cup',
    soccer_uefa_euro:'EM',
    soccer_fifa_world_cup:'VM',
    americanfootball_nfl:'NFL',basketball_nba:'NBA',icehockey_nhl:'NHL',
    baseball_mlb:'MLB',mma_mixed_martial_arts:'UFC/MMA',
    basketball_wnba:'WNBA',basketball_euroleague:'EuroLeague',
    esports_cs2:'CS2',
  };
  if (map[key]) return map[key];
  // Readable fallback for unknown soccer_ keys
  if (key && key.startsWith('soccer_')) return key.slice(7).replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase());
  return (key||'').replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase()) || '—';
}

function sportGroup(sk) {
  if (!sk) return 'other';
  if (sk.startsWith('soccer_'))            return 'soccer';
  if (sk.startsWith('tennis_'))           return 'tennis';
  if (sk.startsWith('baseball_'))         return 'baseball';
  if (sk.startsWith('icehockey_'))        return 'hockey';
  if (sk.startsWith('americanfootball_')) return 'nfl';
  if (sk.startsWith('mma_'))              return 'mma';
  if (sk.startsWith('basketball_'))       return 'basketball';
  if (sk.startsWith('esports_'))          return 'esports';
  return 'other';
}

const _sportGroupLabel = {
  soccer:'Soccer',baseball:'MLB',tennis:'Tennis',hockey:'NHL',
  nfl:'NFL',mma:'UFC/MMA',basketball:'Basketball',esports:'CS2',other:'Other/Diverse',manual:'Manual',
};
const _sportGroupOrder = ['soccer','baseball','tennis','hockey','nfl','mma','basketball','esports','other','manual'];

function betMarketType(o) {
  if (o.market_type) return o.market_type;
  const t = (o.ticker || '').toUpperCase();
  if (t.includes('SPREAD')) return 'spreads';
  if (t.includes('TOTAL'))  return 'totals';
  return 'h2h';
}

function betDescOf(o) {
  if (!o.market_label) return o.outcome_name || '';
  const ml = o.market_label.replace(/Â·/g, '·');
  const dot = ml.indexOf(' · ');
  return dot > 0 ? ml.slice(0, dot) : ml;
}

function decOdds(o) {
  if (o.odds_decimal && parseFloat(o.odds_decimal) > 1) return parseFloat(o.odds_decimal).toFixed(2) + 'x';
  let p = o.price_cents;
  if (!p && o.contracts > 0) p = Math.round((o.stake_usd||0) / o.contracts * 100);
  if (!p || p <= 0 || p >= 100) return '—';
  return (100 / p).toFixed(2) + 'x';
}

const _STATUS_BADGE = {
  settled_win:  '<span class="badge b-win">Win</span>',
  settled_loss: '<span class="badge b-loss">Loss</span>',
  void:         '<span class="badge b-void">Void</span>',
  pending:      '<span class="badge b-pending">Pending</span>',
  resting:      '<span class="badge b-pending">Resting</span>',
  filled:       '<span class="badge b-buy">Filled</span>',
  executed:     '<span class="badge b-buy">Filled</span>',
  cancelled:    '<span class="badge b-dry">Cancelled</span>',
};

function _sortByStartTime(arr) {
  return [...arr].sort((a, b) => {
    const da = a.commence_time ? new Date(a.commence_time) : parseTickerDate(a.ticker);
    const db = b.commence_time ? new Date(b.commence_time) : parseTickerDate(b.ticker);
    if (!da && !db) return 0;
    if (!da) return 1;
    if (!db) return -1;
    return db - da;
  });
}

// ---- STATS STATE ----
let _statsChart = null, _profitChart = null, _dailyPnlChart = null;
let _statsAllOrders = [];
let _statsFilter = 'all', _statsPeriod = 'all', _statsBetStatusFilter = 'all';
let _statsMonthFilter = 'all', _statsSubtab = 'overview';
let _statsBetSportFilter = 'all', _statsBetSubFilter = 'all';
let _statsMarketTypeFilter = 'all', _leagueMode = 'sports';
let _streakFilter = null, _winStreakBetIds = new Set(), _lossStreakBetIds = new Set();
let _betSortCol = 'placed', _betSortDir = 'desc';

function _applySortBets(arr) {
  const dir = _betSortDir === 'asc' ? 1 : -1;
  return [...arr].sort((a, b) => {
    let va, vb;
    switch (_betSortCol) {
      case 'placed': va = new Date(a.placed_at||0); vb = new Date(b.placed_at||0); break;
      case 'sport':  return dir * (sportLabel(a.sport_key)||'').localeCompare(sportLabel(b.sport_key)||'');
      case 'result': return dir * (a.status||'').localeCompare(b.status||'');
      case 'stake':  va = a.stake_usd||0; vb = b.stake_usd||0; break;
      case 'odds':   va = parseFloat(a.odds_decimal||0)||0; vb = parseFloat(b.odds_decimal||0)||0; break;
      case 'pnl':
        va = a.pnl_usd ?? (dir > 0 ? Infinity : -Infinity);
        vb = b.pnl_usd ?? (dir > 0 ? Infinity : -Infinity); break;
      default:
        va = new Date(a.placed_at||0); vb = new Date(b.placed_at||0);
    }
    return dir * (va - vb);
  });
}

function setBetSort(col) {
  if (_betSortCol === col) _betSortDir = _betSortDir === 'asc' ? 'desc' : 'asc';
  else { _betSortCol = col; _betSortDir = 'desc'; }
  renderStats(_statsAllOrders);
}
function resetBetSort() { _betSortCol = 'placed'; _betSortDir = 'desc'; renderStats(_statsAllOrders); }
function setMonthFilter(val) { _statsMonthFilter = val; renderStats(_statsAllOrders); }

function _populateMonthFilter(orders) {
  const sel = document.getElementById('month-filter');
  if (!sel) return;
  const months = new Set();
  for (const o of orders) {
    const d = new Date(o.placed_at);
    if (isNaN(d)) continue;
    months.add(d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0'));
  }
  const sorted = [...months].sort((a,b) => b.localeCompare(a));
  const current = sel.value;
  sel.innerHTML = '<option value="all">All months</option>' +
    sorted.map(m => {
      const [y, mo] = m.split('-');
      const label = new Date(parseInt(y), parseInt(mo)-1).toLocaleString('default', {month:'long', year:'numeric'});
      return `<option value="${m}"${m===current?' selected':''}>${label}</option>`;
    }).join('');
}

function toggleLeague() {
  const c = document.getElementById('league-container');
  const ch = document.getElementById('league-chevron');
  const hidden = c.style.display === 'none';
  c.style.display = hidden ? '' : 'none';
  ch.innerHTML = hidden ? '&#9660; hide' : '&#9658; show';
}
function setLeagueMode(mode) {
  _leagueMode = mode;
  document.getElementById('lmt-sports').classList.toggle('active', mode === 'sports');
  document.getElementById('lmt-league').classList.toggle('active', mode === 'league');
  document.getElementById('lmt-type').classList.toggle('active', mode === 'type');
  const titles = {sports:'Sports Breakdown', league:'League Breakdown', type:'Type Breakdown'};
  document.getElementById('league-card-title').textContent = titles[mode] || 'Breakdown';
  if (document.getElementById('league-container').style.display !== 'none') renderStats(_statsAllOrders);
}
const _marketTypeLabel = {
  h2h:'H2H', spreads:'Spread', totals:'O/U',
  corners:'Cornere', cards:'Kort', goalscorer:'Målscorer',
  player_props:'Spillere', method:'Metode', maps:'Maps', kills:'Kills',
};

function setStatsMarketType(f, btn) {
  _statsMarketTypeFilter = f;
  document.querySelectorAll('.market-type-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderStats(_statsAllOrders);
}

function _rebuildMarketTypeBtns(orders) {
  const sportFiltered = _statsFilter==='all' ? orders : orders.filter(o=>sportGroup(o.sport_key)===_statsFilter);
  const present = new Set(sportFiltered.map(o=>betMarketType(o)));
  const container = document.getElementById('market-type-btns');
  if (!container) return;
  container.innerHTML = '';
  const allBtn = document.createElement('button');
  allBtn.className = 'status-filter-btn market-type-btn' + (_statsMarketTypeFilter==='all'?' active':'');
  allBtn.textContent = 'All';
  allBtn.onclick = () => setStatsMarketType('all', allBtn);
  container.appendChild(allBtn);
  for (const mt of ['h2h','spreads','totals','corners','cards','goalscorer','player_props','method','maps','kills']) {
    if (!present.has(mt)) continue;
    const btn = document.createElement('button');
    btn.className = 'status-filter-btn market-type-btn' + (_statsMarketTypeFilter===mt?' active':'');
    btn.textContent = _marketTypeLabel[mt] || mt;
    btn.onclick = () => setStatsMarketType(mt, btn);
    container.appendChild(btn);
  }
  if (!present.has(_statsMarketTypeFilter) && _statsMarketTypeFilter!=='all') {
    _statsMarketTypeFilter = 'all';
    allBtn.classList.add('active');
  }
}
function _rebuildSportFilterBtns(orders) {
  const isManual = o => o.manual === true || (o.order_id||'').startsWith('manual-');
  const present = new Set(orders.map(o => sportGroup(o.sport_key)));
  if (orders.some(isManual)) present.add('manual');
  const container = document.getElementById('sport-filter-btns');
  if (!container) return;
  const allBtn = container.querySelector('button');
  container.innerHTML = '';
  container.appendChild(allBtn);
  for (const g of _sportGroupOrder.filter(g => present.has(g))) {
    const btn = document.createElement('button');
    btn.className = 'filter-btn' + (_statsFilter === g ? ' active' : '');
    btn.textContent = _sportGroupLabel[g] || g;
    btn.onclick = () => setStatsFilter(g, btn);
    container.appendChild(btn);
  }
  allBtn.classList.toggle('active', _statsFilter === 'all');
  _rebuildMarketTypeBtns(orders);
}
function setStatsFilter(f, btn) {
  _statsFilter = f;
  _statsMarketTypeFilter = 'all';
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  const sel = document.getElementById('bet-record-sport-select');
  if (sel) { sel.value = [...sel.options].find(o=>o.value===f) ? f : 'all'; _statsBetSportFilter = sel.value; _statsBetSubFilter = 'all'; }
  renderStats(_statsAllOrders);
}
function setStatsPeriod(p, btn) {
  _statsPeriod = p;
  document.querySelectorAll('.date-filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderStats(_statsAllOrders);
}
function setStatsBetFilter(f, btn) {
  _statsBetStatusFilter = f;
  document.querySelectorAll('.status-filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderStats(_statsAllOrders);
}
function setBetRecordSport(v) {
  _statsBetSportFilter = v; _statsBetSubFilter = 'all';
  const top = ['all','soccer','basketball','baseball','tennis','hockey','nfl','mma','esports'];
  _statsFilter = top.includes(v) ? v : 'all';
  document.querySelectorAll('.filter-btn').forEach(b => {
    b.classList.toggle('active', (b.getAttribute('onclick')||'').includes("'"+_statsFilter+"'"));
  });
  renderStats(_statsAllOrders);
}
function setBetRecordSub(v) { _statsBetSubFilter = v; renderStats(_statsAllOrders); }
function setStatsSubtab(tab, btn) {
  _statsSubtab = tab;
  document.querySelectorAll('.stats-subtab').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.getElementById('stats-ov').style.display = tab === 'overview' ? '' : 'none';
  document.getElementById('stats-bd').style.display = tab === 'bydate' ? '' : 'none';
  renderStats(_statsAllOrders);
}
function filterStreakBets(type) {
  _streakFilter = _streakFilter === type ? null : type;
  document.getElementById('st-win-streak-bets-chip').classList.toggle('active', _streakFilter === 'win');
  document.getElementById('st-loss-streak-bets-chip').classList.toggle('active', _streakFilter === 'loss');
  renderStats(_statsAllOrders);
}
function toggleDateGroup(uid) {
  const hdr = document.getElementById(uid+'-hdr'), body = document.getElementById(uid+'-body');
  const isOpen = body.classList.toggle('open');
  hdr.classList.toggle('open', isOpen);
}

function _renderByDate(filtered) {
  const byDate = {};
  for (const o of filtered) {
    const d = new Date(o.placed_at);
    const key = isNaN(d) ? 'unknown'
      : d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
    if (!byDate[key]) byDate[key] = [];
    byDate[key].push(o);
  }
  const dates = Object.keys(byDate).sort((a,b) => b.localeCompare(a));

  const ctx = document.getElementById('daily-pnl-chart').getContext('2d');
  if (_dailyPnlChart) { _dailyPnlChart.destroy(); _dailyPnlChart = null; }
  const chartDates = [...dates].filter(d=>d!=='unknown').reverse();
  let _running = 0;
  const dailyPnlArr = chartDates.map(d => {
    const settled = byDate[d].filter(o => ['settled_win','settled_loss'].includes(o.status));
    _running = Math.round((_running + settled.reduce((s,o) => s+(o.pnl_usd||0), 0))*100)/100;
    return _running;
  });
  if (chartDates.length) {
    const finalVal = dailyPnlArr[dailyPnlArr.length-1]||0;
    const lineColor = finalVal>=0?'#10b981':'#ef4444', fillColor = finalVal>=0?'rgba(16,185,129,.08)':'rgba(239,68,68,.08)';
    _dailyPnlChart = new Chart(ctx, {
      type:'line',
      data:{ labels:chartDates.map(d=>{ const [y,m,day]=d.split('-'); return new Date(parseInt(y),parseInt(m)-1,parseInt(day)).toLocaleDateString('en-GB',{month:'short',day:'numeric'}); }),
             datasets:[{data:dailyPnlArr,borderColor:lineColor,backgroundColor:fillColor,borderWidth:2,fill:true,tension:0.3,
               pointBackgroundColor:dailyPnlArr.map(v=>v>=0?'rgba(16,185,129,.9)':'rgba(239,68,68,.9)'),
               pointRadius:chartDates.length>40?0:4,pointHoverRadius:6}] },
      options:{ responsive:true,maintainAspectRatio:false,
        plugins:{legend:{display:false},tooltip:{backgroundColor:'#1a2235',borderColor:'#1e2d45',borderWidth:1,
          callbacks:{label:c=>(c.raw>=0?'+':'-')+Math.abs(c.raw).toFixed(0)+' kr'}}},
        scales:{x:{grid:{color:'rgba(30,45,69,.4)'},ticks:{color:'#64748b',maxRotation:35,maxTicksLimit:12}},
          y:{grid:{color:'rgba(30,45,69,.4)'},ticks:{color:'#64748b',callback:v=>(v>=0?'+':'-')+Math.abs(v).toFixed(0)+' kr'}}}},
    });
  }

  const subEl = document.getElementById('date-groups-sub');
  if (subEl) subEl.textContent = dates.length+' import batch'+(dates.length===1?'':'es')+' · '+filtered.length+' bet'+(filtered.length===1?'':'s');

  const container = document.getElementById('date-groups-container');
  if (!dates.length) { container.innerHTML='<div class="empty"><p style="color:var(--muted);font-size:13px">No bets yet</p></div>'; return; }

  container.innerHTML = dates.map(dateKey => {
    const bets = byDate[dateKey];
    const settled = bets.filter(o => ['settled_win','settled_loss'].includes(o.status));
    const wins = settled.filter(o=>o.status==='settled_win'), losses = settled.filter(o=>o.status==='settled_loss');
    const pnl = Math.round(settled.reduce((s,o)=>s+(o.pnl_usd||0),0)*100)/100;
    const wagered = settled.reduce((s,o)=>s+(o.stake_usd||0),0);
    const pnlHtml = settled.length ? `<span class="dg-pnl" style="color:${pnl>=0?'var(--green)':'var(--red)'}">${pnl>=0?'+':'-'}${Math.abs(pnl).toFixed(0)} kr</span>` : '';
    const wlHtml = settled.length ? `<span style="font-size:12px;color:var(--muted)">${wins.length}W-${losses.length}L</span>` : '';
    const wageredHtml = wagered>0 ? `<span style="font-size:12px;color:var(--muted)">${wagered.toFixed(0)} kr staked</span>` : '';
    const displayDate = dateKey==='unknown' ? 'No date' : new Date(...dateKey.split('-').map((v,i)=>i===1?parseInt(v)-1:parseInt(v))).toLocaleDateString('en-GB',{weekday:'short',month:'short',day:'numeric'});
    const betRowsHtml = bets.map(o => {
      const st = _STATUS_BADGE[o.status] || `<span class="badge b-dry">${o.status||'—'}</span>`;
      const opnl = o.pnl_usd;
      const pnlCell = opnl!=null ? `<span style="color:${opnl>=0?'var(--green)':'var(--red)'};font-weight:600">${opnl>=0?'+':'-'}${Math.abs(opnl).toFixed(0)} kr</span>` : '<span style="color:var(--muted)">—</span>';
      const matchup = o.market_label || o.ticker || '—';
      const accTag = o.bet_type ? `<span class="badge ${betTypeBadgeClass(o.bet_type)}" style="margin-right:4px">${o.bet_type}</span>` : '';
      return `<tr>
        <td><span class="badge b-sport">${sportLabel(o.sport_key)}</span></td>
        <td style="padding-top:6px;padding-bottom:6px"><div style="max-width:260px">
          ${accTag}<span style="font-size:12px;color:var(--text)">${matchup}</span>
        </div></td>
        <td>${st}</td>
        <td class="mono">${(o.stake_usd||0).toFixed(0)} kr</td>
        <td class="mono">${decOdds(o)}</td>
        <td class="mono">${pnlCell}</td>
      </tr>`;
    }).join('');
    const uid = 'dg-'+dateKey.replace(/-/g,'');
    return `<div>
      <div class="dg-row" id="${uid}-hdr" onclick="toggleDateGroup('${uid}')">
        <span class="dg-date">${displayDate}</span>
        <div class="dg-meta">
          <span style="font-size:12px;color:var(--accent)">${bets.length} bet${bets.length===1?'':'s'}</span>
          ${wlHtml}${wageredHtml}${pnlHtml}
        </div>
        <span class="dg-chevron">&#9654;</span>
      </div>
      <div class="dg-body" id="${uid}-body">
        <div class="tbl-scroll" style="padding-bottom:4px">
          <table class="tbl"><thead><tr>
            <th>Sport</th><th>Description</th><th>Result</th><th>Stake</th><th>Odds</th><th>P&amp;L</th>
          </tr></thead><tbody>${betRowsHtml}</tbody></table>
        </div>
      </div>
    </div>`;
  }).join('');
}

function renderStats(orders) {
  _rebuildSportFilterBtns(orders);
  const _toggleEl = document.getElementById('league-mode-toggle');
  const _titleEl  = document.getElementById('league-card-title');
  if (_toggleEl) _toggleEl.style.display = 'flex';
  const _modeTitle = {sports:'Sports Breakdown', league:'League Breakdown', type:'Type Breakdown'};
  if (_titleEl) _titleEl.textContent = (_statsFilter==='all'&&_leagueMode==='sports') ? 'Sports Breakdown' : (_modeTitle[_leagueMode]||'League Breakdown');

  _populateMonthFilter(orders);
  let periodOrders = orders;
  if (_statsMonthFilter !== 'all') {
    const [fy, fm] = _statsMonthFilter.split('-').map(Number);
    periodOrders = orders.filter(o=>{ const d=new Date(o.placed_at); return !isNaN(d)&&d.getFullYear()===fy&&d.getMonth()+1===fm; });
  } else if (_statsPeriod !== 'all') {
    const now = new Date(), todayStart = new Date(now.getFullYear(),now.getMonth(),now.getDate());
    if (_statsPeriod==='today') {
      const e=new Date(todayStart); e.setDate(e.getDate()+1);
      periodOrders = orders.filter(o=>{ const d=new Date(o.placed_at); return d>=todayStart&&d<e; });
    } else if (_statsPeriod==='yesterday') {
      const s=new Date(todayStart); s.setDate(s.getDate()-1);
      periodOrders = orders.filter(o=>{ const d=new Date(o.placed_at); return d>=s&&d<todayStart; });
    } else if (_statsPeriod==='week') {
      const s=new Date(todayStart); const day=s.getDay(); s.setDate(s.getDate()-(day===0?6:day-1));
      periodOrders = orders.filter(o=>new Date(o.placed_at)>=s);
    } else if (_statsPeriod==='month') {
      const s=new Date(now.getFullYear(),now.getMonth(),1);
      periodOrders = orders.filter(o=>new Date(o.placed_at)>=s);
    }
  }

  const isManual = o => o.manual===true || (o.order_id||'').startsWith('manual-');
  let filtered = _statsFilter==='all' ? periodOrders
    : _statsFilter==='manual' ? periodOrders.filter(isManual)
    : periodOrders.filter(o=>sportGroup(o.sport_key)===_statsFilter);
  if (_statsMarketTypeFilter!=='all') filtered = filtered.filter(o=>betMarketType(o)===_statsMarketTypeFilter);
  if (_statsBetSubFilter!=='all') filtered = filtered.filter(o=>o.sport_key===_statsBetSubFilter);

  const settled    = filtered.filter(o=>['settled_win','settled_loss'].includes(o.status));
  const wins       = settled.filter(o=>o.status==='settled_win');
  const losses     = settled.filter(o=>o.status==='settled_loss');
  const voids      = filtered.filter(o=>o.status==='void');
  const open       = filtered.filter(o=>['pending','resting','filled','executed'].includes(o.status));
  const totalPnl   = settled.reduce((s,o)=>s+(o.pnl_usd||0),0);
  const settledWag = settled.reduce((s,o)=>s+(o.stake_usd||0),0);
  const winRate    = settled.length ? wins.length/settled.length : null;
  const roi        = settledWag>0 ? totalPnl/settledWag : null;

  document.getElementById('st-total').textContent = settled.length||'0';
  document.getElementById('st-wl').textContent = settled.length ? wins.length+'-'+losses.length : '—';
  document.getElementById('st-open').textContent = open.length||'0';
  document.getElementById('st-void').textContent = voids.length||'0';

  // Streaks
  const settledAsc = [...settled].sort((a,b)=>new Date(a.placed_at)-new Date(b.placed_at));
  let maxWinBets=0,maxLossBets=0,bestWinIds=[],bestLossIds=[],curWinBets=0,curLossBets=0,curWinIds=[],curLossIds=[];
  for (const o of settledAsc) {
    if (o.status==='settled_win') {
      curWinBets++; curWinIds.push(o.order_id);
      if (curWinBets>maxWinBets){maxWinBets=curWinBets;bestWinIds=[...curWinIds];}
      curLossBets=0;curLossIds=[];
    } else {
      curLossBets++;curLossIds.push(o.order_id);
      if (curLossBets>maxLossBets){maxLossBets=curLossBets;bestLossIds=[...curLossIds];}
      curWinBets=0;curWinIds=[];
    }
  }
  _winStreakBetIds=new Set(bestWinIds); _lossStreakBetIds=new Set(bestLossIds);

  const dayPnl = {};
  for (const o of settled) {
    const d=new Date(o.placed_at); if(isNaN(d))continue;
    const k=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
    dayPnl[k]=(dayPnl[k]||0)+(o.pnl_usd||0);
  }
  const dayVals=Object.values(dayPnl);
  const bestDay=dayVals.length?Math.max(...dayVals):null;
  const worstDay=dayVals.length?Math.min(...dayVals):null;

  document.getElementById('st-win-streak-bets').textContent=maxWinBets||'—';
  document.getElementById('st-loss-streak-bets').textContent=maxLossBets||'—';
  document.getElementById('st-winrate').textContent=winRate!=null?(winRate*100).toFixed(1)+'%':'—';
  document.getElementById('st-wagered').textContent=settledWag>0?Math.round(settledWag).toLocaleString('no-NO')+' kr':'—';
  document.getElementById('st-best-day').textContent=bestDay!=null&&bestDay>0?'+'+Math.round(bestDay).toLocaleString('no-NO')+' kr':'—';
  document.getElementById('st-worst-day').textContent=worstDay!=null&&worstDay<0?'-'+Math.round(Math.abs(worstDay)).toLocaleString('no-NO')+' kr':'—';

  const roiEl=document.getElementById('st-roi');
  if (roi!=null){roiEl.textContent=(roi>=0?'+':'')+(roi*100).toFixed(1)+'%';roiEl.className='val '+(roi>=0?'g':'r');}
  else {roiEl.textContent='—';roiEl.className='val';}

  const pnlEl=document.getElementById('st-pnl');
  if (settled.length){
    pnlEl.textContent=(totalPnl>=0?'+':'-')+Math.round(Math.abs(totalPnl)).toLocaleString('no-NO')+' kr';
    pnlEl.className='val '+(totalPnl>=0?'g':'r');
  } else {pnlEl.textContent='—';pnlEl.className='val';}

  if (_statsSubtab==='bydate'){_renderByDate(filtered);return;}

  // Sport chart
  const settledF=filtered.filter(o=>o.pnl_usd!=null&&['settled_win','settled_loss'].includes(o.status));
  const pnlMap={};
  const chartTitle=_statsFilter==='all'?'Profit by Sport':'Profit by League';
  for (const o of settledF) {
    const lbl=_statsFilter==='all'
      ? (_sportGroupLabel[sportGroup(o.sport_key)]||sportLabel(o.sport_key))
      : sportLabel(o.sport_key);
    pnlMap[lbl]=(pnlMap[lbl]||0)+(o.pnl_usd||0);
  }
  const sportEntries=Object.entries(pnlMap).sort((a,b)=>b[1]-a[1]);
  _renderSportChart(sportEntries.map(e=>e[0]),sportEntries.map(e=>e[1]),chartTitle);
  _renderProfitChart(settled);

  // Breakdown table
  const showSports=_statsFilter==='all'&&_leagueMode==='sports';
  const showType=_leagueMode==='type';
  const ld={};
  for (const o of filtered) {
    if (!['settled_win','settled_loss'].includes(o.status)) continue;
    let k;
    if (showType) k=betMarketType(o)||'h2h';
    else if (showSports) k=sportGroup(o.sport_key)||'unknown';
    else k=o.sport_key||'unknown';
    if (!ld[k]) ld[k]={bets:0,wins:0,losses:0,pnl:0,wagered:0};
    ld[k].bets++; ld[k].wagered+=(o.stake_usd||0);
    if (o.status==='settled_win'){ld[k].wins++;ld[k].pnl+=(o.pnl_usd||0);}
    if (o.status==='settled_loss'){ld[k].losses++;ld[k].pnl+=(o.pnl_usd||0);}
  }
  const maxB=Math.max(...Object.values(ld).map(d=>d.bets),1);
  const breakdownRows=Object.entries(ld).sort((a,b)=>{
    const ra=a[1].wagered>0?a[1].pnl/a[1].wagered:-Infinity;
    const rb=b[1].wagered>0?b[1].pnl/b[1].wagered:-Infinity;
    return rb-ra;
  }).map(([sk,d])=>{
    const wr=d.wins+d.losses?(d.wins/(d.wins+d.losses)*100).toFixed(0)+'%':'—';
    const roiVal=d.wagered>0?d.pnl/d.wagered:null;
    const roiStr=roiVal!=null?`<span style="color:${roiVal>=0?'var(--green)':'var(--red)'}">${roiVal>=0?'+':''}${(roiVal*100).toFixed(1)}%</span>`:'—';
    const bw=Math.round(d.bets/maxB*100);
    let lbl;
    if (showType) lbl=_marketTypeLabel[sk]||sk;
    else if (showSports) lbl=_sportGroupLabel[sk]||sk;
    else lbl=sportLabel(sk);
    const badgeClass=showType?'b-dry':'b-sport';
    return `<tr>
      <td><span class="badge ${badgeClass}">${lbl}</span></td>
      <td class="mono">${d.bets}</td><td class="mono">${wr}</td>
      <td class="mono">${Math.round(d.wagered).toLocaleString('no-NO')} kr</td>
      <td class="mono">${roiStr}</td>
      <td class="mono" style="color:${d.pnl>=0?'var(--green)':'var(--red)'}">${d.pnl>=0?'+':'-'}${Math.round(Math.abs(d.pnl)).toLocaleString('no-NO')} kr</td>
      <td style="min-width:80px"><div style="background:rgba(59,130,246,.1);border-radius:3px;height:6px">
        <div style="background:var(--accent);border-radius:3px;height:6px;width:${bw}%"></div></div></td>
    </tr>`;
  }).join('');
  const firstColLabel=showType?'Type':showSports?'Sport':'League';
  document.getElementById('league-container').innerHTML=breakdownRows
    ?`<div class="tbl-scroll"><table class="tbl"><thead><tr>
        <th>${firstColLabel}</th><th>Bets</th><th>Win%</th><th>Wagered</th><th>ROI</th><th>P&amp;L</th><th>Vol</th>
      </tr></thead><tbody>${breakdownRows}</tbody></table></div>`
    :'<div class="empty"><p style="color:var(--muted);font-size:13px">No bets for this filter</p></div>';

  // Sub-filter select (leagues within sport)
  const subSel=document.getElementById('bet-record-sub-select');
  if (subSel) {
    if (_statsBetSportFilter!=='all') {
      const keys=[...new Set(filtered.filter(o=>sportGroup(o.sport_key)===_statsBetSportFilter).map(o=>o.sport_key))].sort();
      subSel.innerHTML='<option value="all">All Leagues</option>'+
        keys.map(k=>`<option value="${k}"${k===_statsBetSubFilter?' selected':''}>${sportLabel(k)}</option>`).join('');
      subSel.disabled=false;
    } else {
      subSel.innerHTML='<option value="all">All Leagues</option>'; subSel.disabled=true;
    }
  }

  // Bet record
  const _openSt=['pending','resting','filled','executed'];
  const _settledSt=['settled_win','settled_loss','void'];
  let betDisplayed=filtered;
  if (_statsBetStatusFilter==='open')    betDisplayed=betDisplayed.filter(o=>_openSt.includes(o.status));
  if (_statsBetStatusFilter==='settled') betDisplayed=betDisplayed.filter(o=>_settledSt.includes(o.status));
  if (_statsBetSportFilter==='manual')   betDisplayed=betDisplayed.filter(o=>isManual(o));
  else if (_statsBetSportFilter!=='all') betDisplayed=betDisplayed.filter(o=>sportGroup(o.sport_key)===_statsBetSportFilter);
  if (_statsBetSubFilter!=='all')        betDisplayed=betDisplayed.filter(o=>o.sport_key===_statsBetSubFilter);
  if (_streakFilter==='win')  betDisplayed=betDisplayed.filter(o=>_winStreakBetIds.has(o.order_id));
  if (_streakFilter==='loss') betDisplayed=betDisplayed.filter(o=>_lossStreakBetIds.has(o.order_id));

  const streakSuffix=_streakFilter==='win'?' · win streak':_streakFilter==='loss'?' · loss streak':'';
  const subEl=document.getElementById('st-bets-sub');
  if (subEl) subEl.textContent=betDisplayed.length+' bet'+(betDisplayed.length===1?'':'s')+streakSuffix;

  const sortedBets=_applySortBets(betDisplayed);
  const BET_LIMIT=100;
  const betsToShow=sortedBets.slice(0,BET_LIMIT);
  const hiddenBets=sortedBets.length-betsToShow.length;
  const betRows=betsToShow.map(o=>{
    const st=_STATUS_BADGE[o.status]||`<span class="badge b-dry">${o.status||'—'}</span>`;
    const pnl=o.pnl_usd;
    const pnlCell=pnl!=null?`<span style="color:${pnl>=0?'var(--green)':'var(--red)'};font-weight:600">${pnl>=0?'+':'-'}${Math.round(Math.abs(pnl)).toLocaleString('no-NO')} kr</span>`:'<span style="color:var(--muted)">—</span>';
    const matchup=o.market_label||o.ticker||'—';
    const accTag=o.bet_type?`<span class="badge ${betTypeBadgeClass(o.bet_type)}" style="margin-right:4px">${o.bet_type}</span>`:'';
    const mtBadge=o.market_type&&o.market_type!=='h2h'?`<span class="badge b-dry" style="font-size:10px;margin-left:4px">${o.market_type}</span>`:'';
    const gradeCell=_openSt.includes(o.status)?`<span style="display:flex;gap:4px">
      <button onclick="gradeBet(this,'${o.order_id}','win')" style="padding:3px 8px;border-radius:5px;border:1px solid rgba(16,185,129,.4);background:rgba(16,185,129,.12);color:var(--green);cursor:pointer;font-size:11px;font-weight:600">Won</button>
      <button onclick="gradeBet(this,'${o.order_id}','loss')" style="padding:3px 8px;border-radius:5px;border:1px solid rgba(239,68,68,.4);background:rgba(239,68,68,.12);color:var(--red);cursor:pointer;font-size:11px;font-weight:600">Lost</button>
    </span>`:'';
    return `<tr>
      <td style="color:var(--muted);font-size:12px;white-space:nowrap">${fmtTime(o.placed_at)}</td>
      <td><span class="badge b-sport">${sportLabel(o.sport_key)}</span></td>
      <td style="padding-top:6px;padding-bottom:6px"><div style="max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${accTag}${matchup}${mtBadge}</div></td>
      <td>${st}</td>
      <td class="mono">${Math.round(o.stake_usd||0).toLocaleString('no-NO')} kr</td>
      <td class="mono" style="color:var(--muted)">${decOdds(o)}</td>
      <td class="mono">${pnlCell}</td>
      <td>${gradeCell}</td>
    </tr>`;
  }).join('');

  const _bth=(lbl,col)=>{
    const active=_betSortCol===col;
    const icon=active?(_betSortDir==='asc'?'▲':'▼'):'⇅';
    return `<th onclick="setBetSort('${col}')" style="cursor:pointer;user-select:none;white-space:nowrap${active?';color:var(--text)':''}">${lbl} <span style="font-size:9px;opacity:${active?1:.4}">${icon}</span></th>`;
  };
  const thead=`<tr>${_bth('Date','placed')}<th>Sport</th><th>Description</th>${_bth('Result','result')}${_bth('Stake','stake')}${_bth('Odds','odds')}${_bth('P&L','pnl')}<th>Grade</th></tr>`;
  document.getElementById('bet-sort-reset-btn').classList.toggle('active',_betSortCol!=='placed'||_betSortDir!=='desc');
  const hiddenNote=hiddenBets>0?`<div style="font-size:12px;color:var(--muted);margin-top:10px;text-align:center">Showing latest ${BET_LIMIT} of ${sortedBets.length} bets</div>`:'';
  document.getElementById('st-bets-container').innerHTML=betRows
    ?`<div class="tbl-scroll"><table class="tbl"><thead>${thead}</thead><tbody>${betRows}</tbody></table></div>${hiddenNote}`
    :'<div class="empty"><p style="color:var(--muted);font-size:13px">No bets yet — import some data</p></div>';
}

function _renderSportChart(labels,data,title) {
  document.getElementById('sport-chart-title').textContent=title||'Profit by Sport';
  const ctx=document.getElementById('sport-chart').getContext('2d');
  if (_statsChart){_statsChart.destroy();_statsChart=null;}
  if (!labels.length) return;
  _statsChart=new Chart(ctx,{type:'bar',data:{labels,datasets:[{data,
    backgroundColor:data.map(v=>v>=0?'rgba(16,185,129,.7)':'rgba(239,68,68,.7)'),
    borderColor:data.map(v=>v>=0?'#10b981':'#ef4444'),borderWidth:1,borderRadius:4}]},
    options:{responsive:true,maintainAspectRatio:false,
      plugins:{legend:{display:false},tooltip:{backgroundColor:'#1a2235',borderColor:'#1e2d45',borderWidth:1,
        callbacks:{label:c=>(c.raw>=0?'+':'-')+Math.round(Math.abs(c.raw)).toLocaleString('no-NO')+' kr'}}},
      scales:{x:{grid:{color:'rgba(30,45,69,.4)'},ticks:{color:'#64748b',maxRotation:35}},
        y:{grid:{color:'rgba(30,45,69,.4)'},ticks:{color:'#64748b',callback:v=>(v>=0?'+':'-')+Math.abs(v).toFixed(0)+' kr'},beginAtZero:true}}}});
}
function _renderProfitChart(settled) {
  const ctx=document.getElementById('profit-chart').getContext('2d');
  if (_profitChart){_profitChart.destroy();_profitChart=null;}
  const sorted=[...settled].filter(o=>o.pnl_usd!=null).sort((a,b)=>new Date(a.placed_at)-new Date(b.placed_at));
  if (!sorted.length) return;
  let running=0; const labels=[],data=[],ptColors=[];
  for (const o of sorted) {
    running=Math.round((running+(o.pnl_usd||0))*100)/100;
    labels.push(fmtDate(o.placed_at)); data.push(running);
    ptColors.push(running>=0?'rgba(16,185,129,.9)':'rgba(239,68,68,.9)');
  }
  const finalPnl=data[data.length-1]||0;
  _profitChart=new Chart(ctx,{type:'line',data:{labels,datasets:[{data,
    borderColor:finalPnl>=0?'#10b981':'#ef4444',backgroundColor:finalPnl>=0?'rgba(16,185,129,.08)':'rgba(239,68,68,.08)',
    borderWidth:2,fill:true,tension:0.3,pointBackgroundColor:ptColors,pointRadius:sorted.length>40?0:3,pointHoverRadius:5}]},
    options:{responsive:true,maintainAspectRatio:false,
      plugins:{legend:{display:false},tooltip:{backgroundColor:'#1a2235',borderColor:'#1e2d45',borderWidth:1,
        callbacks:{label:c=>(c.parsed.y>=0?'+':'-')+Math.round(Math.abs(c.parsed.y)).toLocaleString('no-NO')+' kr'}}},
      scales:{x:{grid:{color:'rgba(30,45,69,.4)'},ticks:{color:'#64748b',maxRotation:35,maxTicksLimit:10}},
        y:{grid:{color:'rgba(30,45,69,.4)'},ticks:{color:'#64748b',callback:v=>(v>=0?'+':'-')+Math.abs(v).toFixed(0)+' kr'}}}}});
}

async function gradeBet(btn,orderId,result) {
  btn.disabled=true;
  try {
    const res=await fetch('/api/grade',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({order_id:orderId,result})});
    const d=await res.json();
    if (!d.ok){alert('Grade failed: '+(d.error||'unknown'));btn.disabled=false;return;}
    await loadStats();
  } catch(e){alert('Error: '+e.message);btn.disabled=false;}
}

async function loadStats() {
  try {
    const res=await fetch('/api/stats');
    const d=await res.json();
    _statsAllOrders=d.orders||[];
    renderStats(_statsAllOrders);
  } catch(e) {
    document.getElementById('st-bets-container').innerHTML=`<div class="empty"><p style="color:var(--red)">Error: ${e.message}</p></div>`;
  }
}

// ---- IMPORT ----
function renderImportLastBets() {
  const el=document.getElementById('import-last5');
  if (!el) return;
  const orders=(_statsAllOrders||[]).slice().sort((a,b)=>new Date(b.placed_at||0)-new Date(a.placed_at||0)).slice(0,5).reverse();
  if (!orders.length){el.innerHTML='';return;}
  const rows=orders.map(o=>{
    const pnl=o.pnl_usd||0;
    const pnlColor=pnl>0?'var(--green)':pnl<0?'var(--red)':'var(--muted)';
    const bt=o.bet_type?`<span class="badge ${betTypeBadgeClass(o.bet_type)}" style="margin-right:4px">${o.bet_type}</span>`:'';
    return `<tr>
      <td>${bt}</td>
      <td style="font-size:12px;color:var(--muted)">${sportLabel(o.sport_key)}</td>
      <td style="font-size:12px;max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${o.market_label||'—'}</td>
      <td class="mono" style="color:var(--muted)">${o.odds_decimal?parseFloat(o.odds_decimal).toFixed(2)+'x':'—'}</td>
      <td class="mono">${Math.round(o.stake_usd||0).toLocaleString('no-NO')} kr</td>
      <td class="mono" style="color:${pnlColor}">${pnl>0?'+':pnl<0?'-':''}${Math.round(Math.abs(pnl)).toLocaleString('no-NO')} kr</td>
    </tr>`;
  }).join('');
  el.innerHTML=`<div style="margin-bottom:10px">
    <div style="font-size:12px;font-weight:600;color:var(--muted);margin-bottom:6px;text-transform:uppercase;letter-spacing:.05em">Last 5 entries — continue from here</div>
    <div class="tbl-scroll"><table class="tbl" style="opacity:.75">
      <thead><tr><th>Type</th><th>Sport</th><th>Description</th><th>Odds</th><th>Stake</th><th>P&amp;L</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div>
  </div>`;
}

function parseNum(s) {
  if (s==null) return NaN;
  return parseFloat(String(s).replace(/\s/g,'').replace(',','.'));
}

function parseImportRows(text) {
  let _rid=0;
  return text.split('\n').filter(l=>l.trim()).map((line,idx)=>{
    const cols=line.split('\t').map(s=>s.trim());
    if (cols.length<6) return {_error:`Row ${idx+1}: got ${cols.length} columns, need at least 6`};
    const [betType,sportLeague,sportMarket,description,col4,col5,col6]=cols;
    // Odds column is optional — detect by checking if col4 looks like stake/pnl or odds
    let oddsStr, stakeStr, pnlStr;
    if (cols.length>=7) {
      [oddsStr,stakeStr,pnlStr]=[col4,col5,col6];
    } else {
      // 6 columns: no odds
      [oddsStr,stakeStr,pnlStr]=['',col4,col5];
    }
    const odds=oddsStr?parseNum(oddsStr):null;
    const stake=stakeStr?parseNum(stakeStr):0, pnl=parseNum(pnlStr);
    if (oddsStr&&isNaN(odds)) return {_error:`Row ${idx+1}: can't parse odds ("${oddsStr}")`};
    if (isNaN(stake)||isNaN(pnl)) return {_error:`Row ${idx+1}: can't parse numbers (stake:"${stakeStr}" pnl:"${pnlStr}")`};
    const warns=[];
    if (stake===0) warns.push('No stake');
    if (odds!==null && odds<1.01) warns.push('Odds < 1.01');
    if (odds!==null && odds>100) warns.push('Odds > 100');
    if (stake>0 && Math.abs(pnl)/stake>50) warns.push('P&L > 50× stake');
    if (!description.trim()) warns.push('No description');
    return {betType,sportLeague,sportMarket,description,odds,stake,pnl,_warns:warns.length?warns:null,_id:_rid++};
  });
}

function previewImport() {
  const text=document.getElementById('import-input').value.trim();
  const statusEl=document.getElementById('import-status');
  const preview=document.getElementById('import-preview');
  if (!text){statusEl.textContent='Paste some rows first';return;}

  const rows=parseImportRows(text);
  const errors=rows.filter(r=>r._error);
  const valid=rows.filter(r=>!r._error);
  const warned=valid.filter(r=>r._warns);
  statusEl.textContent=`${valid.length} valid${warned.length?' ('+warned.length+' flagged)':''}${errors.length?', '+errors.length+' error'+(errors.length===1?'':'s'):''}`;

  let html='';
  if (errors.length) html+=`<div style="color:var(--red);font-size:12px;margin:10px 0;font-family:monospace">${errors.map(e=>e._error).join('<br>')}</div>`;
  if (!valid.length){preview.innerHTML=html;return;}

  const PREVIEW_LIMIT=30;
  const clean=valid.filter(r=>!r._warns);
  const showRows=[...warned,...clean.slice(0,PREVIEW_LIMIT)].sort((a,b)=>valid.indexOf(a)-valid.indexOf(b));
  const hiddenClean=Math.max(0,clean.length-PREVIEW_LIMIT);

  const tableRows=showRows.map((r)=>{
    const pnlColor=r.pnl>0?'var(--green)':r.pnl<0?'var(--red)':'var(--muted)';
    const result=r.pnl>0?'Win':r.pnl<0?'Loss':'Void';
    const rowStyle=r._warns?'background:rgba(245,158,11,.08);outline:1px solid rgba(245,158,11,.3)':'';
    const warnCell=r._warns?`<td style="font-size:10px;color:var(--yellow)">${r._warns.join(', ')}</td>`:'<td></td>';
    return `<tr data-id="${r._id}" style="${rowStyle}">
      <td><span class="badge ${betTypeBadgeClass(r.betType)}">${r.betType}</span></td>
      <td style="font-size:12px">${r.sportLeague}</td>
      <td style="font-size:12px">${r.description||'<span style="color:var(--muted)">—</span>'}</td>
      <td class="mono">${r.odds!=null?r.odds.toFixed(2)+'x':'—'}</td>
      <td class="mono">${Math.round(r.stake).toLocaleString('no-NO')} kr</td>
      <td class="mono" style="color:${pnlColor}">${r.pnl>0?'+':r.pnl<0?'-':''}${Math.round(Math.abs(r.pnl)).toLocaleString('no-NO')} kr</td>
      <td style="color:${pnlColor};font-weight:600;font-size:12px">${result}</td>
      ${warnCell}
      <td><button onclick="removeImportRow(this)" style="background:none;border:none;color:var(--muted);cursor:pointer;font-size:16px;padding:0 4px;line-height:1" title="Remove row">×</button></td>
    </tr>`;
  }).join('');

  const totalStake=valid.reduce((s,r)=>s+r.stake,0);
  const totalPnl=valid.reduce((s,r)=>s+r.pnl,0);
  const totalPnlColor=totalPnl>0?'var(--green)':totalPnl<0?'var(--red)':'var(--muted)';
  const tfoot=`<tfoot><tr id="import-tfoot-row" style="border-top:2px solid var(--border);font-weight:600">
    <td id="import-total-label" colspan="4" style="padding-top:8px;color:var(--muted);font-size:12px">Total (${valid.length} bet${valid.length===1?'':'s'})</td>
    <td id="import-total-stake" class="mono" style="padding-top:8px">${Math.round(totalStake).toLocaleString('no-NO')} kr</td>
    <td id="import-total-pnl" class="mono" style="padding-top:8px;color:${totalPnlColor}">${totalPnl>0?'+':totalPnl<0?'-':''}${Math.round(Math.abs(totalPnl)).toLocaleString('no-NO')} kr</td>
    <td></td><td></td><td></td>
  </tr></tfoot>`;
  const removeFlaggedBtn=warned.length?`<button onclick="removeAllFlagged()" class="filter-btn" style="margin-top:14px;border-color:rgba(245,158,11,.5);color:var(--yellow)">Remove all flagged (${warned.length})</button>`:'';
  const hiddenNote=hiddenClean>0?`<div style="font-size:12px;color:var(--muted);margin-top:8px">+ ${hiddenClean} more clean row${hiddenClean===1?'':'s'} not shown</div>`:'';
  html+=`<div class="tbl-scroll" style="margin-top:16px">
    <table class="tbl"><thead><tr>
      <th>Type</th><th>Sport/League</th><th>Description</th><th>Odds</th><th>Stake</th><th>P&amp;L</th><th>Result</th><th>Flags</th><th></th>
    </tr></thead><tbody>${tableRows}</tbody>${tfoot}</table></div>
    ${hiddenNote}
    <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:14px">
      <button id="import-confirm-btn" onclick="confirmImport()" class="filter-btn active">Import ${valid.length} bet${valid.length===1?'':'s'}</button>
      ${removeFlaggedBtn}
    </div>`;

  preview.innerHTML=html;
  window._pendingImport=valid;
}

function _updateImportTotals() {
  const p=window._pendingImport||[];
  const totalStake=p.reduce((s,r)=>s+r.stake,0);
  const totalPnl=p.reduce((s,r)=>s+r.pnl,0);
  const pnlColor=totalPnl>0?'var(--green)':totalPnl<0?'var(--red)':'var(--muted)';
  const lbl=document.getElementById('import-total-label');
  const stk=document.getElementById('import-total-stake');
  const pnlEl=document.getElementById('import-total-pnl');
  const btn=document.getElementById('import-confirm-btn');
  if (lbl) lbl.textContent=`Total (${p.length} bet${p.length===1?'':'s'})`;
  if (stk) stk.textContent=Math.round(totalStake).toLocaleString('no-NO')+' kr';
  if (pnlEl){pnlEl.style.color=pnlColor;pnlEl.textContent=(totalPnl>0?'+':totalPnl<0?'-':'')+Math.round(Math.abs(totalPnl)).toLocaleString('no-NO')+' kr';}
  if (btn) btn.textContent=`Import ${p.length} bet${p.length===1?'':'s'}`;
}

function removeImportRow(btn) {
  const tr=btn.closest('tr');
  const id=parseInt(tr.dataset.id);
  window._pendingImport=(window._pendingImport||[]).filter(r=>r._id!==id);
  tr.remove();
  _updateImportTotals();
}

function removeAllFlagged() {
  const flagged=new Set((window._pendingImport||[]).filter(r=>r._warns).map(r=>r._id));
  flagged.forEach(id=>{const tr=document.querySelector(`tr[data-id="${id}"]`);if(tr)tr.remove();});
  window._pendingImport=(window._pendingImport||[]).filter(r=>!r._warns);
  document.querySelectorAll('#import-preview button[onclick="removeAllFlagged()"]').forEach(b=>b.remove());
  _updateImportTotals();
}

async function confirmImport() {
  const rows=window._pendingImport;
  if (!rows||!rows.length) return;
  const btn=document.querySelector('#import-preview button');
  if (btn){btn.disabled=true;btn.textContent='Importing...';}
  try {
    const res=await fetch('/api/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({rows})});
    const d=await res.json();
    document.getElementById('import-status').textContent=`✓ Imported ${d.imported} bet${d.imported===1?'':'s'}${d.skipped?' ('+d.skipped+' duplicates skipped)':''}`;
    document.getElementById('import-preview').innerHTML='';
    document.getElementById('import-input').value='';
    window._pendingImport=null;
    switchTab('stats', document.querySelector('.tab-btn'));
    await loadStats();
  } catch(e) {
    document.getElementById('import-status').textContent='Error: '+e.message;
    if (btn){btn.disabled=false;btn.textContent=`Import ${rows.length} bets`;}
  }
}

function clearImport() {
  document.getElementById('import-input').value='';
  document.getElementById('import-preview').innerHTML='';
  document.getElementById('import-status').textContent='';
  window._pendingImport=null;
}

if (location.hash) switchTab(location.hash.replace('#', ''));
window.addEventListener('load', loadStats);
</script>
</body>
</html>"""

# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def index():
    return HTML


@app.get("/api/stats")
async def get_stats() -> dict:
    return {"orders": _read_orders()}


@app.post("/api/grade")
async def grade_bet(req: Request) -> dict:
    body = await req.json()
    order_id = body.get("order_id")
    result   = body.get("result")
    if not order_id or result not in ("win", "loss"):
        return JSONResponse({"ok": False, "error": "order_id and result (win|loss) required"}, status_code=400)
    if not ORDERS_FILE.exists():
        return JSONResponse({"ok": False, "error": "orders file not found"}, status_code=404)

    lines = ORDERS_FILE.read_text(encoding="utf-8").splitlines()
    updated = False
    out: list[str] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            out.append(line)
            continue
        if o.get("order_id") == order_id:
            stake = o.get("stake_usd", 0) or 0
            odds  = float(o.get("odds_decimal") or 0)
            if result == "win":
                o["pnl_usd"] = round(stake * (odds - 1), 2) if odds > 1 else round(stake, 2)
                o["status"]  = "settled_win"
            else:
                o["pnl_usd"] = round(-stake, 2)
                o["status"]  = "settled_loss"
            updated = True
        out.append(json.dumps(o))

    if not updated:
        return JSONResponse({"ok": False, "error": f"order {order_id!r} not found"}, status_code=404)
    ORDERS_FILE.write_text("\n".join(out) + "\n", encoding="utf-8")
    return {"ok": True}


@app.post("/api/import")
async def import_bets(req: Request) -> dict:
    body = await req.json()
    rows = body.get("rows", [])

    now   = datetime.now(timezone.utc)
    total = len(rows)
    ts    = int(now.timestamp() * 1000)

    imported = 0

    with ORDERS_FILE.open("a", encoding="utf-8") as f:
        for idx, row in enumerate(rows):
            pnl   = float(row["pnl"])
            stake = float(row["stake"])
            odds  = float(row["odds"]) if row.get("odds") is not None else None
            label = row.get("description", "").strip()
            bt    = row.get("betType", "").strip()
            sl    = row.get("sportLeague", "").strip()
            sm    = row.get("sportMarket", "").strip()

            if pnl > 0:
                status = "settled_win"
            elif pnl < 0:
                status = "settled_loss"
            else:
                status = "void"

            oid = f"hist-{ts}-{idx}"

            entry: dict = {
                "order_id":    oid,
                "status":      status,
                "stake_usd":   stake,
                "pnl_usd":     pnl if pnl != 0 else 0.0,
                "odds_decimal": odds,  # None if not provided
                "sport_key":   parse_sport_key(sl),
                "market_type": parse_market_type(sm),
                "market_label": label,
                "bet_type":    bt,
                "placed_at":   (now - timedelta(seconds=(total - 1 - idx))).isoformat(),
                "side":        "yes",
                "ev_pct":      None,
                "manual":      False,
            }
            f.write(json.dumps(entry) + "\n")
            imported += 1

    _log.info("Import: %d imported", imported)
    return {"imported": imported, "skipped": 0}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _read_orders() -> list[dict]:
    if not ORDERS_FILE.exists():
        return []
    by_id: dict[str, dict] = {}
    with ORDERS_FILE.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
                oid = o.get("order_id") or f"auto__{o.get('placed_at','')}"
                by_id[oid] = o
            except json.JSONDecodeError:
                continue
    return list(by_id.values())


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8082, log_level="info")
