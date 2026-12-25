'use strict';
const $=s=>document.querySelector(s),app=$('#app'),nav=$('nav'),demo=location.search==='?demo=1';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
const fmt=v=>v==null?'—':Number(v).toLocaleString('ko-KR',{maximumFractionDigits:4});
const value=v=>'<b class="'+(v>0?'pos':v<0?'neg':'')+'">'+(v>0?'+':'')+fmt(v)+'</b>';
const pct=(a,b)=>b?(100*a/b).toFixed(1)+'%':'—';
const time=t=>t?new Date(t*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}):'—';
const btn=(id,label,cls='',dis=false)=>`<button class="${cls}" data-act="${esc(id)}" ${dis?'disabled':''}>${label}</button>`;
const card=s=>'<section>'+s+'</section>';
const grid=items=>'<div class="grid">'+items.map(([k,v])=>'<div><small>'+k+'</small><b>'+v+'</b></div>').join('')+'</div>';
const paths=['M3 10L12 3L21 10V21H15V14H9V21H3Z','M5 5V19M12 5V19M19 5V19M2 9H8M9 15H15M16 8H22','M4 20V11M12 20V4M20 20V8','M3 7H21M3 17H21M7 4V10M16 14V20'];
let tab=0,model={},auth,user,config,registration,code='',until=0,busy=false,serial=0,timer;
function toast(msg){clearTimeout(timer);$('#toast').textContent=msg;$('#toast').hidden=false;timer=setTimeout(()=>$('#toast').hidden=true,4500)}
let db;
const randomHex=n=>Array.from(crypto.getRandomValues(new Uint8Array(n)),x=>x.toString(16).padStart(2,'0')).join('');
const now=()=>Math.floor(Date.now()/1000);
async function api(op,body={}){
 const ref=db.doc('relay/main');
 if(op==='forget')return ref.delete();
 if(op==='code'){
  const code=randomHex(8).toUpperCase();
  await ref.set({code,created:firebase.firestore.FieldValue.serverTimestamp(),pc:'',session:'',state:'',cmd:'',ack:'',stamp:'0',sub:'',test:'',pub:''});
  return {code};
 }
 if(op==='state'){
  const d=(await ref.get({source:'server'})).data()||{};
  const c=d.cmd&&JSON.parse(d.cmd),ack=d.ack&&JSON.parse(d.ack),updated=Number(d.stamp||0);
  const active=c&&c.session===d.session,done=active&&ack?.id===c.id;
  const expired=active&&!done&&c.expires<=now();
  if(d.pc){code='';until=0}
  return {state:d.state?JSON.parse(d.state):null,updated,online:updated>0&&Math.abs(now()-updated)<45,session:d.session,pub:d.pub,
    pending:active&&!done&&!expired?c.action:null,ack:done?ack:expired?{time:c.expires,message:'요청 만료 · PC 확인 필요'}:null,
    subscribed:!!d.sub&&JSON.parse(d.sub).endpoint===localStorage.endpoint};
 }
 return db.runTransaction(async tx=>{
   const d=(await tx.get(ref)).data();
   if(!d?.pc)throw Error('먼저 PC를 연결하세요.');
   if(op==='unpush'){if(d.sub&&JSON.parse(d.sub).endpoint===localStorage.endpoint)tx.update(ref,{sub:'',test:''});return}
   if(!model.session||model.session!==d.session||Math.abs(now()-Number(d.stamp))>=45)throw Error('PC 수신 상태를 확인하세요.');
   if(op==='command'){
    const old=d.cmd&&JSON.parse(d.cmd);
    if(old&&old.session===d.session&&old.expires>now()&&(!d.ack||JSON.parse(d.ack).id!==old.id)&&!(['start','resume'].includes(old.action)&&['stop','stopAll'].includes(body.action)))throw Error('이전 요청이 처리 중입니다.');
    tx.update(ref,{cmd:JSON.stringify({...body,id:randomHex(16),expires:now()+50}),ack:''});return
   }
   if(op==='push')tx.update(ref,{sub:JSON.stringify(body),test:String(now())});
   if(op==='test')tx.update(ref,{test:String(now())});
 });
}
function render(){
 const m=model,s=m.state,bots=s?.bots||[],live=m.online&&!m.error,mode=({paper:'모의',live:'실거래',testnet:'테스트넷'})[s?.mode]||'';
 $('#status').textContent=demo?'미리보기 · 예시 데이터':mode+' · '+(live?'● PC 연결됨':s?'PC 응답 대기':'기기 설정');
 nav.hidden=false;nav.innerHTML=['홈','내 봇','거래 내역','설정'].map((label,i)=>btn('tab'+i,`<svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[i]}"/></svg>`+label,i===tab?'active':'')).join('');
 let h=m.error?'<div class="notice">'+esc(m.error)+'</div>':'';
 if(s)h+='<p>마지막 수신 '+time(m.updated)+' KST</p>';
 if(s&&!live)h+='<div class="notice">지난 기록입니다. 거래소에서 보유분과 주문을 확인하세요.</div>';
 if(m.pending||m.ack)h+='<div class="notice">'+(m.pending?'PC 처리 대기 중'+(m.pending==='start'?' · PC에서 승인하세요':''):time(m.ack.time)+' '+esc(m.ack.message))+'</div>';
 if(tab===3){
  h+=card('<h2>휴대폰 알림</h2><p>진입 · 종료 · 오류 · 정지 · 일일 결산<br>PC가 켜져 있고 인터넷에 연결된 동안 발송됩니다.</p>'+ (m.subscribed?btn('test','테스트 알림 보내기','primary')+btn('off','알림 끄기'):btn('push','이 기기에서 알림 받기','primary',!live))+'<p>한 대만 등록됩니다. 다른 휴대폰 등록 시 이전 알림이 해제됩니다.</p>');
  h+=card('<h2>PC 연결</h2><small>프로젝트 ID</small><br><code>'+esc(config?.projectId||'demo-project')+'</code><p>PC 설정 · 백업 → 휴대폰 연결에 프로젝트 ID와 아래 코드를 입력하세요. 코드를 새로 발급하면 이전 연결과 알림 등록은 해제됩니다.</p>'+(until>Date.now()?'<code>'+code+'</code><p>발급 후 5분 이내 한 번만 사용</p>':'')+btn('code','PC 연결 코드 발급'));
  h+=card('<h2>계정 관리</h2><p>'+esc(user?.email||'미리보기')+'</p>'+btn('logout','로그아웃')+btn('forget','서버 연결 및 거래 요약 삭제','stop')+'<p>연결 해제나 로그아웃으로 PC 봇이 중지되지는 않습니다.</p>');
 }else if(!s)h+=card('<h2>첫 PC 연결을 기다리고 있어요</h2><p>먼저 설정에서 연결 코드를 받으세요.</p>'+btn('tab3','기기 설정 열기','primary'));
 else if(tab===0){
  h+=`<section class="hero"><small>최근 계좌 잔고 · USDT</small><h1>${fmt(s.total)}</h1><div class="line"><div><small>봇 오늘 실현손익</small><br><strong>${value(s.today)}</strong></div><div><small>미실현손익</small><br><strong>${value(bots.reduce((a,b)=>a+b.pnl,0))}</strong></div></div></section>`;
  h+=card('<h2>거래 성과</h2>'+grid([['봇 누적 순손익',value(s.net)],['전체 승률 · '+fmt(s.count)+'건',pct(s.wins,s.count)],['봇 어제 순손익',value(s.yday)],['감시 중',bots.filter(b=>b.run).length+' / '+bots.length]])+(s.botCount!=null?'<div class="item">'+grid([['봇 승률 · '+s.botCount+'건',pct(s.botWins,s.botCount)],['수동·기타 · '+s.otherCount+'건',pct(s.otherWins,s.otherCount)]])+'</div><p>'+(s.closedError?'계좌 내역 확인 필요 · 이전 기록 표시':s.closedAt?'계좌 내역 '+time(s.closedAt)+' KST':'계좌 종료 내역 대기')+'</p><p>전체 승률은 봇과 수동·기타 합산입니다. 수동·기타에는 다른 앱의 거래도 포함될 수 있습니다.</p>':'')+'<p>한국 시간 기준 · 종료된 거래만 집계</p>');
  h+=card('<h2>내 봇</h2>'+bots.map(b=>`<div class="item"><div class="line"><b>${esc(b.name)}</b>${value(b.pnl)}</div><small>${esc(b.coin)} · ${b.run?'감시 중':'신규 진입 꺼짐'} · ${b.pos?b.pos>0?'롱':'숏':'보유 없음'}</small> <small class="warn">${esc(b.issue)}</small></div>`).join('')+btn('tab1','봇별 관리 열기'));
  h+=btn('stopAll','전체 신규 진입 중지','stop',!live||(!bots.some(b=>b.run)&&!['start','resume'].includes(m.pending))||m.pending&&!['start','resume'].includes(m.pending));
 }else if(tab===1){
  h+='<h2>내 봇</h2><p>'+(s.resume?'모바일 재개 허용됨 · 이전에 가동한 봇만 바로 재개할 수 있습니다.':'PC 1.5.0 이상에서 설정 · 백업 → 모바일 재개 허용을 켜세요.')+'</p><p>중지는 신규 진입만 차단합니다. 기존 주문과 포지션은 거래소에서 확인하세요.</p>';
  h+=bots.map(b=>card(`<h3>${esc(b.name)} · ${esc(b.coin)}</h3><p>${esc(b.tf)} · ${fmt(b.lev)}배 · RSI ${fmt(b.rsi)} · ${b.run?'감시 중':'정지'}</p><p class="warn">${esc(b.issue)}</p>`+grid([['오늘 순손익',value(b.today)],['누적 순손익',value(b.net)],['승률 · '+fmt(b.count)+'건',pct(b.wins,b.count)],['기준액 대비 누적',pct(b.net,b.cap)]])+ (b.pos?`<div class="item">${b.pos>0?'롱':'숏'} ${fmt(b.quantity)} · 미실현 ${value(b.pnl)}<br><small>진입가 ${fmt(b.entry)} · 표시가 ${fmt(b.mark)}</small></div>`:'')+btn((b.run?'stop:':s.resume&&b.canResume?'resume:':'start:')+b.id,b.run?'신규 진입 중지':s.resume&&b.canResume?'모바일에서 재개':'시작 요청 · PC 승인 필요',b.run?'stop':'',!live||m.pending&&!(['start','resume'].includes(m.pending)&&b.run)))).join('')||card('PC에서 봇을 추가하세요.');
 }else h+=card('<h2>최근 종료 거래</h2><p>최대 12건 · USDT</p>'+(s.history.map(r=>`<div class="item"><div class="line"><b>${esc(r.coin)} ${r.side>0?'롱':'숏'} · ${esc(r.why)}</b>${value(r.net)}</div><small>${esc(r.name)} · 수수료 ${fmt(r.fee)}<br>${time(r.end)} KST</small></div>`).join('')||'종료된 거래가 없습니다.'));
 app.innerHTML=h;
}
async function refresh(){
 if(!user||demo)return;
 const n=++serial;
 try{const m=await api('state');if(n!==serial)return;model=m}
 catch(e){if(n!==serial)return;model.error=e.code==="permission-denied"?"소유자 Google 계정과 서버 권한을 확인하세요.":e.message;model.online=false}
 render();
}
document.addEventListener('click',async e=>{
 const a=e.target.closest('button')?.dataset.act;if(!a||busy)return;
 if(a.startsWith('tab')){tab=Number(a[3]);render();scrollTo(0,0);return}
 if(demo)return toast('미리보기에서는 실행되지 않습니다.');
 busy=true;
 try{
   if(a==='login')return await auth.signInWithPopup(new firebase.auth.GoogleAuthProvider().setCustomParameters({prompt:'select_account'}));
   if(a==='logout'||a==='off'||a==='forget'){
     if(a==='forget'&&!confirm('PC 연결과 서버의 거래 요약, 알림 등록을 삭제할까요? PC의 거래는 계속됩니다.'))return;
     if(a==='forget')await api(a);
     else if(model.subscribed||a==='off')await api('unpush');
     if(localStorage.endpoint)await (await registration).pushManager.getSubscription().then(x=>x?.unsubscribe()).catch(()=>{});
     localStorage.removeItem('endpoint');code='';until=0;
     if(a==='logout')return await auth.signOut();
   }else if(a==='push'){
     if(!('Notification'in window)||await Notification.requestPermission()!=='granted')throw Error('Chrome 사이트 설정에서 알림을 허용하세요.');
     const pm=(await registration).pushManager;
     const prev=await pm.getSubscription();if(prev)await prev.unsubscribe();
     const key=Uint8Array.from(atob(model.pub.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));
     const sub=await pm.subscribe({userVisibleOnly:true,applicationServerKey:key});
     if(!sub.endpoint.startsWith('https://fcm.googleapis.com/'))throw Error('갤럭시 Chrome에서 사용하세요.');
     localStorage.endpoint=sub.endpoint;
     await api('push',sub.toJSON());toast('PC에 테스트 알림을 요청했습니다.');
   }else if(a==='test'){await api('test');toast('PC에 테스트 알림을 요청했습니다.')}
   else if(a==='code'){if(!confirm('새 연결 코드를 발급할까요? 기존 기기와 알림 연결이 해제됩니다.'))return;code=(await api('code')).code.match(/.{4}/g).join('-');until=Date.now()+300000}
   else{
     const [action,bot='*']=a.split(':');
     const request={action,bot,session:model.session};
     if(action==='resume'){
       const b=model.state?.bots.find(x=>x.id===bot),mode=model.state?.mode;
       if(!model.online||!model.state?.resume||!b?.canResume||b.run)throw Error('PC 상태 또는 재개 권한을 확인하세요.');
       Object.assign(request,{mode,coin:b.coin,cap:b.cap,lev:b.lev});
       const message=[({live:'실거래',paper:'모의매매',testnet:'테스트넷'})[mode]+' · '+b.name,b.coin+' '+b.tf+' · '+b.lev+'배 · 기준액 '+b.cap+' USDT','PC 승인 없이 재개하며 신호에 따라 주문합니다.'].join('\n');
       if(mode==='live'){if(prompt(message+'\n실제 자금으로 거래합니다. LIVE를 입력하세요.')!=='LIVE')return}
       else if(!confirm(message))return;
     }else if(!confirm(action==='start'?'PC에 시작 승인 요청을 보낼까요?':'신규 진입을 중지할까요? 보유 포지션은 청산되지 않습니다.'))return;
     await api('command',request);toast('요청 접수 · PC 확인 대기');
   }
   await refresh();
 }catch(e){toast(e.message)}finally{busy=false}
});
async function boot(){
 if(demo){
   model={online:true,updated:Date.now()/1000,state:{total:246.92,today:2.81,net:16.52,yday:-.8,count:25,wins:16,bots:[{name:'RSI 반등',coin:'BTC',run:true,tf:'3m',lev:5,rsi:34.5,today:2,net:10,count:15,wins:9,cap:50,pos:1,entry:48250,mark:48385,quantity:.004,pnl:.54},{name:'이더리움',coin:'ETH',tf:'5m',lev:5,rsi:56.7,net:6.52,today:.81,count:10,wins:7,cap:100,pnl:0}],history:[{name:'RSI 반등',coin:'BTC',side:1,end:Date.now()/1000,net:2,fee:.12,why:'익절'}]}};
   return render();
 }
 config=await (await fetch('/__/firebase/init.json')).json();
 for(const lib of ['app','auth','firestore'])await new Promise((resolve,reject)=>{const el=document.createElement('script');el.src='https://www.gstatic.com/firebasejs/11.10.0/firebase-'+lib+'-compat.js';el.onload=resolve;el.onerror=reject;document.head.append(el)});
 firebase.initializeApp(config);auth=firebase.auth();db=firebase.firestore();
 registration=navigator.serviceWorker.register('/sw.js').then(()=>navigator.serviceWorker.ready);
 auth.onAuthStateChanged(u=>{
   serial++;user=u;model={};tab=0;
   if(user)refresh();
   else{nav.hidden=true;$('#status').textContent='개인 전용';app.innerHTML=card('<h2>내 봇을 한눈에</h2><p>등록된 Google 계정으로 로그인하세요.</p>'+btn('login','Google로 로그인','primary'))}
 });
 setInterval(()=>{if(!document.hidden&&!busy)refresh()},15000);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
}
boot().catch(()=>app.innerHTML=card('Firebase 설정과 인터넷 연결을 확인하세요.'));
