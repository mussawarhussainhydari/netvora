// Site Memory duplicate fix: dedupe identical site+notes, keep earliest,
// unique notes preserved, sync merge does not duplicate.
const assert=require('assert');
const sync=require('../sync.js');
const dup={site:'The Pad',notes:'Idf location B1, Ground Floor, 1st Floor'};
const list=[
 {...dup,date:'16/12/2026, 6:20:47 PM'},
 {...dup,date:'16/12/2026, 6:20:45 PM'},
 {...dup,date:'16/12/2026, 6:20:32 PM'},
 {site:'The Pad',notes:'NVR on 2nd floor',date:'16/12/2026, 6:21:00 PM'},
 {site:'MQB 4',notes:'Idf location B1, Ground Floor, 1st Floor',date:'21/12/2026, 9:00:00 AM'},
 {site:' the  pad ',notes:'IDF LOCATION B1,  Ground Floor, 1st Floor',date:'16/12/2026, 6:20:50 PM'},
];
const clean=sync.dedupeMemory(list);
assert.strictEqual(clean.length,3,'dupes removed, unique kept');
assert.strictEqual(clean[0].date,'16/12/2026, 6:20:32 PM','earliest kept');
// sync merge both sides having same note -> one copy
const merged=sync.mergeMemory(list,list);
assert.strictEqual(merged.length,3,'sync merge no duplicates');
// bundle round-trip through fake store
const store={_:{netvora_memory:JSON.stringify(list)},
 getItem(k){return this._[k]||null},setItem(k,v){this._[k]=v}};
const bundle=sync.buildBundle(store);
assert.strictEqual(bundle.memory.length,3,'bundle deduped');
sync.applyBundle(bundle,store);
assert.strictEqual(JSON.parse(store._.netvora_memory).length,3,'apply deduped');
// MainActivity guards present
const java=require('fs').readFileSync('android/app/src/main/java/com/netvora/app/MainActivity.java','utf8');
for(const needle of ['dedupeMemoryItems','Already saved (duplicate prevented)','Clean Duplicates','memSaving','btn.disabled=true'])
 assert(java.includes(needle),'MainActivity missing '+needle);
console.log('test_v51_memory_dedupe PASS');
// IDF seed: locations only, no credentials, never overwrites edited IDF
const nvr=require('fs').readFileSync('nvr_compare.js','utf8');
assert(nvr.includes('var IDF_SEED={}'),'no private site data baked into public app');
assert(nvr.includes('importIdfSeedData')&&nvr.includes('Import IDF'));
const seedBlock=nvr.slice(nvr.indexOf('var IDF_SEED='),nvr.indexOf('function applyIdfSeed'));
assert(!/@|password/i.test(seedBlock),'seed must not contain credentials');
assert(nvr.includes("if(!(rec.idfs||[]).length)"),'seed only when no IDF saved');
console.log('idf seed checks PASS');
