// The same ranking as cbd/rank.py. tests/test_core.py checks that the two agree.
const Rank = {
  all(rows, size, share, ticket) {
    const out = [];
    for (const r of rows) {
      if (r.status === "sold" || r.room <= 0) continue;
      const most = r.room * share, take = Math.min(size, most);
      if (take < Math.min(ticket, size)) continue;
      const bought = r.status === "bought" || r.status === "both";
      out.push({...r, take, group: (bought ? 0 : 2) + (most >= size ? 0 : 1), gap: Math.abs(Math.log(most / size))});
    }
    return out.sort((a, b) => a.group - b.group || (a.basis !== "federal") - (b.basis !== "federal") || a.gap - b.gap || a.cik - b.cik);
  },
  // The top n, with places kept for companies with no purchase found.
  mix(ranked, n, fresh) {
    const past = ranked.filter(r => r.group < 2), rest = ranked.filter(r => r.group >= 2);
    const keep = Math.min(rest.length, Math.max(fresh, n - past.length));
    return past.slice(0, Math.max(0, n - keep)).concat(rest.slice(0, keep)).slice(0, n);
  },
};
if (typeof module !== "undefined") module.exports = Rank;
