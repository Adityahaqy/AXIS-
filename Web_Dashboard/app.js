/* Plant Disease Monitor — app.js
   Urutan: klien MQTT mini → modal detail → data & status robot → koneksi MQTT → lintasan (canvas) */
/* ══ KLIEN MQTT-over-WebSocket MINI (tanpa internet / tanpa CDN) ══
   Mendukung MQTT 3.1.1: CONNECT, SUBSCRIBE, terima PUBLISH (QoS 0/1),
   PING, dan auto-reconnect. Antarmuka dibuat mirip mqtt.js:
   mqtt.connect(url) → .on('connect'|'reconnect'|'close'|'error'|'message') , .subscribe(topics, cb) */
(function(){
  const enc=new TextEncoder(), dec=new TextDecoder();
  const str=s=>{const b=enc.encode(s);return [b.length>>8,b.length&255,...b];};
  function remLen(n){const o=[];do{let d=n%128;n=Math.floor(n/128);if(n>0)d|=128;o.push(d);}while(n>0);return o;}
  function pkt(first,body){return new Uint8Array([first,...remLen(body.length),...body]);}

  function connect(url){
    const h={connect:[],reconnect:[],close:[],error:[],message:[]};
    const emit=(e,...a)=>h[e].forEach(f=>{try{f(...a);}catch(x){console.error(x);}});
    let ws=null,buf=new Uint8Array(0),ping=null,timer=null,pid=1,topics=[],subCb=null,closed=false;
    const api={
      on(e,f){h[e].push(f);return api;},
      subscribe(t,cb){
        topics=Array.isArray(t)?t:[t];subCb=cb||null;
        if(ws&&ws.readyState===1)sendSub();
      },
      publish(topic,message){
        if(!ws||ws.readyState!==1)throw new Error('MQTT belum terhubung');
        const payload=enc.encode(String(message));
        send(pkt(0x30,[...str(topic),...payload])); // QoS 0
      },
      end(){closed=true;clearTimeout(timer);if(ws)ws.close();}
    };
    function send(u8){if(ws&&ws.readyState===1)ws.send(u8);}
    function sendSub(){
      const id=pid++;const body=[id>>8,id&255];
      topics.forEach(t=>body.push(...str(t),1));   // QoS 1
      send(pkt(0x82,body));
    }
    function open(){
      buf=new Uint8Array(0);
      try{ws=new WebSocket(url,'mqtt');}catch(e){emit('error',e);schedule();return;}
      ws.binaryType='arraybuffer';
      ws.onopen=()=>{
        const cid='dash-'+Math.random().toString(16).slice(2,10);
        // protokol "MQTT" v4, clean session, keepalive 30 dtk
        send(pkt(0x10,[...str('MQTT'),4,0x02,0,30,...str(cid)]));
      };
      ws.onmessage=ev=>{
        const d=new Uint8Array(ev.data),n=new Uint8Array(buf.length+d.length);
        n.set(buf);n.set(d,buf.length);buf=n;parse();
      };
      ws.onerror=e=>emit('error',e);
      ws.onclose=()=>{
        clearInterval(ping);emit('close');
        if(!closed)schedule();
      };
    }
    function schedule(){emit('reconnect');clearTimeout(timer);timer=setTimeout(open,2000);}
    function parse(){
      while(buf.length>=2){
        let mul=1,len=0,i=1,b;
        do{
          if(i>=buf.length)return;         // header belum lengkap
          b=buf[i++];len+=(b&127)*mul;mul*=128;
        }while(b&128);
        if(buf.length<i+len)return;         // body belum lengkap
        const first=buf[0],body=buf.slice(i,i+len);
        buf=buf.slice(i+len);
        const type=first>>4;
        if(type===2){                        // CONNACK
          if(body[1]===0){
            clearInterval(ping);ping=setInterval(()=>send(new Uint8Array([0xC0,0])),15000);
            emit('connect');
            if(topics.length)sendSub();
          }else emit('error',new Error('CONNACK ditolak, kode '+body[1]));
        }else if(type===3){                  // PUBLISH
          const qos=(first>>1)&3,tl=(body[0]<<8)|body[1];
          const topic=dec.decode(body.slice(2,2+tl));
          let p=2+tl,id=0;
          if(qos>0){id=(body[p]<<8)|body[p+1];p+=2;}
          const raw=body.slice(p);
          if(qos===1)send(new Uint8Array([0x40,2,id>>8,id&255]));   // PUBACK
          emit('message',topic,{length:raw.length,toString:()=>dec.decode(raw)});
        }else if(type===9){                  // SUBACK
          if(subCb){const f=subCb;subCb=null;f(null);}
        }
      }
    }
    open();
    return api;
  }
  window.mqtt={connect};
})();

/* ── DETAIL MODAL ── */
const diseaseInfo={
  "Early Blight":"Bercak coklat dengan cincin konsentris (target spot), biasanya muncul di daun tua lebih dulu. Disebabkan jamur Alternaria solani.",
  "Tomato Healthy":"Daun tanaman tomat dalam kondisi sehat, berwarna hijau relatif merata, dan tidak menunjukkan gejala penyakit yang terdeteksi oleh model.",
  "Yellow Leaf Curl Virus":"Daun menguning, menggulung ke atas, dan pertumbuhan tanaman kerdil. Virus ditularkan oleh kutu kebul (whitefly) sehingga perlu pengendalian vektor."
};
function openDetail(kind){
  const ov=document.getElementById('detail-overlay');
  const icon=document.getElementById('detail-icon');
  const title=document.getElementById('detail-title');
  const sub=document.getElementById('detail-sub');
  const body=document.getElementById('detail-body');
  let html='';

  if(kind==='dist'){
    icon.textContent='📏';title.textContent='Jarak tanaman';sub.textContent='Posisi sensor relatif ke tanaman';
    const last=detLog.slice(0,10);
    const cur=last[0]?Math.round(last[0].distance_m):null;
    html+=`<div class="detail-big">${cur!==null?cur:'—'}<span class="mcard-unit"> cm</span></div>
      <div class="detail-desc">Jarak terakhir antara sensor robot dan tanaman saat pengambilan citra dilakukan.</div>`;
    if(last.length){
      const vals=last.map(d=>d.distance_m);
      const mn=Math.round(Math.min(...vals)),mx=Math.round(Math.max(...vals));
      const av=Math.round(vals.reduce((a,b)=>a+b,0)/vals.length);
      html+=`<div class="detail-stats">
        <div class="detail-stat"><div class="detail-stat-label">Min</div><div class="detail-stat-val">${mn}</div></div>
        <div class="detail-stat"><div class="detail-stat-label">Rata²</div><div class="detail-stat-val">${av}</div></div>
        <div class="detail-stat"><div class="detail-stat-label">Max</div><div class="detail-stat-val">${mx}</div></div>
      </div>
      <div class="detail-list-title">10 pembacaan terakhir</div>
      <div class="detail-list">`+last.map(d=>{
        const c=diseaseColor[d.disease]||'#888';
        const time=(d.timestamp||'').split(' ')[1]||d.timestamp;
        return `<div class="detail-row"><div class="detail-row-dot" style="background:${c};"></div>
          <div class="detail-row-main">${Math.round(d.distance_m)} cm</div>
          <div class="detail-row-meta">${time}</div></div>`;
      }).join('')+`</div>`;
    } else html+=`<div class="detail-empty">Belum ada data jarak masuk.</div>`;
  }

  else if(kind==='disease'){
    const cur=detLog[0];
    const dName=cur?cur.disease:null;
    icon.textContent='🦠';title.textContent='Penyakit terdeteksi';sub.textContent=dName||'Belum ada deteksi';
    if(dName){
      const c=diseaseColor[dName]||'#888';
      html+=`<div style="margin-bottom:10px;"><span class="badge ${bc(dName)}">${dName}</span></div>
        <div class="detail-desc">${diseaseInfo[dName]||'Tidak ada deskripsi tersedia.'}</div>`;
    } else {
      html+=`<div class="detail-empty">Belum ada penyakit yang terdeteksi.</div>`;
    }
    const counts={};
    detLog.forEach(d=>{counts[d.disease]=(counts[d.disease]||0)+1;});
    const entries=Object.entries(counts).sort((a,b)=>b[1]-a[1]);
    if(entries.length){
      const max=Math.max(...entries.map(e=>e[1]));
      html+=`<div class="detail-list-title" style="margin-top:6px;">Frekuensi jenis penyakit</div>`+
        entries.map(([name,n])=>{
          const c=diseaseColor[name]||'#888';
          return `<div class="detail-bar-row">
            <div class="detail-bar-name">${name}</div>
            <div class="detail-bar-track"><div class="detail-bar-fill" style="width:${(n/max*100)}%;background:${c};"></div></div>
            <div class="detail-bar-count">${n}</div>
          </div>`;
        }).join('');
    }
  }

  else if(kind==='conf'){
    icon.textContent='🎯';title.textContent='Confidence';sub.textContent='Tingkat keyakinan model deteksi';
    const cur=confHistory.length?Math.round(confHistory[confHistory.length-1]*100):null;
    html+=`<div class="detail-big">${cur!==null?cur:'—'}<span class="mcard-unit">%</span></div>
      <div class="detail-desc">Seberapa yakin model terhadap hasil klasifikasi penyakit pada deteksi terakhir.</div>`;
    if(confHistory.length){
      const mn=Math.round(Math.min(...confHistory)*100);
      const mx=Math.round(Math.max(...confHistory)*100);
      const av=Math.round(confHistory.reduce((a,b)=>a+b,0)/confHistory.length*100);
      html+=`<div class="detail-stats">
        <div class="detail-stat"><div class="detail-stat-label">Min</div><div class="detail-stat-val">${mn}%</div></div>
        <div class="detail-stat"><div class="detail-stat-label">Rata²</div><div class="detail-stat-val">${av}%</div></div>
        <div class="detail-stat"><div class="detail-stat-label">Max</div><div class="detail-stat-val">${mx}%</div></div>
      </div>
      <div class="detail-list-title">Riwayat confidence (terbaru dulu)</div>
      <div class="detail-list">`+detLog.slice(0,10).map(d=>{
        const c=diseaseColor[d.disease]||'#888';
        const conf=Math.round(d.confidence*100);
        return `<div class="detail-row"><div class="detail-row-dot" style="background:${c};"></div>
          <div class="detail-row-main">${d.disease}</div>
          <div class="detail-row-meta">${conf}%</div></div>`;
      }).join('')+`</div>`;
    } else html+=`<div class="detail-empty">Belum ada data confidence.</div>`;
  }

  else if(kind==='total'){
    icon.textContent='🔍';title.textContent='Total deteksi';sub.textContent=`${totalDet} deteksi tercatat`;
    html+=`<div class="detail-big">${totalDet}</div>
      <div class="detail-desc">Jumlah total deteksi yang sudah masuk sejak dashboard dibuka, dirinci per jenis penyakit.</div>`;
    const counts={};
    detLog.forEach(d=>{counts[d.disease]=(counts[d.disease]||0)+1;});
    const entries=Object.entries(counts).sort((a,b)=>b[1]-a[1]);
    if(entries.length){
      const max=Math.max(...entries.map(e=>e[1]));
      html+=entries.map(([name,n])=>{
        const c=diseaseColor[name]||'#888';
        return `<div class="detail-bar-row">
          <div class="detail-bar-name">${name}</div>
          <div class="detail-bar-track"><div class="detail-bar-fill" style="width:${(n/max*100)}%;background:${c};"></div></div>
          <div class="detail-bar-count">${n}</div>
        </div>`;
      }).join('');
    } else html+=`<div class="detail-empty">Belum ada data untuk dirinci.</div>`;
  }

  body.innerHTML=html;
  ov.classList.add('open');
}
function closeDetail(){
  document.getElementById('detail-overlay').classList.remove('open');
}
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeDetail();});

/* ── DATA ── */
const diseaseColor={"Early Blight":"#e0a83e","Tomato Healthy":"#4f8f7b","Yellow Leaf Curl Virus":"#c1452f"};
const diseaseBadge={"Early Blight":"b-amber","Tomato Healthy":"b-green","Yellow Leaf Curl Virus":"b-red"};
// Dashboard menampilkan seluruh tiga kelas model: Early Blight, Tomato Healthy, dan Yellow Leaf Curl Virus.
function isHealthy(name){return /healthy|sehat/i.test(String(name||""));}
let detLog=[],totalDet=0,confHistory=[];
let lastDist=null;   // jarak deteksi sebelumnya, untuk auto-deteksi misi baru

/* ══ STATUS ROBOT LIVE (heartbeat) ══
   Raspi mengirim "detak" ke topic plant/status tiap ±2 detik:
   {"state":"idle"|"running","distance_cm":..,"detections":..}
   Kalau tidak ada kabar > HEARTBEAT_TIMEOUT_MS → dashboard menandai robot terputus. */
const HEARTBEAT_TIMEOUT_MS=7000;
let robotState='wait', lastBeat=0, brokerOk=false, lostExplicit=false;

function setBanner(cls,text){
  const b=document.getElementById('robot-banner'),t=document.getElementById('robot-banner-text');
  if(!b||!t)return;
  b.className='robot-banner '+cls;
  t.textContent=text;
}
function toast(msg,kind){
  const w=document.getElementById('toast-wrap');if(!w)return;
  const t=document.createElement('div');
  t.className='toast t-'+(kind||'ok');t.textContent=msg;w.appendChild(t);
  setTimeout(()=>{t.classList.add('out');setTimeout(()=>t.remove(),450);},4500);
}
function handleStatus(d){
  const st=d&&d.state, prev=robotState;
  if(st==='offline'){
    robotState='lost';lostExplicit=true;
    if(missionDone){   // misi sudah selesai → robot berhenti itu normal
      setBanner('rb-done','✅ Misi selesai — robot sudah berhenti (offline)');
      return;
    }
    setBanner('rb-lost','🔴 Robot terputus dari broker (offline)');
    if(prev!=='lost')toast('🔴 Robot terputus','bad');
    return;
  }
  lastBeat=Date.now();lostExplicit=false;
  robotState=(st==='running')?'running':'idle';
  if(prev==='lost')toast('🟢 Robot tersambung kembali','ok');
  if(st==='running'){
    if(prev!=='running'&&prev!=='lost')toast('🤖 Robot mulai berjalan','ok');
    const dist=(d.distance_cm!=null)?Math.round(d.distance_cm)+' cm':'–';
    const n=(d.detections!=null)?d.detections:0;
    setBanner('rb-run','🤖 Robot berjalan — terhubung · jarak '+dist+' · '+n+' deteksi tercatat');
  }else{
    setBanner(missionDone?'rb-done':'rb-idle',
      missionDone?'✅ Misi selesai — robot terhubung':'🟢 Robot terhubung — siap, belum menjalankan misi');
  }
}
setInterval(()=>{
  if(!brokerOk)return;
  const sec=Math.round((Date.now()-lastBeat)/1000);
  if(robotState!=='lost'&&Date.now()-lastBeat>HEARTBEAT_TIMEOUT_MS){
    const was=robotState;
    robotState='lost';lostExplicit=false;
    if(!missionDone)toast(was==='running'?'⚠️ Sinyal robot hilang saat misi berjalan!':'⚠️ Robot tidak terhubung','bad');
  }
  if(robotState==='lost'&&!lostExplicit){
    if(missionDone)setBanner('rb-done','✅ Misi selesai — robot sudah berhenti');
    else setBanner('rb-lost','⚠️ Robot tidak terhubung — tidak ada kabar '+sec+' dtk terakhir');
  }
},1000);

/* ── AUTO UPDATE SAAT MISI SELESAI ──
   Setelah robot kirim "finish", hasil misi tetap tampil selama
   AUTO_RESET_SEC detik (biar sempat dibaca), lalu dashboard otomatis
   dikosongkan dan siap menerima data misi berikutnya.
   Isi 0 kalau mau langsung kosong begitu misi selesai. */
const AUTO_RESET_SEC=-1;   // -1 = data tetap tampil sampai misi berikutnya | 0 = langsung kosong | >0 = detik
let missionDone=false, resetTimer=null;
function clearResetTimer(){if(resetTimer){clearInterval(resetTimer);resetTimer=null;}}

/* ── RESET MISI ──
   Dipanggil saat robot mulai misi baru: semua data misi lama dihapus,
   dashboard kembali kosong lalu terisi data misi yang baru. */
function resetMission(){
  clearResetTimer();missionDone=false;
  totalDet=0;detLog=[];confHistory=[];lastDist=null;
  if(typeof trackDets!=='undefined')trackDets=[];
  if(typeof cancelAnimationFrame==='function'&&typeof raf!=='undefined')cancelAnimationFrame(raf);
  if(typeof playing!=='undefined')playing=false;
  if(typeof animIdx!=='undefined')animIdx=0;
   if(typeof animProgress!=='undefined')animProgress=0;
  const bp=document.getElementById('btn-play');if(bp)bp.innerHTML='▶️ Play';
  renderEmptyState();
  if(typeof redraw==='function')redraw();
  closeDetail();
  document.getElementById('live-text').textContent='Misi baru dimulai, menunggu data…';
}
/* Misi selesai: tandai selesai, lalu (opsional) reset otomatis setelah jeda */
function finishMission(msg){
  const lt=document.getElementById('live-text');
  clearResetTimer();
  missionDone=true;
  setBanner('rb-done','✅ '+(msg||'Misi selesai'));
  toast('✅ '+(msg||'Misi selesai'),'ok');
  if(AUTO_RESET_SEC<0){                 // data tetap tampil sampai misi berikutnya
    lt.textContent=msg||'Misi selesai (data tetap tampil)';
    return;
  }
  if(AUTO_RESET_SEC===0){
    resetMission();
    lt.textContent='Misi selesai, siap misi berikutnya…';
    return;
  }
  let left=AUTO_RESET_SEC;
  const tick=()=>{
    if(left<=0){
      resetMission();
      lt.textContent='Siap untuk misi berikutnya, menunggu data…';
      return;
    }
    lt.textContent='Misi selesai — data direset otomatis dalam '+left+' dtk';
    left--;
  };
  tick();
  resetTimer=setInterval(tick,1000);
}

/* Terima hasil SATU MISI penuh sekaligus (dikirim Raspi setelah robot selesai):
   {"event":"result","detections":[{distance_m,disease,confidence,timestamp},...]}
   Data misi lama dihapus, lalu semua deteksi misi baru dimasukkan berurutan. */
let inBatch=false;
function loadMissionResult(list){
  resetMission();
  inBatch=true;
  try{
    (Array.isArray(list)?list:[]).forEach(d=>processPayload(d));
  }finally{
    inBatch=false;
  }
  // robot sudah selesai → tandai posisi di garis finish
  if(typeof TOTAL!=='undefined'&&typeof animIdx!=='undefined'){animIdx=TOTAL-1;}
   if(typeof animProgress!=='undefined')animProgress=animIdx;
  if(typeof redraw==='function')redraw();
  finishMission('Misi selesai — '+totalDet+' penyakit terdeteksi');
}

/* Format hasil misi dari axis_mqtt.py:
   distance_m = METER (dashboard bekerja dalam cm → dikali 100),
   timestamp_s = detik sejak robot meninggalkan START → ditampilkan T+mm:ss */
function fmtT(sec){
  const v=Math.max(0,Number(sec)||0);
  return 'T+'+String(Math.floor(v/60)).padStart(2,'0')+':'+String(Math.floor(v%60)).padStart(2,'0');
}
let lastMissionSummary=null;
function handleMission(ev,data){
  if(ev==='mission_result'){
    lastMissionSummary=data;
    const dets=((data&&data.detections)||[]).map(d=>Object.assign({},d,{
      distance_m:(Number(d.distance_m)||0)*100,
      location_m:Number(d.distance_m)||0,
      timestamp:fmtT(d.timestamp_s)
    }));
    loadMissionResult(dets);
  }
  else if(ev==='result'){loadMissionResult(data&&data.detections);}
  else if(ev==='start'||ev==='reset'){
    resetMission();
    if(ev==='start'){
      robotState='running';lastBeat=Date.now();lostExplicit=false;
      setBanner('rb-run','🤖 Robot mulai berjalan — terhubung, menunggu kabar…');
      toast('🤖 Robot mulai berjalan','ok');
    }
  }
  else if(ev==='finish'||ev==='end'){finishMission();}
}
function bc(d){return diseaseBadge[d]||'b-amber';}

function processPayload(data){
  // Simpan setiap deteksi penyakit ke database SQLite di server lokal.
  saveHistory(data);
  // Deteksi masuk setelah misi ditandai selesai = misi baru → kosongkan dulu.
  if(missionDone&&!inBatch)resetMission();
  // Cadangan: kalau jarak tiba-tiba turun jauh (robot balik ke start = misi baru)
  // dan Raspi lupa kirim sinyal "start", dashboard tetap reset sendiri.
  const dNow=Number(data.distance_m);
  if(!inBatch&&lastDist!==null&&totalDet>0&&dNow<lastDist-100)resetMission();
  lastDist=dNow;
  totalDet++;
  detLog.unshift(data);
  if(detLog.length>30)detLog.pop();

  // Konversi jarak (cm) dari sensor jadi posisi animIdx di lintasan,
  // supaya titik/robot di canvas ikut bergerak sesuai data ASLI,
  // bukan cuma digerakkan tombol Play manual.
  if(typeof distanceToIdx==='function'){
    animIdx = distanceToIdx(data.distance_m);
     if(typeof animProgress!=='undefined')animProgress=animIdx;
  }
  if(typeof addTrackDet==='function')addTrackDet(data.disease);
  if(typeof redraw==='function')redraw();

  confHistory.push(data.confidence);
  if(confHistory.length>30)confHistory.shift();
  const conf=Math.round(data.confidence*100);
  const color=diseaseColor[data.disease]||'#4f9cf9';
  const maxC=Math.round(Math.max(...confHistory)*100);
  const avgC=Math.round(confHistory.reduce((a,b)=>a+b,0)/confHistory.length*100);
  document.getElementById('live-dot').classList.add('on');
  document.getElementById('live-text').textContent='Live';
  document.getElementById('m-dist').innerHTML=Math.round(data.distance_m)+'<span class="mcard-unit"> cm</span>';
  document.getElementById('m-disease').innerHTML=`<span class="badge ${bc(data.disease)}">${escapeHTML(data.disease)}</span>`;
  document.getElementById('m-conf').innerHTML=conf+'<span class="mcard-unit">%</span>';
  document.getElementById('m-total').textContent=totalDet;
  document.getElementById('last-ts').textContent=data.timestamp;
  document.getElementById('m-acc').style.background=color;
  document.getElementById('conf-name').textContent=data.disease;
  document.getElementById('conf-bar').style.width=conf+'%';
  document.getElementById('conf-bar').style.background=color;
  document.getElementById('conf-pct').textContent=conf+'%';
  document.getElementById('stat-max').textContent=maxC+'%';
  document.getElementById('stat-avg').textContent=avgC+'%';
  renderLog();
}

function renderLog(){
  const el=document.getElementById('log-list');
  el.innerHTML=detLog.slice(0,8).map(d=>{
    const conf=Math.round(d.confidence*100);
    const time=(d.timestamp||'').split(' ')[1]||d.timestamp;
    const c=diseaseColor[d.disease]||'#888';
    return `<div class="log-item">
      <div class="log-dot" style="background:${c};"></div>
      <div class="log-disease">${d.disease}</div>
      <div class="log-meta">${time}<br>${Math.round(d.distance_m)}cm · ${conf}%</div>
    </div>`;
  }).join('');
}

const diseases=["Early Blight","Tomato Healthy","Yellow Leaf Curl Virus"];

/* ── HISTORY DETEKSI (tersimpan di SQLite melalui API lokal) ── */
const HISTORY_API='/api/history';
let historyRows=[];
function escapeHTML(value){
  return String(value??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}
function formatHistoryDate(value){
  if(!value)return '—';
  const d=new Date(value);
  return Number.isNaN(d.getTime())?value:d.toLocaleString('id-ID',{dateStyle:'medium',timeStyle:'medium'});
}
function renderHistory(){
  const body=document.getElementById('history-body');
  const count=document.getElementById('history-count');
  if(!body)return;
  if(count)count.textContent=`${historyRows.length} data tersimpan`;
  if(!historyRows.length){
    body.innerHTML='<tr><td colspan="5" class="history-empty">Belum ada riwayat deteksi.</td></tr>';
    return;
  }
  body.innerHTML=historyRows.map((d,i)=>{
    const conf=Math.round(Number(d.confidence||0)*100);
    const color=diseaseColor[d.disease]||'#888';
    const distance=Number(d.distance_m);
    return `<tr>
      <td>${i+1}</td>
      <td>${escapeHTML(formatHistoryDate(d.created_at))}</td>
      <td><span class="history-dot" style="background:${color}"></span>${escapeHTML(d.disease)}</td>
      <td>${conf}%</td>
      <td>${Number.isFinite(distance)?distance.toFixed(2)+' m':'—'}</td>
    </tr>`;
  }).join('');
}
async function loadHistory(){
  try{
    const response=await fetch(HISTORY_API);
    if(!response.ok)throw new Error('HTTP '+response.status);
    const data=await response.json();
    historyRows=Array.isArray(data)?data:[];
    renderHistory();
  }catch(err){
    console.error('Gagal mengambil history SQLite:',err);
    const body=document.getElementById('history-body');
    if(body)body.innerHTML='<tr><td colspan="5" class="history-empty">Tidak dapat memuat database. Pastikan dashboard dijalankan melalui server Flask.</td></tr>';
  }
}
async function saveHistory(data){
  try{
    const response=await fetch(HISTORY_API,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      disease:data.disease,confidence:Number(data.confidence),distance_m:Number(data.location_m??(Number(data.distance_m)/100)),robot_timestamp:data.timestamp??null
    })});
    if(!response.ok)throw new Error('HTTP '+response.status);
    const saved=await response.json();
    historyRows.unshift(saved);
    historyRows.sort((a,b)=>new Date(b.created_at)-new Date(a.created_at)||Number(b.id)-Number(a.id));
    // Jangan pangkas riwayat di sisi browser; data lama tetap ditampilkan.
    renderHistory();
  }catch(err){
    console.error('Gagal menyimpan history ke SQLite:',err);
    toast('⚠️ Deteksi diterima, tetapi gagal disimpan ke database','bad');
  }
}
document.addEventListener('DOMContentLoaded',()=>{
  loadHistory();
  const refresh=document.getElementById('history-refresh');
  if(refresh)refresh.addEventListener('click',loadHistory);
});

/* ── STATE KOSONG (sebelum ada data asli dari MQTT) ── */
function renderEmptyState(){
  document.getElementById('m-dist').innerHTML='<span class="mcard-unit">–</span>';
  document.getElementById('m-disease').innerHTML='<span class="badge" style="background:var(--surface2);color:var(--txt2);">Menunggu data</span>';
  document.getElementById('m-conf').innerHTML='<span class="mcard-unit">–</span>';
  document.getElementById('m-total').textContent='0';
  document.getElementById('last-ts').textContent='–';
  document.getElementById('m-acc').style.background='var(--border2)';
  document.getElementById('conf-name').textContent='Belum ada deteksi';
  document.getElementById('conf-bar').style.width='0%';
  document.getElementById('stat-max').textContent='–';
  document.getElementById('stat-avg').textContent='–';
  document.getElementById('log-list').innerHTML=
    '<div class="empty-note">Menunggu data dari robot / broker MQTT…</div>';
}
renderEmptyState();

/* ══════════════════════════════════════════════════════════
   KONEKSI MQTT ASLI
   ══════════════════════════════════════════════════════════
   Testing cepat pakai broker publik HiveMQ (gratis, tanpa daftar).
   GANTI MQTT_TOPIC di bawah dengan ID unik kamu sendiri —
   ini broker publik, dipakai bareng banyak orang, jadi kalau
   topic-nya generik bisa "ketiban" data punya orang lain.
   ══════════════════════════════════════════════════════════ */
/* Alamat broker (WebSocket Mosquitto, port 9001) — 100% lokal.
   Urutan: ?broker=ws://IP:9001 di URL  →  hostname halaman (kalau dashboard
   dibuka dari http://IP-PI:PORT/)  →  raspberrypi.local (kalau file dibuka langsung).
   Catatan: pakai http:// (bukan https://), kalau tidak browser memblokir ws://. */
// >>> ISI SEKALI DI SINI: IP Raspberry Pi (contoh '192.168.1.20'). Kalau diisi, URL tidak perlu ?broker=...
// Kosongkan ('') kalau dashboard dibuka langsung dari Pi (pakai alamat halaman).
const MQTT_PI_HOST = 'raspberrypi.local';
const MQTT_HOST = MQTT_PI_HOST || ((location.protocol.startsWith('http') && location.hostname) ? location.hostname : 'raspberrypi.local');
const MQTT_BROKER = new URLSearchParams(location.search).get('broker') || ('ws://' + MQTT_HOST + ':9001');
const MQTT_TOPIC   = 'plant/diseases';
const MQTT_TOPIC_MISSION = 'plant/mission';   // start / hasil misi dari Raspi
const MQTT_TOPIC_STATUS  = 'plant/status';    // heartbeat live robot\n
const MQTT_TOPIC_CONTROL = 'plant/robot/control'; // perintah dari dashboard

if (typeof mqtt === 'undefined') {
  console.warn('Library MQTT.js gagal dimuat (cek koneksi internet / CDN).');
  document.getElementById('live-text').textContent = 'Library MQTT gagal dimuat';
} else {
  const startBtn=document.getElementById('robot-start');
  const stopBtn=document.getElementById('robot-stop');
  const connLabel=document.getElementById('control-connection');
  const controlNote=document.getElementById('robot-control-note');
  function updateControlAvailability(connected){
    startBtn.disabled=!connected;
    stopBtn.disabled=!connected;
    connLabel.textContent=connected?'Broker: terhubung':'Broker: tidak terhubung';
    connLabel.classList.toggle('connected',connected);
  }
  function sendRobotCommand(command){
    if(!brokerOk){toast('Broker MQTT belum terhubung','bad');return;}
    try{
      mqttClient.publish(MQTT_TOPIC_CONTROL,command);
      controlNote.textContent=command==='START'
        ? 'START terkirim. Raspberry Pi akan mengaktifkan kamera dan memulai misi saat siap…'
        : 'STOP terkirim. Robot menghentikan misi dan kembali menunggu START…';
      toast(command==='START'?'START terkirim — kamera akan aktif':'STOP terkirim — robot berhenti','ok');
    }catch(err){
      console.error('Gagal mengirim perintah robot:',err);
      toast('Gagal mengirim perintah: '+err.message,'bad');
    }
  }
  startBtn.addEventListener('click',()=>{
    if(robotState==='running'){toast('Robot sudah berjalan','bad');return;}
    if(!confirm('Jalankan robot Line Follower sekarang? Pastikan robot berada di lintasan yang aman.'))return;
    sendRobotCommand('START');
  });
  stopBtn.addEventListener('click',()=>sendRobotCommand('STOP'));

  updateControlAvailability(false);
  const mqttClient = mqtt.connect(MQTT_BROKER);

  mqttClient.on('connect', () => {
    brokerOk=true;robotState='wait';lastBeat=Date.now();lostExplicit=false;updateControlAvailability(true);
    setBanner('rb-idle','🔌 Terhubung ke broker — menunggu kabar dari robot…');
    document.getElementById('live-text').textContent = 'Terhubung, menunggu data…';
    mqttClient.subscribe([MQTT_TOPIC, MQTT_TOPIC_MISSION, MQTT_TOPIC_STATUS], (err) => {
      if (err) console.error('Gagal subscribe:', err);
    });
  });

  mqttClient.on('reconnect', () => {
    brokerOk=false;updateControlAvailability(false);setBanner('rb-lost','🔴 Dashboard tidak terhubung ke broker MQTT — menyambung ulang…');
    document.getElementById('live-dot').classList.remove('on');
    document.getElementById('live-text').textContent = 'Menyambung ulang…';
  });

  mqttClient.on('close', () => {
    brokerOk=false;updateControlAvailability(false);setBanner('rb-lost','🔴 Dashboard tidak terhubung ke broker MQTT (cek Raspi / Wi-Fi)');
    document.getElementById('live-dot').classList.remove('on');
    document.getElementById('live-text').textContent = 'Koneksi terputus';
  });

  mqttClient.on('error', (err) => {
    console.error('MQTT error:', err);
    document.getElementById('live-text').textContent = 'Error koneksi MQTT';
  });

  mqttClient.on('message', (topic, payload) => {
    // payload kosong = broker menghapus hasil misi lama (retained) → abaikan
    if (!payload || payload.length === 0) return;
    let data;
    try {
      data = JSON.parse(payload.toString());
    } catch (e) {
      console.error('Payload MQTT bukan JSON valid:', payload.toString(), e);
      return;
    }
    console.log('[MQTT]', topic, data);
    try {
      if (topic === MQTT_TOPIC_STATUS) { handleStatus(data); return; }
      if (topic === MQTT_TOPIC_MISSION) { handleMission(data.event, data); return; }
      // data WAJIB punya field: distance_m (number), disease (string),
      // confidence (number 0–1), timestamp (string)
      processPayload(data);
    } catch (e) {
      // error saat MEMPROSES data (bukan JSON rusak)
      console.error('Gagal memproses pesan dari topic', topic, e);
      toast('⚠️ Gagal memproses data dari robot (lihat Console F12)', 'bad');
    }
  });
}

/* ── CANVAS / TRACK ── */
// Lintasan: zigzag S-shape (seperti gambar referensi)
// 3 garis lurus horizontal + 2 tikungan setengah lingkaran
// Baris 1: kiri→kanan (atas), tikungan kanan, baris 2: kanan→kiri (tengah),
// tikungan kiri, baris 3: kiri→kanan (bawah)

const canvas = document.getElementById('track');
const ctx    = canvas.getContext('2d');

// Aset robot Line Follower yang ditampilkan pada animasi lintasan.
const lineFollowerImage = new Image();
lineFollowerImage.src = 'assets/line-follower-robot.png';
lineFollowerImage.onload = () => renderTrack();

// Virtual space — koordinat VISUAL proporsional
// Dari gambar: 2 lurus × 215cm + 2 tikungan setengah (masing2 215cm) = 860cm
// Panjang lurus = panjang busur tikungan → radius tikungan r = L/π
// Visual: lurus dan tikungan dibuat sama panjang (lihat VR di bawah)
const VL   = 650;        // panjang visual garis lurus (proporsional ke 215cm)
// Panjang BUSUR tikungan (setengah lingkaran = π·VR) dibuat SAMA dengan panjang garis lurus (VL)
// → VR = VL/π. Jadi 3 lurus + 2 tikungan = 5 segmen sama panjang, robot jalan dengan kecepatan visual konstan.
const LURUS_EXTRA = 1.00; // 1.00 = lurus sama dengan busur tikungan; 1.40 = lurus 40% lebih panjang, 0.9 = tikungan sedikit lebih panjang (naikkan lagi kalau masih kurang)
const VR   = VL / (Math.PI * LURUS_EXTRA);
const VPAD = 72;         // padding visual (diperbesar agar label tidak terpotong)

// Nilai cm ASLI
const CM_STRAIGHT = 215;   // satu lurus = 215 cm
const CM_TOTAL    = 860;   // total lintasan

// 3 jalur: y1 (atas), y2 (tengah), y3 (bawah)
// Jarak antar jalur = VR*2
const VY1 = VPAD;               // row 1
const VY2 = VPAD + VR*2;        // row 2
const VY3 = VPAD + VR*4;        // row 3

const VXL = VPAD + VR;          // x kiri garis lurus
const VXR = VPAD + VR + VL;     // x kanan garis lurus

const VW  = VL + VR*2 + VPAD*2;  // lebar: padding + radius + lurus + radius + padding
const VH  = VR*4 + VPAD*2;

// Titik center tikungan
const VC_R1 = {x: VXR, y: VY1 + VR}; // tikungan kanan: center di (VXR, VY1+VR)
const VC_L1 = {x: VXL, y: VY2 + VR}; // tikungan kiri: center di (VXL, VY2+VR)

function setupCanvas(){
  const wrap = document.getElementById('canvas-wrap');
  const cs = getComputedStyle(wrap);
  const W = wrap.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  const scale = W / VW;
  const H = VH * scale;
  canvas.width  = Math.round(W);
  canvas.height = Math.round(H);
  canvas.style.width  = W  + 'px';
  canvas.style.height = H  + 'px';
  return scale;
}

let SCALE = setupCanvas();

function buildPath(){
  const pts = [];
  const N = 60;
  // Row 1: kiri → kanan (y=VY1)
  for(let i=0;i<=N;i++){const t=i/N;pts.push({x:VXL+t*(VXR-VXL),y:VY1});}
  // Tikungan kanan: CW, center=(VXR+VR, VY1+VR)
  // mulai -90° (atas) → +90° (bawah), melingkar ke luar kanan
  for(let i=1;i<=N;i++){const a=-Math.PI/2+Math.PI*(i/N);pts.push({x:VC_R1.x+VR*Math.cos(a),y:VC_R1.y+VR*Math.sin(a)});}
  // Row 2: kanan → kiri (y=VY2)
  for(let i=1;i<=N;i++){const t=i/N;pts.push({x:VXR+t*(VXL-VXR),y:VY2});}
  // Tikungan kiri: CCW, center=(VXL, VY2+VR)
  // mulai -90° → (VXL, VY2) ✓, akhir +90° → (VXL, VY3) ✓, melingkar ke luar kiri
  for(let i=1;i<=N;i++){const a=-Math.PI/2-Math.PI*(i/N);pts.push({x:VC_L1.x+VR*Math.cos(a),y:VC_L1.y+VR*Math.sin(a)});}
  // Row 3: kiri → kanan (y=VY3)
  for(let i=1;i<=N;i++){const t=i/N;pts.push({x:VXL+t*(VXR-VXL),y:VY3});}
  return pts;
}

let PATH = buildPath();
const HALF = PATH.length;                                   // panjang satu arah (start → checkpoint)
const FORWARD_STEPS = HALF - 1;                              // jumlah langkah sampai checkpoint
let ROUND_PATH = PATH.concat(PATH.slice(0, -1).slice().reverse()); // pergi + pulang (retrace)
const TOTAL = ROUND_PATH.length;                             // total titik (start → checkpoint → start/finish)

// Titik deteksi di jalur ini SEKARANG diisi otomatis dari data asli yang masuk
// lewat processPayload() (lihat fungsi addTrackDet di bawah) — bukan contoh statis lagi.
let trackDets=[];

// Warna titik deteksi di jalur mengikuti diseaseColor yang sama dengan kartu di atas
const trackDetColor={"Early Blight":"#f5a623","Tomato Healthy":"#4f8f7b","Yellow Leaf Curl Virus":"#e05252"};

// Panggil ini tiap ada data MQTT asli masuk, supaya titik deteksinya
// otomatis ditempatkan di posisi robot sekarang di sepanjang jalur.
function addTrackDet(disease){
  trackDets.push({idx:animIdx, disease:disease, color:trackDetColor[disease]||"#dc9a4c"});
  redraw();
}

let animIdx=0,animProgress=0,playing=false,raf=null,lastTime=0;

// Kebalikan dari perhitungan di redraw(): ubah jarak tempuh (cm, 0–1720)
// jadi index posisi di ROUND_PATH, supaya titik robot bisa ditempatkan
// langsung sesuai data jarak dari sensor.
function distanceToIdx(distCm){
  const backSteps = (TOTAL-1) - FORWARD_STEPS;
  const totalCm   = CM_TOTAL*2;
  const d = Math.max(0, Math.min(distCm, totalCm)); // clamp 0..1720
  let idx;
  if(d<=CM_TOTAL){
    idx = Math.round((d/CM_TOTAL)*FORWARD_STEPS);
  } else {
    const backCm = d - CM_TOTAL;
    idx = FORWARD_STEPS + Math.round((backCm/CM_TOTAL)*backSteps);
  }
  return Math.max(0, Math.min(idx, TOTAL-1));
}

function scaledPts(){
  return ROUND_PATH.map(p=>({x:p.x*SCALE,y:p.y*SCALE}));
}

function drawZigzagPath(lineWidth, strokeStyle, dash){
  const rS  = VR*SCALE;
  const xL  = VXL*SCALE, xR = VXR*SCALE;
  const y1  = VY1*SCALE, y2 = VY2*SCALE, y3 = VY3*SCALE;
  const cR1x = VC_R1.x*SCALE, cR1y = VC_R1.y*SCALE;
  const cL1x = VC_L1.x*SCALE, cL1y = VC_L1.y*SCALE;

  ctx.save();
  ctx.strokeStyle = strokeStyle;
  ctx.lineWidth   = lineWidth;
  ctx.lineCap='round'; ctx.lineJoin='round';
  if(dash)ctx.setLineDash(dash);
  ctx.beginPath();
  // Row 1: kiri → kanan
  ctx.moveTo(xL, y1);
  ctx.lineTo(xR, y1);
  // Tikungan kanan CW: center=(xR+rS, y1+rS), dari -90°→+90°
  ctx.arc(cR1x, cR1y, rS, -Math.PI/2, Math.PI/2, false);
  // Row 2: kanan → kiri  (setelah arc posisi di (xR, y2))
  ctx.lineTo(xL, y2);
  // Tikungan kiri CCW: center=(xL, y2+rS), dari -90°→+90° CCW (true) → melingkar ke luar kiri
  ctx.arc(cL1x, cL1y, rS, -Math.PI/2, Math.PI/2, true);
  // Row 3: kiri → kanan (setelah arc posisi di (xL, y3))
  ctx.lineTo(xR, y3);
  ctx.stroke();
  ctx.restore();
}

function drawTrack(){
  // Bedengan tanah (soil bed) — shadow lembut di bawah jalur
  drawZigzagPath(30, 'rgba(0,0,0,0.18)');
  // Permukaan jalur — seperti tanah gembur
  drawZigzagPath(20, '#27452F');
  // Garis jalur — seperti jalan setapak kerikil/kapur kebun
  drawZigzagPath(3,  'rgba(238,243,233,0.5)', [1,7]);

  const xL = VXL*SCALE, y1 = VY1*SCALE, xR = VXR*SCALE, y3 = VY3*SCALE;

  // START tick
  ctx.save();
  ctx.strokeStyle='rgba(238,243,233,0.55)';
  ctx.lineWidth=3;
  ctx.beginPath();ctx.moveTo(xL-1,y1-12);ctx.lineTo(xL-1,y1+12);ctx.stroke();
  // END tick
  ctx.beginPath();ctx.moveTo(xR+1,y3-12);ctx.lineTo(xR+1,y3+12);ctx.stroke();
  ctx.restore();

  const fs = Math.max(9,11*SCALE);
  ctx.font=`500 ${fs}px 'Bricolage Grotesque',system-ui,sans-serif`;
  ctx.fillStyle='#A9C0A6';
  ctx.fillText('🏁 START / FINISH', xL-2, y1-12);
  ctx.fillText('🚩 CHECKPOINT',   xR-95, y3+18);
}

function drawDets(){
  if(!document.getElementById('show-detect').checked)return;
  const pts=scaledPts();
  trackDets.filter(d=>d.idx<=animIdx).forEach(d=>{
    if(d.idx>=pts.length)return;
    const p=pts[d.idx];
    ctx.beginPath();ctx.arc(p.x,p.y,13,0,Math.PI*2);
    ctx.fillStyle=d.color+'28';ctx.fill();
    ctx.beginPath();ctx.arc(p.x,p.y,7,0,Math.PI*2);
    ctx.fillStyle=d.color;ctx.fill();
    ctx.strokeStyle='rgba(15,17,23,0.7)';
    ctx.lineWidth=1.5;ctx.stroke();
  });
}

function drawRobot(){
  if(animIdx===0)return;
  const pts=scaledPts();
  if(animIdx>=pts.length)return;
  const p=pts[animIdx];
  const prev=pts[Math.max(0,animIdx-3)];
  const angle=Math.atan2(p.y-prev.y,p.x-prev.x);
  ctx.save();
  // pulse rings
  ctx.beginPath();ctx.arc(p.x,p.y,26,0,Math.PI*2);
  ctx.strokeStyle='rgba(220,154,76,0.25)';ctx.lineWidth=1.5;
  ctx.setLineDash([4,5]);ctx.stroke();ctx.setLineDash([]);
  ctx.beginPath();ctx.arc(p.x,p.y,18,0,Math.PI*2);
  ctx.strokeStyle='rgba(220,154,76,0.4)';ctx.lineWidth=1.5;ctx.stroke();
  // Gambar robot Line Follower dari aset PNG transparan.
  ctx.translate(p.x,p.y);ctx.rotate(angle);
  if(lineFollowerImage.complete && lineFollowerImage.naturalWidth){
    const robotSize=58;
    ctx.drawImage(lineFollowerImage,-robotSize/2,-robotSize/2,robotSize,robotSize);
  } else {
    ctx.font='22px "Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif';
    ctx.textAlign='center';ctx.textBaseline='middle';
    ctx.fillText('🤖',0,1);
  }
  // penanda arah gerak (panah kecil di depan)
  ctx.fillStyle='#dc9a4c';
  ctx.beginPath();ctx.moveTo(34,0);ctx.lineTo(27,-4);ctx.lineTo(27,4);ctx.closePath();ctx.fill();
  ctx.restore();
}

function drawProgressBar(){
  const prog=animIdx/(TOTAL-1);
  const BW=canvas.width-VPAD*2*SCALE;
  const BX=VPAD*SCALE, BY=canvas.height-8;
  ctx.fillStyle='rgba(238,243,233,0.08)';
  ctx.beginPath();if(ctx.roundRect)ctx.roundRect(BX,BY,BW,4,2);else ctx.rect(BX,BY,BW,4);ctx.fill();
  ctx.fillStyle='#dc9a4c';
  ctx.beginPath();if(ctx.roundRect)ctx.roundRect(BX,BY,BW*prog,4,2);else ctx.rect(BX,BY,BW*prog,4);ctx.fill();
}

function redraw(){
  ctx.clearRect(0,0,canvas.width,canvas.height);
  ctx.fillStyle='#0F2118';ctx.fillRect(0,0,canvas.width,canvas.height);
  drawTrack();drawDets();drawRobot();drawProgressBar();

  const totalCm = CM_TOTAL*2;
  const backSteps = (TOTAL-1) - FORWARD_STEPS;
  let distCm, phase;

  if(animIdx===0){
    distCm = 0; phase = 'Siap berangkat';
  } else if(animIdx<=FORWARD_STEPS){
    distCm = Math.round((animIdx/FORWARD_STEPS)*CM_TOTAL);
    phase  = '➡️ Menuju checkpoint';
  } else if(animIdx>=TOTAL-1){
    distCm = totalCm;
    phase  = '🏁 Selesai — kembali ke start (finish)';
  } else {
    const backIdx = animIdx - FORWARD_STEPS;
    distCm = CM_TOTAL + Math.round((backIdx/backSteps)*CM_TOTAL);
    phase  = '⬅️ Kembali ke start (finish)';
  }

  document.getElementById('robot-pos').textContent=(isNaN(distCm)?0:distCm)+' / '+totalCm+' cm';
  const phaseEl=document.getElementById('track-phase');
  if(phaseEl)phaseEl.textContent=phase;
}

function animate(ts){
  // Kecepatan 1x = 1 titik lintasan per frame; 5x = 5 titik per frame.
  // Dengan demikian pilihan 1x–5x tetap terasa berbeda dan tidak dibatasi
  // oleh interval waktu minimum requestAnimationFrame.
  const speed=parseFloat(document.getElementById('speed-slider').value)||1;
  const previousIndex=animIdx;
  animProgress=Math.min(animProgress+speed,TOTAL-1);
  animIdx=Math.floor(animProgress);

  if(animIdx!==previousIndex)redraw();

  if(animProgress>=TOTAL-1){
    animIdx=TOTAL-1;
    animProgress=TOTAL-1;
    redraw();
    playing=false;
    document.getElementById('btn-play').innerHTML='▶️ Play';
    return;
  }
  if(playing)raf=requestAnimationFrame(animate);
}
function togglePlay(){
  playing=!playing;
  document.getElementById('btn-play').innerHTML=playing
    ?'⏸️ Pause'
    :'▶️ Play';
  if(playing)raf=requestAnimationFrame(animate);else cancelAnimationFrame(raf);
}
function resetAnim(){
  playing=false;cancelAnimationFrame(raf);animIdx=0;animProgress=0;
  document.getElementById('btn-play').innerHTML='▶️ Play';
  redraw();
}
document.getElementById('speed-slider').addEventListener('input',function(){
  document.getElementById('speed-val').textContent=this.value+'x';
});

// Handle resize
let resizeTimer;
window.addEventListener('resize',()=>{
  clearTimeout(resizeTimer);
  resizeTimer=setTimeout(()=>{SCALE=setupCanvas();redraw();},150);
});

redraw();

/* ── PEMASANGAN EVENT (dulu atribut onclick/onchange di HTML) ── */
document.querySelectorAll('[data-detail]').forEach(el=>el.addEventListener('click',()=>openDetail(el.dataset.detail)));
document.getElementById('btn-play').addEventListener('click',togglePlay);
document.getElementById('btn-reset').addEventListener('click',resetAnim);
document.getElementById('show-detect').addEventListener('change',redraw);
document.getElementById('detail-close').addEventListener('click',closeDetail);
document.getElementById('detail-overlay').addEventListener('click',e=>{if(e.target===e.currentTarget)closeDetail();});

/* ── MAXIMIZE / MINIMIZE VISUALISASI LINTASAN ── */
const trackCard=document.querySelector('.track-card');
const trackToggle=document.getElementById('track-size-toggle');
function setTrackExpanded(expanded){
  trackCard.classList.toggle('track-expanded',expanded);
  trackToggle.textContent=expanded?'↙ Minimalkan':'⛶ Maksimalkan';
  trackToggle.setAttribute('aria-expanded',String(expanded));
  trackToggle.setAttribute('aria-label',expanded?'Minimalkan visualisasi lintasan':'Maksimalkan visualisasi lintasan');
  document.body.classList.toggle('track-lock-scroll',expanded);
  requestAnimationFrame(()=>{SCALE=setupCanvas();redraw();});
}
trackToggle.addEventListener('click',()=>setTrackExpanded(!trackCard.classList.contains('track-expanded')));
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&trackCard.classList.contains('track-expanded'))setTrackExpanded(false);
});
