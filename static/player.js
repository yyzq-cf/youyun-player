/* 有云转晴播放器 · 嵌入脚本
 * 用法: <script src="http://你的服务器/player.js" defer></script>
 * 带 defer, 可放 <head> 或 </body> 前均可正常生效。
 * 播放器会悬浮在页面左下角,歌单从同源 /api/playlist 读取。
 * 主题在后台「设置」里切换:dark 深蓝黑 / light 纯白浅色 / mint 薄荷绿 / grape 紫夜。
 */
(function () {
  var script = document.currentScript;
  var BASE = script ? script.src.replace(/\/player\.js.*$/, "") : "";
  if (document.getElementById("yy-player")) return;

  var THEMES = {
    dark:  {"--yy-bg":"rgba(18,20,28,.93)","--yy-fg":"#e8eaf2","--yy-sub":"#9aa3b8","--yy-dim":"#68718a","--yy-line":"rgba(255,255,255,.08)","--yy-hover":"rgba(255,255,255,.06)","--yy-field":"rgba(255,255,255,.07)","--yy-field-border":"rgba(255,255,255,.12)","--yy-accent":"#4da3ff","--yy-accent-hover":"#2f8bff","--yy-cov1":"#3b4a6b","--yy-cov2":"#7a4a8c","--yy-shadow":"0 12px 40px rgba(0,0,0,.45)"},
    light: {"--yy-bg":"rgba(255,255,255,.95)","--yy-fg":"#1c2333","--yy-sub":"#5b6578","--yy-dim":"#98a0b3","--yy-line":"rgba(0,0,0,.08)","--yy-hover":"rgba(0,0,0,.05)","--yy-field":"rgba(0,0,0,.04)","--yy-field-border":"rgba(0,0,0,.12)","--yy-accent":"#2f8bff","--yy-accent-hover":"#1c74e0","--yy-cov1":"#7fb2f0","--yy-cov2":"#c39bd8","--yy-shadow":"0 12px 40px rgba(30,40,60,.22)"},
    mint:  {"--yy-bg":"rgba(233,247,241,.96)","--yy-fg":"#0c2b27","--yy-sub":"#3f6f68","--yy-dim":"#7fa8a1","--yy-line":"rgba(13,148,136,.18)","--yy-hover":"rgba(13,148,136,.09)","--yy-field":"rgba(255,255,255,.65)","--yy-field-border":"rgba(13,148,136,.28)","--yy-accent":"#0d9488","--yy-accent-hover":"#0b7a6e","--yy-cov1":"#2dd4bf","--yy-cov2":"#0d9488","--yy-shadow":"0 12px 40px rgba(12,60,54,.25)"},
    grape: {"--yy-bg":"rgba(26,18,40,.94)","--yy-fg":"#efe9fa","--yy-sub":"#b3a6d6","--yy-dim":"#7d6fa3","--yy-line":"rgba(255,255,255,.09)","--yy-hover":"rgba(255,255,255,.06)","--yy-field":"rgba(255,255,255,.07)","--yy-field-border":"rgba(255,255,255,.14)","--yy-accent":"#a06bff","--yy-accent-hover":"#8b4dff","--yy-cov1":"#5b3a8c","--yy-cov2":"#a04a8c","--yy-shadow":"0 12px 40px rgba(10,0,30,.5)"}
  };

  var css = `
#yy-player{position:fixed;left:14px;bottom:14px;z-index:99999;width:330px;max-width:calc(100vw - 28px);
 background:var(--yy-bg);color:var(--yy-fg);border-radius:14px;box-shadow:var(--yy-shadow);
 backdrop-filter:blur(10px);overflow:hidden;font:14px/1.5 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;user-select:none}
#yy-player *{box-sizing:border-box;margin:0;padding:0}
#yy-player .bgimg{position:absolute;inset:0;background-size:cover;background-position:center;z-index:0;display:none}
#yy-player .hd,#yy-player .main,#yy-player .ctl,#yy-player .panel{position:relative;z-index:1}
#yy-player .hd{display:flex;align-items:center;gap:6px;padding:8px 12px;background:var(--yy-hover);font-size:12px;color:var(--yy-sub)}
#yy-player .hd b{color:var(--yy-fg);font-size:12.5px}
#yy-player .hd .sp{flex:1}
#yy-player .hd button{background:none;border:0;color:var(--yy-sub);cursor:pointer;font-size:13px;padding:2px 4px}
#yy-player .hd button:hover{color:var(--yy-fg)}
#yy-player .main{display:flex;gap:12px;padding:12px}
#yy-player .cov{width:64px;height:64px;border-radius:10px;flex:none;background:linear-gradient(135deg,var(--yy-cov1),var(--yy-cov2));display:flex;align-items:center;justify-content:center;overflow:hidden}
#yy-player .cov svg{width:30px;height:30px;fill:rgba(255,255,255,.88)}
#yy-player .cov img{width:100%;height:100%;object-fit:cover;display:none;border-radius:50%}
#yy-player .cov.spin svg{animation:yyrot 6s linear infinite}
#yy-player .cov.spin img{animation:yyrot 9s linear infinite}
#yy-tab.spin svg{animation:yyrot 4s linear infinite}
@keyframes yyrot{to{transform:rotate(360deg)}}
#yy-player .inf{flex:1;min-width:0}
#yy-player .tt{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#yy-player .ar{color:var(--yy-sub);font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}
#yy-player .prog{display:flex;align-items:center;gap:8px;margin-top:10px;font-size:11px;color:var(--yy-sub)}
#yy-player input[type=range]{-webkit-appearance:none;appearance:none;height:4px;border-radius:2px;background:var(--yy-line);outline:none;cursor:pointer}
#yy-player input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:12px;height:12px;border-radius:50%;background:var(--yy-accent);cursor:pointer}
#yy-player .seek{flex:1}
#yy-player .ctl{display:flex;align-items:center;gap:3px;padding:0 12px 12px;flex-wrap:nowrap}
#yy-player .ctl button{background:none;border:0;color:var(--yy-fg);cursor:pointer;padding:6px;border-radius:8px;display:flex}
#yy-player .ctl button:hover{background:var(--yy-hover)}
#yy-player .ctl button svg{width:20px;height:20px;fill:currentColor}
#yy-player .ctl .play{background:var(--yy-accent);color:#fff;border-radius:50%;padding:9px}
#yy-player .ctl .play:hover{background:var(--yy-accent-hover)}
#yy-player .ctl .play svg{width:22px;height:22px}
#yy-player .ctl .on{color:var(--yy-accent)}
#yy-player .ctl #yy-lrcbar-toggle:not(.on){color:var(--yy-dim);opacity:.55}
#yy-player .vol{flex:1;min-width:52px;width:auto}
#yy-player .vol-ico{flex:none;display:flex;align-items:center;color:var(--yy-sub);margin-left:2px}
#yy-player .vol-ico svg{width:16px;height:16px;fill:currentColor}
#yy-player .panel{max-height:0;overflow:hidden;transition:max-height .3s ease}
#yy-player.open .panel{max-height:330px;display:flex;flex-direction:column}
#yy-player .tabs{display:flex;gap:4px;padding:8px 12px 0}
#yy-player .tabs button{flex:1;background:var(--yy-hover);border:0;color:var(--yy-sub);padding:6px 0;border-radius:8px;cursor:pointer;font-size:13px}
#yy-player .tabs button.act{background:var(--yy-accent);color:#fff}
#yy-player .srch{margin:8px 12px 4px}
#yy-player .srch input{width:100%;background:var(--yy-field);border:1px solid var(--yy-field-border);border-radius:8px;color:var(--yy-fg);padding:7px 10px;font-size:13px;outline:none}
#yy-player .list{overflow-y:auto;padding:4px 6px 10px;max-height:238px}
#yy-player .it{display:flex;gap:8px;padding:7px 8px;border-radius:8px;cursor:pointer;align-items:baseline}
#yy-player .it:hover{background:var(--yy-hover)}
#yy-player .it .no{color:var(--yy-dim);font-size:12px;width:28px;flex:none;text-align:right}
#yy-player .it .nm{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#yy-player .it .nm small{color:var(--yy-sub)}
#yy-player .it.cur{background:var(--yy-hover)}
#yy-player .it.cur .nm{color:var(--yy-accent)}
#yy-player .lrc{overflow-y:auto;padding:12px 16px 16px;text-align:center;max-height:262px}
#yy-player .lrc div{padding:4px 0;color:var(--yy-sub);font-size:13.5px;line-height:1.5;cursor:pointer}
#yy-player .lrc div.act{color:var(--yy-fg);font-weight:600;font-size:15px}
#yy-player .lrc .none{color:var(--yy-dim);cursor:default}
#yy-lrcbar-inner{display:inline-block;white-space:nowrap;will-change:transform;transition:transform .25s ease}
#yy-lrcbar .c{display:inline-block;padding:0 1px;transition:transform .18s ease,color .18s ease}
#yy-lrcbar .c.on{transform:translateY(-5px) scale(1.22);color:var(--yy-accent);font-weight:700}
#yy-player .toast{position:absolute;left:50%;bottom:58px;transform:translateX(-50%);background:rgba(0,0,0,.78);color:#fff;font-size:12px;padding:5px 14px;border-radius:20px;opacity:0;transition:opacity .25s;pointer-events:none;white-space:nowrap;z-index:2}
#yy-player .toast.show{opacity:1}`;
  var st = document.createElement("style");
  st.textContent = css;
  document.head.appendChild(st);

  var el = document.createElement("div");
  el.id = "yy-player";
  el.innerHTML = `
    <div class="bgimg" id="yy-bg"></div>
    <div class="hd"><b id="yy-name">音乐播放器</b><span class="sp"></span>
      <button id="yy-panel">☰ 歌单</button><button id="yy-hide" title="隐藏播放器">—</button></div>
    <div class="main">
      <div class="cov" id="yy-cov"><img id="yy-cover" alt=""><svg id="yy-note" viewBox="0 0 24 24"><path d="M12 3v10.55A4 4 0 1 0 14 17V7h4V3h-6z"/></svg></div>
      <div class="inf">
        <div class="tt" id="yy-tt">未播放</div>
        <div class="ar" id="yy-ar">点开歌单,选一首试试</div>
        <div class="prog"><span id="yy-cur">00:00</span><input class="seek" id="yy-seek" type="range" min="0" max="1000" value="0"><span id="yy-dur">00:00</span></div>
      </div>
    </div>
    <div class="ctl">
      <button id="yy-mode" title="播放模式:顺序播放">
        <svg id="yy-ico-order" viewBox="0 0 24 24"><path d="M16.01 11H4v2h12.01v3L20 12l-3.99-4z"/></svg>
        <svg id="yy-ico-list" viewBox="0 0 24 24" style="display:none"><path d="M7 7h10v3l4-4-4-4v3H5v6h2V7zm10 10H7v-3l-4 4 4 4v-3h12v-6h-2v4z"/></svg>
        <svg id="yy-ico-shuffle" viewBox="0 0 24 24" style="display:none"><path d="M10.59 9.17L5.41 4 4 5.41l5.17 5.17 1.42-1.41zM14.5 4l2.04 2.04L4 18.59 5.41 20 17.96 7.46 20 9.5V4h-5.5zm.33 9.41l-1.41 1.41 3.13 3.13L14.5 20H20v-5.5l-2.04 2.04-3.13-3.13z"/></svg>
        <svg id="yy-ico-one" viewBox="0 0 24 24" style="display:none"><path d="M7 7h10v3l4-4-4-4v3H5v6h2V7zm10 10H7v-3l-4 4 4 4v-3h12v-6h-2v4zm-4-2V9h-1l-2 1v1h1.5v4H13z"/></svg>
      </button>
      <button id="yy-prev" title="上一曲"><svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9.5 12z"/></svg></button>
      <button class="play" id="yy-play" title="播放/暂停"><svg id="yy-ico-play" viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg><svg id="yy-ico-pause" viewBox="0 0 24 24" style="display:none"><path d="M6 5h4v14H6zM14 5h4v14h-4z"/></svg></button>
      <button id="yy-next" title="下一曲"><svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l10.5-7z"/></svg></button>
      <button id="yy-stop" title="停止" style="margin-right:2px;"><svg viewBox="0 0 24 24"><rect x="4.5" y="4.5" width="15" height="15" rx="3"/></svg></button>
      <button id="yy-lrcbar-toggle" title="歌词条:开">
        <svg viewBox="0 0 24 24"><path d="M12 3v10.55A4 4 0 1 0 14 17V7h4V3h-6z"/></svg>
      </button>
      <span class="vol-ico" title="音量"><svg viewBox="0 0 24 24"><path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z"/></svg></span>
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

  var bar = document.createElement("div");
  bar.id = "yy-lrcbar";
  bar.style.cssText = "position:fixed;left:0;right:0;bottom:0;z-index:99998;text-align:center;"
    + "padding:8px 12px;font-size:14px;letter-spacing:.5px;display:none;backdrop-filter:blur(6px);"
    + "border-top:1px solid rgba(128,128,128,.25);white-space:nowrap;overflow:hidden;text-overflow:ellipsis";
  document.body.appendChild(bar);
  var barOn = true, barCur = -2, barCharIdx = -1;
  var tab = document.createElement("div");
  tab.id = "yy-tab";
  tab.title = "显示播放器";
  tab.innerHTML = '<svg viewBox="0 0 24 24" style="width:20px;height:20px;fill:#fff"><path d="M12 3v10.55A4 4 0 1 0 14 17V7h4V3h-6z"/></svg>';
  tab.style.cssText = "position:fixed;z-index:99999;width:40px;height:40px;border-radius:12px;background:#3b82f6;"
    + "display:none;align-items:center;justify-content:center;cursor:pointer;box-shadow:0 6px 20px rgba(0,0,0,.35)";
  document.body.appendChild(tab);
  var curPos = "bl";

  var curTheme = THEMES.dark;
  function applyTheme(name) {
    var t = THEMES[name] || THEMES.dark;
    curTheme = t;
    for (var k in t) el.style.setProperty(k, t[k]);
    bar.style.background = t["--yy-bg"];
    bar.style.color = t["--yy-fg"];
    tab.style.background = t["--yy-accent"];
  }
  applyTheme("dark");
  // 歌词条自定义样式(字体大小/颜色/加粗/背景透明/字体族/描边发光)
  var lrcFontSize = 14, lrcColor = "", lrcBold = false, lrcTransparent = false;
  var lrcFontFamily = "inherit", lrcGlowColor = "", lrcGlowSize = 0;
  var lrcKaraoke = true, lrcKaraokeSpeed = 180;

  function applyLrcStyle() {
    bar.style.fontSize = lrcFontSize + "px";
    bar.style.fontWeight = lrcBold ? "bold" : "normal";
    bar.style.fontFamily = lrcFontFamily === "inherit" ? "" : lrcFontFamily;

    // 描边/发光效果 (通过多重阴影实现实体包围)
    if (lrcGlowColor && lrcGlowSize > 0) {
      var s = lrcGlowSize;
      var c = lrcGlowColor;
      bar.style.textShadow = 
        `${s}px 0 0 ${c}, -${s}px 0 0 ${c}, 0 ${s}px 0 ${c}, 0 -${s}px 0 ${c}, ` +
        `${s}px ${s}px 0 ${c}, -${s}px -${s}px 0 ${c}, ${s}px -${s}px 0 ${c}, -${s}px ${s}px 0 ${c}, ` +
        `0 0 ${s*2}px ${c}`;
    } else {
      bar.style.textShadow = "none";
    }

    if (lrcColor) {
      if (lrcColor.indexOf("gradient") !== -1) {
        bar.style.backgroundImage = lrcColor;
        bar.style.webkitBackgroundClip = "text";
        bar.style.webkitTextFillColor = "transparent";
      } else {
        bar.style.backgroundImage = "none";
        bar.style.webkitBackgroundClip = "initial";
        bar.style.webkitTextFillColor = "initial";
        bar.style.color = lrcColor;
      }
    }
    if (lrcTransparent) {
      if (!lrcColor || lrcColor.indexOf("gradient") === -1) {
        bar.style.background = "transparent";
      }
      bar.style.backdropFilter = "none";
      bar.style.borderTop = "none";
      bar.style.boxShadow = "none";
    }
  }
  function applyPos(p) {
    curPos = p;
    el.style.left = "auto"; el.style.right = "auto"; el.style.top = "auto"; el.style.bottom = "auto";
    tab.style.left = "auto"; tab.style.right = "auto"; tab.style.top = "auto"; tab.style.bottom = "auto";
    if (p === "br") { el.style.right = "14px"; el.style.bottom = "14px"; tab.style.right = "14px"; tab.style.bottom = "14px"; }
    else if (p === "tl") { el.style.left = "14px"; el.style.top = "14px"; tab.style.left = "14px"; tab.style.top = "14px"; }
    else if (p === "tr") { el.style.right = "14px"; el.style.top = "14px"; tab.style.right = "14px"; tab.style.top = "14px"; }
    else { el.style.left = "14px"; el.style.bottom = "14px"; tab.style.left = "14px"; tab.style.bottom = "14px"; }
  }
  function applyBg(url, dim) {
    var bg = document.getElementById("yy-bg");
    if (!url) { bg.style.display = "none"; return; }
    bg.style.backgroundImage = "url(" + (url.indexOf("http") === 0 ? url : BASE + url) + ")";
    bg.style.opacity = String(1 - (dim || 0) / 100);
    bg.style.display = "block";
  }

  var $ = function (id) { return document.getElementById(id); };
  var au = $("yy-au"), SONGS = [], idx = -1, mode = 0, lrcLines = [];
  var autoWanted = false, songsReady = false, isAuthFailed = false, unauthAudio = "";

  // ---- 实时收听上报: 后台「嵌入站点 → 正在播放」用 ----
  var CID = (function () {
    try {
      var k = "yy_cid", v = sessionStorage.getItem(k);
      if (!v) { v = Math.random().toString(36).slice(2, 10) + Date.now().toString(36); sessionStorage.setItem(k, v); }
      return v;
    } catch (e) { return Math.random().toString(36).slice(2, 12); }
  })();
  var npLast = 0;
  function npPayload(playing) {
    var s = SONGS[idx] || {};
    return JSON.stringify({
      host: location.hostname, page: location.pathname + location.search, cid: CID,
      song_id: s.id || 0, title: s.title || "", artist: s.artist || "",
      pos: au.currentTime || 0, dur: au.duration || 0, playing: playing
    });
  }
  function reportNow(force) {
    if (isAuthFailed || !songsReady || idx < 0) return;
    var t = Date.now();
    if (!force && t - npLast < 10000) return;   // 心跳节流: 10 秒一次(进度由后台按时间推算, 1 秒刷新)
    npLast = t;
    try {
      fetch(BASE + "/api/now-playing", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: npPayload(au.paused || au.ended ? 0 : 1), keepalive: true, credentials: "omit"
      }).catch(function () {});
    } catch (e) {}
  }
  function reportStop() {
    if (isAuthFailed || idx < 0) return;
    try {
      fetch(BASE + "/api/now-playing", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: npPayload(0), keepalive: true, credentials: "omit"
      }).catch(function () {});
    } catch (e) {}
  }
  window.addEventListener("pagehide", reportStop);

  // ---- 播放事件(报表用): 真正开始播放才记一次, 同一首 1 分钟内不重复 ----
  var peKey = "", peAt = 0;
  function reportPlay() {
    if (isAuthFailed || !songsReady || idx < 0) return;
    var s = SONGS[idx]; if (!s) return;
    var k = String(s.id || 0) + "@" + idx;
    var t = Date.now();
    if (k === peKey && t - peAt < 60000) return;
    peKey = k; peAt = t;
    try {
      fetch(BASE + "/api/play-event", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          host: location.hostname, page: location.pathname + location.search, cid: CID,
          song_id: s.id || 0, title: s.title || "", artist: s.artist || ""
        }), keepalive: true, credentials: "omit"
      }).catch(function () {});
    } catch (e) {}
  }
  function attemptAuto() {
    if (!autoWanted || !songsReady || !SONGS.length) return;
    if (idx < 0) play(0);
    var p = au.play(); if (p && p.catch) p.catch(function () {});
  }
  ["pointerdown", "keydown", "touchstart"].forEach(function (ev) {
    document.addEventListener(ev, function () {
      if (autoWanted && au.paused && SONGS.length) attemptAuto();
    });
  });
  au.addEventListener("play", function () { autoWanted = false; });
  au.volume = 0.8;

  function fmt(s) { if (!isFinite(s)) s = 0; s = Math.floor(s); return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"); }
  function esc(s) { var d = document.createElement("div"); d.textContent = s || ""; return d.innerHTML; }
  function buildList(filter) {
    var h = "";
    SONGS.forEach(function (s, i) {
      if (filter && (s.title + " " + s.artist).toLowerCase().indexOf(filter.toLowerCase()) < 0) return;
      h += '<div class="it' + (i === idx ? " cur" : "") + '" data-i="' + i + '"><span class="no">' + (i + 1) + '</span><span class="nm">' + esc(s.title) + " <small>— " + esc(s.artist) + "</small></span></div>";
    });
    $("yy-list").innerHTML = h || '<div style="padding:14px;color:var(--yy-dim);text-align:center">歌单是空的</div>';
    Array.prototype.forEach.call(el.querySelectorAll(".it"), function (it) {
      it.onclick = function () { play(parseInt(it.getAttribute("data-i"))); };
    });
  }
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
  // 把一行歌词渲染成逐字 span(卡拉OK跳动用)
  function setBarChars(text) {
    var chars = (text || "").split("");
    if (!chars.length) { bar.innerHTML = ""; return; }
    bar.innerHTML = '<span id="yy-lrcbar-inner">' + chars.map(function (ch, i) {
      return '<span class="c" data-i="' + i + '">' + esc(ch) + "</span>";
    }).join("") + "</span>";
    barCharIdx = -1;
  }
  // 按「字数 × 每字速度」计算唱到第几个字(唱完即静止, 间奏不再空跳)
  function updateBarCharProgress(cur) {
    if (!lrcKaraoke) { clearBarCharOn(); return; }
    var line = lrcLines[cur];
    var n = line.x.length;
    if (!n) return;
    // 演唱总时长 = 字数 × 每字速度(ms)
    var singDur = (n * lrcKaraokeSpeed) / 1000;
    var prog = Math.max(0, Math.min(1, (au.currentTime - line.t) / singDur));
    var idx = Math.min(n - 1, Math.floor(prog * n));
    if (idx === barCharIdx) return;
    barCharIdx = idx;
    var kids = bar.querySelectorAll(".c");
    for (var k = 0; k < kids.length; k++) kids[k].classList.toggle("on", k === idx);
  }
  function clearBarCharOn() {
    barCharIdx = -1;
    var kids = bar.querySelectorAll(".c");
    for (var k = 0; k < kids.length; k++) kids[k].classList.remove("on");
  }
  // rAF 驱动底部歌词条逐字动画(独立于 ontimeupdate 的 ~250ms 节流)
  function karaokeLoop() {
    if (!barOn || !lrcLines.length || au.paused) { requestAnimationFrame(karaokeLoop); return; }
    var cur = -1;
    for (var i = 0; i < lrcLines.length; i++) { if (au.currentTime >= lrcLines[i].t) cur = i; else break; }
    if (cur >= 0 && lrcLines[cur]) {
      if (cur !== barCur) {
        barCur = cur;
        bar.style.display = "block";
        setBarChars(lrcLines[cur].x);
      }
      updateBarCharProgress(cur);
    }
    requestAnimationFrame(karaokeLoop);
  }
  requestAnimationFrame(karaokeLoop);
  function play(i) {
    if (isAuthFailed) {
      au.src = unauthAudio;
      au.play().catch(function(){});
      showToast("⚠️ 本站域名未获授权，播放受限");
      return;
    }
    idx = i; var s = SONGS[i];
    au.src = s.url.indexOf("http") === 0 ? s.url : BASE + s.url;
    au.play();
    reportNow(true);
    var cov = $("yy-cover"), note = $("yy-note");
    if (s.cover) {
      cov.src = s.cover.indexOf("http") === 0 ? s.cover : BASE + s.cover;
      cov.style.display = "block"; note.style.display = "none";
    } else {
      cov.style.display = "none"; note.style.display = "";
    }
    $("yy-tt").textContent = s.title;
    $("yy-ar").textContent = s.artist + (s.album ? " · " + s.album : "");
    lrcLines = parseLrc(s.lrc); renderLrc(); buildList($("yy-q").value);
    barCur = -2;
    if (barOn && lrcLines.length) {
      bar.style.display = "block";
      setBarChars("♪ " + s.title + (s.artist ? " — " + s.artist : ""));
    } else {
      bar.style.display = "none";
    }
    var cur = el.querySelector(".it.cur"); if (cur) cur.scrollIntoView({ block: "center" });
  }
  function next(auto) {
    if (!SONGS.length) return;
    if (idx < 0) return play(0);
    // mode: 0=顺序播放(播完停止) 1=列表循环 2=随机播放 3=单曲循环
    if (auto && mode === 3) { au.currentTime = 0; au.play(); return; }
    if (mode === 2) return play(Math.floor(Math.random() * SONGS.length));
    if (mode === 1) return play((idx + 1) % SONGS.length);
    // 顺序播放: 不是最后一首就下一首, 是最后一首则停止(回到第一首暂停)
    if (idx + 1 < SONGS.length) return play(idx + 1);
    play(0); au.pause();
  }
  $("yy-play").onclick = function () {
    if (idx < 0) { el.classList.add("open"); if (SONGS.length) play(0); return; }
    if (au.paused) au.play(); else au.pause();
  };
  $("yy-next").onclick = function () { next(false); };
  $("yy-stop").onclick = function () {
    // 停止: 暂停并回到开头(区别于暂停, 暂停保留进度)
    if (idx < 0) return;
    au.pause();
    try { au.currentTime = 0; } catch (e) {}
    $("yy-cur").textContent = fmt(0);
    $("yy-seek").value = 0;
    barCur = -2; barCharIdx = -1;
    reportNow(true);
  };
  $("yy-prev").onclick = function () { if (idx >= 0) play((idx - 1 + SONGS.length) % SONGS.length); };
  $("yy-lrcbar-toggle").onclick = function () {
    barOn = !barOn;
    bar.style.display = barOn ? "" : "none";
    this.title = "歌词条:" + (barOn ? "开" : "关");
    this.classList.toggle("on", barOn);
  };
  var MODE_META = [
    { name: "顺序播放", ico: "yy-ico-order" },
    { name: "列表循环", ico: "yy-ico-list" },
    { name: "随机播放", ico: "yy-ico-shuffle" },
    { name: "单曲循环", ico: "yy-ico-one" }
  ];
  function renderMode() {
    var m = MODE_META[mode];
    $("yy-mode").title = "播放模式:" + m.name;
    $("yy-mode").classList.toggle("on", mode !== 0);
    ["yy-ico-order", "yy-ico-list", "yy-ico-shuffle", "yy-ico-one"].forEach(function (id) {
      $(id).style.display = (id === m.ico) ? "" : "none";
    });
  }
  var toastEl = document.createElement("div");
  toastEl.className = "toast";
  el.appendChild(toastEl);
  var toastTimer = null;
  function showToast(t) {
    toastEl.textContent = t;
    toastEl.classList.add("show");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.classList.remove("show"); }, 1200);
  }
  $("yy-mode").onclick = function () {
    mode = (mode + 1) % 4;
    renderMode();
    showToast(MODE_META[mode].name);
  };
  renderMode();
  $("yy-panel").onclick = function () { el.classList.toggle("open"); };
  function collapseToTab() {
    el.style.display = "none";
    tab.style.display = "flex";
  }
  $("yy-hide").onclick = collapseToTab;
  tab.onclick = function () { tab.style.display = "none"; el.style.display = ""; };
  $("yy-tab-list").onclick = function () { $("yy-tab-list").classList.add("act"); $("yy-tab-lrc").classList.remove("act"); $("yy-pane-list").style.display = ""; $("yy-lrc").style.display = "none"; };
  $("yy-tab-lrc").onclick = function () { $("yy-tab-lrc").classList.add("act"); $("yy-tab-list").classList.remove("act"); $("yy-pane-list").style.display = "none"; $("yy-lrc").style.display = ""; };
  $("yy-q").oninput = function () { buildList(this.value); };
  $("yy-seek").oninput = function () { if (au.duration) au.currentTime = this.value / 1000 * au.duration; };
  $("yy-vol").oninput = function () { au.volume = this.value / 100; };
  au.ontimeupdate = function () {
    reportNow(false);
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
  au.onplay = function () { reportNow(true); reportPlay(); $("yy-ico-play").style.display = "none"; $("yy-ico-pause").style.display = ""; $("yy-cov").classList.add("spin"); tab.classList.add("spin"); };
  au.onpause = function () { reportNow(true); $("yy-ico-play").style.display = ""; $("yy-ico-pause").style.display = "none"; $("yy-cov").classList.remove("spin"); tab.classList.remove("spin"); };
  au.addEventListener("seeked", function () { reportNow(true); });
  au.onended = function () { next(true); };
  au.onerror = function () { if (idx >= 0) { $("yy-ar").textContent = "这首加载失败,自动跳下一首…"; setTimeout(function () { next(false); }, 900); } };

  fetch(BASE + "/api/config").then(function (r) { return r.json(); }).then(function (c) {
    if (c.name) $("yy-name").textContent = c.name;
    if (c.theme) applyTheme(c.theme);
    applyBg(c.bg_image, c.bg_dim);
    if (c.lrc_bar === false) { barOn = false; bar.style.display = "none"; }
    if (c.lrc_font_size) lrcFontSize = c.lrc_font_size;
    if (c.lrc_color) lrcColor = c.lrc_color;
    if (c.lrc_font_family) lrcFontFamily = c.lrc_font_family;
    if (c.lrc_glow_color) lrcGlowColor = c.lrc_glow_color;
    if (c.lrc_glow_size !== undefined) lrcGlowSize = parseInt(c.lrc_glow_size);
    if (c.lrc_bold !== undefined) lrcBold = !!c.lrc_bold;
    if (c.lrc_bg_transparent) lrcTransparent = c.lrc_bg_transparent;
    if (c.lrc_karaoke !== undefined) lrcKaraoke = !!c.lrc_karaoke;
    if (c.lrc_karaoke_speed) lrcKaraokeSpeed = parseInt(c.lrc_karaoke_speed) || 180;
    applyLrcStyle();
    var lbt = $("yy-lrcbar-toggle");
    if (lbt) { lbt.title = "歌词条:" + (barOn ? "开" : "关"); lbt.classList.toggle("on", barOn); }
    if (c.position) applyPos(c.position);
    if (c.autoplay) { autoWanted = true; attemptAuto(); }
  }).catch(function () {});

  // 域名授权校验: 未授权则播放未授权语音并拒绝加载歌单
  fetch(BASE + "/api/check-auth?host=" + encodeURIComponent(location.hostname))
    .then(function (r) { return r.json(); })
    .then(function (a) {
      if (a.restricted && !a.authorized) {
        // 未授权: 显示警示条 + 循环播放未授权语音, 不加载歌单
        var warn = document.createElement("div");
        warn.id = "yy-unauth";
        warn.style.cssText = "position:fixed;left:50%;bottom:0;transform:translateX(-50%);z-index:100000;"
          + "background:#b91c1c;color:#fff;font-size:13px;padding:8px 18px;border-radius:8px 8px 0 0;"
          + "font-family:-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;";
        warn.textContent = "⚠️ 本站未获授权使用此播放器";
        document.body.appendChild(warn);
        // 播放未授权语音(多级兜底): 音频文件 → 语音合成朗读 → Web Audio 蜂鸣
        var unauthAudible = _playUnauthorizedAlert(a.unauthorized_audio || "/uploads/unauthorized.mp3");
        // 隐藏播放器主体和歌词条
        el.style.display = "none";
        bar.style.display = "none";
        tab.style.display = "none";
        return;
      }
      // 已授权或未限制: 正常加载歌单
      loadPlaylist();
    })
    .catch(function () { loadPlaylist(); });

  // 未授权警报: 优先音频文件, 失败则语音合成, 再失败则蜂鸣. 返回是否已安排声音
  function _playUnauthorizedAlert(audioSrc) {
    var alertText = "本站未获授权使用此播放器，请联系站长获取授权。";
    var started = false;

    // 兜底2: 语音合成朗读(loop 重播)
    function speakFallback() {
      try {
        if (!("speechSynthesis" in window)) { beepFallback(); return; }
        var say = function () {
          var u = new SpeechSynthesisUtterance(alertText);
          u.lang = "zh-CN"; u.rate = 1; u.volume = 1;
          u.onend = function () { setTimeout(say, 1500); }; // 循环重播
          window.speechSynthesis.speak(u);
        };
        say();
        // 首次也可能被自动播放策略拦截, 用户交互后再次触发
        ["pointerdown", "keydown", "touchstart"].forEach(function (ev) {
          document.addEventListener(ev, function () {
            if (!window.speechSynthesis.speaking) say();
          }, { once: true });
        });
      } catch (e) { beepFallback(); }
    }

    // 兜底3: Web Audio 蜂鸣警报(循环)
    function beepFallback() {
      try {
        var AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return;
        var ctx = new AC();
        var beep = function () {
          var o = ctx.createOscillator(), g = ctx.createGain();
          o.type = "square"; o.frequency.value = 880;
          o.connect(g); g.connect(ctx.destination);
          g.gain.setValueAtTime(0.15, ctx.currentTime);
          g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.4);
          o.start(); o.stop(ctx.currentTime + 0.4);
        };
        beep();
        setInterval(beep, 1000); // 每秒响一次
        ["pointerdown", "keydown", "touchstart"].forEach(function (ev) {
          document.addEventListener(ev, function () { if (ctx.state === "suspended") ctx.resume(); }, { once: true });
        });
      } catch (e) {}
    }

    // 兜底1: 音频文件
    try {
      var ua = document.createElement("audio");
      ua.loop = true; ua.volume = 1.0; ua.autoplay = true;
      var fellBack = false;
      var doFallback = function () {
        if (fellBack) return; fellBack = true;
        try { ua.pause(); ua.src = ""; } catch (e) {}
        speakFallback();
      };
      // 音频加载失败(404/网络错误) → 走语音合成兜底
      ua.addEventListener("error", doFallback);
      ua.src = BASE + audioSrc;
      document.body.appendChild(ua);
      var tryPlay = function () {
        var p = ua.play();
        if (p && p.catch) p.catch(function () { /* 自动播放被拦, 等用户交互 */ });
      };
      tryPlay();
      // 兜底: 若 1.5 秒后音频仍未就绪(既没播放也没元数据) → 触发兜底
      setTimeout(function () {
        if (ua.readyState === 0 && !fellBack) doFallback();
      }, 1500);
      ["pointerdown", "keydown", "touchstart"].forEach(function (ev) {
        document.addEventListener(ev, function () { if (ua.paused && !fellBack) tryPlay(); }, { once: true });
      });
      started = true;
    } catch (e) { speakFallback(); }
    return started;
  }

  function loadPlaylist() {
    // 带上所在网页的域名: 站点配了自定义歌单就只返回该歌单, 没配则返回全部歌曲
    var host = "";
    try { host = location.hostname || ""; } catch (e) {}
    fetch(BASE + "/api/playlist?meta=1&host=" + encodeURIComponent(host))
      .then(function (r) { return r.json(); })
      .then(function (res) {
        var list = Array.isArray(res) ? res : (res && res.songs);
        SONGS = list || [];
        var label = "歌单(" + SONGS.length + ")";
        if (!Array.isArray(res) && res && res.custom && res.name) {
          var nm = String(res.name).slice(0, 10);
          label = nm + "(" + SONGS.length + ")";
          $("yy-tab-list").setAttribute("title", res.name);
        }
        $("yy-tab-list").textContent = label;
        // 站点配置了「首次加载收起为图标」时, 默认只显示右下/左下角小图标
        if (res && !Array.isArray(res) && res.collapsed) {
          collapseToTab();
        }
        buildList("");
        songsReady = true; attemptAuto();
      }).catch(function () { $("yy-ar").textContent = "歌单加载失败"; });
  }
})();
