'use strict';
// Audit by default. Run from a local checkout: node .github/tools/analytics-rollout.cjs
// Only after the three pilot pages and owner-side settings are verified:
// node .github/tools/analytics-rollout.cjs --apply
// This script does not commit, deploy, call external services, or change counter settings.
const fs=require('node:fs');
const path=require('node:path');
function prepare(html){
 const counter=/<div class="site-visit-counter"><span>ページ閲覧回数（累計）<\/span><img[^>]+data-visitor-counter[^>]+><span[^>]+data-counter-status[^>]*>読み込み中<\/span><\/div>/g;
 const scriptTag=/<script\b[^>]*\bsrc="https:\/\/www\.stats4u\.net\/s4u\.js"[^>]*>/g;
 const found=[...html.matchAll(counter)], installed=[...html.matchAll(scriptTag)];
 let result=html;
 const csp=html.match(/<meta[^>]+Content-Security-Policy[^>]*>/i)?.[0];
 if(!csp) throw Error("CSP missing");
 if(installed.length===1&&found.length===0){
  if(!installed[0][0].includes('data-id="4227535141"')||!installed[0][0].includes('data-style="3300"')||!csp.includes("script-src 'self' https://www.stats4u.net;")||!csp.includes("connect-src 'self' https://www.stats4u.net;"))throw Error("unexpected installed configuration");
 }else if(installed.length===0&&found.length===1&&found[0][0].includes("4227535141-3300.png")){
  if(!csp.includes("script-src 'self';")||!csp.includes("connect-src 'self';"))throw Error("unexpected CSP");
  const revised=csp.replace("script-src 'self';","script-src 'self' https://www.stats4u.net;").replace("connect-src 'self';","connect-src 'self' https://www.stats4u.net;");
  result=result.replace(csp,revised).replace(found[0][0],'<div class="site-visit-counter"><span>ページ閲覧回数（累計）</span><script src="https://www.stats4u.net/s4u.js" data-id="4227535141" data-style="3300" async referrerpolicy="no-referrer"></script><noscript><img src="https://www.stats4u.net/c/4227535141-3300.png" alt="Stats4Uのページ閲覧回数カウンター" referrerpolicy="no-referrer"></noscript></div>');
 }else throw Error("counter missing, duplicate or unexpected");
 let amazon=0,company=0;
 result=result.replace(/<a\b[^>]*\bhref="([^"]+)"[^>]*>/gi,(tag,url)=>{
  let event="";
  if(/^https:\/\/www\.amazon\.co\.jp\//.test(url)&&/[?&]tag=genbatsunagi-22(?:&|$)/.test(url.replace(/&amp;/g,"&"))){event="amazon-click";amazon++;}
  else if(url==="https://www.navida.ne.jp/snavi/100401_1.html"){event="diamond-kogyo-click";company++;}
  if(!event)return tag;
  const existing=tag.match(/\bdata-s4u-event="([^"]+)"/);
  if(existing&&existing[1]!==event)throw Error("conflicting event name");
  if(!/\brel="[^"]*\bsponsored\b[^"]*"/.test(tag))throw Error("missing sponsored disclosure attribute");
  return existing?tag:tag.slice(0,-1)+' data-s4u-event="'+event+'">';
 });
 if([...result.matchAll(scriptTag)].length!==1||result.includes("data-visitor-counter")||result.includes('data-screen="1"'))throw Error("post-change invariant failed");
 const links=x=>[...x.matchAll(/<a\b[^>]*\bhref="([^"]+)"/gi)].map(m=>m[1]);
 if(JSON.stringify(links(html))!==JSON.stringify(links(result)))throw Error("link targets changed");
 return {html:result,changed:result!==html,amazon,company};
}
function main(){
 const root=process.cwd();
 const args=process.argv.slice(2);
 if(args.some(x=>x!=='--apply'))throw Error('Unknown argument');
 const apply=args.includes('--apply');
 const cat=fs.readFileSync(path.join(root,'catalog.js'),'utf8');
 const m=cat.match(/const ARTICLE_CATALOG\s*=\s*(\[[\s\S]*?\]);/);
 if(!m)throw Error('catalog not found');
 const entries=JSON.parse(m[1]);
 if(!entries.length||entries.some(x=>!x.slug||!/^[a-z0-9-]+$/.test(x.slug)))throw Error('invalid catalog slugs');
 const targets=[...new Set(['index.html','article-guide.html',...['diy','domestic','infrastructure','inspection','global','tools','methods'].map(x=>'category-'+x+'.html'),...entries.map(x=>'articles/'+x.slug+'.html')])];
 const plan=[],errors=[];
 for(const p of targets){try{const f=path.join(root,p), original=fs.readFileSync(f,'utf8'), v=prepare(original);if(prepare(v.html).changed)throw Error('not idempotent');plan.push({p,f,...v});}catch(e){errors.push({p,error:e.message});}}
 console.log(JSON.stringify({mode:apply?'apply':'audit',targets:targets.length,alreadyInstalled:plan.filter(x=>!x.changed).length,ready:plan.filter(x=>x.changed).length,amazon:plan.reduce((n,x)=>n+x.amazon,0),company:plan.reduce((n,x)=>n+x.company,0),errors,details:plan.map(({p,changed,amazon,company})=>({p,changed,amazon,company}))},null,2));
 if(errors.length){process.exitCode=1;return;}
 if(apply)for(const item of plan)if(item.changed)fs.writeFileSync(item.f,item.html,'utf8');
}
if(require.main===module)main();
module.exports={prepare};
