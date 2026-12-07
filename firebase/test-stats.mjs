import test from "node:test";
import assert from "node:assert/strict";
import {readReports, summarize} from "./dashboard/stats.mjs";

test("optional consent, empty errors, unique service failures and last update", () => {
  const now = Date.UTC(2026,11,7);
  const rows = [
    {fields:{profile:{booleanValue:true},cpu:{stringValue:"Ryzen 7"},errors:{arrayValue:{}}},updateTime:"2026-12-06"},
    {fields:{installation:{booleanValue:true},errors:{arrayValue:{values:Array(2).fill({stringValue:"network"})}}},updateTime:"2026-12-04"},
    {fields:{country:{stringValue:"UA"}},updateTime:"2026-11-01"}
  ];
  const s = summarize(rows, 7, now);
  assert.deepEqual([s.reports,s.profiles,s.installations,s.failed],[2,1,1,1]);
  assert.equal(s.groups.errors.shared,2);
  assert.equal(s.groups.errors.counts.network,1);
  assert.equal(s.groups.cpu.shared,1);
  assert.equal(s.groups.country.shared,0);
  assert.equal(summarize(rows).groups.country.counts.UA,1);
  assert.equal(summarize([]).reports,0);
});

test("bounded queries, exclusive cursor and no retained IDs", async () => {
  const user = {getIdToken:async () => "test"};
  let pages = 0;
  const rows = await readReports(user, async (_,options) => {
    const {structuredQuery:q} = JSON.parse(options.body);
    assert.equal(q.limit,500);
    if (pages++) {
      assert.deepEqual(q.startAt,{values:[{referenceValue:"doc499"}],before:false});
      return {ok:true,json:async()=>[{readTime:"today"}]};
    }
    return {ok:true,json:async()=>Array.from({length:500},(_,i)=>({document:{name:"doc"+i,fields:{}}}))};
  });
  assert.equal(rows.length,500);
  assert.ok(!("name" in rows[0]));
  await assert.rejects(readReports(user,async()=>({ok:false,status:403})),/denied/);
});
