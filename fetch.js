'use strict';
const BibleFetch=(()=>{
 const pending=new Map();
 function json(path){if(pending.has(path))return pending.get(path);const task=fetch(path,{cache:'no-store'}).then(r=>{if(!r.ok)throw Error(String(r.status));return r.json()}).finally(()=>pending.delete(path));pending.set(path,task);return task;}
 function safe(url){try{return typeof url==='string'&&new URL(url).protocol==='https:'}catch{return false}}
 return {json,safe};
})();
