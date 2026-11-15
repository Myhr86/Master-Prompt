const {chromium}=require('playwright');
(async()=>{
 const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
 const views=(process.argv[2]||'hero').split(',');
 for(const v of views){
  const p=await b.newPage({viewport:{width:1800,height:1200}});
  p.on('console',m=>console.log(v,m.text())); p.on('pageerror',e=>console.log(v,'ERR',e.message));
  await p.goto(`http://localhost:8765/render.html?view=${v}`);
  await p.waitForFunction(()=>window.__done===true,{timeout:240000});
  await p.waitForTimeout(500);
  await p.screenshot({path:`${process.argv[3]}/${v}.png`});
  console.log('ok',v); await p.close();
 }
 await b.close();})();
