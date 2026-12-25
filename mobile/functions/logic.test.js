const {transition:f}=require('./index'),test=require('node:test'),a=require('node:assert/strict');
const session='a'.repeat(32),bot='b'.repeat(12);
function pair(){
 const d={},code=f(d,'code',{},'uid','',100,[]).code;
 const {key}=f(d,'pair',{mode:'paper',code},null,'',101,[]);
 return {d,key,code,b:{state:{day:'2026-12-25',mode:'paper',bots:[{id:bot,run:true}],history:[]},session,events:[]}};
}
test('owner and pairing',()=>{
 const {d,code,b}=pair();
 a.throws(()=>f(d,'code',{},'other','',110,[]));
 a.throws(()=>f(d,'pair',{code,mode:'live'},null,'',110,[]));
 a.throws(()=>f(d,'sync',b,null,'wrong',110,[]));
 const c=f(d,'code',{},'uid','',111,[]).code;
 a.throws(()=>f(d,'pair',{code:c,mode:'live'},null,'',411,[]));
});
test('command, duplicate, ack, expiry, session change',()=>{
 const {d,key,b}=pair(),sync=t=>f(d,'sync',b,null,key,t,[]).command,stop=t=>f(d,'command',{session,bot,action:'stop'},'uid','',t,[]);
 sync(105);stop(106);a.throws(()=>stop(107));const c=sync(108);a.equal(c.action,'stop');
 b.ack={id:c.id,message:'done'};a.equal(sync(110),null);a.equal(d.ack.message,'done');
 stop(111);a.equal(sync(162),null);stop(163);b.session='c'.repeat(32);a.equal(sync(164),null);
 a.throws(()=>stop(165));b.session=session;sync(170);a.throws(()=>stop(230));
});
test('push dedup, heartbeat and revoke',()=>{
 const {d,key,b}=pair(),push=[];
 b.events=[{kind:'진입',coin:'BTC',id:session,time:110}];
 for(const t of [110,111])f(d,'sync',b,null,key,t,push);
 for(const t of [240,360])f(d,'clock',{},null,'',t,push);
 a.equal(push.length,2);
 f(d,'forget',{},'uid','',370,[]);a.throws(()=>f(d,'sync',b,null,key,380,[]));a.deepEqual(d,{uid:'uid'});
});
