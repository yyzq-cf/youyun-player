/* 有云转晴播放器 · 嵌入脚本
 * 用法: <script src="http://你的服务器/player.js"></script>
 * 播放器会悬浮在页面左下角,歌单从同源 /api/playlist 读取。
 */
(function () {
  var script = document.currentScript;
  var BASE = script ? script.src.replace(/\/player\.js.*$/, "") : "";
  if (document.getElementById("yy-player")) return;

  var css = `
#yy-player{position:fixed;left:14px;bottom:14px;z-index:99999;width:330px;max-width:calc(100vw - 28px);
 background:rgba(18,20,28,.93);color:#e8eaf2;border-radius:14px;box-shadow:0 12px 40px rgba(0,0,0,.45);
 backdrop-filter:blur(10px);overflow:hidden;font:14px/1.5 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;user-select:none}
#yy-player *{box-sizing:border-box;margin:0;padding:0}
#yy-player .hd{display:flex;align-items:center;gap:6px;padding:8px 12px;background:rgba(255,255,255,.05);font-size:12px;color:#9aa3b8}
#yy-player .hd b{color:#fff;font-size:12.5px}
#yy-player .hd .sp{flex:1}
#yy-player .hd button{background:none;border:0;color:#9aa3b8;cursor:pointer;font-size:13px;padding:2px 4px}
#yy-player .hd button:hover{color:#fff}
#yy-player .main{display:flex;gap:12px;padding:12px}
#yy-player .cov{width:64px;height:64px;border-radius:10px;flex:none;background:linear-gradient(135deg,#3b4a6b,#7a4a8c);display:flex;align-items:center;justify-content:center}
#yy-player .cov svg{width:30px;height:30px;fill:rgba(255,255,255,.85)}
#yy-player .cov.spin svg{animation:yyrot 6s linear infinite}
@keyframes yyrot{to{transform:rotate(360deg)}}
#yy-player .inf{flex:1;min-width:0}
#yy-player .tt{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#yy-player .ar{color:#9aa3b8;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}
#yy-player .prog{display:flex;align-items:center;gap:8px;margin-top:10px;font-size:11px;color:#9aa3b8}
#yy-player input[type=range]{-webkit-appearance:none;appearance:none;height:4px;border-radius:2px;background:rgba(255,255,255,.18);outline:none;cursor:pointer}
#yy-player input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:12px;height:12px;border-radius:50%;background:#4da3ff;cursor:pointer}
#yy-player .seek{flex:1}
#yy-player .ctl{display:flex;align-items:center;gap:4px;padding:0 12px 12px}
#yy-player .ctl button{background:none;border:0;color:#dfe4f2;cursor:pointer;padding:6px;border-radius:8px;display:flex}
#yy-player .ctl button:hover{background:rgba(255,255,255,.08)}
#yy-player .ctl button svg{width:20px;height:20px;fill:currentColor}
#yy-player .ctl .play{background:#4da3ff;color:#fff;border-radius:50%;padding:9px}
#yy-player .ctl .play:hover{background:#2f8bff}
#yy-player .ctl .play svg{width:22px;height:22px}
#yy-player .ctl .on{color:#4da3ff}
#yy-player .vol{width:74px}
#yy-player .panel{max-height:0;overflow:hidden;transition:max-height .3s ease}
#yy-player.open .panel{max-height:330px;display:flex;flex-direction:column}
#yy-player .tabs{display:flex;gap:4px;padding:8px 12px 0}
#yy-player .tabs button{flex:1;background:rgba(255,255,255,.06);border:0;color:#9aa3b8;padding:6px 0;border-radius:8px;cursor:pointer;font-size:13px}
#yy-player .tabs button.act{background:#4da3ff;color:#fff}
#yy-player .srch{margin:8px 12px 4px}
#yy-player .srch input{width:100%;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.1);border-radius:8px;color:#fff;padding:7px 10px;font-size:13px;outline:none}
#yy-player .list{overflow-y:auto;padding:4px 6px 10px;max-height:238px}
#yy-player .it{display:flex;gap:8px;padding:7px 8px;border-radius:8px;cursor:pointer;align-items:baseline}
#yy-player .it:hover{background:rgba(255,255,255,.06)}
#yy-player .it .no{color:#68718a;font-size:12px;width:28px;flex:none;text-align:right}
#yy-player .it .nm{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#yy-player .it .nm small{color:#9aa3b8}
#yy-player .it.cur{background:rgba(77,163,255,.14)}
#yy-player .it.cur .nm{color:#4da3ff}
#yy-player .lrc{overflow-y:auto;padding:12px 16px 16px;text-align:center;max-height:262px}
#yy-player .lrc div{padding:4px 0;color:#8b93a7;font-size:13.5px;line-height:1.5;cursor:pointer}
#yy-player .lrc div.act{color:#fff;font-weight:600;font-size:15px}
#yy-player .lrc .none{color:#68718a;cursor:default}`;
  var st = document.createElement("style");
  st.textContent = css;
  document.head.appendChild(st);

  var el = document.createElement("div");
  el.id = "yy-player";
  el.innerHTML = `
    <div class="hd"><b id="yy-name">音乐播放器</b><span class="sp"></span>
      <button id="yy-panel">☰ 歌单</button></div>
    <div class="main">
      <div class="cov" id="yy-cov"><svg viewBox="0 0 24 24"><path d="M12 3v10.55A4 4 0 1 0 14 17V7h4V3h-6z"/></svg></div>
      <div class="inf">
        <div class="tt" id="yy-tt">未播放</div>
        <div class="ar" id="yy-ar">点开歌单,选一首试试</div>
        <div class="prog"><span id="yy-cur">00:00</span><input class="seek" id="yy-seek" type="range" min="0" max="1000" value="0"><span id="yy-dur">00:00</span></div>
      </div>
    </div>
    <div class="ctl">
      <button id="yy-mode" title="播放模式:顺序"><svg viewBox="0 0 24 24"><path d="M17 2l4 4-4 4V7H8.5A3.5 3.5 0 0 0 5 10.5v.5H3v-1A5.5 5.5 0 0 1 8.5 5H17V2zM5 13h2v.5A3.5 3.5 0 0 0 10.5 17H17v-3l4 4-4 4v-3h-6.5A5.5 5.5 0 0 1 5 13.5V13z" transform="scale(0.92)"/></svg></button>
      <button id="yy-prev" title="上一曲"><svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9.5 12z"/></svg></button>
      <button class="play" id="yy-play" title="播放/暂停"><svg id="yy-ico-play" viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg><svg id="yy-ico-pause" viewBox="0 0 24 24" style="display:none"><path d="M6 5h4v14H6zM14 5h4v14h-4z"/></svg></button>
      <button id="yy-next" title="下一曲"><svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l10.5-7z"/></svg></button>
      <span style="flex:1"></span>
      <span style="font-size:11px;color:#9aa3b8">音量</span>
      <input class="vol" id="yy-vol" type="range" min="0" max="100" value="80">
    </div>
    <div class="panel">
      <div class="tabs"><button id="yy-tab-list" class="act">歌单</button><button id="yy-tab-lrc">歌词</button></div>
      <div id="yy-pane-list">
        <div class="srch"><input id="yy-q" type="text" placeholder="搜歌名 / 歌手…"></div>
        <div class="list" id="yy-list"></div>
      </div>
      <div class="lrc" id="yy-lrc" style="display:none"></div>
    </div>
    <audio id="yy-au" preload="metadata"></audio>`;
  document.body.appendChild(el);

  var $ = function (id) { return document.getElementById(id); };
  var au = $("yy-au"), SONGS = [], idx = -1, mode = 0, lrcLines = [];
  au.volume = 0.8;

  function fmt(s) { if (!isFinite(s)) s = 0; s = Math.floor(s); return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"); }
  function buildList(filter) {
    var h = "";
    SONGS.forEach(function (s, i) {
      if (filter && (s.title + " " + s.artist).toLowerCase().indexOf(filter.toLowerCase()) < 0) return;
      h += '<div class="it' + (i === idx ? " cur" : "") + '" data-i="' + i + '"><span class="no">' + (i + 1) + '</span><span class="nm">' + esc(s.title) + " <small>— " + esc(s.artist) + "</small></span></div>";
    });
    $("yy-list").innerHTML = h || '<div style="padding:14px;color:#68718a;text-align:center">歌单是空的</div>';
    Array.prototype.forEach.call(el.querySelectorAll(".it"), function (it) {
      it.onclick = function () { play(parseInt(it.getAttribute("data-i"))); };
    });
  }
  function esc(s) { var d = document.createElement("div"); d.textContent = s || ""; return d.innerHTML; }
  function parseLrc(text) {
    var out = [];
    (text || "").split("\n").forEach(function (line) {
      var m = line.match(/\[(\d+):(\d+(?:\.\d+)?)\](.*)/);
      if (m) out.push({ t: parseInt(m[1]) * 60 + parseFloat(m[2]), x: m[3].trim() });
    });
    out.sort(function (a, b) { return a.t - b.t; });
    return out.filter(function (l) { return l.x; });
  }
  function renderLrc() {
    if (!lrcLines.length) { $("yy-lrc").innerHTML = '<div class="none">这首歌暂无歌词</div>'; return; }
    $("yy-lrc").innerHTML = lrcLines.map(function (l) { return "<div>" + esc(l.x) + "</div>"; }).join("");
    Array.prototype.forEach.call($("yy-lrc").children, function (d, i) {
      d.onclick = function () { au.currentTime = lrcLines[i].t + 0.01; };
    });
  }
  function play(i) {
    idx = i; var s = SONGS[i];
    au.src = s.url.indexOf("http") === 0 ? s.url : BASE + s.url;
    au.play();
    $("yy-tt").textContent = s.title;
    $("yy-ar").textContent = s.artist + (s.album ? " · " + s.album : "");
    lrcLines = parseLrc(s.lrc); renderLrc(); buildList($("yy-q").value);
    var cur = el.querySelector(".it.cur"); if (cur) cur.scrollIntoView({ block: "center" });
  }
  function next(auto) {
    if (!SONGS.length) return;
    if (idx < 0) return play(0);
    if (auto && mode === 2) { au.currentTime = 0; au.play(); return; }
    if (mode === 1) return play(Math.floor(Math.random() * SONGS.length));
    play((idx + 1) % SONGS.length);
  }
  $("yy-play").onclick = function () {
    if (idx < 0) { el.classList.add("open"); if (SONGS.length) play(0); return; }
    if (au.paused) au.play(); else au.pause();
  };
  $("yy-next").onclick = function () { next(false); };
  $("yy-prev").onclick = function () { if (idx >= 0) play((idx - 1 + SONGS.length) % SONGS.length); };
  $("yy-mode").onclick = function () {
    mode = (mode + 1) % 3;
    this.classList.toggle("on", mode !== 0);
    this.title = "播放模式:" + ["顺序", "随机", "单曲循环"][mode];
  };
  $("yy-panel").onclick = function () { el.classList.toggle("open"); };
  $("yy-tab-list").onclick = function () { $("yy-tab-list").classList.add("act"); $("yy-tab-lrc").classList.remove("act"); $("yy-pane-list").style.display = ""; $("yy-lrc").style.display = "none"; };
  $("yy-tab-lrc").onclick = function () { $("yy-tab-lrc").classList.add("act"); $("yy-tab-list").classList.remove("act"); $("yy-pane-list").style.display = "none"; $("yy-lrc").style.display = ""; };
  $("yy-q").oninput = function () { buildList(this.value); };
  $("yy-seek").oninput = function () { if (au.duration) au.currentTime = this.value / 1000 * au.duration; };
  $("yy-vol").oninput = function () { au.volume = this.value / 100; };
  au.ontimeupdate = function () {
    $("yy-cur").textContent = fmt(au.currentTime); $("yy-dur").textContent = fmt(au.duration);
    if (au.duration) $("yy-seek").value = Math.floor(au.currentTime / au.duration * 1000);
    if (lrcLines.length) {
      var cur = -1;
      for (var i = 0; i < lrcLines.length; i++) { if (au.currentTime >= lrcLines[i].t) cur = i; else break; }
      var kids = $("yy-lrc").children;
      for (var j = 0; j < kids.length; j++) kids[j].classList.toggle("act", j === cur);
      if (cur >= 0 && kids[cur] && $("yy-lrc").style.display !== "none") kids[cur].scrollIntoView({ block: "center", behavior: "smooth" });
    }
  };
  au.onplay = function () { $("yy-ico-play").style.display = "none"; $("yy-ico-pause").style.display = ""; $("yy-cov").classList.add("spin"); };
  au.onpause = function () { $("yy-ico-play").style.display = ""; $("yy-ico-pause").style.display = "none"; $("yy-cov").classList.remove("spin"); };
  au.onended = function () { next(true); };
  au.onerror = function () { if (idx >= 0) { $("yy-ar").textContent = "这首加载失败,自动跳下一首…"; setTimeout(function () { next(false); }, 900); } };

  fetch(BASE + "/api/config").then(function (r) { return r.json(); }).then(function (c) {
    if (c.name) $("yy-name").textContent = c.name;
  }).catch(function () {});
  fetch(BASE + "/api/playlist").then(function (r) { return r.json(); }).then(function (list) {
    SONGS = list || [];
    $("yy-tab-list").textContent = "歌单(" + SONGS.length + ")";
    buildList("");
  }).catch(function () { $("yy-ar").textContent = "歌单加载失败"; });
})();
