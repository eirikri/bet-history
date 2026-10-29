"""
Bet History Dashboard
=====================
Run: python dashboard.py
Open: http://localhost:8082
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

app = FastAPI(title="Bet History", docs_url=None, redoc_url=None)

DB_DIR = Path(__file__).parent / "db"
DB_DIR.mkdir(exist_ok=True)
ORDERS_FILE = DB_DIR / "orders.jsonl"
QB_GAMES_FILE = DB_DIR / "qb_games.jsonl"
SCHEDULE_FILE = DB_DIR / "schedule.jsonl"
PL_SCHEDULE_FILE = DB_DIR / "pl_schedule.jsonl"
PL_UNDERS_FILE = DB_DIR / "pl_unders.jsonl"
PL_UNDERS_CATEGORIES = ("goals", "corners", "bookings")
PL_UNDERS_STAKE_NOK = 500
NFL_QB_BETS_FILE = DB_DIR / "nfl_qb_bets.jsonl"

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
.nfl-lbl{display:block;font-size:11px;color:var(--muted);margin-bottom:4px;text-transform:uppercase;letter-spacing:.5px}
.nfl-input{width:100%;padding:8px 10px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px}
.nfl-icon-btn{background:none;border:none;cursor:pointer;font-size:13px;padding:2px 6px;border-radius:4px;color:var(--text)}
.nfl-icon-btn:hover{background:var(--bg-input)}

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
    <button class="tab-btn" onclick="switchTab('nfl',this)">NFL QB</button>
    <button class="tab-btn" onclick="switchTab('qbledger',this)">QB Ledger</button>
    <button class="tab-btn" onclick="switchTab('plunders',this)">PL Unders</button>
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
        <br>
        6 columns (no P&amp;L) = open/pending bet, e.g. <span style="color:var(--text)">Singel&nbsp;&nbsp;NFL&nbsp;&nbsp;NFL - Spillere&nbsp;&nbsp;Gibbs OPOY&nbsp;&nbsp;7.5&nbsp;&nbsp;5000</span>. Tick "Season" in the preview to keep a row pending even if it does have a P&amp;L.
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

          <div style="margin-top:18px;padding-top:16px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:8px" id="sys-stakes-wrap"></div>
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

<!-- NFL QB PAGE -->
<div id="page-nfl" class="page">

  <div class="filter-bar" style="margin-bottom:20px">
    <span style="font-size:11px;color:var(--muted);font-weight:600;letter-spacing:.5px;white-space:nowrap;align-self:center">Season</span>
    <div id="nfl-season-btns" style="display:flex;gap:6px;flex-wrap:wrap">
      <button class="filter-btn active" onclick="nflSetSeason('all',this)">All</button>
    </div>
  </div>

  <div class="card" style="margin-bottom:20px">
    <div class="card-header">
      <div>
        <div class="card-title">Predict Completions</div>
        <div class="card-sub">Matchup-adjusted vs. simple average</div>
      </div>
      <button class="filter-btn" onclick="nflResetPredict()" title="Clear all prediction inputs">&#8635; Reset</button>
    </div>
    <div style="padding:20px;display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end">
      <div style="width:200px">
        <label class="nfl-lbl">Quarterback</label>
        <input list="nfl-qb-list" id="nfl-pred-qb" placeholder="e.g. Josh Allen" class="nfl-input" onkeydown="nflQbAutocompleteKeydown(event)">
      </div>
      <div>
        <label class="nfl-lbl">Home / Away</label>
        <div style="display:flex;gap:4px">
          <button class="filter-btn active" id="nfl-pred-either" onclick="nflSetPredHome(null,this)">Either</button>
          <button class="filter-btn" id="nfl-pred-home" onclick="nflSetPredHome(true,this)">Home</button>
          <button class="filter-btn" id="nfl-pred-away" onclick="nflSetPredHome(false,this)">Away</button>
        </div>
      </div>
      <div style="width:200px">
        <label class="nfl-lbl">Opponent Defense</label>
        <select id="nfl-pred-opp" class="nfl-input"></select>
      </div>
      <div>
        <label class="nfl-lbl">Games</label>
        <div style="display:flex;gap:4px" id="nfl-pred-gametype-btns">
          <button class="filter-btn active" id="nfl-pred-gt-all" onclick="nflSetPredGameType('all',this)">All</button>
          <button class="filter-btn" id="nfl-pred-gt-regular" onclick="nflSetPredGameType('regular',this)">Regular</button>
          <button class="filter-btn" id="nfl-pred-gt-playoffs" onclick="nflSetPredGameType('playoffs',this)">Playoffs</button>
        </div>
      </div>
      <button class="filter-btn active" style="padding:8px 20px" onclick="nflRunPredict()">Predict</button>
    </div>
    <div style="padding:0 20px 20px;display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;border-top:1px solid var(--border);margin-top:4px">
      <div style="width:130px;margin-top:14px">
        <label class="nfl-lbl">Line (O/U)</label>
        <input type="number" step="0.5" id="nfl-pred-line" placeholder="e.g. 24.5" class="nfl-input">
      </div>
      <div style="margin-top:14px">
        <label class="nfl-lbl">Your Side</label>
        <div style="display:flex;gap:4px">
          <button class="filter-btn active" id="nfl-pred-side-over" onclick="nflSetPredSide('over',this)">Over</button>
          <button class="filter-btn" id="nfl-pred-side-under" onclick="nflSetPredSide('under',this)">Under</button>
        </div>
      </div>
      <div style="width:130px;margin-top:14px">
        <label class="nfl-lbl">Odds</label>
        <input type="number" step="1" id="nfl-pred-odds" placeholder="-110 or 1.91" class="nfl-input">
      </div>
      <div style="font-size:11px;color:var(--muted);margin-top:14px;padding-bottom:9px">American (e.g. -110, +150) or decimal (e.g. 1.91) — auto-detected</div>
    </div>
    <div id="nfl-pred-result" style="padding:0 20px 20px"></div>
  </div>

  <div class="card" style="margin-bottom:20px">
    <div class="card-header">
      <div>
        <div class="card-title">Add Game</div>
        <div class="card-sub">Pick a scheduled matchup, then log each team's QB(s) — backups get their own row too</div>
        <div id="nfl-last-logged" style="font-size:12px;color:var(--muted);margin-top:6px"></div>
      </div>
    </div>
    <div style="padding:20px">
      <datalist id="nfl-qb-list"></datalist>
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;margin-bottom:16px">
        <div style="width:110px">
          <label class="nfl-lbl">Season</label>
          <input type="number" id="nfl-sched-season" value="2026" class="nfl-input" onchange="nflLoadWeekGames()">
        </div>
        <div style="width:110px">
          <label class="nfl-lbl">Week</label>
          <select id="nfl-sched-week" class="nfl-input" onchange="nflLoadWeekGames()"></select>
        </div>
        <div style="width:300px">
          <label class="nfl-lbl">Game</label>
          <select id="nfl-sched-game" class="nfl-input" onchange="nflSelectGame()">
            <option value="">Pick a season and week first…</option>
          </select>
        </div>
      </div>
      <div id="nfl-game-rows" style="display:none">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px">
          <div>
            <div style="font-weight:600;margin-bottom:8px" id="nfl-away-label">Away Team</div>
            <div id="nfl-away-qbs"></div>
            <a href="#" onclick="nflAddQbRow('away',event)" style="font-size:12px;color:var(--accent);text-decoration:none">+ Add another QB</a>
          </div>
          <div>
            <div style="font-weight:600;margin-bottom:8px" id="nfl-home-label">Home Team</div>
            <div id="nfl-home-qbs"></div>
            <a href="#" onclick="nflAddQbRow('home',event)" style="font-size:12px;color:var(--accent);text-decoration:none">+ Add another QB</a>
          </div>
        </div>
        <div style="margin-top:16px">
          <button class="filter-btn active" onclick="nflSaveGameRows()">Save Game</button>
          <span id="nfl-add-status" style="font-size:12px;margin-left:10px"></span>
        </div>
      </div>
    </div>
  </div>

  <!-- Shown only when editing an existing Game Log row -->
  <div class="card" style="margin-bottom:20px;display:none" id="nfl-edit-card">
    <div class="card-header">
      <div>
        <div class="card-title">Edit Game</div>
      </div>
      <button class="filter-btn" onclick="nflCancelEdit()">Cancel</button>
    </div>
    <div style="padding:20px">
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px">
        <div>
          <label class="nfl-lbl">Season</label>
          <input type="number" id="nfl-in-season" class="nfl-input">
        </div>
        <div>
          <label class="nfl-lbl">Week</label>
          <input type="number" id="nfl-in-week" min="1" max="22" class="nfl-input">
        </div>
        <div>
          <label class="nfl-lbl">Date</label>
          <input type="date" id="nfl-in-date" class="nfl-input">
        </div>
        <div>
          <label class="nfl-lbl">QB Name</label>
          <input list="nfl-qb-list" id="nfl-in-qb" placeholder="Josh Allen" class="nfl-input" onkeydown="nflQbAutocompleteKeydown(event)">
        </div>
        <div>
          <label class="nfl-lbl">Team</label>
          <select id="nfl-in-team" class="nfl-input"></select>
        </div>
        <div>
          <label class="nfl-lbl">Opponent</label>
          <select id="nfl-in-opp" class="nfl-input"></select>
        </div>
        <div>
          <label class="nfl-lbl">Home / Away</label>
          <div style="display:flex;gap:4px">
            <button class="filter-btn active" id="nfl-in-home-btn" onclick="nflSetInHome(true)">Home</button>
            <button class="filter-btn" id="nfl-in-away-btn" onclick="nflSetInHome(false)">Away</button>
          </div>
        </div>
        <div>
          <label class="nfl-lbl">Attempts</label>
          <input type="number" id="nfl-in-att" min="0" class="nfl-input">
        </div>
        <div>
          <label class="nfl-lbl">Completions</label>
          <input type="number" id="nfl-in-comp" min="0" class="nfl-input">
        </div>
      </div>
      <div style="margin-top:10px">
        <a href="#" onclick="nflToggleMore(event)" id="nfl-more-toggle" style="font-size:12px;color:var(--accent);text-decoration:none">+ Yards / TDs / INTs</a>
      </div>
      <div id="nfl-more-stats" style="display:none;margin-top:10px;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px">
        <div><label class="nfl-lbl">Pass Yards</label><input type="number" id="nfl-in-yards" class="nfl-input"></div>
        <div><label class="nfl-lbl">Pass TDs</label><input type="number" id="nfl-in-tds" class="nfl-input"></div>
        <div><label class="nfl-lbl">INTs</label><input type="number" id="nfl-in-ints" class="nfl-input"></div>
      </div>
      <div style="margin-top:14px">
        <button class="filter-btn active" onclick="nflSaveEdit()">Save Changes</button>
        <span id="nfl-form-status" style="font-size:12px;margin-left:10px"></span>
      </div>
    </div>
  </div>

  <div class="card">
    <div class="card-header">
      <div class="card-title">Game Log</div>
      <div style="display:flex;gap:10px;align-items:center">
        <div style="display:flex;gap:4px">
          <button class="filter-btn active" id="nfl-log-view-qb" onclick="nflSetLogView('qb',this)">QB</button>
          <button class="filter-btn" id="nfl-log-view-def" onclick="nflSetLogView('defense',this)">Defense</button>
        </div>
        <div style="display:flex;gap:4px" id="nfl-log-gametype-btns">
          <button class="filter-btn active" onclick="nflSetLogGameType('all',this)">All</button>
          <button class="filter-btn" onclick="nflSetLogGameType('regular',this)">Regular</button>
          <button class="filter-btn" onclick="nflSetLogGameType('playoffs',this)">Playoffs</button>
        </div>
        <span id="nfl-log-count" style="font-size:12px;color:var(--muted)"></span>
      </div>
    </div>
    <div style="padding:14px 16px;border-bottom:1px solid var(--border);display:flex;gap:12px;flex-wrap:wrap">
      <div style="width:200px" id="nfl-log-qb-filter-wrap">
        <label class="nfl-lbl">Filter by QB</label>
        <select id="nfl-log-qb-filter" class="nfl-input" onchange="nflSetLogQbFilter(this.value)">
          <option value="all">All QBs</option>
        </select>
      </div>
      <div style="width:200px">
        <label class="nfl-lbl" id="nfl-log-team-filter-lbl">Filter by Team</label>
        <select id="nfl-log-team-filter" class="nfl-input" onchange="nflSetLogTeamFilter(this.value)">
          <option value="all">All Teams</option>
        </select>
      </div>
      <div style="width:140px">
        <label class="nfl-lbl">Home / Away</label>
        <select id="nfl-log-homeaway-filter" class="nfl-input" onchange="nflSetLogHomeAwayFilter(this.value)">
          <option value="all">All</option>
          <option value="home">Home</option>
          <option value="away">Away</option>
        </select>
      </div>
      <div style="display:flex;align-items:flex-end">
        <button class="filter-btn" onclick="nflResetLogFilters()" title="Reset QB/Team/Home-Away filters">&#8635; Reset</button>
      </div>
    </div>
    <div id="nfl-log-summary" class="summary-bar" style="display:none;padding:14px 16px;margin-bottom:0;border-bottom:1px solid var(--border)"></div>
    <div id="nfl-log-chart" style="display:none;padding:14px 16px;border-bottom:1px solid var(--border)"></div>
    <div class="tbl-scroll">
      <table class="tbl">
        <thead id="nfl-log-thead"><tr>
          <th>Date</th><th>Wk</th><th>QB</th><th>Team</th><th>Opp</th><th>H/A</th>
          <th style="text-align:right">Att</th><th style="text-align:right">Comp</th><th style="text-align:right">Comp%</th><th></th>
        </tr></thead>
        <tbody id="nfl-log-body"><tr><td colspan="10" style="text-align:center;color:var(--muted);padding:20px">Loading…</td></tr></tbody>
      </table>
    </div>
  </div>

</div>

<!-- QB LEDGER PAGE -->
<div id="page-qbledger" class="page">

  <div class="card" style="margin-bottom:20px">
    <div class="card-header">
      <div>
        <div class="card-title">Place a Bet</div>
        <div class="card-sub">NFL QB completions — manual prop bet ledger</div>
      </div>
    </div>
    <div style="padding:20px">
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;margin-bottom:16px">
        <div style="width:110px">
          <label class="nfl-lbl">Season</label>
          <input type="number" id="qbl-sched-season" value="2026" class="nfl-input" onchange="qblLoadWeekGames()">
        </div>
        <div style="width:160px">
          <label class="nfl-lbl">Week</label>
          <select id="qbl-sched-week" class="nfl-input" onchange="qblLoadWeekGames()"></select>
        </div>
        <div style="width:320px">
          <label class="nfl-lbl">Game</label>
          <select id="qbl-sched-game" class="nfl-input" onchange="qblSelectGame()">
            <option value="">Pick a season and week first…</option>
          </select>
        </div>
        <span id="qbl-sched-status" style="font-size:12px;color:var(--muted)"></span>
      </div>

      <div id="qbl-bet-row" style="display:none">
        <div style="display:grid;grid-template-columns:1fr 140px 100px 110px 110px;gap:8px;align-items:end">
          <div>
            <label class="nfl-lbl">Quarterback</label>
            <input list="nfl-qb-list" id="qbl-qb" placeholder="e.g. Josh Allen" class="nfl-input" onkeydown="nflQbAutocompleteKeydown(event)">
          </div>
          <div>
            <label class="nfl-lbl">Side</label>
            <div style="display:flex;gap:4px">
              <button class="filter-btn active" id="qbl-side-over" onclick="qblSetSide('over',this)">Over</button>
              <button class="filter-btn" id="qbl-side-under" onclick="qblSetSide('under',this)">Under</button>
            </div>
          </div>
          <div>
            <label class="nfl-lbl">Line</label>
            <input type="number" step="0.5" id="qbl-line" placeholder="22.5" class="nfl-input">
          </div>
          <div>
            <label class="nfl-lbl">Odds</label>
            <input type="text" id="qbl-odds" placeholder="1.91" class="nfl-input" style="text-align:right">
          </div>
          <div>
            <label class="nfl-lbl">Stake (kr)</label>
            <input type="number" step="1" id="qbl-stake" placeholder="500" class="nfl-input" style="text-align:right">
          </div>
        </div>
        <div style="margin-top:10px">
          <button class="filter-btn active" onclick="qblAddBet()">Add Bet</button>
          <span id="qbl-add-status" style="font-size:12px;margin-left:10px"></span>
        </div>
      </div>
    </div>
  </div>

  <!-- Shown only when editing an existing Ledger row -->
  <div class="card" style="margin-bottom:20px;display:none" id="qbl-edit-card">
    <div class="card-header">
      <div class="card-title">Edit Bet</div>
      <button class="filter-btn" onclick="qblCancelEdit()">Cancel</button>
    </div>
    <div style="padding:20px">
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;margin-bottom:14px">
        <div style="width:110px">
          <label class="nfl-lbl">Season</label>
          <input type="number" id="qbl-edit-season" class="nfl-input">
        </div>
        <div style="width:100px">
          <label class="nfl-lbl">Week</label>
          <input type="number" id="qbl-edit-week" min="1" max="22" class="nfl-input">
        </div>
        <div style="width:200px">
          <label class="nfl-lbl">Home Team</label>
          <input type="text" id="qbl-edit-home" class="nfl-input">
        </div>
        <div style="width:200px">
          <label class="nfl-lbl">Away Team</label>
          <input type="text" id="qbl-edit-away" class="nfl-input">
        </div>
      </div>
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end">
        <div style="width:200px">
          <label class="nfl-lbl">Quarterback</label>
          <input list="nfl-qb-list" id="qbl-edit-qb" class="nfl-input">
        </div>
        <div>
          <label class="nfl-lbl">Side</label>
          <div style="display:flex;gap:4px">
            <button class="filter-btn active" id="qbl-edit-side-over" onclick="qblEditSetSide('over',this)">Over</button>
            <button class="filter-btn" id="qbl-edit-side-under" onclick="qblEditSetSide('under',this)">Under</button>
          </div>
        </div>
        <div style="width:100px">
          <label class="nfl-lbl">Line</label>
          <input type="number" step="0.5" id="qbl-edit-line" class="nfl-input">
        </div>
        <div style="width:110px">
          <label class="nfl-lbl">Odds</label>
          <input type="text" id="qbl-edit-odds" class="nfl-input" style="text-align:right">
        </div>
        <div style="width:110px">
          <label class="nfl-lbl">Stake (kr)</label>
          <input type="number" step="1" id="qbl-edit-stake" class="nfl-input" style="text-align:right">
        </div>
      </div>
      <div style="margin-top:14px">
        <button class="filter-btn active" onclick="qblSaveEdit()">Save Changes</button>
        <span id="qbl-edit-status" style="font-size:12px;margin-left:10px"></span>
      </div>
    </div>
  </div>

  <div class="card">
    <div class="card-header">
      <div class="card-title">Ledger</div>
      <div class="card-sub" id="qbl-ledger-sub">—</div>
    </div>
    <div style="padding:16px 20px 0">
      <div class="filter-bar" style="margin-bottom:0">
        <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center">
          <select id="qbl-qb-filter-select" class="nfl-input" style="width:180px" onchange="setQblQbFilter(this.value)">
            <option value="all">All QBs</option>
          </select>
          <select id="qbl-week-filter-select" class="nfl-input" style="width:150px" onchange="setQblWeekFilter(this.value)">
            <option value="all">All Weeks</option>
          </select>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end">
          <button class="status-filter-btn active" onclick="setQblStatusFilter('all',this)">All</button>
          <button class="status-filter-btn" onclick="setQblStatusFilter('pending',this)">Pending</button>
          <button class="status-filter-btn" onclick="setQblStatusFilter('settled',this)">Settled</button>
        </div>
      </div>
    </div>
    <div class="summary-bar" style="padding:16px 20px 0">
      <div class="chip"><span class="lbl">Bets</span><span class="val b" id="qbl-st-total">—</span></div>
      <div class="chip"><span class="lbl">W-L</span><span class="val g" id="qbl-st-wl">—</span></div>
      <div class="chip"><span class="lbl">Win Rate</span><span class="val g" id="qbl-st-winrate">—</span></div>
      <div class="chip"><span class="lbl">Total Staked</span><span class="val" id="qbl-st-staked">—</span></div>
      <div class="chip"><span class="lbl">ROI</span><span class="val" id="qbl-st-roi">—</span></div>
      <div class="chip"><span class="lbl">Total P&amp;L</span><span class="val" id="qbl-st-pnl">—</span></div>
    </div>

    <div class="charts-grid" style="padding:0 20px;margin-top:4px">
      <div class="chart-card" style="margin-bottom:0">
        <h3>Profit by QB</h3>
        <div class="chart-wrap"><canvas id="qbl-qb-chart"></canvas></div>
      </div>
      <div class="chart-card" style="margin-bottom:0">
        <h3>Cumulative P&amp;L Over Time</h3>
        <div class="chart-wrap"><canvas id="qbl-profit-chart"></canvas></div>
      </div>
    </div>

    <div class="tbl-scroll" style="margin-top:20px">
      <table class="tbl">
        <thead><tr>
          <th>Wk</th><th>Game</th><th>QB</th><th>Bet</th>
          <th style="text-align:right">Odds</th><th style="text-align:right">Stake</th>
          <th>Status</th><th style="text-align:right">P&amp;L</th><th></th>
        </tr></thead>
        <tbody id="qbl-ledger-body"><tr><td colspan="9" style="text-align:center;color:var(--muted);padding:20px">Loading…</td></tr></tbody>
      </table>
    </div>
  </div>
</div>

<!-- PL UNDERS PAGE -->
<div id="page-plunders" class="page">

  <div class="card" style="margin-bottom:20px">
    <div class="card-header">
      <div>
        <div class="card-title">Place a Bet</div>
        <div class="card-sub">Premier League 2026/27 — dry-run unders on Goals / Corners / Bookings, kr 500 flat stake</div>
      </div>
      <button class="filter-btn" onclick="plRefreshSchedule()" id="pl-refresh-btn">&#8635; Refresh Schedule</button>
    </div>
    <div style="padding:20px">
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;margin-bottom:16px">
        <div style="width:160px">
          <label class="nfl-lbl">Gameweek</label>
          <select id="pl-gw-select" class="nfl-input" onchange="plLoadGwMatches()">
            <option value="">Load schedule first…</option>
          </select>
        </div>
        <div style="width:320px">
          <label class="nfl-lbl">Match</label>
          <select id="pl-match-select" class="nfl-input" onchange="plSelectMatch()">
            <option value="">Pick a gameweek first…</option>
          </select>
        </div>
        <span id="pl-sched-status" style="font-size:12px;color:var(--muted)"></span>
      </div>

      <div id="pl-bet-rows" style="display:none">
        <div id="pl-rows-container"></div>
      </div>
    </div>
  </div>

  <!-- Shown only when editing an existing Ledger row -->
  <div class="card" style="margin-bottom:20px;display:none" id="pl-edit-card">
    <div class="card-header">
      <div>
        <div class="card-title">Edit Bet</div>
      </div>
      <button class="filter-btn" onclick="plCancelEdit()">Cancel</button>
    </div>
    <div style="padding:20px">
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;margin-bottom:16px">
        <div style="width:160px">
          <label class="nfl-lbl">Gameweek</label>
          <select id="pl-edit-gw" class="nfl-input" onchange="plEditLoadMatches()"></select>
        </div>
        <div style="width:320px">
          <label class="nfl-lbl">Match</label>
          <select id="pl-edit-match" class="nfl-input"></select>
        </div>
      </div>
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end">
        <div style="width:140px">
          <label class="nfl-lbl">Category</label>
          <select id="pl-edit-category" class="nfl-input">
            <option value="goals">Goals</option>
            <option value="corners">Corners</option>
            <option value="bookings">Bookings</option>
          </select>
        </div>
        <div style="flex:1;min-width:200px">
          <label class="nfl-lbl">Description</label>
          <input type="text" id="pl-edit-desc" class="nfl-input">
        </div>
        <div style="width:120px">
          <label class="nfl-lbl">Odds</label>
          <input type="text" id="pl-edit-odds" class="nfl-input" style="text-align:right">
        </div>
        <div style="width:130px">
          <label class="nfl-lbl">Result</label>
          <select id="pl-edit-result" class="nfl-input">
            <option value="pending">Pending</option>
            <option value="win">Won</option>
            <option value="loss">Lost</option>
            <option value="void">Void</option>
          </select>
        </div>
      </div>
      <div style="margin-top:14px">
        <button class="filter-btn active" onclick="plSaveEdit()">Save Changes</button>
        <span id="pl-edit-status" style="font-size:12px;margin-left:10px"></span>
      </div>
    </div>
  </div>

  <div class="card">
    <div class="card-header">
      <div class="card-title">Ledger</div>
      <div class="card-sub" id="pl-ledger-sub">—</div>
    </div>
    <div style="padding:16px 20px 0">
      <div class="filter-bar" style="margin-bottom:0">
        <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center">
          <div id="pl-category-filter-btns" style="display:flex;gap:6px;flex-wrap:wrap">
            <button class="filter-btn active" onclick="setPlCategoryFilter('all',this)">All</button>
            <button class="filter-btn" onclick="setPlCategoryFilter('goals',this)">Goals</button>
            <button class="filter-btn" onclick="setPlCategoryFilter('corners',this)">Corners</button>
            <button class="filter-btn" onclick="setPlCategoryFilter('bookings',this)">Bookings</button>
          </div>
          <select id="pl-gw-filter-select" class="nfl-input" style="width:150px" onchange="setPlGwFilter(this.value)">
            <option value="all">All Gameweeks</option>
          </select>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end">
          <button class="status-filter-btn active" onclick="setPlStatusFilter('all',this)">All</button>
          <button class="status-filter-btn" onclick="setPlStatusFilter('pending',this)">Pending</button>
          <button class="status-filter-btn" onclick="setPlStatusFilter('settled',this)">Settled</button>
        </div>
      </div>
    </div>
    <div class="summary-bar" style="padding:16px 20px 0">
      <div class="chip"><span class="lbl">Bets</span><span class="val b" id="pl-st-total">—</span></div>
      <div class="chip"><span class="lbl">W-L</span><span class="val g" id="pl-st-wl">—</span></div>
      <div class="chip"><span class="lbl">Win Rate</span><span class="val g" id="pl-st-winrate">—</span></div>
      <div class="chip"><span class="lbl">Total Staked</span><span class="val" id="pl-st-staked">—</span></div>
      <div class="chip"><span class="lbl">ROI</span><span class="val" id="pl-st-roi">—</span></div>
      <div class="chip"><span class="lbl">Total P&amp;L</span><span class="val" id="pl-st-pnl">—</span></div>
    </div>

    <div class="charts-grid" style="padding:0 20px;margin-top:4px">
      <div class="chart-card" style="margin-bottom:0">
        <h3>Profit by Category</h3>
        <div class="chart-wrap"><canvas id="pl-category-chart"></canvas></div>
      </div>
      <div class="chart-card" style="margin-bottom:0">
        <h3>Cumulative P&amp;L Over Time</h3>
        <div class="chart-wrap"><canvas id="pl-profit-chart"></canvas></div>
      </div>
    </div>

    <div class="tbl-scroll" style="margin-top:20px">
      <table class="tbl">
        <thead><tr>
          <th>GW</th><th>Match</th><th>Category</th><th>Description</th>
          <th style="text-align:right">Odds</th><th style="text-align:right">Stake</th>
          <th>Status</th><th style="text-align:right">P&amp;L</th><th></th>
        </tr></thead>
        <tbody id="pl-ledger-body"><tr><td colspan="9" style="text-align:center;color:var(--muted);padding:20px">Loading…</td></tr></tbody>
      </table>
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
  if (name==='nfl') loadNflTab();
  if (name==='qbledger') loadQbLedgerTab();
  if (name==='plunders') loadPlUndersTab();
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
const MAX_LEGS = 15;
const FOLD_NAMES = ['','Single','Double','Triple'];
for (let k = 4; k <= MAX_LEGS; k++) FOLD_NAMES.push(k + '-Fold');

function sysBuildStakeRows() {
  let html = '';
  for (let k = 1; k <= MAX_LEGS; k++) {
    html += '<div id="sys-stake-row-' + k + '" style="display:none;align-items:center;gap:10px;flex-wrap:wrap">'
      + '<label style="font-size:12px;color:var(--muted);width:110px;flex-shrink:0;white-space:nowrap">Stake / ' + FOLD_NAMES[k] + ':</label>'
      + '<div style="position:relative;flex-shrink:0"><span style="position:absolute;left:9px;top:50%;transform:translateY(-50%);color:var(--muted);font-size:12px">kr</span>'
      + '<input id="sys-stake-' + k + '" type="number" min="0" step="1" oninput="sysCalc()" style="width:100px;padding:7px 8px 7px 26px;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:13px"></div>'
      + '<div id="sys-stake-info-' + k + '" style="font-size:12px;color:var(--muted)"></div>'
      + '</div>';
  }
  document.getElementById('sys-stakes-wrap').innerHTML = html;
}

function sysInit() {
  const sel = document.getElementById('sys-count');
  for (let i = 2; i <= MAX_LEGS; i++) {
    const opt = document.createElement('option');
    opt.value = i;
    opt.textContent = i + ' selections';
    if (i === 4) opt.selected = true;
    sel.appendChild(opt);
  }
  sysBuildStakeRows();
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

  for (let k = 1; k <= MAX_LEGS; k++) {
    const row = document.getElementById('sys-stake-row-' + k);
    if (row) row.style.display = k <= n ? 'flex' : 'none';
  }

  let totalStake = 0, totalBets = 0;
  for (let k = 1; k <= Math.min(n, MAX_LEGS); k++) {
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
  for (let k = 1; k <= Math.min(n, MAX_LEGS); k++) {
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
  for (let k = 1; k <= Math.min(n, MAX_LEGS); k++) {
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
    for (let k = 1; k <= Math.min(n, MAX_LEGS); k++) {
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
  for (let k = 1; k <= MAX_LEGS; k++) {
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
  for (let k = 1; k <= Math.min(n, MAX_LEGS); k++) {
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
    // The documented format is 7 columns (odds is always col 5, P&L always
    // col 7). A 6-column row means P&L was omitted — i.e. an open/pending
    // bet with odds+stake, not a legacy no-odds row. To paste a settled bet
    // with no odds (e.g. a System combo), use 7 columns with col 5 blank.
    let oddsStr, stakeStr, pnlStr;
    if (cols.length>=7) {
      [oddsStr,stakeStr,pnlStr]=[col4,col5,col6];
    } else {
      [oddsStr,stakeStr,pnlStr]=[col4,col5,''];
    }
    const odds=oddsStr?parseNum(oddsStr):null;
    const stake=stakeStr?parseNum(stakeStr):0;
    // Blank P&L means the bet hasn't settled yet — import it as open rather
    // than erroring or guessing at a result.
    const pnl=pnlStr?parseNum(pnlStr):null;
    if (oddsStr&&isNaN(odds)) return {_error:`Row ${idx+1}: can't parse odds ("${oddsStr}")`};
    if (isNaN(stake)) return {_error:`Row ${idx+1}: can't parse numbers (stake:"${stakeStr}")`};
    if (pnlStr&&isNaN(pnl)) return {_error:`Row ${idx+1}: can't parse numbers (pnl:"${pnlStr}")`};
    const warns=[];
    if (stake===0) warns.push('No stake');
    if (odds!==null && odds<1.01) warns.push('Odds < 1.01');
    if (odds!==null && odds>100) warns.push('Odds > 100');
    if (pnl!==null && stake>0 && Math.abs(pnl)/stake>50) warns.push('P&L > 50× stake');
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
    if (r._origPnl===undefined) r._origPnl=r.pnl;
    const pnlColor=r.pnl==null?'var(--muted)':r.pnl>0?'var(--green)':r.pnl<0?'var(--red)':'var(--muted)';
    const result=r.pnl==null?(r._season?'Season':'Open'):r.pnl>0?'Win':r.pnl<0?'Loss':'Void';
    const pnlCell=r.pnl==null?'—':`${r.pnl>0?'+':r.pnl<0?'-':''}${Math.round(Math.abs(r.pnl)).toLocaleString('no-NO')} kr`;
    const rowStyle=r._warns?'background:rgba(245,158,11,.08);outline:1px solid rgba(245,158,11,.3)':'';
    const warnCell=r._warns?`<td style="font-size:10px;color:var(--yellow)">${r._warns.join(', ')}</td>`:'<td></td>';
    return `<tr data-id="${r._id}" style="${rowStyle}">
      <td><span class="badge ${betTypeBadgeClass(r.betType)}">${r.betType}</span></td>
      <td style="font-size:12px">${r.sportLeague}</td>
      <td style="font-size:12px">${r.description||'<span style="color:var(--muted)">—</span>'}</td>
      <td class="mono">${r.odds!=null?r.odds.toFixed(2)+'x':'—'}</td>
      <td class="mono">${Math.round(r.stake).toLocaleString('no-NO')} kr</td>
      <td class="mono" style="color:${pnlColor}">${pnlCell}</td>
      <td style="color:${pnlColor};font-weight:600;font-size:12px">${result}</td>
      <td style="text-align:center" title="Season/futures bet — keep pending regardless of P&amp;L"><input type="checkbox" ${r._season?'checked':''} onchange="toggleSeasonRow(${r._id},this.checked)"></td>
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
    <td></td><td></td><td></td><td></td>
  </tr></tfoot>`;
  const removeFlaggedBtn=warned.length?`<button onclick="removeAllFlagged()" class="filter-btn" style="margin-top:14px;border-color:rgba(245,158,11,.5);color:var(--yellow)">Remove all flagged (${warned.length})</button>`:'';
  const hiddenNote=hiddenClean>0?`<div style="font-size:12px;color:var(--muted);margin-top:8px">+ ${hiddenClean} more clean row${hiddenClean===1?'':'s'} not shown</div>`:'';
  html+=`<div class="tbl-scroll" style="margin-top:16px">
    <table class="tbl"><thead><tr>
      <th>Type</th><th>Sport/League</th><th>Description</th><th>Odds</th><th>Stake</th><th>P&amp;L</th><th>Result</th><th title="Season/futures bet — keep pending">Season</th><th>Flags</th><th></th>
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

function toggleSeasonRow(id, checked) {
  const rows=window._pendingImport||[];
  const r=rows.find(r=>r._id===id);
  if (!r) return;
  r._season=checked;
  r.pnl=checked?null:r._origPnl;
  const tr=document.querySelector(`tr[data-id="${id}"]`);
  if (tr) {
    const pnlColor=r.pnl==null?'var(--muted)':r.pnl>0?'var(--green)':r.pnl<0?'var(--red)':'var(--muted)';
    const result=r.pnl==null?(r._season?'Season':'Open'):r.pnl>0?'Win':r.pnl<0?'Loss':'Void';
    const pnlCell=r.pnl==null?'—':`${r.pnl>0?'+':r.pnl<0?'-':''}${Math.round(Math.abs(r.pnl)).toLocaleString('no-NO')} kr`;
    const cells=tr.children;
    cells[5].style.color=pnlColor; cells[5].textContent=pnlCell;
    cells[6].style.color=pnlColor; cells[6].textContent=result;
  }
  _updateImportTotals();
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

// ---- NFL QB ----
const NFL_TEAMS = ["Arizona Cardinals","Atlanta Falcons","Baltimore Ravens","Buffalo Bills",
  "Carolina Panthers","Chicago Bears","Cincinnati Bengals","Cleveland Browns","Dallas Cowboys",
  "Denver Broncos","Detroit Lions","Green Bay Packers","Houston Texans","Indianapolis Colts",
  "Jacksonville Jaguars","Kansas City Chiefs","Las Vegas Raiders","Los Angeles Chargers",
  "Los Angeles Rams","Miami Dolphins","Minnesota Vikings","New England Patriots",
  "New Orleans Saints","New York Giants","New York Jets","Philadelphia Eagles",
  "Pittsburgh Steelers","San Francisco 49ers","Seattle Seahawks","Tampa Bay Buccaneers",
  "Tennessee Titans","Washington Commanders"];

// Playoff rounds are stored as weeks 19-22 (regular season is 1-18).
const NFL_PLAYOFF_WEEK_LABELS = {19: 'Wild Card', 20: 'Divisional', 21: 'Conf Championship', 22: 'Super Bowl'};
function nflIsPlayoffWeek(w) { return w != null && w >= 19; }
function nflWeekLabel(w) { return NFL_PLAYOFF_WEEK_LABELS[w] || `Week ${w}`; }

let nflGames = [];
let nflEditId = null;
let nflInHome = true;
let nflPredHome = null;
let nflSeasonFilter = 2026;
let nflLogQbFilter = 'all';
let nflLogTeamFilter = 'all';
let nflLogHomeAwayFilter = 'all';
let nflLogView = 'qb';
let nflLogGameType = 'all';

function nflSetLogView(view, btn) {
  nflLogView = view;
  document.getElementById('nfl-log-view-qb').classList.toggle('active', view==='qb');
  document.getElementById('nfl-log-view-def').classList.toggle('active', view==='defense');
  document.getElementById('nfl-log-qb-filter-wrap').style.display = view==='qb' ? 'block' : 'none';
  document.getElementById('nfl-log-team-filter-lbl').textContent = view==='qb' ? 'Filter by Team' : 'Filter by Defense';
  renderNflLog();
}

function nflSetLogGameType(gt, btn) {
  nflLogGameType = gt;
  document.querySelectorAll('#nfl-log-gametype-btns .filter-btn').forEach(b => b.classList.toggle('active', b === btn));
  renderNflLog();
}

function nflApplyGameType(games) {
  if (nflLogGameType === 'regular') return games.filter(g => !nflIsPlayoffWeek(g.week));
  if (nflLogGameType === 'playoffs') return games.filter(g => nflIsPlayoffWeek(g.week));
  return games;
}

function nflPopulateTeamSelects() {
  ['nfl-in-team','nfl-in-opp','nfl-pred-opp'].forEach(id => {
    const el = document.getElementById(id);
    if (!el || el.options.length) return;
    el.innerHTML = NFL_TEAMS.map(t => `<option value="${t}">${t}</option>`).join('');
  });
}

let nflQbNames = [];
function nflPopulateQbList() {
  const names = [...new Set(nflVisibleGames().map(g => g.qb_name).filter(Boolean))].sort();
  nflQbNames = names;
  document.getElementById('nfl-qb-list').innerHTML = names.map(n => `<option value="${n}">`).join('');
}

// Tab-completes a partial QB name to the first matching known name, without
// forcing an actual <option> click/selection from the datalist dropdown.
function nflQbAutocompleteKeydown(e) {
  if (e.key !== 'Tab') return;
  const input = e.target;
  const val = input.value.trim();
  if (!val) return;
  const lower = val.toLowerCase();
  if (nflQbNames.some(n => n.toLowerCase() === lower)) return;
  const match = nflQbNames.find(n => n.toLowerCase().startsWith(lower));
  if (match) input.value = match;
}

function nflPopulateSeasonBtns(seasons) {
  const wrap = document.getElementById('nfl-season-btns');
  const known = new Set(['all', ...seasons.map(String)]);
  if (nflSeasonFilter !== 'all' && !known.has(String(nflSeasonFilter))) nflSeasonFilter = 'all';
  wrap.innerHTML = ['all', ...seasons].map(s =>
    `<button class="filter-btn${String(s)===String(nflSeasonFilter)?' active':''}" onclick="nflSetSeason('${s}',this)">${s==='all'?'All':s}</button>`
  ).join('');
}

function nflSetSeason(season, btn) {
  nflSeasonFilter = season;
  document.querySelectorAll('#nfl-season-btns .filter-btn').forEach(b => b.classList.toggle('active', b===btn));
  nflPopulateQbList();
  nflPopulateLogFilters();
  renderNflLog();
}

function nflVisibleGames() {
  if (nflSeasonFilter === 'all') return nflGames;
  return nflGames.filter(g => String(g.season) === String(nflSeasonFilter));
}

function nflPopulateLogFilters() {
  const seasonGames = nflVisibleGames();
  const qbs = [...new Set(seasonGames.map(g => g.qb_name).filter(Boolean))].sort();
  const teams = [...new Set(seasonGames.map(g => g.team).filter(Boolean))].sort();
  if (!qbs.includes(nflLogQbFilter)) nflLogQbFilter = 'all';
  if (!teams.includes(nflLogTeamFilter)) nflLogTeamFilter = 'all';

  const qbSel = document.getElementById('nfl-log-qb-filter');
  const teamSel = document.getElementById('nfl-log-team-filter');
  qbSel.innerHTML = '<option value="all">All QBs</option>' +
    qbs.map(q => `<option value="${q}"${q===nflLogQbFilter?' selected':''}>${q}</option>`).join('');
  teamSel.innerHTML = '<option value="all">All Teams</option>' +
    teams.map(t => `<option value="${t}"${t===nflLogTeamFilter?' selected':''}>${t}</option>`).join('');
}

function nflSetLogQbFilter(v) { nflLogQbFilter = v; renderNflLog(); }
function nflSetLogTeamFilter(v) { nflLogTeamFilter = v; renderNflLog(); }
function nflSetLogHomeAwayFilter(v) { nflLogHomeAwayFilter = v; renderNflLog(); }

function nflResetLogFilters() {
  nflLogQbFilter = 'all';
  nflLogTeamFilter = 'all';
  nflLogHomeAwayFilter = 'all';
  nflLogGameType = 'all';
  document.getElementById('nfl-log-qb-filter').value = 'all';
  document.getElementById('nfl-log-team-filter').value = 'all';
  document.getElementById('nfl-log-homeaway-filter').value = 'all';
  document.querySelectorAll('#nfl-log-gametype-btns .filter-btn').forEach((b, i) => b.classList.toggle('active', i === 0));
  renderNflLog();
}

function nflLogFilteredGames() {
  let games = nflVisibleGames();
  if (nflLogQbFilter !== 'all') games = games.filter(g => g.qb_name === nflLogQbFilter);
  if (nflLogTeamFilter !== 'all') games = games.filter(g => g.team === nflLogTeamFilter);
  if (nflLogHomeAwayFilter !== 'all') games = games.filter(g => !!g.is_home === (nflLogHomeAwayFilter === 'home'));
  return games;
}

async function loadNflTab() {
  nflPopulateTeamSelects();
  nflPopulateWeekSelect();
  const res = await fetch('/api/nfl/games');
  const d = await res.json();
  nflGames = d.games || [];
  nflPopulateSeasonBtns(d.seasons || []);
  nflPopulateQbList();
  nflPopulateLogFilters();
  renderNflLog();
  renderNflLastLogged();
}

// Shows which game was most recently entered (by created_at), so the user
// knows where they left off when logging a new week's QB stats.
function renderNflLastLogged() {
  const el = document.getElementById('nfl-last-logged');
  if (!el) return;
  if (!nflGames.length) { el.textContent = ''; return; }
  const withCreated = nflGames.filter(g => g.created_at);
  const source = withCreated.length ? withCreated : nflGames;
  const last = [...source].sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''))[0];
  const away = last.is_home ? last.opponent : last.team;
  const home = last.is_home ? last.team : last.opponent;
  el.textContent = `Last logged: Season ${last.season} · ${nflWeekLabel(last.week)} — ${away} @ ${home} (${last.date})`;
}

function nflPopulateWeekSelect() {
  const sel = document.getElementById('nfl-sched-week');
  if (sel.options.length) return;
  sel.innerHTML = '<option value="">–</option>' +
    Array.from({length: 22}, (_, i) => i + 1).map(w => `<option value="${w}">${nflWeekLabel(w)}</option>`).join('');
}

// Builds the "Games / Att per G / Comp% / …" chip row shown above the log
// table once a single QB (or single defense) is selected. `allowed` just
// swaps the chip labels to "…Allowed/Forced" phrasing for the defense view —
// the underlying rows and math are identical either way.
function nflSummaryChips(games, allowed) {
  const n = games.length;
  if (!n) return '';
  const sum = (f) => games.reduce((s, g) => s + (g[f] || 0), 0);
  const avgOf = (f) => {
    const rows = games.filter(g => g[f] != null);
    return rows.length ? rows.reduce((s, g) => s + g[f], 0) / rows.length : null;
  };
  const totalAtt = sum('attempts');
  const totalComp = sum('completions');
  const compPct = totalAtt ? (totalComp / totalAtt * 100) : null;

  const chips = [
    ['Games', n],
    [allowed ? 'Att Allowed/G' : 'Att/G', (totalAtt / n).toFixed(1)],
    [allowed ? 'Comp Allowed/G' : 'Comp/G', (totalComp / n).toFixed(1)],
    [allowed ? 'Comp% Allowed' : 'Comp%', compPct != null ? compPct.toFixed(1) + '%' : '—'],
  ];
  if (games.some(g => g.pass_yards != null)) chips.push([allowed ? 'Yards Allowed/G' : 'Yards/G', avgOf('pass_yards').toFixed(0)]);
  if (games.some(g => g.pass_tds != null)) chips.push([allowed ? 'TDs Allowed/G' : 'TDs/G', avgOf('pass_tds').toFixed(2)]);
  if (games.some(g => g.interceptions != null)) chips.push([allowed ? 'INTs Forced/G' : 'INTs/G', avgOf('interceptions').toFixed(2)]);

  return chips.map(([lbl, val]) => `<div class="chip"><div class="lbl">${lbl}</div><div class="val">${val}</div></div>`).join('');
}

function nflSetLogSummary(html) {
  const el = document.getElementById('nfl-log-summary');
  if (html) { el.innerHTML = html; el.style.display = 'flex'; }
  else { el.style.display = 'none'; el.innerHTML = ''; }
}

// Trend line of Comp% (or raw Completions), Allowed variants for defense, per
// game in gameweek order, for the single QB/defense currently selected.
// Single series, so no legend — the title above the chart names what's plotted
// (per dataviz guidance).
let nflTrendGames = [];
let nflTrendAllowed = false;
let nflTrendMetric = 'pct'; // 'pct' | 'comp'

function nflSetTrendMetric(metric, btn) {
  nflTrendMetric = metric;
  document.querySelectorAll('#nfl-trend-metric-btns .filter-btn').forEach(b => b.classList.toggle('active', b === btn));
  nflRenderTrendChart(nflTrendGames, nflTrendAllowed, true);
}

function nflWeekShortLabel(w) {
  const map = {19: 'WC', 20: 'Div', 21: 'Conf', 22: 'SB'};
  return map[w] || (w != null ? 'W' + w : '—');
}

// Rounds a step up to a "nice" 1/2/5 x 10^n number so axis ticks land on
// clean values (used for the raw-completions scale; Comp% always uses 25s).
function nflNiceStep(maxVal, targetTicks) {
  if (!(maxVal > 0)) return 1;
  const rough = maxVal / targetTicks;
  const mag = Math.pow(10, Math.floor(Math.log10(rough)));
  const norm = rough / mag;
  const step = norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10;
  return step * mag;
}

function nflRenderTrendChart(games, allowed, skipCache) {
  if (!skipCache) { nflTrendGames = games; nflTrendAllowed = allowed; }
  const wrap = document.getElementById('nfl-log-chart');
  if (games.length < 2) { wrap.style.display = 'none'; wrap.innerHTML = ''; return; }

  const sorted = games.slice().sort((a, b) => {
    const wa = a.week != null ? a.week : -1, wb = b.week != null ? b.week : -1;
    return wa !== wb ? wa - wb : (a.date || '').localeCompare(b.date || '');
  });
  const pts = sorted.map(g => ({
    week: g.week,
    date: g.date || '',
    opp: allowed ? g.qb_name : g.opponent,
    team: allowed ? g.team : null,
    att: g.attempts,
    comp: g.completions,
    pct: g.attempts ? (g.completions / g.attempts * 100) : 0,
  }));

  const metric = nflTrendMetric;
  const values = pts.map(p => metric === 'pct' ? p.pct : p.comp);
  let axisMax, gridVals, fmt;
  if (metric === 'pct') {
    axisMax = Math.max(100, ...values);
    gridVals = [0, 25, 50, 75, 100].filter(v => v <= axisMax + 0.01);
    fmt = v => v + '%';
  } else {
    const maxComp = Math.max(1, ...values);
    const step = nflNiceStep(maxComp, 4);
    axisMax = Math.ceil(maxComp / step) * step;
    gridVals = [];
    for (let v = 0; v <= axisMax + 0.001; v += step) gridVals.push(v);
    fmt = v => String(v);
  }

  const W = 900, H = 220, padL = 40, padR = 16, padT = 16, padB = 26;
  const innerW = W - padL - padR, innerH = H - padT - padB;
  const n = pts.length;
  const x = i => n <= 1 ? padL + innerW / 2 : padL + (innerW * i / (n - 1));
  const y = v => padT + innerH * (1 - v / (axisMax || 1));

  const gridLines = gridVals.map(v => `
    <line x1="${padL}" y1="${y(v).toFixed(1)}" x2="${W - padR}" y2="${y(v).toFixed(1)}" stroke="var(--border)" stroke-width="1"/>
    <text x="${padL - 8}" y="${(y(v) + 3).toFixed(1)}" text-anchor="end" font-size="10" fill="var(--muted)">${fmt(v)}</text>
  `).join('');

  const linePath = values.map((v, i) => `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const dots = values.map((v, i) => `
    <circle cx="${x(i).toFixed(1)}" cy="${y(v).toFixed(1)}" r="4" fill="var(--accent)" stroke="var(--bg-card)" stroke-width="2"/>
  `).join('');

  const labelIdxs = new Set([0, n - 1]);
  const step2 = Math.max(1, Math.round(n / 6));
  for (let i = 0; i < n; i += step2) labelIdxs.add(i);
  const xLabels = [...labelIdxs].sort((a, b) => a - b).map(i => `
    <text x="${x(i).toFixed(1)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="var(--muted)">${nflWeekShortLabel(pts[i].week)}</text>
  `).join('');

  const titleBase = metric === 'pct'
    ? (allowed ? 'Comp% Allowed per game' : 'Comp% per game')
    : (allowed ? 'Completions Allowed per game' : 'Completions per game');

  wrap.style.display = 'block';
  wrap.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
      <div style="font-size:12px;color:var(--muted)">${titleBase}</div>
      <div style="display:flex;gap:4px" id="nfl-trend-metric-btns">
        <button class="filter-btn${metric === 'pct' ? ' active' : ''}" onclick="nflSetTrendMetric('pct',this)">Comp %</button>
        <button class="filter-btn${metric === 'comp' ? ' active' : ''}" onclick="nflSetTrendMetric('comp',this)">Completions</button>
      </div>
    </div>
    <div style="position:relative">
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;cursor:crosshair" id="nfl-trend-svg">
        ${gridLines}
        <path d="${linePath}" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
        ${dots}
        <line id="nfl-trend-crosshair" x1="0" y1="${padT}" x2="0" y2="${H - padB}" stroke="var(--muted)" stroke-width="1" style="display:none"/>
        ${xLabels}
      </svg>
      <div id="nfl-trend-tooltip" style="position:absolute;pointer-events:none;display:none;background:var(--bg-card);border:1px solid var(--border);border-radius:6px;padding:8px 10px;font-size:12px;white-space:nowrap;box-shadow:0 4px 12px rgba(0,0,0,.4);z-index:5"></div>
    </div>
  `;

  const svg = document.getElementById('nfl-trend-svg');
  const tooltip = document.getElementById('nfl-trend-tooltip');
  const crosshair = document.getElementById('nfl-trend-crosshair');

  svg.addEventListener('pointermove', (e) => {
    const rect = svg.getBoundingClientRect();
    const mouseX = (e.clientX - rect.left) * (W / rect.width);
    let nearest = 0, best = Infinity;
    for (let i = 0; i < n; i++) {
      const d = Math.abs(x(i) - mouseX);
      if (d < best) { best = d; nearest = i; }
    }
    const p = pts[nearest];
    crosshair.style.display = '';
    crosshair.setAttribute('x1', x(nearest).toFixed(1));
    crosshair.setAttribute('x2', x(nearest).toFixed(1));

    tooltip.innerHTML = '';
    const strong = document.createElement('div');
    strong.style.fontWeight = '700';
    strong.textContent = `${p.comp}/${p.att} (${p.pct.toFixed(1)}%)`;
    const sub = document.createElement('div');
    sub.style.color = 'var(--muted)';
    sub.style.marginTop = '2px';
    sub.textContent = `${nflWeekLabel(p.week)} · vs ${p.opp}${p.team ? ' (' + p.team + ')' : ''}`;
    tooltip.appendChild(strong);
    tooltip.appendChild(sub);
    tooltip.style.display = 'block';

    const px = (x(nearest) / W) * rect.width;
    const py = (y(values[nearest]) / H) * rect.height;
    tooltip.style.left = Math.max(0, Math.min(px + 12, rect.width - 170)) + 'px';
    tooltip.style.top = Math.max(0, py - 44) + 'px';
  });
  svg.addEventListener('pointerleave', () => {
    tooltip.style.display = 'none';
    crosshair.style.display = 'none';
  });
}

function renderNflLog() {
  const thead = document.getElementById('nfl-log-thead');
  const body = document.getElementById('nfl-log-body');

  if (nflLogView === 'defense') {
    let games = nflApplyGameType(nflVisibleGames());
    if (nflLogTeamFilter !== 'all') games = games.filter(g => g.opponent === nflLogTeamFilter);

    if (nflLogTeamFilter !== 'all') {
      // One team selected: show the per-game breakdown behind the aggregate,
      // not just a single collapsed summary row.
      const totalAtt = games.reduce((s, g) => s + g.attempts, 0);
      const totalComp = games.reduce((s, g) => s + g.completions, 0);
      const allowedPct = totalAtt ? (totalComp / totalAtt * 100).toFixed(1) : '—';
      document.getElementById('nfl-log-count').textContent =
        `${games.length} game${games.length===1?'':'s'} · ${totalComp}/${totalAtt} allowed (${allowedPct}%)`;
      nflSetLogSummary(nflSummaryChips(games, true));
      nflRenderTrendChart(games, true);
      thead.innerHTML = `<tr>
        <th>Date</th><th>Wk</th><th>Opposing QB</th><th>Opposing Team</th><th>Defense H/A</th>
        <th style="text-align:right">Att Faced</th><th style="text-align:right">Comp Faced</th><th style="text-align:right">Comp% Allowed</th>
      </tr>`;
      if (!games.length) {
        body.innerHTML = '<tr><td colspan="8" style="text-align:center;color:var(--muted);padding:20px">No games match this filter</td></tr>';
        return;
      }
      const sorted = games.slice().sort((a, b) => (b.date||'').localeCompare(a.date||''));
      body.innerHTML = sorted.map(g => {
        const pct = g.attempts ? (g.completions/g.attempts*100).toFixed(1) : '—';
        const defenseHome = !g.is_home; // g.is_home describes the OFFENSE in this row
        return `<tr>
          <td class="mono">${g.date||'—'}</td>
          <td>${g.week!=null ? nflWeekLabel(g.week) : '—'}</td>
          <td>${g.qb_name}</td>
          <td>${g.team}</td>
          <td>${defenseHome?'Home':'Away'}</td>
          <td style="text-align:right" class="mono">${g.attempts}</td>
          <td style="text-align:right" class="mono">${g.completions}</td>
          <td style="text-align:right" class="mono">${pct}%</td>
        </tr>`;
      }).join('');
      return;
    }

    // "All Teams": leaderboard, one aggregate row per defense.
    const byTeam = {};
    games.forEach(g => {
      const t = g.opponent;
      if (!byTeam[t]) byTeam[t] = { team: t, games: 0, att: 0, comp: 0 };
      byTeam[t].games++;
      byTeam[t].att += g.attempts;
      byTeam[t].comp += g.completions;
    });
    const rows = Object.values(byTeam).sort((a, b) => (a.comp / a.att) - (b.comp / b.att));
    document.getElementById('nfl-log-count').textContent = rows.length + ' defense' + (rows.length===1?'':'s');
    nflSetLogSummary('');
    nflRenderTrendChart([], true);
    thead.innerHTML = `<tr>
      <th>Team (Defense)</th><th style="text-align:right">Games</th>
      <th style="text-align:right">Att Faced</th><th style="text-align:right">Comp Faced</th>
      <th style="text-align:right">Comp% Allowed</th>
    </tr>`;
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:20px">No games match this filter</td></tr>';
      return;
    }
    body.innerHTML = rows.map(r => `<tr>
      <td>${r.team}</td>
      <td style="text-align:right" class="mono">${r.games}</td>
      <td style="text-align:right" class="mono">${r.att}</td>
      <td style="text-align:right" class="mono">${r.comp}</td>
      <td style="text-align:right" class="mono">${(r.comp/r.att*100).toFixed(1)}%</td>
    </tr>`).join('');
    return;
  }

  thead.innerHTML = `<tr>
    <th>Date</th><th>Wk</th><th>QB</th><th>Team</th><th>Opp</th><th>H/A</th>
    <th style="text-align:right">Att</th><th style="text-align:right">Comp</th><th style="text-align:right">Comp%</th><th></th>
  </tr>`;
  const games = nflApplyGameType(nflLogFilteredGames());
  document.getElementById('nfl-log-count').textContent = games.length + ' game' + (games.length===1?'':'s');
  nflSetLogSummary(nflLogQbFilter !== 'all' ? nflSummaryChips(games, false) : '');
  nflRenderTrendChart(nflLogQbFilter !== 'all' ? games : [], false);
  if (!games.length) {
    body.innerHTML = '<tr><td colspan="10" style="text-align:center;color:var(--muted);padding:20px">No games match this filter</td></tr>';
    return;
  }
  body.innerHTML = games.map(g => {
    const pct = g.attempts ? (g.completions/g.attempts*100).toFixed(1) : '—';
    return `<tr>
      <td class="mono">${g.date||'—'}</td>
      <td>${g.week!=null ? nflWeekLabel(g.week) : '—'}</td>
      <td>${g.qb_name}</td>
      <td>${g.team}</td>
      <td>${g.opponent}</td>
      <td>${g.is_home?'Home':'Away'}</td>
      <td style="text-align:right" class="mono">${g.attempts}</td>
      <td style="text-align:right" class="mono">${g.completions}</td>
      <td style="text-align:right" class="mono">${pct}%</td>
      <td style="white-space:nowrap">
        <button class="nfl-icon-btn" onclick="nflEditGame('${g.id}')" title="Edit">✏️</button>
        <button class="nfl-icon-btn" onclick="nflDeleteGame('${g.id}')" title="Delete" style="color:var(--red)">✕</button>
      </td>
    </tr>`;
  }).join('');
}

function nflSetInHome(isHome) {
  nflInHome = isHome;
  document.getElementById('nfl-in-home-btn').classList.toggle('active', isHome);
  document.getElementById('nfl-in-away-btn').classList.toggle('active', !isHome);
}

function nflToggleMore(e) {
  e.preventDefault();
  const el = document.getElementById('nfl-more-stats');
  const isHidden = getComputedStyle(el).display === 'none';
  el.style.display = isHidden ? 'grid' : 'none';
  document.getElementById('nfl-more-toggle').textContent = isHidden ? '- Hide extra stats' : '+ Yards / TDs / INTs';
}

async function nflSaveEdit() {
  const status = document.getElementById('nfl-form-status');
  const payload = {
    id: nflEditId,
    season: parseInt(document.getElementById('nfl-in-season').value) || null,
    week: parseInt(document.getElementById('nfl-in-week').value) || null,
    date: document.getElementById('nfl-in-date').value,
    qb_name: document.getElementById('nfl-in-qb').value.trim(),
    team: document.getElementById('nfl-in-team').value,
    opponent: document.getElementById('nfl-in-opp').value,
    is_home: nflInHome,
    attempts: parseInt(document.getElementById('nfl-in-att').value),
    completions: parseInt(document.getElementById('nfl-in-comp').value),
    pass_yards: document.getElementById('nfl-in-yards').value ? parseInt(document.getElementById('nfl-in-yards').value) : null,
    pass_tds: document.getElementById('nfl-in-tds').value ? parseInt(document.getElementById('nfl-in-tds').value) : null,
    interceptions: document.getElementById('nfl-in-ints').value ? parseInt(document.getElementById('nfl-in-ints').value) : null,
  };
  if (!payload.qb_name || !payload.team || !payload.opponent || isNaN(payload.attempts) || isNaN(payload.completions)) {
    status.textContent = 'Fill in QB, team, opponent, attempts and completions.';
    status.style.color = 'var(--red)';
    return;
  }
  if (payload.team === payload.opponent) {
    status.textContent = 'Team and opponent must be different.';
    status.style.color = 'var(--red)';
    return;
  }
  if (payload.completions > payload.attempts) {
    status.textContent = 'Completions cannot exceed attempts.';
    status.style.color = 'var(--red)';
    return;
  }
  const res = await fetch('/api/nfl/games/update', {
    method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload)
  });
  const d = await res.json();
  if (!d.ok) {
    status.textContent = 'Error: ' + (d.error || 'unknown');
    status.style.color = 'var(--red)';
    return;
  }
  nflCancelEdit();
  await loadNflTab();
}

function nflEditGame(id) {
  const g = nflGames.find(x => x.id === id);
  if (!g) return;
  nflEditId = id;
  document.getElementById('nfl-edit-card').style.display = 'block';
  document.getElementById('nfl-in-season').value = g.season || '';
  document.getElementById('nfl-in-week').value = g.week || '';
  document.getElementById('nfl-in-date').value = g.date || '';
  document.getElementById('nfl-in-qb').value = g.qb_name || '';
  document.getElementById('nfl-in-team').value = g.team || '';
  document.getElementById('nfl-in-opp').value = g.opponent || '';
  nflSetInHome(!!g.is_home);
  document.getElementById('nfl-in-att').value = g.attempts;
  document.getElementById('nfl-in-comp').value = g.completions;
  document.getElementById('nfl-in-yards').value = g.pass_yards || '';
  document.getElementById('nfl-in-tds').value = g.pass_tds || '';
  document.getElementById('nfl-in-ints').value = g.interceptions || '';
  document.getElementById('nfl-form-status').textContent = '';
  document.getElementById('nfl-edit-card').scrollIntoView({behavior:'smooth'});
}

function nflCancelEdit() {
  nflEditId = null;
  document.getElementById('nfl-edit-card').style.display = 'none';
}

async function nflDeleteGame(id) {
  if (!confirm('Delete this game?')) return;
  await fetch('/api/nfl/games/delete', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({id})});
  if (nflEditId === id) nflCancelEdit();
  await loadNflTab();
}

// ---- Schedule-driven Add Game ----
let nflWeekGames = [];
let nflSelectedGame = null;
let nflQbRowSeq = 0;

async function nflLoadWeekGames() {
  const season = parseInt(document.getElementById('nfl-sched-season').value) || 2026;
  const week = document.getElementById('nfl-sched-week').value;
  const gameSel = document.getElementById('nfl-sched-game');
  document.getElementById('nfl-game-rows').style.display = 'none';
  nflSelectedGame = null;
  if (!week) {
    gameSel.innerHTML = '<option value="">Pick a season and week first…</option>';
    return;
  }
  const res = await fetch(`/api/nfl/schedule?season=${season}&week=${week}`);
  const d = await res.json();
  nflWeekGames = d.games || [];
  if (!nflWeekGames.length) {
    gameSel.innerHTML = '<option value="">No schedule loaded for this week</option>';
    return;
  }
  gameSel.innerHTML = '<option value="">Select a game…</option>' +
    nflWeekGames.map((g, i) => `<option value="${i}">${g.away_team} @ ${g.home_team}${g.date?' — '+g.date:''}</option>`).join('');
}

function nflQbRowHtml(side) {
  const id = ++nflQbRowSeq;
  return `<div class="nfl-qb-row" data-row-id="${id}" style="display:flex;gap:6px;margin-bottom:6px;align-items:center">
    <input list="nfl-qb-list" placeholder="QB name" class="nfl-input nfl-row-qb" style="flex:2" onkeydown="nflQbAutocompleteKeydown(event)">
    <input type="number" min="0" placeholder="Att" class="nfl-input nfl-row-att" style="flex:1">
    <input type="number" min="0" placeholder="Comp" class="nfl-input nfl-row-comp" style="flex:1">
    <button class="nfl-icon-btn" style="color:var(--red)" title="Remove" onclick="nflRemoveQbRow(this)">✕</button>
  </div>`;
}

function nflAddQbRow(side, e) {
  if (e) e.preventDefault();
  document.getElementById(side === 'home' ? 'nfl-home-qbs' : 'nfl-away-qbs')
    .insertAdjacentHTML('beforeend', nflQbRowHtml(side));
}

function nflRemoveQbRow(btn) {
  const row = btn.closest('.nfl-qb-row');
  const parent = row.parentElement;
  if (parent.children.length > 1) row.remove();
}

function nflSelectGame() {
  const idx = document.getElementById('nfl-sched-game').value;
  const rowsEl = document.getElementById('nfl-game-rows');
  if (idx === '') { rowsEl.style.display = 'none'; nflSelectedGame = null; return; }
  nflSelectedGame = nflWeekGames[parseInt(idx)];
  document.getElementById('nfl-away-label').textContent = nflSelectedGame.away_team + ' (Away)';
  document.getElementById('nfl-home-label').textContent = nflSelectedGame.home_team + ' (Home)';
  document.getElementById('nfl-away-qbs').innerHTML = nflQbRowHtml('away');
  document.getElementById('nfl-home-qbs').innerHTML = nflQbRowHtml('home');
  document.getElementById('nfl-add-status').textContent = '';
  rowsEl.style.display = 'block';
}

async function nflSaveGameRows() {
  const status = document.getElementById('nfl-add-status');
  if (!nflSelectedGame) return;
  const season = parseInt(document.getElementById('nfl-sched-season').value) || null;
  const week = parseInt(document.getElementById('nfl-sched-week').value) || null;
  const g = nflSelectedGame;

  const sides = [
    { key: 'away', team: g.away_team, opponent: g.home_team, is_home: false, wrap: 'nfl-away-qbs' },
    { key: 'home', team: g.home_team, opponent: g.away_team, is_home: true,  wrap: 'nfl-home-qbs' },
  ];

  const payloads = [];
  for (const side of sides) {
    const rows = document.getElementById(side.wrap).querySelectorAll('.nfl-qb-row');
    for (const row of rows) {
      const qb = row.querySelector('.nfl-row-qb').value.trim();
      const att = parseInt(row.querySelector('.nfl-row-att').value);
      const comp = parseInt(row.querySelector('.nfl-row-comp').value);
      if (!qb && isNaN(att) && isNaN(comp)) continue; // blank row, skip silently
      if (!qb || isNaN(att) || isNaN(comp)) {
        status.textContent = `Fill in QB name, attempts and completions for ${side.team} (or leave the whole row blank).`;
        status.style.color = 'var(--red)';
        return;
      }
      if (comp > att) {
        status.textContent = `${side.team}: completions (${comp}) can't exceed attempts (${att}).`;
        status.style.color = 'var(--red)';
        return;
      }
      payloads.push({
        season, week, date: g.date || '', qb_name: qb, team: side.team, opponent: side.opponent,
        is_home: side.is_home, attempts: att, completions: comp,
      });
    }
  }
  if (!payloads.length) {
    status.textContent = 'Enter at least one QB line.';
    status.style.color = 'var(--red)';
    return;
  }

  let saved = 0;
  for (const payload of payloads) {
    const res = await fetch('/api/nfl/games/add', {
      method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload)
    });
    const d = await res.json();
    if (d.ok) saved++;
  }
  status.textContent = `✓ Saved ${saved}/${payloads.length} QB line(s)`;
  status.style.color = 'var(--green)';
  document.getElementById('nfl-sched-game').value = '';
  document.getElementById('nfl-game-rows').style.display = 'none';
  nflSelectedGame = null;
  await loadNflTab();
}

function nflSetPredHome(val, btn) {
  nflPredHome = val;
  ['nfl-pred-either','nfl-pred-home','nfl-pred-away'].forEach(id => document.getElementById(id).classList.remove('active'));
  btn.classList.add('active');
}

let nflPredSide = 'over';
function nflSetPredSide(side, btn) {
  nflPredSide = side;
  ['nfl-pred-side-over','nfl-pred-side-under'].forEach(id => document.getElementById(id).classList.remove('active'));
  btn.classList.add('active');
}

let nflPredGameType = 'all';
function nflSetPredGameType(gt, btn) {
  nflPredGameType = gt;
  document.querySelectorAll('#nfl-pred-gametype-btns .filter-btn').forEach(b => b.classList.toggle('active', b === btn));
}

// Abramowitz & Stegun erf approximation (max error ~1.5e-7) — good enough for
// turning a normal-approximation prediction into a probability of clearing a line.
function nflErf(x) {
  const sign = x < 0 ? -1 : 1;
  x = Math.abs(x);
  const a1=0.254829592, a2=-0.284496736, a3=1.421413741, a4=-1.453152027, a5=1.061405429, p=0.3275911;
  const t = 1 / (1 + p * x);
  const y = 1 - (((((a5*t + a4)*t) + a3)*t + a2)*t + a1) * t * Math.exp(-x*x);
  return sign * y;
}
function nflNormalCdf(x, mean, sd) {
  if (!sd || sd <= 0) return x >= mean ? 1 : 0;
  return 0.5 * (1 + nflErf((x - mean) / (sd * Math.SQRT2)));
}
// Auto-detects American (e.g. -110, +150) vs decimal (e.g. 1.91) odds.
function nflOddsToImpliedProb(oddsStr) {
  const odds = parseFloat(oddsStr);
  if (isNaN(odds)) return null;
  if (Math.abs(odds) >= 100) {
    return odds > 0 ? 100 / (odds + 100) : (-odds) / ((-odds) + 100);
  }
  return odds > 1 ? 1 / odds : null;
}

function nflResetPredict() {
  document.getElementById('nfl-pred-qb').value = '';
  document.getElementById('nfl-pred-opp').selectedIndex = 0;
  document.getElementById('nfl-pred-line').value = '';
  document.getElementById('nfl-pred-odds').value = '';
  document.getElementById('nfl-pred-result').innerHTML = '';
  nflSetPredHome(null, document.getElementById('nfl-pred-either'));
  nflSetPredSide('over', document.getElementById('nfl-pred-side-over'));
  nflSetPredGameType('all', document.getElementById('nfl-pred-gt-all'));
}

async function nflRunPredict() {
  const qb = document.getElementById('nfl-pred-qb').value.trim();
  const opp = document.getElementById('nfl-pred-opp').value;
  const resultEl = document.getElementById('nfl-pred-result');
  if (!qb || !opp) {
    resultEl.innerHTML = '<div style="color:var(--red);font-size:13px;padding-top:10px">Pick a quarterback and an opponent.</div>';
    return;
  }
  const params = new URLSearchParams({qb, opponent: opp, game_type: nflPredGameType});
  if (nflPredHome !== null) params.set('is_home', nflPredHome ? 'true' : 'false');
  if (nflSeasonFilter !== 'all') params.set('season', nflSeasonFilter);
  const res = await fetch('/api/nfl/predict?' + params.toString());
  const d = await res.json();
  if (d.error) {
    resultEl.innerHTML = `<div style="color:var(--red);font-size:13px;padding-top:10px">${d.error}</div>`;
    return;
  }
  const warn = d.warning ? `<div style="font-size:12px;color:var(--yellow);margin-top:8px">⚠ ${d.warning}</div>` : '';

  // Bet assessment: treat the prediction as ~Normal(mean, sd) (sd derived from
  // the ±1SD range already returned), get P(clears the line) for the chosen
  // side, and compare to the sportsbook's implied probability from the odds.
  let assessment = '';
  const line = parseFloat(document.getElementById('nfl-pred-line').value);
  const impliedProb = nflOddsToImpliedProb(document.getElementById('nfl-pred-odds').value);
  if (!isNaN(line) && impliedProb !== null) {
    const mean = d.predicted_completions;
    const sd = Math.max(0.01, (d.range_high - d.range_low) / 2);
    const probOver = 1 - nflNormalCdf(line, mean, sd);
    const modelProb = nflPredSide === 'over' ? probOver : (1 - probOver);
    const edgePp = (modelProb - impliedProb) * 100;
    const good = edgePp > 0;
    const verdict = good ? 'Looks like a good bet' : 'Looks like a bad bet';
    const verdictColor = good ? 'var(--green)' : 'var(--red)';
    assessment = `
      <div class="card" style="margin-top:14px;background:var(--bg-input)">
        <div style="padding:14px 16px">
          <div style="font-weight:700;color:${verdictColor};margin-bottom:8px">${verdict} (${edgePp>=0?'+':''}${edgePp.toFixed(1)}pp edge)</div>
          <div style="font-size:12px;color:var(--muted);line-height:1.6">
            Model says ${(modelProb*100).toFixed(1)}% chance of ${nflPredSide.toUpperCase()} ${line} —
            the odds you entered imply ${(impliedProb*100).toFixed(1)}%.
            ${good ? 'Model thinks this is more likely than the price suggests.' : 'Model thinks this is less likely than the price suggests.'}
          </div>
        </div>
      </div>`;
  } else if (!isNaN(line) || document.getElementById('nfl-pred-odds').value) {
    assessment = '<div style="font-size:12px;color:var(--muted);margin-top:10px">Fill in both the line and the odds to get a bet assessment.</div>';
  }

  resultEl.innerHTML = `
    <div class="summary-bar" style="margin-bottom:0;margin-top:14px">
      <div class="chip"><span class="lbl">Simple Avg</span><span class="val">${d.simple_avg_completions ?? '—'}</span></div>
      <div class="chip"><span class="lbl">Matchup-Adjusted</span><span class="val b">${d.predicted_completions}</span></div>
      <div class="chip"><span class="lbl">Likely Range</span><span class="val sm">${d.range_low} – ${d.range_high}</span></div>
      <div class="chip"><span class="lbl">Predicted Attempts</span><span class="val sm">${d.predicted_attempts}</span></div>
      <div class="chip"><span class="lbl">Predicted Comp %</span><span class="val sm">${d.predicted_comp_pct}%</span></div>
      <div class="chip"><span class="lbl">Sample Size</span><span class="val sm">${d.qb_games_logged} QB / ${d.defense_games_logged} Def</span></div>
    </div>
    ${warn}
    ${assessment}`;
}

// ---- PL UNDERS ----
let plScheduleRows = [];
let plGwMatches = [];
let plSelectedMatch = null;
let plAllBets = [];
let plCategoryFilter = 'all';
let plStatusFilter = 'all';
let plGwFilter = 'all';
let _plCategoryChart = null;
let _plProfitChart = null;
const PL_UNDERS_STAKE_NOK_JS = 500;
const PL_CATEGORIES = [
  {key:'goals',    label:'Goals'},
  {key:'corners',  label:'Corners'},
  {key:'bookings', label:'Bookings'},
];

function plFmtKr(v) {
  return 'kr ' + (v||0).toLocaleString('nb-NO', {minimumFractionDigits:2, maximumFractionDigits:2});
}

async function loadPlUndersTab() {
  if (!plScheduleRows.length) await plLoadSchedule();
  await plLoadLedger();
}

async function plLoadSchedule() {
  const status = document.getElementById('pl-sched-status');
  const res = await fetch('/api/pl/schedule');
  const d = await res.json();
  plScheduleRows = d.fixtures || [];
  const gwSel = document.getElementById('pl-gw-select');
  if (!plScheduleRows.length) {
    gwSel.innerHTML = '<option value="">No schedule cached — click Refresh Schedule</option>';
    status.textContent = '';
    return;
  }
  const gws = [...new Set(plScheduleRows.map(r => r.gameweek))].sort((a,b) => a-b);
  gwSel.innerHTML = '<option value="">Select a gameweek…</option>' +
    gws.map(gw => `<option value="${gw}">Gameweek ${gw}</option>`).join('');
  status.textContent = `${plScheduleRows.length} fixtures loaded`;
}

async function plRefreshSchedule() {
  const btn = document.getElementById('pl-refresh-btn');
  const status = document.getElementById('pl-sched-status');
  btn.disabled = true;
  const prevText = btn.textContent;
  btn.textContent = 'Refreshing…';
  try {
    const res = await fetch('/api/pl/schedule/refresh', {method:'POST'});
    const d = await res.json();
    if (!d.ok) {
      status.textContent = 'Refresh failed: ' + (d.error || 'unknown error');
    } else {
      await plLoadSchedule();
      status.textContent = `Refreshed — ${d.count} fixtures cached`;
    }
  } catch(e) {
    status.textContent = 'Refresh failed: ' + e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = prevText;
  }
}

function plLoadGwMatches() {
  const gw = document.getElementById('pl-gw-select').value;
  const matchSel = document.getElementById('pl-match-select');
  document.getElementById('pl-bet-rows').style.display = 'none';
  plSelectedMatch = null;
  if (!gw) {
    matchSel.innerHTML = '<option value="">Pick a gameweek first…</option>';
    return;
  }
  plGwMatches = plScheduleRows.filter(r => String(r.gameweek) === String(gw))
    .sort((a,b) => (a.match_date||'').localeCompare(b.match_date||''));
  if (!plGwMatches.length) {
    matchSel.innerHTML = '<option value="">No matches found for this gameweek</option>';
    return;
  }
  matchSel.innerHTML = '<option value="">Select a match…</option>' +
    plGwMatches.map((m, i) => `<option value="${i}">${m.home_team} vs ${m.away_team}</option>`).join('');
}

function plSelectMatch() {
  const idx = document.getElementById('pl-match-select').value;
  const rowsEl = document.getElementById('pl-bet-rows');
  if (idx === '') { rowsEl.style.display = 'none'; plSelectedMatch = null; return; }
  plSelectedMatch = plGwMatches[parseInt(idx)];
  plRenderBetRows();
  rowsEl.style.display = 'block';
}

function plRenderBetRows() {
  const cont = document.getElementById('pl-rows-container');
  cont.innerHTML = PL_CATEGORIES.map(c => `
    <div style="display:grid;grid-template-columns:100px 1fr 110px 90px 90px;gap:8px;margin-bottom:8px;align-items:center">
      <div style="font-size:12px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.5px">${c.label}</div>
      <input type="text" placeholder="e.g. Under 2.5 goals" id="pl-desc-${c.key}" class="nfl-input">
      <input type="text" placeholder="Odds e.g. 1.85" id="pl-odds-${c.key}" class="nfl-input" style="text-align:right">
      <div style="font-size:12px;color:var(--muted);text-align:right">${plFmtKr(500)}</div>
      <button class="filter-btn active" onclick="plAddBet('${c.key}')" id="pl-add-${c.key}">Add Bet</button>
    </div>`).join('') + `<div id="pl-add-status" style="font-size:12px;margin-top:6px"></div>`;
}

async function plAddBet(category) {
  const status = document.getElementById('pl-add-status');
  const descEl = document.getElementById('pl-desc-' + category);
  const oddsEl = document.getElementById('pl-odds-' + category);
  const desc = descEl.value.trim();
  const odds = parseFloat((oddsEl.value || '').replace(',', '.'));
  if (!plSelectedMatch) return;
  if (!desc || !isFinite(odds) || odds < 1.01) {
    status.textContent = 'Enter a description and odds (>= 1.01) for this row.';
    status.style.color = 'var(--red)';
    return;
  }
  const btn = document.getElementById('pl-add-' + category);
  btn.disabled = true;
  try {
    const res = await fetch('/api/pl/unders/add', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        gameweek: plSelectedMatch.gameweek,
        home_team: plSelectedMatch.home_team,
        away_team: plSelectedMatch.away_team,
        match_date: plSelectedMatch.match_date,
        category,
        description: desc,
        odds_decimal: odds,
      }),
    });
    const d = await res.json();
    if (!d.ok) {
      status.textContent = 'Failed: ' + (d.error || 'unknown error');
      status.style.color = 'var(--red)';
      return;
    }
    descEl.value = '';
    oddsEl.value = '';
    status.textContent = `Added ${category} bet for ${plSelectedMatch.home_team} vs ${plSelectedMatch.away_team}.`;
    status.style.color = 'var(--green)';
    await plLoadLedger();
  } catch(e) {
    status.textContent = 'Failed: ' + e.message;
    status.style.color = 'var(--red)';
  } finally {
    btn.disabled = false;
  }
}

function setPlCategoryFilter(f, btn) {
  plCategoryFilter = f;
  document.querySelectorAll('#pl-category-filter-btns .filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  plRenderLedger();
}

function setPlStatusFilter(f, btn) {
  plStatusFilter = f;
  document.querySelectorAll('#page-plunders .status-filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  plRenderLedger();
}

function _plStatusMatches(b) {
  if (plStatusFilter === 'all') return true;
  if (plStatusFilter === 'pending') return b.status === 'pending';
  return b.status !== 'pending'; // 'settled'
}

function setPlGwFilter(v) {
  plGwFilter = v;
  plRenderLedger();
}

function _plGwMatches(b) {
  return plGwFilter === 'all' || String(b.gameweek) === String(plGwFilter);
}

// Repopulate the gameweek dropdown from whatever gameweeks actually have
// bets (not the full schedule — a gameweek with no bets yet isn't a useful
// filter option), preserving the current selection if it's still valid.
function _plPopulateGwFilter() {
  const sel = document.getElementById('pl-gw-filter-select');
  if (!sel) return;
  const prev = plGwFilter;
  const gws = [...new Set(plAllBets.map(b => b.gameweek).filter(gw => gw != null))]
    .sort((a,b) => a-b);
  sel.innerHTML = '<option value="all">All Gameweeks</option>' +
    gws.map(gw => `<option value="${gw}">Gameweek ${gw}</option>`).join('');
  if (prev !== 'all' && gws.some(gw => String(gw) === String(prev))) {
    sel.value = prev;
  } else {
    plGwFilter = 'all';
    sel.value = 'all';
  }
}

async function plLoadLedger() {
  const res = await fetch('/api/pl/unders');
  const d = await res.json();
  plAllBets = (d.bets || []).slice().sort((a,b) => (b.placed_at||'').localeCompare(a.placed_at||''));
  _plPopulateGwFilter();
  plRenderLedger();
}

function plRenderLedger() {
  // Category chart always breaks down by category (respecting only the status
  // and gameweek filters) so switching to a single category still shows how
  // it compares — filtering to just "Goals" would otherwise make its own
  // chart a single bar. Gameweek filtering applies at this same level (not
  // just to the ledger table) so both the stats chips and charts reflect a
  // single-gameweek view, not just the row list.
  const byStatus = plAllBets.filter(_plStatusMatches).filter(_plGwMatches);
  const bets = byStatus.filter(b => plCategoryFilter === 'all' || b.category === plCategoryFilter);

  const total = bets.length;
  const settled = bets.filter(b => b.status !== 'pending');
  const wins = bets.filter(b => b.status === 'settled_win').length;
  const losses = bets.filter(b => b.status === 'settled_loss').length;
  const winRate = (wins+losses) > 0 ? ((wins/(wins+losses))*100).toFixed(1)+'%' : '—';
  const staked = total * PL_UNDERS_STAKE_NOK_JS;
  const pnl = bets.reduce((sum,b) => sum + (b.pnl_nok||0), 0);
  // ROI denominator excludes voids (stake returned, never really at risk) —
  // same win/loss-only convention as the main Stats tab's ROI.
  const settledStaked = (wins + losses) * PL_UNDERS_STAKE_NOK_JS;
  const roi = settledStaked > 0 ? pnl / settledStaked : null;

  document.getElementById('pl-st-total').textContent = total;
  document.getElementById('pl-st-wl').textContent = `${wins}-${losses}`;
  document.getElementById('pl-st-winrate').textContent = winRate;
  document.getElementById('pl-st-staked').textContent = plFmtKr(staked);
  const roiEl = document.getElementById('pl-st-roi');
  if (roi != null) {
    roiEl.textContent = (roi>=0?'+':'') + (roi*100).toFixed(1) + '%';
    roiEl.className = 'val ' + (roi>=0 ? 'g' : 'r');
  } else {
    roiEl.textContent = '—';
    roiEl.className = 'val';
  }
  const pnlEl = document.getElementById('pl-st-pnl');
  pnlEl.textContent = (pnl>=0?'+':'') + plFmtKr(pnl);
  pnlEl.className = 'val ' + (pnl>=0 ? 'g' : 'r');
  document.getElementById('pl-ledger-sub').textContent = `${total} bet${total===1?'':'s'} — ${settled.length} settled`;

  const catPnl = {goals:0, corners:0, bookings:0};
  for (const b of byStatus) {
    if (b.pnl_nok != null) catPnl[b.category] = (catPnl[b.category]||0) + b.pnl_nok;
  }
  _renderPlCategoryChart(
    PL_CATEGORIES.map(c => c.label),
    PL_CATEGORIES.map(c => catPnl[c.key] || 0),
  );
  _renderPlProfitChart(settled);

  const body = document.getElementById('pl-ledger-body');
  if (!bets.length) {
    body.innerHTML = '<tr><td colspan="9" class="empty">No bets match this filter</td></tr>';
    return;
  }
  body.innerHTML = bets.map(b => {
    let statusCell;
    if (b.status === 'pending') {
      statusCell = `<span class="badge b-pending">Pending</span>
        <span style="margin-left:8px;white-space:nowrap">
          <button class="btn-grade-w" onclick="plSettleBet(this,'${b.id}','win')"
            style="padding:3px 8px;border-radius:5px;border:1px solid rgba(16,185,129,.4);background:rgba(16,185,129,.12);color:var(--green);cursor:pointer;font-size:11px;font-weight:600">Won</button>
          <button class="btn-grade-l" onclick="plSettleBet(this,'${b.id}','loss')"
            style="padding:3px 8px;border-radius:5px;border:1px solid rgba(239,68,68,.4);background:rgba(239,68,68,.12);color:var(--red);cursor:pointer;font-size:11px;font-weight:600">Lost</button>
          <button class="btn-grade-void" onclick="plSettleBet(this,'${b.id}','void')"
            style="padding:3px 8px;border-radius:5px;border:1px dashed rgba(100,116,139,.4);background:rgba(100,116,139,.08);color:var(--muted);cursor:pointer;font-size:11px;font-weight:600">Void</button>
        </span>`;
    } else if (b.status === 'void') {
      statusCell = '<span class="badge b-void">Void</span>';
    } else {
      statusCell = b.status === 'settled_win'
        ? '<span class="badge b-win">Won</span>'
        : '<span class="badge b-loss">Lost</span>';
    }
    const pnlCell = b.pnl_nok != null
      ? `<span style="color:${b.pnl_nok>=0?'var(--green)':'var(--red)'};font-weight:600">${b.pnl_nok>=0?'+':'-'}${plFmtKr(Math.abs(b.pnl_nok))}</span>`
      : '<span style="color:var(--muted)">—</span>';
    return `<tr data-id="${b.id}">
      <td class="mono">${b.gameweek ?? '—'}</td>
      <td>${b.home_team} vs ${b.away_team}</td>
      <td style="text-transform:capitalize">${b.category}</td>
      <td>${b.description}</td>
      <td class="mono" style="text-align:right">${b.odds_decimal}</td>
      <td class="mono" style="text-align:right">${plFmtKr(b.stake_nok)}</td>
      <td>${statusCell}</td>
      <td style="text-align:right">${pnlCell}</td>
      <td style="white-space:nowrap">
        <button class="nfl-icon-btn" onclick="plEditBet('${b.id}')" title="Edit">&#9998;</button>
        ${b.status==='pending' ? `<button class="nfl-icon-btn" onclick="plDeleteBet('${b.id}')" title="Delete">&#10005;</button>` : ''}
      </td>
    </tr>`;
  }).join('');
}

// ---- Edit an existing ledger bet ----
let plEditId = null;
let plEditGwMatches = [];

function plEditBet(id) {
  const b = plAllBets.find(x => x.id === id);
  if (!b) return;
  plEditId = id;

  const gws = [...new Set(plScheduleRows.map(r => r.gameweek))].sort((a,b) => a-b);
  const gwSel = document.getElementById('pl-edit-gw');
  gwSel.innerHTML = gws.length
    ? gws.map(gw => `<option value="${gw}">Gameweek ${gw}</option>`).join('')
    : `<option value="${b.gameweek}">Gameweek ${b.gameweek}</option>`;
  gwSel.value = b.gameweek;

  plEditLoadMatches(b.home_team, b.away_team);

  document.getElementById('pl-edit-category').value = b.category;
  document.getElementById('pl-edit-desc').value = b.description;
  document.getElementById('pl-edit-odds').value = b.odds_decimal;
  document.getElementById('pl-edit-result').value =
    {settled_win:'win', settled_loss:'loss', void:'void'}[b.status] || 'pending';
  document.getElementById('pl-edit-status').textContent = '';
  document.getElementById('pl-edit-card').style.display = 'block';
  document.getElementById('pl-edit-card').scrollIntoView({behavior:'smooth'});
}

function plEditLoadMatches(preselectHome, preselectAway) {
  const gw = document.getElementById('pl-edit-gw').value;
  const matchSel = document.getElementById('pl-edit-match');
  plEditGwMatches = plScheduleRows.filter(r => String(r.gameweek) === String(gw))
    .sort((a,b) => (a.match_date||'').localeCompare(b.match_date||''));

  if (!plEditGwMatches.length) {
    matchSel.innerHTML = '<option value="">No matches found for this gameweek</option>';
    return;
  }
  matchSel.innerHTML = plEditGwMatches.map((m, i) => `<option value="${i}">${m.home_team} vs ${m.away_team}</option>`).join('');

  if (preselectHome && preselectAway) {
    const idx = plEditGwMatches.findIndex(m => m.home_team === preselectHome && m.away_team === preselectAway);
    if (idx >= 0) matchSel.value = idx;
  }
}

function plCancelEdit() {
  plEditId = null;
  document.getElementById('pl-edit-card').style.display = 'none';
}

async function plSaveEdit() {
  const status = document.getElementById('pl-edit-status');
  const gw = parseInt(document.getElementById('pl-edit-gw').value);
  const matchIdx = document.getElementById('pl-edit-match').value;
  const category = document.getElementById('pl-edit-category').value;
  const description = document.getElementById('pl-edit-desc').value.trim();
  const odds = parseFloat((document.getElementById('pl-edit-odds').value || '').replace(',', '.'));
  const result = document.getElementById('pl-edit-result').value;

  if (matchIdx === '' || !plEditGwMatches[matchIdx]) {
    status.textContent = 'Pick a match.';
    status.style.color = 'var(--red)';
    return;
  }
  if (!description || !isFinite(odds) || odds < 1.01) {
    status.textContent = 'Enter a description and odds (>= 1.01).';
    status.style.color = 'var(--red)';
    return;
  }
  const match = plEditGwMatches[matchIdx];

  try {
    const res = await fetch('/api/pl/unders/update', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        id: plEditId,
        gameweek: gw,
        home_team: match.home_team,
        away_team: match.away_team,
        match_date: match.match_date,
        category,
        description,
        odds_decimal: odds,
        result,
      }),
    });
    const d = await res.json();
    if (!d.ok) {
      status.textContent = 'Failed: ' + (d.error || 'unknown error');
      status.style.color = 'var(--red)';
      return;
    }
    plCancelEdit();
    await plLoadLedger();
  } catch(e) {
    status.textContent = 'Failed: ' + e.message;
    status.style.color = 'var(--red)';
  }
}

function _renderPlCategoryChart(labels, data) {
  const ctx = document.getElementById('pl-category-chart').getContext('2d');
  if (_plCategoryChart) { _plCategoryChart.destroy(); _plCategoryChart = null; }
  _plCategoryChart = new Chart(ctx, {type:'bar', data:{labels, datasets:[{data,
    backgroundColor:data.map(v=>v>=0?'rgba(16,185,129,.7)':'rgba(239,68,68,.7)'),
    borderColor:data.map(v=>v>=0?'#10b981':'#ef4444'), borderWidth:1, borderRadius:4}]},
    options:{responsive:true, maintainAspectRatio:false,
      plugins:{legend:{display:false}, tooltip:{backgroundColor:'#1a2235', borderColor:'#1e2d45', borderWidth:1,
        callbacks:{label:c=>(c.raw>=0?'+':'-')+Math.round(Math.abs(c.raw)).toLocaleString('nb-NO')+' kr'}}},
      scales:{x:{grid:{color:'rgba(30,45,69,.4)'}, ticks:{color:'#64748b'}},
        y:{grid:{color:'rgba(30,45,69,.4)'}, ticks:{color:'#64748b', callback:v=>(v>=0?'+':'-')+Math.abs(v).toFixed(0)+' kr'}, beginAtZero:true}}}});
}

function _renderPlProfitChart(settled) {
  const ctx = document.getElementById('pl-profit-chart').getContext('2d');
  if (_plProfitChart) { _plProfitChart.destroy(); _plProfitChart = null; }
  const sorted = [...settled].filter(b => b.pnl_nok != null).sort((a,b) => new Date(a.settled_at||a.placed_at) - new Date(b.settled_at||b.placed_at));
  if (!sorted.length) return;
  let running = 0; const labels = [], data = [], ptColors = [];
  for (const b of sorted) {
    running = Math.round((running + (b.pnl_nok||0)) * 100) / 100;
    labels.push(b.settled_at ? new Date(b.settled_at).toLocaleDateString('nb-NO') : '—');
    data.push(running);
    ptColors.push(running >= 0 ? 'rgba(16,185,129,.9)' : 'rgba(239,68,68,.9)');
  }
  const finalPnl = data[data.length-1] || 0;
  _plProfitChart = new Chart(ctx, {type:'line', data:{labels, datasets:[{data,
    borderColor:finalPnl>=0?'#10b981':'#ef4444', backgroundColor:finalPnl>=0?'rgba(16,185,129,.08)':'rgba(239,68,68,.08)',
    borderWidth:2, fill:true, tension:0.3, pointBackgroundColor:ptColors, pointRadius:sorted.length>40?0:3, pointHoverRadius:5}]},
    options:{responsive:true, maintainAspectRatio:false,
      plugins:{legend:{display:false}, tooltip:{backgroundColor:'#1a2235', borderColor:'#1e2d45', borderWidth:1,
        callbacks:{label:c=>(c.parsed.y>=0?'+':'-')+Math.round(Math.abs(c.parsed.y)).toLocaleString('nb-NO')+' kr'}}},
      scales:{x:{grid:{color:'rgba(30,45,69,.4)'}, ticks:{color:'#64748b', maxRotation:35, maxTicksLimit:10}},
        y:{grid:{color:'rgba(30,45,69,.4)'}, ticks:{color:'#64748b', callback:v=>(v>=0?'+':'-')+Math.abs(v).toFixed(0)+' kr'}}}}});
}

async function plSettleBet(btn, id, result) {
  const row = btn.closest('tr');
  row.querySelectorAll('button').forEach(b => { b.disabled = true; b.style.opacity = '0.5'; });
  try {
    const res = await fetch('/api/pl/unders/settle', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id, result}),
    });
    const d = await res.json();
    if (!d.ok) {
      alert('Settle failed: ' + (d.error || 'unknown error'));
      row.querySelectorAll('button').forEach(b => { b.disabled = false; b.style.opacity = ''; });
      return;
    }
    await plLoadLedger();
  } catch(e) {
    alert('Settle failed: ' + e.message);
    row.querySelectorAll('button').forEach(b => { b.disabled = false; b.style.opacity = ''; });
  }
}

async function plDeleteBet(id) {
  if (!confirm('Delete this bet? This cannot be undone.')) return;
  await fetch('/api/pl/unders/delete', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({id}),
  });
  if (plEditId === id) plCancelEdit();
  await plLoadLedger();
}

// ---- NFL QB Ledger (manual completions prop bets) ----
let qblWeekGames = [];
let qblSelectedGame = null;
let qblSide = 'over';
let qblAllBets = [];
let qblStatusFilter = 'all';
let qblQbFilter = 'all';
let qblWeekFilter = 'all';
let _qblQbChart = null;
let _qblProfitChart = null;

function qblFmtKr(v) {
  return 'kr ' + (v||0).toLocaleString('nb-NO', {minimumFractionDigits:2, maximumFractionDigits:2});
}

function qblPopulateWeekSelect() {
  const sel = document.getElementById('qbl-sched-week');
  if (sel.options.length) return;
  sel.innerHTML = '<option value="">Select a week…</option>' +
    Array.from({length: 22}, (_, i) => i + 1).map(w => `<option value="${w}">${nflWeekLabel(w)}</option>`).join('');
}

async function loadQbLedgerTab() {
  qblPopulateWeekSelect();
  if (!nflGames.length) await loadNflTab();
  await qblLoadLedger();
}

async function qblLoadWeekGames() {
  const season = parseInt(document.getElementById('qbl-sched-season').value) || 2026;
  const week = document.getElementById('qbl-sched-week').value;
  const gameSel = document.getElementById('qbl-sched-game');
  document.getElementById('qbl-bet-row').style.display = 'none';
  qblSelectedGame = null;
  if (!week) {
    gameSel.innerHTML = '<option value="">Pick a season and week first…</option>';
    return;
  }
  const res = await fetch(`/api/nfl/schedule?season=${season}&week=${week}`);
  const d = await res.json();
  qblWeekGames = d.games || [];
  if (!qblWeekGames.length) {
    gameSel.innerHTML = '<option value="">No schedule loaded for this week</option>';
    return;
  }
  gameSel.innerHTML = '<option value="">Select a game…</option>' +
    qblWeekGames.map((g, i) => `<option value="${i}">${g.away_team} @ ${g.home_team}${g.date?' — '+g.date:''}</option>`).join('');
}

function qblSelectGame() {
  const idx = document.getElementById('qbl-sched-game').value;
  const rowEl = document.getElementById('qbl-bet-row');
  if (idx === '') { rowEl.style.display = 'none'; qblSelectedGame = null; return; }
  qblSelectedGame = qblWeekGames[parseInt(idx)];
  document.getElementById('qbl-qb').value = '';
  document.getElementById('qbl-line').value = '';
  document.getElementById('qbl-odds').value = '';
  document.getElementById('qbl-stake').value = '';
  document.getElementById('qbl-add-status').textContent = '';
  rowEl.style.display = 'block';
}

function qblSetSide(side, btn) {
  qblSide = side;
  document.getElementById('qbl-side-over').classList.toggle('active', side==='over');
  document.getElementById('qbl-side-under').classList.toggle('active', side==='under');
}

async function qblAddBet() {
  const status = document.getElementById('qbl-add-status');
  if (!qblSelectedGame) return;
  const qbName = document.getElementById('qbl-qb').value.trim();
  const line = parseFloat(document.getElementById('qbl-line').value);
  const odds = parseFloat((document.getElementById('qbl-odds').value || '').replace(',', '.'));
  const stake = parseFloat(document.getElementById('qbl-stake').value);
  if (!qbName || !isFinite(line) || !isFinite(odds) || odds < 1.01 || !isFinite(stake) || stake <= 0) {
    status.textContent = 'Enter QB, line, odds (>= 1.01) and a stake > 0.';
    status.style.color = 'var(--red)';
    return;
  }
  const season = parseInt(document.getElementById('qbl-sched-season').value) || null;
  const week = parseInt(document.getElementById('qbl-sched-week').value) || null;
  const g = qblSelectedGame;
  try {
    const res = await fetch('/api/nfl/qbbets/add', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        season, week, date: g.date || '', home_team: g.home_team, away_team: g.away_team,
        qb_name: qbName, side: qblSide, line, odds_decimal: odds, stake_nok: stake,
      }),
    });
    const d = await res.json();
    if (!d.ok) {
      status.textContent = 'Failed: ' + (d.error || 'unknown error');
      status.style.color = 'var(--red)';
      return;
    }
    document.getElementById('qbl-qb').value = '';
    document.getElementById('qbl-line').value = '';
    document.getElementById('qbl-odds').value = '';
    document.getElementById('qbl-stake').value = '';
    status.textContent = `Added ${qbName} ${qblSide} ${line} completions.`;
    status.style.color = 'var(--green)';
    await qblLoadLedger();
  } catch(e) {
    status.textContent = 'Failed: ' + e.message;
    status.style.color = 'var(--red)';
  }
}

function setQblStatusFilter(f, btn) {
  qblStatusFilter = f;
  document.querySelectorAll('#page-qbledger .status-filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  qblRenderLedger();
}

function _qblStatusMatches(b) {
  if (qblStatusFilter === 'all') return true;
  if (qblStatusFilter === 'pending') return b.status === 'pending';
  return b.status !== 'pending'; // 'settled'
}

function setQblQbFilter(v) { qblQbFilter = v; qblRenderLedger(); }
function setQblWeekFilter(v) { qblWeekFilter = v; qblRenderLedger(); }

function _qblQbMatches(b) { return qblQbFilter === 'all' || b.qb_name === qblQbFilter; }
function _qblWeekMatches(b) { return qblWeekFilter === 'all' || String(b.week) === String(qblWeekFilter); }

function _qblPopulateFilters() {
  const qbSel = document.getElementById('qbl-qb-filter-select');
  const weekSel = document.getElementById('qbl-week-filter-select');
  const prevQb = qblQbFilter, prevWeek = qblWeekFilter;

  const qbs = [...new Set(qblAllBets.map(b => b.qb_name).filter(Boolean))].sort();
  qbSel.innerHTML = '<option value="all">All QBs</option>' +
    qbs.map(q => `<option value="${q}">${q}</option>`).join('');
  qblQbFilter = qbs.includes(prevQb) ? prevQb : 'all';
  qbSel.value = qblQbFilter;

  const weeks = [...new Set(qblAllBets.map(b => b.week).filter(w => w != null))].sort((a,b) => a-b);
  weekSel.innerHTML = '<option value="all">All Weeks</option>' +
    weeks.map(w => `<option value="${w}">${nflWeekLabel(w)}</option>`).join('');
  qblWeekFilter = weeks.some(w => String(w) === String(prevWeek)) ? prevWeek : 'all';
  weekSel.value = qblWeekFilter;
}

async function qblLoadLedger() {
  const res = await fetch('/api/nfl/qbbets');
  const d = await res.json();
  qblAllBets = (d.bets || []).slice().sort((a,b) => (b.placed_at||'').localeCompare(a.placed_at||''));
  _qblPopulateFilters();
  qblRenderLedger();
}

function qblRenderLedger() {
  const byStatus = qblAllBets.filter(_qblStatusMatches).filter(_qblWeekMatches);
  const bets = byStatus.filter(_qblQbMatches);

  const total = bets.length;
  const settled = bets.filter(b => b.status !== 'pending');
  const wins = bets.filter(b => b.status === 'settled_win').length;
  const losses = bets.filter(b => b.status === 'settled_loss').length;
  const winRate = (wins+losses) > 0 ? ((wins/(wins+losses))*100).toFixed(1)+'%' : '—';
  const staked = bets.reduce((sum,b) => sum + (b.stake_nok||0), 0);
  const pnl = bets.reduce((sum,b) => sum + (b.pnl_nok||0), 0);
  const settledStaked = bets.filter(b => b.status === 'settled_win' || b.status === 'settled_loss')
    .reduce((sum,b) => sum + (b.stake_nok||0), 0);
  const roi = settledStaked > 0 ? pnl / settledStaked : null;

  document.getElementById('qbl-st-total').textContent = total;
  document.getElementById('qbl-st-wl').textContent = `${wins}-${losses}`;
  document.getElementById('qbl-st-winrate').textContent = winRate;
  document.getElementById('qbl-st-staked').textContent = qblFmtKr(staked);
  const roiEl = document.getElementById('qbl-st-roi');
  if (roi != null) {
    roiEl.textContent = (roi>=0?'+':'') + (roi*100).toFixed(1) + '%';
    roiEl.className = 'val ' + (roi>=0 ? 'g' : 'r');
  } else {
    roiEl.textContent = '—';
    roiEl.className = 'val';
  }
  const pnlEl = document.getElementById('qbl-st-pnl');
  pnlEl.textContent = (pnl>=0?'+':'') + qblFmtKr(pnl);
  pnlEl.className = 'val ' + (pnl>=0 ? 'g' : 'r');
  document.getElementById('qbl-ledger-sub').textContent = `${total} bet${total===1?'':'s'} — ${settled.length} settled`;

  const qbPnl = {};
  for (const b of byStatus) {
    if (b.pnl_nok != null) qbPnl[b.qb_name] = (qbPnl[b.qb_name]||0) + b.pnl_nok;
  }
  const qbLabels = Object.keys(qbPnl).sort((a,b) => qbPnl[b] - qbPnl[a]);
  _renderQblQbChart(qbLabels, qbLabels.map(q => qbPnl[q]));
  _renderQblProfitChart(settled);

  const body = document.getElementById('qbl-ledger-body');
  if (!bets.length) {
    body.innerHTML = '<tr><td colspan="9" class="empty">No bets match this filter</td></tr>';
    return;
  }
  body.innerHTML = bets.map(b => {
    let statusCell;
    if (b.status === 'pending') {
      statusCell = `<span class="badge b-pending">Pending</span>
        <span style="margin-left:8px;white-space:nowrap">
          <button class="btn-grade-w" onclick="qblSettleBet(this,'${b.id}','win')"
            style="padding:3px 8px;border-radius:5px;border:1px solid rgba(16,185,129,.4);background:rgba(16,185,129,.12);color:var(--green);cursor:pointer;font-size:11px;font-weight:600">Won</button>
          <button class="btn-grade-l" onclick="qblSettleBet(this,'${b.id}','loss')"
            style="padding:3px 8px;border-radius:5px;border:1px solid rgba(239,68,68,.4);background:rgba(239,68,68,.12);color:var(--red);cursor:pointer;font-size:11px;font-weight:600">Lost</button>
          <button class="btn-grade-void" onclick="qblSettleBet(this,'${b.id}','void')"
            style="padding:3px 8px;border-radius:5px;border:1px dashed rgba(100,116,139,.4);background:rgba(100,116,139,.08);color:var(--muted);cursor:pointer;font-size:11px;font-weight:600">Void</button>
        </span>`;
    } else if (b.status === 'void') {
      statusCell = '<span class="badge b-void">Void</span>';
    } else {
      statusCell = b.status === 'settled_win'
        ? '<span class="badge b-win">Won</span>'
        : '<span class="badge b-loss">Lost</span>';
    }
    const pnlCell = b.pnl_nok != null
      ? `<span style="color:${b.pnl_nok>=0?'var(--green)':'var(--red)'};font-weight:600">${b.pnl_nok>=0?'+':'-'}${qblFmtKr(Math.abs(b.pnl_nok))}</span>`
      : '<span style="color:var(--muted)">—</span>';
    const sideLbl = b.side === 'over' ? 'O' : 'U';
    return `<tr data-id="${b.id}">
      <td class="mono">${b.week ?? '—'}</td>
      <td>${b.away_team} @ ${b.home_team}</td>
      <td>${b.qb_name}</td>
      <td>${sideLbl} ${b.line} completions</td>
      <td class="mono" style="text-align:right">${b.odds_decimal}</td>
      <td class="mono" style="text-align:right">${qblFmtKr(b.stake_nok)}</td>
      <td>${statusCell}</td>
      <td style="text-align:right">${pnlCell}</td>
      <td style="white-space:nowrap">
        <button class="nfl-icon-btn" onclick="qblEditBet('${b.id}')" title="Edit">&#9998;</button>
        ${b.status==='pending' ? `<button class="nfl-icon-btn" onclick="qblDeleteBet('${b.id}')" title="Delete">&#10005;</button>` : ''}
      </td>
    </tr>`;
  }).join('');
}

// ---- Edit an existing ledger bet ----
let qblEditId = null;
let qblEditSide = 'over';

function qblEditSetSide(side, btn) {
  qblEditSide = side;
  document.getElementById('qbl-edit-side-over').classList.toggle('active', side==='over');
  document.getElementById('qbl-edit-side-under').classList.toggle('active', side==='under');
}

function qblEditBet(id) {
  const b = qblAllBets.find(x => x.id === id);
  if (!b) return;
  qblEditId = id;
  document.getElementById('qbl-edit-season').value = b.season ?? '';
  document.getElementById('qbl-edit-week').value = b.week ?? '';
  document.getElementById('qbl-edit-home').value = b.home_team;
  document.getElementById('qbl-edit-away').value = b.away_team;
  document.getElementById('qbl-edit-qb').value = b.qb_name;
  qblEditSetSide(b.side);
  document.getElementById('qbl-edit-line').value = b.line;
  document.getElementById('qbl-edit-odds').value = b.odds_decimal;
  document.getElementById('qbl-edit-stake').value = b.stake_nok;
  document.getElementById('qbl-edit-status').textContent = '';
  document.getElementById('qbl-edit-card').style.display = 'block';
  document.getElementById('qbl-edit-card').scrollIntoView({behavior:'smooth'});
}

function qblCancelEdit() {
  qblEditId = null;
  document.getElementById('qbl-edit-card').style.display = 'none';
}

async function qblSaveEdit() {
  const status = document.getElementById('qbl-edit-status');
  const season = parseInt(document.getElementById('qbl-edit-season').value) || null;
  const week = parseInt(document.getElementById('qbl-edit-week').value) || null;
  const home_team = document.getElementById('qbl-edit-home').value.trim();
  const away_team = document.getElementById('qbl-edit-away').value.trim();
  const qb_name = document.getElementById('qbl-edit-qb').value.trim();
  const line = parseFloat(document.getElementById('qbl-edit-line').value);
  const odds = parseFloat((document.getElementById('qbl-edit-odds').value || '').replace(',', '.'));
  const stake = parseFloat(document.getElementById('qbl-edit-stake').value);

  if (!home_team || !away_team || !qb_name || !isFinite(line) || !isFinite(odds) || odds < 1.01 || !isFinite(stake) || stake <= 0) {
    status.textContent = 'Fill in teams, QB, line, odds (>= 1.01) and a stake > 0.';
    status.style.color = 'var(--red)';
    return;
  }

  try {
    const res = await fetch('/api/nfl/qbbets/update', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        id: qblEditId, season, week, home_team, away_team,
        qb_name, side: qblEditSide, line, odds_decimal: odds, stake_nok: stake,
      }),
    });
    const d = await res.json();
    if (!d.ok) {
      status.textContent = 'Failed: ' + (d.error || 'unknown error');
      status.style.color = 'var(--red)';
      return;
    }
    qblCancelEdit();
    await qblLoadLedger();
  } catch(e) {
    status.textContent = 'Failed: ' + e.message;
    status.style.color = 'var(--red)';
  }
}

function _renderQblQbChart(labels, data) {
  const ctx = document.getElementById('qbl-qb-chart').getContext('2d');
  if (_qblQbChart) { _qblQbChart.destroy(); _qblQbChart = null; }
  _qblQbChart = new Chart(ctx, {type:'bar', data:{labels, datasets:[{data,
    backgroundColor:data.map(v=>v>=0?'rgba(16,185,129,.7)':'rgba(239,68,68,.7)'),
    borderColor:data.map(v=>v>=0?'#10b981':'#ef4444'), borderWidth:1, borderRadius:4}]},
    options:{responsive:true, maintainAspectRatio:false,
      plugins:{legend:{display:false}, tooltip:{backgroundColor:'#1a2235', borderColor:'#1e2d45', borderWidth:1,
        callbacks:{label:c=>(c.raw>=0?'+':'-')+Math.round(Math.abs(c.raw)).toLocaleString('nb-NO')+' kr'}}},
      scales:{x:{grid:{color:'rgba(30,45,69,.4)'}, ticks:{color:'#64748b'}},
        y:{grid:{color:'rgba(30,45,69,.4)'}, ticks:{color:'#64748b', callback:v=>(v>=0?'+':'-')+Math.abs(v).toFixed(0)+' kr'}, beginAtZero:true}}}});
}

function _renderQblProfitChart(settled) {
  const ctx = document.getElementById('qbl-profit-chart').getContext('2d');
  if (_qblProfitChart) { _qblProfitChart.destroy(); _qblProfitChart = null; }
  const sorted = [...settled].filter(b => b.pnl_nok != null).sort((a,b) => new Date(a.settled_at||a.placed_at) - new Date(b.settled_at||b.placed_at));
  if (!sorted.length) return;
  let running = 0; const labels = [], data = [], ptColors = [];
  for (const b of sorted) {
    running = Math.round((running + (b.pnl_nok||0)) * 100) / 100;
    labels.push(b.settled_at ? new Date(b.settled_at).toLocaleDateString('nb-NO') : '—');
    data.push(running);
    ptColors.push(running >= 0 ? 'rgba(16,185,129,.9)' : 'rgba(239,68,68,.9)');
  }
  const finalPnl = data[data.length-1] || 0;
  _qblProfitChart = new Chart(ctx, {type:'line', data:{labels, datasets:[{data,
    borderColor:finalPnl>=0?'#10b981':'#ef4444', backgroundColor:finalPnl>=0?'rgba(16,185,129,.08)':'rgba(239,68,68,.08)',
    borderWidth:2, fill:true, tension:0.3, pointBackgroundColor:ptColors, pointRadius:sorted.length>40?0:3, pointHoverRadius:5}]},
    options:{responsive:true, maintainAspectRatio:false,
      plugins:{legend:{display:false}, tooltip:{backgroundColor:'#1a2235', borderColor:'#1e2d45', borderWidth:1,
        callbacks:{label:c=>(c.parsed.y>=0?'+':'-')+Math.round(Math.abs(c.parsed.y)).toLocaleString('nb-NO')+' kr'}}},
      scales:{x:{grid:{color:'rgba(30,45,69,.4)'}, ticks:{color:'#64748b', maxRotation:35, maxTicksLimit:10}},
        y:{grid:{color:'rgba(30,45,69,.4)'}, ticks:{color:'#64748b', callback:v=>(v>=0?'+':'-')+Math.abs(v).toFixed(0)+' kr'}}}}});
}

async function qblSettleBet(btn, id, result) {
  const row = btn.closest('tr');
  row.querySelectorAll('button').forEach(b => { b.disabled = true; b.style.opacity = '0.5'; });
  try {
    const res = await fetch('/api/nfl/qbbets/settle', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id, result}),
    });
    const d = await res.json();
    if (!d.ok) {
      alert('Settle failed: ' + (d.error || 'unknown error'));
      row.querySelectorAll('button').forEach(b => { b.disabled = false; b.style.opacity = ''; });
      return;
    }
    await qblLoadLedger();
  } catch(e) {
    alert('Settle failed: ' + e.message);
    row.querySelectorAll('button').forEach(b => { b.disabled = false; b.style.opacity = ''; });
  }
}

async function qblDeleteBet(id) {
  if (!confirm('Delete this bet? This cannot be undone.')) return;
  await fetch('/api/nfl/qbbets/delete', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({id}),
  });
  if (qblEditId === id) qblCancelEdit();
  await qblLoadLedger();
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
            # Blank/missing pnl means the bet hasn't settled yet — import it
            # as open (matches the live bot's "pending" status for open
            # positions) rather than guessing at a result.
            pnl_raw = row.get("pnl")
            pnl   = float(pnl_raw) if pnl_raw is not None else None
            stake = float(row["stake"])
            odds  = float(row["odds"]) if row.get("odds") is not None else None
            label = row.get("description", "").strip()
            bt    = row.get("betType", "").strip()
            sl    = row.get("sportLeague", "").strip()
            sm    = row.get("sportMarket", "").strip()

            if pnl is None:
                status = "pending"
            elif pnl > 0:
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
                "pnl_usd":     pnl,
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
# NFL QB completions tracker
# ---------------------------------------------------------------------------

@app.get("/api/nfl/schedule")
async def nfl_get_schedule(season: int, week: int) -> dict:
    rows = _read_schedule()
    matches = [r for r in rows if r.get("season") == season and r.get("week") == week]
    matches.sort(key=lambda r: r.get("date") or "")
    return {"games": matches}


@app.post("/api/nfl/schedule/add")
async def nfl_add_schedule_game(req: Request) -> dict:
    body = await req.json()
    home = body.get("home_team")
    away = body.get("away_team")
    season = body.get("season")
    week = body.get("week")
    if not home or not away or season is None or week is None:
        return JSONResponse({"ok": False, "error": "season, week, home_team, away_team are required"}, status_code=400)
    entry = {
        "id": str(uuid.uuid4()),
        "season": season,
        "week": week,
        "date": body.get("date") or "",
        "home_team": home,
        "away_team": away,
    }
    rows = _read_schedule()
    rows.append(entry)
    _write_schedule(rows)
    return {"ok": True, "id": entry["id"]}


@app.get("/api/nfl/games")
async def nfl_list_games() -> dict:
    games = _read_qb_games()
    games.sort(key=lambda g: g.get("date") or "", reverse=True)
    # Union with schedule seasons too, so an upcoming season with a loaded
    # schedule but zero logged games yet still shows up as a filter option.
    schedule_seasons = {r["season"] for r in _read_schedule() if r.get("season") is not None}
    game_seasons = {g["season"] for g in games if g.get("season") is not None}
    seasons = sorted(game_seasons | schedule_seasons, reverse=True)
    return {"games": games, "seasons": seasons}


@app.post("/api/nfl/games/add")
async def nfl_add_game(req: Request) -> dict:
    body = await req.json()
    try:
        attempts = int(body["attempts"])
        completions = int(body["completions"])
    except (KeyError, TypeError, ValueError):
        return JSONResponse({"ok": False, "error": "attempts and completions are required integers"}, status_code=400)
    qb_name = (body.get("qb_name") or "").strip()
    team = body.get("team") or ""
    opponent = body.get("opponent") or ""
    if not qb_name or not team or not opponent:
        return JSONResponse({"ok": False, "error": "qb_name, team, and opponent are required"}, status_code=400)
    if team == opponent:
        return JSONResponse({"ok": False, "error": "team and opponent must be different"}, status_code=400)
    if completions > attempts:
        return JSONResponse({"ok": False, "error": "completions cannot exceed attempts"}, status_code=400)

    entry = {
        "id": str(uuid.uuid4()),
        "season": body.get("season"),
        "week": body.get("week"),
        "date": body.get("date") or "",
        "qb_name": qb_name,
        "team": team,
        "opponent": opponent,
        "is_home": bool(body.get("is_home")),
        "attempts": attempts,
        "completions": completions,
        "pass_yards": body.get("pass_yards"),
        "pass_tds": body.get("pass_tds"),
        "interceptions": body.get("interceptions"),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    rows = _read_qb_games()
    rows.append(entry)
    _write_qb_games(rows)
    return {"ok": True, "id": entry["id"]}


@app.post("/api/nfl/games/update")
async def nfl_update_game(req: Request) -> dict:
    body = await req.json()
    gid = body.get("id")
    if not gid:
        return JSONResponse({"ok": False, "error": "id required"}, status_code=400)
    if "team" in body and "opponent" in body and body["team"] == body["opponent"]:
        return JSONResponse({"ok": False, "error": "team and opponent must be different"}, status_code=400)

    rows = _read_qb_games()
    found = False
    editable = ("season", "week", "date", "qb_name", "team", "opponent", "is_home",
                "attempts", "completions", "pass_yards", "pass_tds", "interceptions")
    for r in rows:
        if r.get("id") == gid:
            updated = dict(r)
            for field in editable:
                if field in body:
                    updated[field] = body[field]
            if int(updated.get("completions") or 0) > int(updated.get("attempts") or 0):
                return JSONResponse({"ok": False, "error": "completions cannot exceed attempts"}, status_code=400)
            r.update(updated)
            found = True
            break
    if not found:
        return JSONResponse({"ok": False, "error": "game not found"}, status_code=404)
    _write_qb_games(rows)
    return {"ok": True}


@app.post("/api/nfl/games/delete")
async def nfl_delete_game(req: Request) -> dict:
    body = await req.json()
    gid = body.get("id")
    rows = _read_qb_games()
    new_rows = [r for r in rows if r.get("id") != gid]
    if len(new_rows) == len(rows):
        return JSONResponse({"ok": False, "error": "game not found"}, status_code=404)
    _write_qb_games(new_rows)
    return {"ok": True}


@app.get("/api/nfl/predict")
async def nfl_predict(qb: str, opponent: str, is_home: str = "", season: str = "", game_type: str = "all") -> dict:
    home_filter = {"true": True, "false": False}.get(is_home.lower())
    season_filter = int(season) if season.strip().isdigit() else None
    return _predict_completions(qb, opponent, home_filter, season_filter, game_type)


# ---------------------------------------------------------------------------
# NFL QB Ledger (manual dry-run completions prop bets)
# ---------------------------------------------------------------------------

NFL_QB_BET_SIDES = ("over", "under")


@app.get("/api/nfl/qbbets")
async def nfl_list_qb_bets() -> dict:
    return {"bets": _read_nfl_qb_bets()}


@app.post("/api/nfl/qbbets/add")
async def nfl_add_qb_bet(req: Request) -> dict:
    body = await req.json()
    qb_name = (body.get("qb_name") or "").strip()
    side = body.get("side")
    home_team = body.get("home_team")
    away_team = body.get("away_team")
    try:
        line = float(body.get("line"))
        odds = float(body.get("odds_decimal"))
        stake = float(body.get("stake_nok"))
    except (TypeError, ValueError):
        return JSONResponse({"ok": False, "error": "line, odds_decimal, and stake_nok must be numbers"}, status_code=400)

    if not qb_name:
        return JSONResponse({"ok": False, "error": "qb_name is required"}, status_code=400)
    if side not in NFL_QB_BET_SIDES:
        return JSONResponse({"ok": False, "error": f"side must be one of {NFL_QB_BET_SIDES}"}, status_code=400)
    if not home_team or not away_team:
        return JSONResponse({"ok": False, "error": "home_team and away_team are required"}, status_code=400)
    if odds < 1.01:
        return JSONResponse({"ok": False, "error": "odds_decimal must be >= 1.01"}, status_code=400)
    if stake <= 0:
        return JSONResponse({"ok": False, "error": "stake_nok must be > 0"}, status_code=400)

    entry = {
        "id": str(uuid.uuid4()),
        "season": body.get("season"),
        "week": body.get("week"),
        "date": body.get("date") or "",
        "home_team": home_team,
        "away_team": away_team,
        "qb_name": qb_name,
        "side": side,
        "line": line,
        "odds_decimal": odds,
        "stake_nok": stake,
        "status": "pending",
        "pnl_nok": None,
        "placed_at": datetime.now(timezone.utc).isoformat(),
        "settled_at": None,
    }
    rows = _read_nfl_qb_bets()
    rows.append(entry)
    _write_nfl_qb_bets(rows)
    return {"ok": True, "id": entry["id"]}


@app.post("/api/nfl/qbbets/update")
async def nfl_update_qb_bet(req: Request) -> dict:
    body = await req.json()
    bet_id = body.get("id")
    qb_name = (body.get("qb_name") or "").strip()
    side = body.get("side")
    home_team = body.get("home_team")
    away_team = body.get("away_team")
    try:
        line = float(body.get("line"))
        odds = float(body.get("odds_decimal"))
        stake = float(body.get("stake_nok"))
    except (TypeError, ValueError):
        return JSONResponse({"ok": False, "error": "line, odds_decimal, and stake_nok must be numbers"}, status_code=400)

    if not bet_id:
        return JSONResponse({"ok": False, "error": "id is required"}, status_code=400)
    if not qb_name:
        return JSONResponse({"ok": False, "error": "qb_name is required"}, status_code=400)
    if side not in NFL_QB_BET_SIDES:
        return JSONResponse({"ok": False, "error": f"side must be one of {NFL_QB_BET_SIDES}"}, status_code=400)
    if not home_team or not away_team:
        return JSONResponse({"ok": False, "error": "home_team and away_team are required"}, status_code=400)
    if odds < 1.01:
        return JSONResponse({"ok": False, "error": "odds_decimal must be >= 1.01"}, status_code=400)
    if stake <= 0:
        return JSONResponse({"ok": False, "error": "stake_nok must be > 0"}, status_code=400)

    rows = _read_nfl_qb_bets()
    updated = False
    for r in rows:
        if r.get("id") == bet_id:
            r["season"] = body.get("season")
            r["week"] = body.get("week")
            r["home_team"] = home_team
            r["away_team"] = away_team
            r["qb_name"] = qb_name
            r["side"] = side
            r["line"] = line
            r["odds_decimal"] = odds
            r["stake_nok"] = stake
            # Odds/stake may have changed on an already-settled bet — recompute
            # its P&L rather than leaving a stale number.
            if r.get("status") == "settled_win":
                r["pnl_nok"] = round(stake * (odds - 1), 2) if odds > 1 else round(stake, 2)
            elif r.get("status") == "settled_loss":
                r["pnl_nok"] = round(-stake, 2)
            updated = True
            break

    if not updated:
        return JSONResponse({"ok": False, "error": f"bet {bet_id!r} not found"}, status_code=404)
    _write_nfl_qb_bets(rows)
    return {"ok": True}


@app.post("/api/nfl/qbbets/settle")
async def nfl_settle_qb_bet(req: Request) -> dict:
    body = await req.json()
    bet_id = body.get("id")
    result = body.get("result")
    if not bet_id or result not in ("win", "loss", "void"):
        return JSONResponse({"ok": False, "error": "id and result (win|loss|void) required"}, status_code=400)

    rows = _read_nfl_qb_bets()
    updated = False
    for r in rows:
        if r.get("id") == bet_id:
            stake = r.get("stake_nok", 0) or 0
            odds = float(r.get("odds_decimal") or 0)
            if result == "win":
                r["pnl_nok"] = round(stake * (odds - 1), 2) if odds > 1 else round(stake, 2)
                r["status"] = "settled_win"
            elif result == "loss":
                r["pnl_nok"] = round(-stake, 2)
                r["status"] = "settled_loss"
            else:
                r["pnl_nok"] = 0.0
                r["status"] = "void"
            r["settled_at"] = datetime.now(timezone.utc).isoformat()
            updated = True
            break

    if not updated:
        return JSONResponse({"ok": False, "error": f"bet {bet_id!r} not found"}, status_code=404)
    _write_nfl_qb_bets(rows)
    return {"ok": True}


@app.post("/api/nfl/qbbets/delete")
async def nfl_delete_qb_bet(req: Request) -> dict:
    body = await req.json()
    bet_id = body.get("id")
    rows = _read_nfl_qb_bets()
    new_rows = [r for r in rows if r.get("id") != bet_id]
    if len(new_rows) == len(rows):
        return JSONResponse({"ok": False, "error": f"bet {bet_id!r} not found"}, status_code=404)
    _write_nfl_qb_bets(new_rows)
    return {"ok": True}


# ---------------------------------------------------------------------------
# PL Unders tracker (dry-run manual Goals/Corners/Bookings unders, 2026/27 EPL)
# ---------------------------------------------------------------------------

PL_FIXTURE_FEED_URL = "https://fixturedownload.com/feed/json/epl-2026"


@app.get("/api/pl/schedule")
async def pl_get_schedule() -> dict:
    return {"fixtures": _read_pl_schedule()}


@app.post("/api/pl/schedule/refresh")
async def pl_refresh_schedule() -> dict:
    import urllib.request

    req = urllib.request.Request(
        PL_FIXTURE_FEED_URL,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=502)

    fixtures = [
        {
            "gameweek": row.get("RoundNumber"),
            "home_team": row.get("HomeTeam"),
            "away_team": row.get("AwayTeam"),
            "match_date": row.get("DateUtc"),
        }
        for row in raw
        if row.get("HomeTeam") and row.get("AwayTeam")
    ]
    _write_pl_schedule(fixtures)
    _log.info("PL schedule refreshed: %d fixtures", len(fixtures))
    return {"ok": True, "count": len(fixtures)}


@app.get("/api/pl/unders")
async def pl_list_unders() -> dict:
    return {"bets": _read_pl_unders()}


@app.post("/api/pl/unders/add")
async def pl_add_under(req: Request) -> dict:
    body = await req.json()
    category = body.get("category")
    description = (body.get("description") or "").strip()
    try:
        odds = float(body.get("odds_decimal"))
    except (TypeError, ValueError):
        odds = 0.0
    gameweek = body.get("gameweek")
    home_team = body.get("home_team")
    away_team = body.get("away_team")

    if category not in PL_UNDERS_CATEGORIES:
        return JSONResponse({"ok": False, "error": f"category must be one of {PL_UNDERS_CATEGORIES}"}, status_code=400)
    if not description:
        return JSONResponse({"ok": False, "error": "description is required"}, status_code=400)
    if odds < 1.01:
        return JSONResponse({"ok": False, "error": "odds_decimal must be >= 1.01"}, status_code=400)
    if not home_team or not away_team:
        return JSONResponse({"ok": False, "error": "home_team and away_team are required"}, status_code=400)

    entry = {
        "id": str(uuid.uuid4()),
        "gameweek": gameweek,
        "home_team": home_team,
        "away_team": away_team,
        "match_date": body.get("match_date"),
        "category": category,
        "description": description,
        "odds_decimal": odds,
        "stake_nok": PL_UNDERS_STAKE_NOK,
        "status": "pending",
        "pnl_nok": None,
        "placed_at": datetime.now(timezone.utc).isoformat(),
        "settled_at": None,
    }
    rows = _read_pl_unders()
    rows.append(entry)
    _write_pl_unders(rows)
    return {"ok": True, "id": entry["id"]}


def _pl_apply_result(r: dict, result: str) -> None:
    """Set status + P&L for win|loss|void|pending from the bet's own stake/odds."""
    stake = r.get("stake_nok", 0) or 0
    odds = float(r.get("odds_decimal") or 0)
    if result == "win":
        r["pnl_nok"] = round(stake * (odds - 1), 2) if odds > 1 else round(stake, 2)
        r["status"] = "settled_win"
    elif result == "loss":
        r["pnl_nok"] = round(-stake, 2)
        r["status"] = "settled_loss"
    elif result == "void":
        # Void: market/fixture cancelled — stake returned, no P&L impact.
        r["pnl_nok"] = 0.0
        r["status"] = "void"
    else:
        r["pnl_nok"] = None
        r["status"] = "pending"


@app.post("/api/pl/unders/update")
async def pl_update_under(req: Request) -> dict:
    body = await req.json()
    bet_id = body.get("id")
    category = body.get("category")
    description = (body.get("description") or "").strip()
    try:
        odds = float(body.get("odds_decimal"))
    except (TypeError, ValueError):
        odds = 0.0
    home_team = body.get("home_team")
    away_team = body.get("away_team")
    result = body.get("result")

    if not bet_id:
        return JSONResponse({"ok": False, "error": "id is required"}, status_code=400)
    if result not in (None, "pending", "win", "loss", "void"):
        return JSONResponse({"ok": False, "error": "result must be pending|win|loss|void"}, status_code=400)
    if category not in PL_UNDERS_CATEGORIES:
        return JSONResponse({"ok": False, "error": f"category must be one of {PL_UNDERS_CATEGORIES}"}, status_code=400)
    if not description:
        return JSONResponse({"ok": False, "error": "description is required"}, status_code=400)
    if odds < 1.01:
        return JSONResponse({"ok": False, "error": "odds_decimal must be >= 1.01"}, status_code=400)
    if not home_team or not away_team:
        return JSONResponse({"ok": False, "error": "home_team and away_team are required"}, status_code=400)

    rows = _read_pl_unders()
    updated = False
    for r in rows:
        if r.get("id") == bet_id:
            r["gameweek"] = body.get("gameweek")
            r["home_team"] = home_team
            r["away_team"] = away_team
            r["match_date"] = body.get("match_date")
            r["category"] = category
            r["description"] = description
            r["odds_decimal"] = odds
            # Re-grade (wrong button clicked) and/or recompute P&L with corrected
            # odds. Keep the original settled_at so the profit chart order holds.
            current = {"settled_win": "win", "settled_loss": "loss", "void": "void"}.get(r.get("status"), "pending")
            _pl_apply_result(r, result or current)
            if r["status"] == "pending":
                r["settled_at"] = None
            elif not r.get("settled_at"):
                r["settled_at"] = datetime.now(timezone.utc).isoformat()
            updated = True
            break

    if not updated:
        return JSONResponse({"ok": False, "error": f"bet {bet_id!r} not found"}, status_code=404)
    _write_pl_unders(rows)
    return {"ok": True}


@app.post("/api/pl/unders/settle")
async def pl_settle_under(req: Request) -> dict:
    body = await req.json()
    bet_id = body.get("id")
    result = body.get("result")
    if not bet_id or result not in ("win", "loss", "void"):
        return JSONResponse({"ok": False, "error": "id and result (win|loss|void) required"}, status_code=400)

    rows = _read_pl_unders()
    updated = False
    for r in rows:
        if r.get("id") == bet_id:
            _pl_apply_result(r, result)
            r["settled_at"] = datetime.now(timezone.utc).isoformat()
            updated = True
            break

    if not updated:
        return JSONResponse({"ok": False, "error": f"bet {bet_id!r} not found"}, status_code=404)
    _write_pl_unders(rows)
    return {"ok": True}


@app.post("/api/pl/unders/delete")
async def pl_delete_under(req: Request) -> dict:
    body = await req.json()
    bet_id = body.get("id")
    rows = _read_pl_unders()
    new_rows = [r for r in rows if r.get("id") != bet_id]
    if len(new_rows) == len(rows):
        return JSONResponse({"ok": False, "error": f"bet {bet_id!r} not found"}, status_code=404)
    _write_pl_unders(new_rows)
    return {"ok": True}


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


def _read_qb_games() -> list[dict]:
    if not QB_GAMES_FILE.exists():
        return []
    rows: list[dict] = []
    with QB_GAMES_FILE.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _write_qb_games(rows: list[dict]) -> None:
    text = "\n".join(json.dumps(r) for r in rows)
    QB_GAMES_FILE.write_text(text + ("\n" if rows else ""), encoding="utf-8")


def _read_schedule() -> list[dict]:
    if not SCHEDULE_FILE.exists():
        return []
    rows: list[dict] = []
    with SCHEDULE_FILE.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _write_schedule(rows: list[dict]) -> None:
    text = "\n".join(json.dumps(r) for r in rows)
    SCHEDULE_FILE.write_text(text + ("\n" if rows else ""), encoding="utf-8")


def _read_pl_schedule() -> list[dict]:
    if not PL_SCHEDULE_FILE.exists():
        return []
    rows: list[dict] = []
    with PL_SCHEDULE_FILE.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _write_pl_schedule(rows: list[dict]) -> None:
    text = "\n".join(json.dumps(r) for r in rows)
    PL_SCHEDULE_FILE.write_text(text + ("\n" if rows else ""), encoding="utf-8")


def _read_pl_unders() -> list[dict]:
    if not PL_UNDERS_FILE.exists():
        return []
    rows: list[dict] = []
    with PL_UNDERS_FILE.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _write_pl_unders(rows: list[dict]) -> None:
    text = "\n".join(json.dumps(r) for r in rows)
    PL_UNDERS_FILE.write_text(text + ("\n" if rows else ""), encoding="utf-8")


def _read_nfl_qb_bets() -> list[dict]:
    if not NFL_QB_BETS_FILE.exists():
        return []
    rows: list[dict] = []
    with NFL_QB_BETS_FILE.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _write_nfl_qb_bets(rows: list[dict]) -> None:
    text = "\n".join(json.dumps(r) for r in rows)
    NFL_QB_BETS_FILE.write_text(text + ("\n" if rows else ""), encoding="utf-8")


def _weighted_rate(rows: list[dict], num_key: str, den_key: str, decay: float = 0.9) -> float:
    """Recency-weighted pooled rate: weighted_sum(num)/weighted_sum(den).
    `rows` must be sorted oldest -> newest; most recent game gets weight 1."""
    n = len(rows)
    if n == 0:
        return 0.0
    num_sum = den_sum = 0.0
    for i, r in enumerate(rows):
        w = decay ** (n - 1 - i)
        num_sum += w * r[num_key]
        den_sum += w * r[den_key]
    return num_sum / den_sum if den_sum else 0.0


def _weighted_mean(rows: list[dict], key: str, decay: float = 0.9) -> float:
    n = len(rows)
    if n == 0:
        return 0.0
    w_sum = v_sum = 0.0
    for i, r in enumerate(rows):
        w = decay ** (n - 1 - i)
        w_sum += w
        v_sum += w * r[key]
    return v_sum / w_sum if w_sum else 0.0


def _is_playoff_week(week: int | None) -> bool:
    return week is not None and week >= 19


def _shrink(value: float, n: int, prior: float, k: float = 4.0) -> float:
    """Empirical-Bayes shrinkage toward `prior`, strength `k` "pseudo-games" —
    a QB/defense with only 1-2 logged games stays close to the league average;
    by ~10 games the shrinkage is negligible."""
    return (n * value + k * prior) / (n + k) if (n + k) > 0 else prior


def _predict_completions(qb_name: str, opponent: str, is_home: bool | None, season: int | None = None, game_type: str = "all") -> dict:
    """Matchup-adjusted completions prediction. See plan doc / PR description
    for the full derivation — summary: take the QB's own recency-weighted,
    shrunk completion rate and attempts/game, adjust both multiplicatively by
    how much the specific opponent defense allows relative to league average,
    then multiply adjusted attempts x adjusted rate. `season`, if given,
    restricts the whole calculation (league baseline included) to that season.
    `game_type` ('all'/'regular'/'playoffs') restricts it the same way by week —
    playoff weeks are stored as 19+."""
    games = _read_qb_games()
    if season is not None:
        games = [g for g in games if g.get("season") == season]
    if game_type == "regular":
        games = [g for g in games if not _is_playoff_week(g.get("week"))]
    elif game_type == "playoffs":
        games = [g for g in games if _is_playoff_week(g.get("week"))]
    if not games:
        return {"error": "No games logged yet — add some in the Game Log tab first."}

    total_attempts = sum(g["attempts"] for g in games)
    total_completions = sum(g["completions"] for g in games)
    league_comp_rate = total_completions / total_attempts if total_attempts else 0.60
    league_attempts_pg = total_attempts / len(games)

    qb_rows_all = [g for g in games if g["qb_name"].strip().lower() == qb_name.strip().lower()]
    if is_home is None:
        qb_rows = qb_rows_all
    else:
        qb_rows = [g for g in qb_rows_all if bool(g.get("is_home")) == is_home] or qb_rows_all
    qb_rows.sort(key=lambda g: g.get("date") or "")
    n_qb = len(qb_rows)

    qb_comp_rate = _shrink(_weighted_rate(qb_rows, "completions", "attempts"), n_qb, league_comp_rate)
    qb_attempts = _shrink(_weighted_mean(qb_rows, "attempts"), n_qb, league_attempts_pg)

    # Defense's "allowed" stats = the opposing offense's row in games against them.
    # row['is_home'] describes the OFFENSE in that historical row; the defense's
    # own home/away status is the opposite. We want history matching the
    # defense's upcoming status (away if the QB we're predicting is home), which
    # works out to filtering on the SAME is_home value passed in (not inverted) —
    # e.g. QB home => opponent away => we want rows where the historical offense
    # was also home (opponent was away then too) => row['is_home'] == is_home.
    def_rows_all = [g for g in games if g["opponent"].strip().lower() == opponent.strip().lower()]
    if is_home is None:
        def_rows = def_rows_all
    else:
        def_rows = [g for g in def_rows_all if bool(g.get("is_home")) == is_home] or def_rows_all
    def_rows.sort(key=lambda g: g.get("date") or "")
    n_def = len(def_rows)

    def_comp_allowed = _shrink(_weighted_rate(def_rows, "completions", "attempts"), n_def, league_comp_rate)
    def_attempts_allowed = _shrink(_weighted_mean(def_rows, "attempts"), n_def, league_attempts_pg)

    adj_comp_rate = qb_comp_rate * (def_comp_allowed / league_comp_rate) if league_comp_rate else qb_comp_rate
    adj_comp_rate = min(max(adj_comp_rate, 0.05), 0.95)
    adj_attempts = qb_attempts * (def_attempts_allowed / league_attempts_pg) if league_attempts_pg else qb_attempts

    predicted = adj_attempts * adj_comp_rate

    var_binom = adj_attempts * adj_comp_rate * (1 - adj_comp_rate)
    if n_qb >= 2:
        comps = [g["completions"] for g in qb_rows]
        mean_c = sum(comps) / len(comps)
        game_var = sum((c - mean_c) ** 2 for c in comps) / (len(comps) - 1)
    else:
        game_var = 0.0
    total_sd = (var_binom + game_var) ** 0.5

    simple_avg = round(sum(g["completions"] for g in qb_rows) / n_qb, 1) if n_qb else None

    warnings = []
    if n_qb < 3:
        warnings.append(f"only {n_qb} logged game(s) for {qb_name}")
    if n_def < 3:
        warnings.append(f"only {n_def} logged game(s) against {opponent}")
    warning = ("Small sample: " + "; ".join(warnings) + " — treat this prediction with caution.") if warnings else None

    return {
        "qb_name": qb_name,
        "opponent": opponent,
        "is_home": is_home,
        "predicted_completions": round(predicted, 1),
        "range_low": round(max(0.0, predicted - total_sd), 1),
        "range_high": round(predicted + total_sd, 1),
        "predicted_attempts": round(adj_attempts, 1),
        "predicted_comp_pct": round(adj_comp_rate * 100, 1),
        "simple_avg_completions": simple_avg,
        "qb_games_logged": n_qb,
        "defense_games_logged": n_def,
        "league_comp_pct": round(league_comp_rate * 100, 1),
        "warning": warning,
    }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8082, log_level="info")
