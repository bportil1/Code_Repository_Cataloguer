// Search retained graph records without changing the graph or source selection.
(function(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.CodeAnalyzerAtlasRecordSearch = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function() {
  const fields = new Set(["name","kind","id","status","path","parent","source","target","type","line"]);
  const normalize = value => String(value ?? "").toLowerCase();
  function compile(query) {
    const tokens = [];
    const pattern = /(?:([a-zA-Z_]+):)?(?:"([^"]*)"|(\S+))/g;
    let match;
    while ((match = pattern.exec(String(query ?? "")))) {
      const field = normalize(match[1]);
      const value = normalize(match[2] ?? match[3]);
      if (!value) continue;
      if (field && !fields.has(field)) tokens.push({field:"text",value:normalize(match[0])});
      else tokens.push({field:field || "text",value});
    }
    return record => tokens.every(({field,value}) => {
      if (field === "line") {
        const range = /^(\d+)(?:-(\d+))?$/.exec(value);
        if (!range || !Number.isFinite(record.start_line)) return false;
        const start = Number(range[1]), end = Number(range[2] ?? range[1]);
        return start <= end && record.start_line <= end && (record.end_line ?? record.start_line) >= start;
      }
      const values = field === "text"
        ? [record.name,record.kind,record.id,record.status,record.path,record.parent,record.source,record.target,record.type,record.start_line,record.end_line]
        : [record[field]];
      return values.some(v => normalize(v).includes(value));
    });
  }
  function page(items, offset, size) {
    const start = Math.max(0, Math.min(offset, Math.max(0, Math.ceil(items.length / size) - 1) * size));
    return {start,items:items.slice(start,start+size),total:items.length};
  }
  return {compile,page};
});
