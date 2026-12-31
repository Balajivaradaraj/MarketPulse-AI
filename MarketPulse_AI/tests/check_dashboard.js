// Minimal runtime smoke test for generated HTML (no browser dependency).
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const html=fs.readFileSync(process.argv[2]||'output/demo/dashboard.html','utf8');
const code=html.split('<script>').at(-1).split('</script>')[0];
const ids=Object.fromEntries(['mode','asof','notice','metrics','ranking','detail','sources','evidence-note','posts','validation','validation-chart','sort'].map(id=>[id,{textContent:'',innerHTML:'',value:id==='sort'?'mentions':''}]));
const buttons=['ALL','HKEX','KRX'].map(m=>({dataset:{market:m},classList:{toggle(){}}}));
const ctx={document:{getElementById:id=>ids[id],querySelectorAll:s=>s==='button[data-market]'?buttons:[]},console};
vm.createContext(ctx);vm.runInContext(code,ctx);
assert(ids.mode.textContent.includes('SYNTHETIC'));
assert.equal((ids.ranking.innerHTML.match(/data-ticker=/g)||[]).length,10);
buttons[1].onclick();assert.equal((ids.ranking.innerHTML.match(/data-ticker=/g)||[]).length,5);
buttons[2].onclick();assert.equal((ids.ranking.innerHTML.match(/data-ticker=/g)||[]).length,5);
assert(ids.detail.innerHTML.includes('<svg'));
assert(ids.sources.innerHTML.includes('Naver Finance'));
ids.sort.value='sentiment';ids.sort.onchange();
assert(ids.posts.innerHTML.includes('synthetic fixture'));
assert(ids.validation.innerHTML.includes('covered subset'));
console.log('Dashboard JavaScript smoke test passed: rankings, filters, details, sorting, evidence and metrics.');
