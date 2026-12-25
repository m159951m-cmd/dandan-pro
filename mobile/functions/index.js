'use strict';
const {onRequest}=require('firebase-functions/v2/https');
const {onSchedule}=require('firebase-functions/v2/scheduler');
const {initializeApp}=require('firebase-admin/app');
const {getAuth}=require('firebase-admin/auth');
const {getFirestore}=require('firebase-admin/firestore');
const {getMessaging}=require('firebase-admin/messaging');
const {randomBytes,createHash}=require('node:crypto');
initializeApp();
const hex=n=>randomBytes(n).toString('hex');
const hash=s=>createHash('sha256').update(s).digest('hex');
const id=s=>typeof s==='string'&&/^[a-f0-9]{32}$/.test(s);
const requireOk=(ok,status=400)=>{if(!ok)throw Object.assign(Error('request'),{status})};
const current=()=>Math.floor(Date.now()/1000);
const fresh=(d,t)=>d.session&&t-d.updated<45;
const kst=t=>new Date((t+32400)*1000).toISOString().slice(0,10);
function reset(d){
 for(const k of ['pairHash','until','pc','state','session','updated','cmd','ack','ids','offline','day','mode'])delete d[k];
}
function transition(d,op,b,user,key,t,push){
 if(user){
   requireOk(!d.uid||d.uid===user,403); d.uid=user;
 }else requireOk(['pair','sync','clock'].includes(op),403);
 if(d.cmd&&(d.cmd.expires<=t||d.session!==d.cmd.session)){
   d.ack={message:'요청 만료 · PC 상태를 확인하세요',time:t};delete d.cmd;
 }
 switch(op){
 case 'code':{
   const code=hex(8).toUpperCase();d.pairHash=hash(code);d.until=t+300;return {code};
 }
 case 'pair':{
   requireOk(d.uid&&d.until>t&&typeof b.code==='string'&&hash(b.code)===d.pairHash,403);
   requireOk(['live','paper','testnet'].includes(b.mode));reset(d);
   const secret=hex(32); d.pc=hash(secret);d.mode=b.mode;return {key:secret};
 }
 case 'sync':{
   requireOk(key&&hash(key)===d.pc,403);
   requireOk(id(b.session)&&b.state?.mode===d.mode&&Array.isArray(b.state.bots)&&Array.isArray(b.state.history)&&Array.isArray(b.events));
   if(d.session!==b.session){delete d.cmd;delete d.ack}
   d.state=b.state; d.updated=t;d.session=b.session;
   if(d.offline)push.push('PC 동기화 재개');d.offline=false;
   if(d.cmd&&b.ack?.id===d.cmd.id){
     d.ack={message:String(b.ack.message).slice(0,45),time:t};delete d.cmd;push.push('원격 요청 결과 도착');
   }
   d.ids=d.ids||[];
   for(const e of b.events.slice(-24)){
     if(!id(e.id)||d.ids.includes(e.id)||!['진입','종료','정지','오류'].includes(e.kind))continue;
     d.ids.push(e.id);
     if(t-e.time<600)push.push((['BTC','ETH'].includes(e.coin)?e.coin+' ':'')+e.kind);
   }
   d.ids=d.ids.slice(-72);
   return {command:d.cmd||null};
 }
 case 'command':
   requireOk(fresh(d,t)&&b.session===d.session,409);
   requireOk(['start','stop','stopAll'].includes(b.action));
   requireOk(b.action==='stopAll'?b.bot==='*':d.state.bots.some(x=>x.id===b.bot&&x.run===(b.action==='stop')));
   requireOk(!d.cmd||(d.cmd.action==='start'&&b.action!=='start'),409);
   d.cmd={id:hex(16),action:b.action,bot:b.bot,session:d.session,expires:t+50}; delete d.ack;break;
 case 'state':return {state:d.state||null,updated:d.updated||0,session:d.session||null,online:!!fresh(d,t),pending:d.cmd?.action||null,ack:d.ack||null,subscribed:!!d.token&&hash(d.token)===b.tokenHash};
 case 'push':
   requireOk(typeof b.token==='string'&&b.token.length>40&&b.token.length<4096);d.token=b.token;push.push('알림 연결 테스트');break;
 case 'unpush':delete d.token;break;
 case 'test':requireOk(d.token,409);push.push('알림 연결 테스트');break;
 case 'forget':reset(d);delete d.token;break;
 case 'clock':
   if(!d.updated)return {};
   if(t-d.updated>=120&&!d.offline){d.offline=true;push.push('PC 응답 없음 · 거래소에서 주문과 포지션을 확인하세요')}
   if(fresh(d,t)&&d.state.day===kst(t)&&d.day!==d.state.day){
     if(d.day||t%86400>=54000&&t%86400<54600)push.push('어제의 손익을 확인하세요');
     d.day=d.state.day;
   }break;
 default:requireOk(false,404);
 }
 return {ok:true};
}
async function execute(op,b,user,key){
 const db=getFirestore(),ref=db.doc('private/owner');
 const result=await db.runTransaction(async tx=>{
   const d=(await tx.get(ref)).data()||{},before=JSON.stringify(d),push=[];
   const data=transition(d,op,b,user,key,current(),push);
   if(before!==JSON.stringify(d))tx.set(ref,d);
   return {data,push,token:d.token,mode:d.mode};
 });
 if(result.token&&result.push.length){
   const title='단단 PRO · '+({live:'실거래',paper:'모의',testnet:'테스트넷'}[result.mode]||'모바일');
   try{
     await getMessaging().send({token:result.token,data:{title,body:result.push.join(' · ').slice(0,160)},webpush:{headers:{Urgency:'high',TTL:'300'}}});
   }catch(e){
     if(['messaging/registration-token-not-registered','messaging/invalid-registration-token'].includes(e.code))
       await db.runTransaction(async tx=>{const d=(await tx.get(ref)).data();if(d?.token===result.token){delete d.token;tx.set(ref,d)}});
     if(['push','test'].includes(op))requireOk(false,502);
     console.warn('FCM delivery error',e.code||'unknown');
   }
 }
 return result.data;
}
exports.dandanApi=onRequest({maxInstances:3,invoker:'public'},async(req,res)=>{
 res.set('Cache-Control','private, no-store');
 try{
   requireOk(req.method==='POST'&&req.is('application/json')&&req.rawBody.length<300000&&req.body&&typeof req.body==='object');
   const op=req.path.split('/').pop(),key=(req.get('authorization')||'').replace(/^Bearer /,'');
   requireOk(op!=='clock',404);
   let user=null;
   if(!['pair','sync'].includes(op)){
     const token=await getAuth().verifyIdToken(key,true).catch(()=>null);
     requireOk(token?.email_verified&&token.firebase.sign_in_provider==='google.com'&&token.email?.toLowerCase()===process.env.OWNER_EMAIL?.toLowerCase(),403);
     user=token.uid;
   }
   res.json(await execute(op,req.body,user,key));
 }catch(e){res.status([400,403,404,409,502].includes(e.status)?e.status:500).json({error:true})}
});
exports.dandanMonitor=onSchedule({schedule:'every 2 minutes',timeZone:'Asia/Seoul',maxInstances:1},async()=>{await execute('clock',{},null,'')});
Object.defineProperty(exports,'transition',{value:transition});
