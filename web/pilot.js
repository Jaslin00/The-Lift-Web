let placeDirectory=[], pilotAlerts=[], inspectedDriver=null, selectedDriver="", earningPeriod="all";
const istStamp=value=>new Date(value).toLocaleString("en-IN",{timeZone:"Asia/Kolkata",day:"numeric",month:"short",year:"numeric",hour:"numeric",minute:"2-digit",hour12:true});

function directionsLink(from,to){
 const query=new URLSearchParams({api:"1",origin:from+", Kerala, India",destination:to+", Kerala, India",travelmode:"driving"});
 return `<a target="_blank" rel="noopener noreferrer" href="https://www.google.com/maps/dir/?${esc(query.toString())}">Open in Google Maps ↗</a>`;
}

function placeOptions(value){
 const q=value.trim().toLowerCase();
 const rows=q?placeDirectory.filter(p=>p.toLowerCase().includes(q)):s.stops;
 const matches=[...rows].sort((a,b)=>Number(b.toLowerCase().startsWith(q))-Number(a.toLowerCase().startsWith(q)));
 return matches.slice(0,35).map(p=>`<option value="${esc(p)}">${s.stops.includes(p)?"Pilot route":""}</option>`).join("");
}
function resolvePlace(text){
 const key=text.trim().toLowerCase();
 const exact=placeDirectory.find(p=>p.toLowerCase()===key);
 if(exact)return exact;
 const town=placeDirectory.find(p=>p.toLowerCase()===key+", "+key);
 if(town)return town;
 const names=placeDirectory.filter(p=>p.split(",")[0].toLowerCase()===key);
 return names.length===1?names[0]:null;
}
function updatePlannerInfo(form){
 const from=resolvePlace(form.elements.origin.value),to=resolvePlace(form.elements.destination.value);
 const mapped=from&&to&&s.stops.includes(from)&&s.stops.includes(to);
 const visual=document.querySelector(".hero .diagram");
 if(visual)visual.hidden=!mapped;
 if(mapped && visual){
  const c=visual.querySelector("canvas");Object.assign(c.dataset,{from,to,legFrom:from,legTo:to});
  c.setAttribute("aria-label","Route from "+from+" to "+to);drawRoute(c);
 }
 const message=from&&to&&!mapped?"Outside the pilot corridor. You can save this post. Automatic matching covers seven corridor stops.":"";
 $("placeHelp").innerHTML=esc(message);
 const start=readClock(form.querySelector('[data-clock="early"]'));
 const end=readClock(form.querySelector('[data-clock="late"]'));
 const windowText=start&&end&&!start.startsWith("T")&&!end.startsWith("T")?when(start)+" – "+when(end)+" IST":"";
 const immediate=form.querySelector('[data-args="now"]')?.classList.contains("on");
 $("modeHelp").textContent=driver()
  ? (form.elements.leg_type.value==="return"?"Carry a passenger on the way back after dropping off your original passenger. ":"Carry a passenger on the way to your next booking. ")+
    "Leave "+(from||"your starting point")+" between "+windowText+". Passengers farther along your route can board later."
  : (immediate?"Ready now starts a 30-minute pickup window. ":"Schedule a pickup by choosing when you will be ready and how long you can wait. ")+windowText;
 const clock=form.querySelector('[data-clock="deadline"]');
 if(clock&&!clock.disabled){
  const value=readClock(clock),buffer=form.elements.buffer.value;
  const deadline=new Date(value+"+05:30").getTime();
  $("arriveBy").textContent=Number.isFinite(deadline)&&buffer!==""?
   "Reach "+(to||"your next pickup")+" by "+istStamp(deadline-Number(buffer)*60000)+" IST.":"";
 }
}
function notificationPage(){
 const rows=pilotAlerts.map(n=>{
  const isSignup=n.event==="registered",d=n.details;
  const cancelled=n.event==="cancelled";
  const heading=n.event==="matched"?"New route match":cancelled?"Booking cancelled":isSignup?"New driver registration":n.event==="approved"?"Your driver account is approved":"Driver approval paused";
  const message=n.event==="matched"?`<p>${route(d)} · ${when(d.pickup)} IST</p><small>Availability can change until confirmation.</small>${action("View matches","nav","home")}`:cancelled?`<p>${esc(n.name)} cancelled trip #${esc(d.trip)} · ${esc(d.origin)} → ${esc(d.destination)}.</p>${action("View my posts","nav","posts")}`:isSignup?`<p>${esc(n.name)} · @${esc(n.subject)}</p><p>${esc(d.plate)} · ${esc(d.phone)} · ${esc(d.email)}</p>${d.remarks?`<p>${esc(d.remarks)}</p>`:""}`:n.event==="approved"?"<p>You can publish a vacancy once your profile is complete.</p>":"<p>New vacancies require admin approval.</p>";
  return `<article><small>${n.seen?"Read":"Unread"} · ${istStamp(n.created)} IST</small><h3>${heading}</h3>${message}<div class="actions">${isSignup?action("View driver","driverDetails",n.subject):""}${!n.seen?action("Mark as read","readAlert",n.id):""}</div></article>`;
 });
 return title("Notifications")+ '<div class="cards">'+(rows.join("")||empty("No notifications yet."))+"</div>";
}
function driverRecord(){
 const p=inspectedDriver;
 return title("Driver details")+action("All drivers","nav","drivers")+`<article class="spaced">${p.photo?`<img class="portrait" src="data:image/jpeg;base64,${p.photo}" alt="Driver profile">`:""}<h3>${esc(p.name)} · @${esc(p.id)}</h3><p>${p.complete?"Profile complete":"Profile pending"} · ${p.approved?"Approved":"Approval required"}</p><p>${esc(p.phone)} · ${esc(p.email)} · ${esc(p.town)}</p>${taxiDetails(p)}${action(p.approved?"Pause approval":"Approve driver","approval",p.id+"/"+!p.approved)}</article>`;
}
function postPage(history){
 const labels={revised:"Replaced by edit",withdrawn:"Withdrawn",open:"Open",confirmed:"Booked",started:"Ongoing",completed:"Completed",expired:"Expired without a booking"};
 const posts=[...s.mine].reverse().filter(p=>Boolean(p.archived)===history);
 return title(history?"Post history":"My posts")+ '<div class="cards">'+(posts.map(p=>{
  const booking=p.trip_id?s.offers.find(o=>o.id===p.trip_id):null;
  return `<article><small>Post #${p.id} · ${labels[p.activity]}</small><h3>${route(p)}</h3><p>${when(p.early)} – ${when(p.late)} IST</p>${p.activity==="open"?`<div class="actions">${action("View matches","filter",p.id,"primary")}${action("Edit post","editPost",p.id)}${action("Withdraw","withdrawPost",p.id,"withdraw")}</div>`:""}${booking?.status==="confirmed"?action("Cancel booking","cancelBooking",booking.id,"withdraw"):""}${booking?`<details><summary>Trip #${booking.id} details</summary>${trip(booking)}</details>`:""}</article>`;
 }).join("")||empty(history?"No archived posts yet.":"No active posts."))+"</div>";
}
function earningsPage(){
 const today=new Date(Date.parse(s.server_time)+330*60000).toISOString().slice(0,10);
 const week=new Date(today+"T00:00:00Z");week.setUTCDate(week.getUTCDate()-(week.getUTCDay()+6)%7);
 const weekStart=week.toISOString().slice(0,10);
 const entries=s.offers.filter(o=>{
  if(o.status!=="completed")return false;
  const date=o.completed_at?new Date(Date.parse(o.completed_at)+330*60000).toISOString().slice(0,10):"";
  return earningPeriod==="all"||(earningPeriod==="today"?date===today:date>=weekStart&&date<=today);
 }).sort((a,b)=>(b.completed_at||"").localeCompare(a.completed_at||""));
 const isDriver=driver();
 let earned=0,received=0;
 const cards=entries.map(o=>{
  const total=o.payout+(o.tip||0),paid=o.collections.reduce((a,r)=>a+r.amount,0);
  earned+=total;received+=paid;
  return `<article><small>Trip #${o.id} · ${o.completed_at?istStamp(o.completed_at)+" IST":"Completion date unavailable"}</small><h3>${route(o)}</h3><p>${isDriver?"Client · "+esc(o.passenger):"Driver · "+esc(o.driver)}</p><p>Base ${money(o.minimum)} + supplement ${money(o.fare-o.minimum)} + tip ${money(o.tip||0)} = <b>${money(total)}</b></p>
  ${o.collections.map(r=>`<small>${money(r.amount)} received by ${esc(r.method)} · ${istStamp(r.stamped)} IST</small><br>`).join("")}
  <div class="balance"><span>Recorded received <b>${money(paid)}</b></span><span>${paid===total?"Paid in full":"Outstanding balance"} <b>${money(total-paid)}</b></span></div>
  ${isDriver&&paid<total?`<form class="collection" data-collection="${o.id}" data-total="${total}" data-received="${paid}"><label>Amount received (₹)<input type="number" name="amount" min="1" max="${total-paid}" step="1" value="${total-paid}" required></label><label>Payment method<select name="method"><option>Cash</option><option>UPI</option></select></label><button>Record payment</button></form>`:""}</article>`;
 });
 const filters=[["today","Today"],["week","This week"],["all","All time"]].map(([k,v])=>action(v,"period",k,k===earningPeriod?"on":"")).join("");
 return title(isDriver?"Driver earnings":"Payment history",isDriver?"Record cash and UPI collected from passengers.":"Your receipts show direct payments recorded by your driver.")+`<div class="tabs">${filters}</div><dl class="taxi-id"><div><dt>${isDriver?"Earned":"Trip totals"}</dt><dd>${money(earned)}</dd></div><div><dt>Received</dt><dd>${money(received)}</dd></div><div><dt>Outstanding</dt><dd>${money(earned-received)}</dd></div></dl><div class="cards">${cards.join("")||empty("No completed trips in this period.")}</div>`;
}
