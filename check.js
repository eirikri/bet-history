
// ---- NAV ----
function switchTab(name, btn) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('page-' + name).classList.add('active');
  if (btn) btn.classList.add('active');
}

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
  ch.textContent = hidden ? '&#9660; hide' : '&#9658; show';
}
function setLeagueMode(mode) {
  _leagueMode = mode;
  document.getElementById('lmt-sports').classList.toggle('active', mode === 'sports');
  document.getElementById('lmt-league').classList.toggle('active', mode === 'league');
  document.getElementById('league-card-title').textContent = mode === 'sports' ? 'Sports Breakdown' : 'League Breakdown';
  if (document.getElementById('league-container').style.display !== 'none') renderStats(_statsAllOrders);
}
function setStatsMarketType(f, btn) {
  _statsMarketTypeFilter = f;
  document.querySelectorAll('.market-type-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderStats(_statsAllOrders);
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
}
function setStatsFilter(f, btn) {
  _statsFilter = f;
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
  if (_toggleEl) _toggleEl.style.display = _statsFilter==='all'?'flex':'none';
  if (_titleEl)  _titleEl.textContent = (_statsFilter==='all'&&_leagueMode==='sports')?'Sports Breakdown':'League Breakdown';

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
  const ld={};
  for (const o of filtered) {
    if (!['settled_win','settled_loss'].includes(o.status)) continue;
    const k=showSports?(sportGroup(o.sport_key)||'unknown'):(o.sport_key||'unknown');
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
    const lbl=showSports?(_sportGroupLabel[sk]||sk):sportLabel(sk);
    return `<tr>
      <td><span class="badge b-sport">${lbl}</span></td>
      <td class="mono">${d.bets}</td><td class="mono">${wr}</td>
      <td class="mono">${Math.round(d.wagered).toLocaleString('no-NO')} kr</td>
      <td class="mono">${roiStr}</td>
      <td class="mono" style="color:${d.pnl>=0?'var(--green)':'var(--red)'}">${d.pnl>=0?'+':'-'}${Math.round(Math.abs(d.pnl)).toLocaleString('no-NO')} kr</td>
      <td style="min-width:80px"><div style="background:rgba(59,130,246,.1);border-radius:3px;height:6px">
        <div style="background:var(--accent);border-radius:3px;height:6px;width:${bw}%"></div></div></td>
    </tr>`;
  }).join('');
  document.getElementById('league-container').innerHTML=breakdownRows
    ?`<div class="tbl-scroll"><table class="tbl"><thead><tr>
        <th>${showSports?'Sport':'League'}</th><th>Bets</th><th>Win%</th><th>Wagered</th><th>ROI</th><th>P&amp;L</th><th>Vol</th>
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
  const betRows=sortedBets.map(o=>{
    const st=_STATUS_BADGE[o.status]||`<span class="badge b-dry">${o.status||'—'}</span>`;
    const pnl=o.pnl_usd;
    const pnlCell=pnl!=null?`<span style="color:${pnl>=0?'var(--green)':'var(--red)'};font-weight:600">${pnl>=0?'+':'-'}${Math.round(Math.abs(pnl)).toLocaleString('no-NO')} kr</span>`:'<span style="color:var(--muted)">—</span>';
    const matchup=o.market_label||o.ticker||'—';
    const accTag=o.bet_type?`<span class="badge b-acc" style="margin-right:4px">${o.bet_type}</span>`:'';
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
  document.getElementById('st-bets-container').innerHTML=betRows
    ?`<div class="tbl-scroll"><table class="tbl"><thead>${thead}</thead><tbody>${betRows}</tbody></table></div>`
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
function parseNum(s) {
  if (s==null) return NaN;
  return parseFloat(String(s).replace(/\s/g,'').replace(',','.'));
}

function parseImportRows(text) {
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
    const stake=parseNum(stakeStr), pnl=parseNum(pnlStr);
    if (oddsStr&&isNaN(odds)) return {_error:`Row ${idx+1}: can't parse odds ("${oddsStr}")`};
    if (isNaN(stake)||isNaN(pnl)) return {_error:`Row ${idx+1}: can't parse numbers (stake:"${stakeStr}" pnl:"${pnlStr}")`};
    return {betType,sportLeague,sportMarket,description,odds,stake,pnl};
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
  statusEl.textContent=`${valid.length} valid row${valid.length===1?'':'s'}${errors.length?', '+errors.length+' error'+(errors.length===1?'':'s'):''}`;

  let html='';
  if (errors.length) html+=`<div style="color:var(--red);font-size:12px;margin:10px 0;font-family:monospace">${errors.map(e=>e._error).join('<br>')}</div>`;
  if (!valid.length){preview.innerHTML=html;return;}

  const tableRows=valid.map((r,i)=>{
    const pnlColor=r.pnl>0?'var(--green)':r.pnl<0?'var(--red)':'var(--muted)';
    const result=r.pnl>0?'Win':r.pnl<0?'Loss':'Void';
    return `<tr>
      <td><span class="badge ${betTypeBadgeClass(r.betType)}">${r.betType}</span></td>
      <td style="font-size:12px">${r.sportLeague}</td>
      <td style="font-size:12px">${r.description}</td>
      <td class="mono">${r.odds!=null?r.odds.toFixed(2)+'x':'—'}</td>
      <td class="mono">${Math.round(r.stake).toLocaleString('no-NO')} kr</td>
      <td class="mono" style="color:${pnlColor}">${r.pnl>0?'+':r.pnl<0?'-':''}${Math.round(Math.abs(r.pnl)).toLocaleString('no-NO')} kr</td>
      <td style="color:${pnlColor};font-weight:600;font-size:12px">${result}</td>
    </tr>`;
  }).join('');

  html+=`<div class="tbl-scroll" style="margin-top:16px">
    <table class="tbl"><thead><tr>
      <th>Type</th><th>Sport/League</th><th>Description</th><th>Odds</th><th>Stake</th><th>P&amp;L</th><th>Result</th>
    </tr></thead><tbody>${tableRows}</tbody></table></div>
    <button onclick="confirmImport()" class="filter-btn active" style="margin-top:14px">Import ${valid.length} bet${valid.length===1?'':'s'}</button>`;

  preview.innerHTML=html;
  window._pendingImport=valid;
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

window.addEventListener('load', loadStats);

