const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const read=p=>fs.readFileSync(p,'utf8');
const scanner=read('scanner_table.js');
const extra=read('android/app/src/main/java/com/netvora/app/ExtraFeatures.java');
const main=read('android/app/src/main/java/com/netvora/app/MainActivity.java');
const vault=read('site_vault.js');
const app=read('app.py');
test('home dark and old grid removed',()=>{
for(const src of [scanner,extra]){
assert.match(src,/nv-home-group\{background:#0d2138/);
assert.doesNotMatch(src,/nv-home-group\{background:#fff/);
assert.match(src,/Array\.prototype\.forEach\.call\(home\.children/); // v1.5.12.12: old Home children hidden, single nvHome
assert.match(src,/ch\.style\.display='none'/); // old sections hidden, not duplicated
}
assert.doesNotMatch(main,/class='grid'/);
});
test('saved unified storage',()=>{
for(const src of [scanner,extra]){
assert.match(src,/SAVED_KEY='netvora_devices'/);
assert.match(src,/netvoraSavedIps','netvora_saved',SAVED_KEY/);
assert.match(src,/function writeSavedDevice/);
assert.match(src,/migrateSavedDevices/);
}
assert.match(app,/netvora_devices/);
});
test('vault search and share removal',()=>{
assert.match(vault,/searchEntries\(this\.value\)/); // debounced search input (v36 perf)
assert.match(vault,/function renderEntries\(queryOverride\)/);
assert.match(vault,/No matching sites found/);
for(const src of [vault,app,main]){
assert.doesNotMatch(src,/checkbox" class="nv-share-check/);
assert.doesNotMatch(src,/Is Site Ki Saari Share Select/);
}
const m=vault.match(/function entryMatches[\s\S]*?\n\}/);
assert.ok(m); const entryMatches=eval('('+m[0]+')');
const e={site:'Bcg',location:'Sharjah',device:'NVR',username:'admin',ip:'192.168.1.10'};
assert.equal(entryMatches(e,'bcg'),true);
assert.equal(entryMatches(e,'Bcg sharjah'),true);
assert.equal(entryMatches(e,'admin 192.168'),true);
assert.equal(entryMatches(e,'dubai'),false);
});
test('version.json released 1.5.12.38 code 300, app local 1.5.12.38 code 300',()=>{
const v=JSON.parse(read('version.json'));
assert.equal(v.version,'1.5.12.38');
assert.equal(v.versionCode,300);
assert.equal(v.version_code,300);
assert.match(read('android/app/build.gradle'),/versionCode 300/);
assert.match(read('android/app/build.gradle'),/versionName "1.5.12.38"/);
});
