// The same ranking as cbd/rank.py. tests/test_js_parity.py checks that the two agree.
const Rank = {
  room: (r, C) => Math.max(C.LIMIT_SHARE * r.tax, (r.status === "bought" || r.status === "both") && r.amount || 0),
  shortlist(rows, size, C, n, share, ticket) {
    const out = [];
    for (const r of rows) {
      const room = Rank.room(r, C);
      if (r.status === "sold" || room <= 0) continue;
      const most = room * share, take = Math.min(size, most);
      if (take < Math.min(ticket, size)) continue;
      const bought = r.status === "bought" || r.status === "both";
      out.push({...r, room, take, group: (bought ? 0 : 2) + (most >= size ? 0 : 1), gap: Math.abs(Math.log(most / size))});
    }
    out.sort((a, b) => a.group - b.group || (a.basis !== "federal") - (b.basis !== "federal") || a.gap - b.gap || a.cik - b.cik);
    return out.slice(0, n);
  },
};
if (typeof module !== "undefined") module.exports = Rank;
