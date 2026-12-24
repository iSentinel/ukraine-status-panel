"use strict";
const assert = require("node:assert/strict");
const {view} = require("../../tools/ai-quota-web-preview/status-model.cjs");
const now = 1800000000;
const source = {schema:1, scope:"selected_publisher", packet_state:"verified",
  panel_delivery:"not_checked", provider_authentication:"not_checked",
  generated_at:now, valid_until:now+120,
  windows:[{provider_index:0,window_index:0,state:"verified",
    remaining_percent:75,age_seconds:0,reset_at:now+60,window_minutes:300}]};
const copy = () => JSON.parse(JSON.stringify(source));
assert.equal(view(source,now,"uk").windows[0].remaining_percent,75);
assert.equal(view(source,now,"ru").windows[0].label,"Проверенный пакет");
assert.equal(view(source,now,"en").windows[0].label,"Verified packet");
assert.equal(view(source,now+60).windows[0].state,"reset_pending");
assert.equal(view(source,now+60).windows[0].remaining_percent,null);
assert.equal(view(source,now+121).windows[0].state,"invalid_or_expired");
assert.equal(view(source,now+121).windows[0].remaining_percent,null);
const missing = copy();
missing.packet_state="missing"; missing.valid_until=null;
missing.windows=[{provider_index:0,window_index:0,state:"missing"}];
assert.equal(view(missing,now).windows[0].remaining_percent,null);
const changes = [
  x=>x.schema=2, x=>x.scope="other", x=>x.panel_delivery="delivered",
  x=>x.provider_authentication="authenticated", x=>x.generated_at=now+31,
  x=>x.valid_until=now+151,x=>x.valid_until=now-1,x=>x.windows=[],
  x=>x.windows.push({...x.windows[0]}), x=>x.windows[0].provider_index=4,
  x=>x.windows[0].remaining_percent=101,x=>x.windows[0].remaining_percent=NaN,
  x=>x.windows[0].observed_at=now,x=>x.windows[0].age_seconds=901,
  x=>x.windows[0].window_minutes=0,x=>x.windows[0].state="missing",
  x=>x.windows[0].reset_at=now+99999999
];
for (const mutate of changes) {
  const value=copy();mutate(value);
  assert.equal(view(value,now).available,false);
  assert.deepEqual(view(value,now).windows,[]);
}
console.log("AI_WEB_STATUS_MODEL=PASS checks=8 negative="+changes.length+" network=0");
