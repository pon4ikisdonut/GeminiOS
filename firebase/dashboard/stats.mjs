const groups = ["country", "cpu", "ram", "gpu", "errors"];

export function summarize(rows, days = 0, now = Date.now()) {
  const result = {reports:0, profiles:0, installations:0, failed:0, groups:{}};
  for (const key of groups) result.groups[key] = {shared:0, counts:Object.create(null)};
  for (const {fields:f, updateTime} of rows) {
    if (days && !(Date.parse(updateTime) >= now - days * 86400000)) continue;
    result.reports++;
    if (f.profile?.booleanValue === true) result.profiles++;
    if (f.installation?.booleanValue === true) result.installations++;
    for (const key of groups) {
      if (!f[key]) continue;
      const group = result.groups[key];
      group.shared++;
      const values = key === "errors"
        ? new Set((f.errors.arrayValue.values || []).map(v => v.stringValue))
        : new Set([f[key].stringValue]);
      if (key === "errors" && values.size) result.failed++;
      for (const value of values) group.counts[value] = (group.counts[value] || 0) + 1;
    }
  }
  return result;
}

export async function readReports(user, request = fetch) {
  const rows = [];
  const url = "https://firestore.googleapis.com/v1/projects/geminios-2fe8d/databases/(default)/documents:runQuery";
  const query = {from:[{collectionId:"aurora_reports"}], limit:500,
    orderBy:[{field:{fieldPath:"__name__"}, direction:"ASCENDING"}]};
  while (true) {
    const response = await request(url, {
      method:"POST", cache:"no-store",
      headers:{"Authorization":"Bearer " + await user.getIdToken(), "Content-Type":"application/json"},
      body:JSON.stringify({structuredQuery:query})
    });
    if (!response.ok) throw new Error(response.status === 403 ? "denied" : "read");
    const page = (await response.json()).filter(r => r.document).map(r => r.document);
    for (const {fields, updateTime} of page) rows.push({fields, updateTime});
    if (page.length < query.limit) return rows;
    const last = page[page.length - 1].name;
    if (!last || last === query.startAt?.values[0].referenceValue) throw new Error("cursor");
    query.startAt = {values:[{referenceValue:last}], before:false};
  }
}
