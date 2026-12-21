const assert=require('assert'),path=require('path');
const api=require(path.join(__dirname,'..','nvr_compare.js'));
// Synthetic IDF rows only; no private site data in the public repo.
const seed=api.idfRowsToSeed([
 ['Site','IDF Name','IDF Location','Switch Model','Switch IP','Ports','Notes'],
 ['Site A','IDF-1','Ground Floor','SW-24','192.168.1.10','24',''],
 ['Site B','IDF-1','First Floor','SW-16','192.168.1.11','16','']]);
assert.strictEqual(Object.keys(seed).length,2);
assert.strictEqual(seed['Site A'][0].location,'Ground Floor');
console.log('ALL PASS');
