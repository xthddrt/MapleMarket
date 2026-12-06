// The Deviation and Equipment tabs are made only when asked for (owner, 2026-12-06: "deviations and equipments page we
// only refresh if i click it and request it"): the button asks (POST /api/tabs/refresh; review_server.ask_tabs), the
// line beside it shows the job's state (research/lean/refresh.py --tabs, both tabs in one run), and the page loads
// again when it is done. tabsAge: how old the page's data is, for its "Updated" line.
const tabsAge = t => {
  const m = Math.round((Date.now() - new Date(t)) / 60000);
  return isNaN(m) ? "" : ` (${m < 90 ? m + " min" : m < 2880 ? Math.round(m / 60) + " h" : Math.round(m / 1440) + " days"} ago; made only on request)`;
};
(() => {
  const box = document.getElementById("tabsrefresh");
  box.innerHTML = `<button class="btn" id="tabsbtn">Refresh from the latest data</button> <span id="tabsstate" class="muted"></span>`;
  const btn = document.getElementById("tabsbtn"), out = document.getElementById("tabsstate");
  const local = s => s ? new Date(s).toLocaleString([], {month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"}) : "–";
  const ago = t => Math.round((Date.now() - new Date(t)) / 60000);
  let seenBusy = false;
  function show(s) {
    const st = s && s.state, busy = st === "requested" || st === "running";
    btn.disabled = busy;
    out.textContent =
      st === "requested" ? `Asked for ${local(s.requested_at)}: waiting to start` + (ago(s.requested_at) >= 5 ?
        ` (not started after ${ago(s.requested_at)} min: the hourly refresh may be running, or mm-refresh-tabs is not set up on this machine)` : "") + "…" :
      st === "running" ? `Refreshing both tabs since ${local(s.started_at)} (${ago(s.started_at)} min; a few minutes in all)…` :
      st === "failed" ? `The last refresh failed ${local(s.finished_at)}: ${s.message || "?"}` :
      st === "done" ? `Last asked-for refresh done ${local(s.finished_at)}.` : "";
    if (busy) { seenBusy = true; setTimeout(poll, 10000); }
    else if (st === "done" && seenBusy) location.reload();   // (the new data)
  }
  const poll = () => fetch("/api/tabs/refresh").then(r => r.ok ? r.json() : null).catch(() => null).then(show);
  btn.onclick = () => {
    btn.disabled = true;
    fetch("/api/tabs/refresh", {method: "POST"}).then(r => r.ok ? r.json() : Promise.reject(r.status)).then(show)
      .catch(e => { btn.disabled = false; out.textContent = `Couldn't ask for a refresh (${e}).`; });
  };
  poll();
})();
