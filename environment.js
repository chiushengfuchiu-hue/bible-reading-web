'use strict';
const BibleEnv=(()=>{
 const test=['localhost','127.0.0.1'].includes(location.hostname)||location.pathname.startsWith('/bible-reading-web-test/');
 const key='bible-test-date';
 function simulated(){try{return test?sessionStorage.getItem(key):null}catch{return null}}
 function today(){return simulated()||new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())}
 function setup(){if(!test)return;const b=document.getElementById('testBanner');if(!b)return;b.hidden=false;document.getElementById('simDate').value=today();document.getElementById('simApply').onclick=()=>{const v=document.getElementById('simDate').value;if(!v)return;sessionStorage.setItem(key,v);location.href=location.pathname};document.getElementById('simReset').onclick=()=>{sessionStorage.removeItem(key);location.href=location.pathname}}
 return {test,today,setup};
})();
