/* Mobile audit — paste into the browser console at 375-430 px wide (or run with the browser tool).
   Reports: page height in screens, text under 11 px, tap targets under 44 px, page overflow,
   horizontal scrollers, bytes transferred. Baseline 12 Dec 2026: Dashboard 10 screens,
   Stock Analysis 17 screens / 801 KB, Learn 70 % of text under 11 px. */
(async()=>{const kb=x=>Math.round(x/1024);await new Promise(r=>setTimeout(r,4000));
const W=document.documentElement.clientWidth,out={url:location.pathname,docW:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,screens:+(document.documentElement.scrollHeight/812).toFixed(1),nodes:document.getElementsByTagName('*').length,canvas:document.querySelectorAll('canvas').length};
const vis=e=>{const r=e.getBoundingClientRect();const s=getComputedStyle(e);return r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none'};
const path=e=>e.id?'#'+e.id:e.tagName.toLowerCase()+(typeof e.className==='string'&&e.className.trim()?'.'+e.className.trim().split(/\s+/).slice(0,2).join('.'):'');
const over=[];document.querySelectorAll('body *').forEach(e=>{if(!vis(e))return;const r=e.getBoundingClientRect();if(r.right>W+2){let a=e.parentElement,c=false;while(a&&a!==document.body){if(/auto|scroll|hidden|clip/.test(getComputedStyle(a).overflowX)){c=true;break}a=a.parentElement}if(!c)over.push(path(e)+' w'+Math.round(r.width))}});out.overflow=[...new Set(over)].slice(0,10);
const scr=[];document.querySelectorAll('body *').forEach(e=>{if(/auto|scroll/.test(getComputedStyle(e).overflowX)&&e.scrollWidth>e.clientWidth+4&&vis(e))scr.push(path(e)+' '+e.clientWidth+'/'+e.scrollWidth)});out.hscroll=scr.slice(0,12);
const small=[];document.querySelectorAll('a,button,input,select,[role=button]').forEach(e=>{if(!vis(e))return;const r=e.getBoundingClientRect();if(r.height<44||r.width<44)small.push((e.innerText||e.getAttribute('aria-label')||path(e)).trim().slice(0,18)+' '+Math.round(r.width)+'x'+Math.round(r.height))});out.smallTapN=small.length;out.smallTap=small.slice(0,14);
let tiny=0,txt=0;document.querySelectorAll('body *').forEach(e=>{if(!vis(e))return;if(![...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim()))return;txt++;if(parseFloat(getComputedStyle(e).fontSize)<11)tiny++});out.tinyFont=tiny+'/'+txt;
out.inputsUnder16=[...document.querySelectorAll('input,select,textarea')].filter(vis).filter(e=>parseFloat(getComputedStyle(e).fontSize)<16).map(e=>(e.type||e.tagName)+' '+getComputedStyle(e).fontSize).slice(0,8);
out.sections=[...document.querySelectorAll('main section, main > div, .sa-sec')].filter(vis).filter(e=>e.getBoundingClientRect().height>300).slice(0,14).map(e=>path(e)+' '+Math.round(e.getBoundingClientRect().height));
const nav=performance.getEntriesByType("navigation")[0],res=performance.getEntriesByType("resource");out.transferKB=kb(nav.transferSize+res.reduce((a,r)=>a+(r.transferSize||0),0));console.table?console.log(out):0;return out})()
