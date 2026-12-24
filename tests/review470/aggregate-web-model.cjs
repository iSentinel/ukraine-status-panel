"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {aggregateView} = require("../../tools/ai-quota-web-preview/aggregate-model.cjs");
const fixture = JSON.parse(fs.readFileSync(process.argv[2],"utf8"));
const now = fixture.generated_at;
let result = aggregateView(fixture, now, "ru");
assert.equal(result.available,true);
assert.equal(result.windows.length,8);
assert.deepEqual(result.windows.filter(w=>w.state==="verified").map(w=>w.remaining_percent),[80,70,60,50]);
assert.equal(result.windows[1].label,"Не настроено");
assert.equal(aggregateView(fixture,now,"constructor").windows[1].label,"Not enrolled");
result = aggregateView(fixture, now+101,"en");
assert.deepEqual(result.windows.filter(w=>w.state==="verified").map(w=>w.remaining_percent),[80,70]);
assert.equal(result.windows[6].remaining_percent,null);
assert.equal(aggregateView(fixture,now+200).windows[0].remaining_percent,null);
const mutations = [
  x=>x.windows.pop(),x=>x.windows.reverse(),x=>x.scope="bad",
  x=>x.windows[0].remaining_percent=1000,x=>x.windows[0].valid_until=now+999,
  x=>x.windows[1].account="leak",x=>x.windows[1].valid_until=null,
  x=>x.windows[0].state="missing",x=>x.panel_delivery="delivered",
  x=>x.windows[0].provider_index=1,x=>x.generated_at=now+31
];
for (const mutate of mutations) {
  const value=structuredClone(fixture);
  mutate(value);
  assert.deepEqual(aggregateView(value,now),{available:false,windows:[]});
}
console.log("AI_AGGREGATE_WEB_MODEL=PASS positives=9 negatives="+mutations.length+" actual_python_fixture=1");
