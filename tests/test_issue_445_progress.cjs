const fs=require('fs'), vm=require('vm'), assert=require('node:assert/strict');
function api(file){const window={onigiriTemplate:s=>s,onigiriText:s=>s};vm.runInNewContext(fs.readFileSync(file,'utf8'),{window,document:{},console});return window.__adDeckList;}
const path=require('path');
const fixed=api(path.join(__dirname,'../things_theme/web/decklist.js'));
const rows=[{did:1,depth:0,progress_percent:42},{did:2,depth:1,progress_percent:97},{did:3,depth:1,progress_percent:5},{did:4,depth:1,progress_percent:100}];
assert.deepEqual(Array.from(fixed.annotateParents(rows),r=>r.progressPct),[42,97,5,100]);
assert.equal(fixed.annotateParents([{did:1,done:100,learn:0,review:0}])[0].progressPct,null);
assert.equal(fixed.annotateParents([{did:1,progress_learned:0,progress_total:250,progress_percent:0}])[0].progressPct,0);
assert.equal(fixed.annotateParents([{did:1,progress_learned:0,progress_total:0}])[0].progressPct,null);
assert.equal(fixed.annotateParents([{did:1,progress_learned:Infinity,progress_total:250}])[0].progressPct,null);
const chemical={did:3,done:13,new:237,learn:0,review:0,progress_learned:13,progress_total:250,progress_percent:5};
assert.equal(fixed.annotateParents([chemical])[0].progressPct,5);
console.log('JS regressions passed: parent 42%, biology 97%, chemistry 5%.');
