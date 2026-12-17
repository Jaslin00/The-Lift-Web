const $=id=>document.getElementById(id);
const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const money=n=>"₹"+Number(n).toLocaleString("en-IN");
const when=v=>new Date(v.replace(" ","T")+("+05:30")).toLocaleString("en-IN",{timeZone:"Asia/Kolkata",day:"numeric",month:"short",hour12:true,hour:"numeric",minute:"2-digit"});
const localTime=ms=>new Date(ms+330*60000).toISOString().slice(0,16);
let s,tab="home",focusPost=null,busy=false;
const driver=()=>s.role==="driver", admin=()=>s.role==="admin";
const action=(text,key,args="",style="")=>`<button type="button" data-act="${key}" data-args="${esc(args)}" class="${style}">${esc(text)}</button>`;
const route=x=>esc(x.origin)+" → "+esc(x.destination);
const empty=msg=>'<div class="empty">'+esc(msg)+'</div>';
function notify(msg="") {$("notice").className=msg?"notice":"";$("notice").textContent=msg;}
async function api(path,method="GET",data){
 const res=await fetch("/api/"+path,{method,headers:{"Content-Type":"application/json","X-FairTaxi-Portal":portal,...(s?{"X-FairTaxi-Account":s.person}:{})},body:data?JSON.stringify(data):undefined});
 const result=await res.json();
 if(!res.ok){const error=new Error(typeof result.detail==="string"?result.detail:result.detail?.[0]?.msg||"Please check the details and try again.");error.status=res.status;throw error;}
 return result;
}
async function load(){
 try {await loadPage();} catch(error){
  error.retryLoad=true;
  throw error;
 }
}
async function loadPage(){
 s=await api("state");
 if(tab==="home"&&s.profile_status==="required")tab="profile";
 if(admin() && (tab==="clients"||tab==="drivers"))registry=await api("operations/accounts/"+(tab==="clients"?"client":"driver"));
 if(admin() && (tab==="home"||tab==="trips") && tripFilter==="suggested")suggestions=await api("operations/matches");
 if(tab==="home"&&!admin()&&!placeDirectory.length)placeDirectory=await api("places");
 if(tab==="alerts")pilotAlerts=await api("alerts");
 if(tab==="driverRecord"&&admin())inspectedDriver=await api("operations/driver/"+encodeURIComponent(selectedDriver));
 if(!admin() && (!profile || tab==="profile"))profile=await api("profile");
 render();
}
function diagram(from,to,legFrom=from,legTo=to){
 return `<div class="diagram"><canvas role="img" aria-label="Planned route from ${esc(legFrom)} to ${esc(legTo)}. Selected segment from ${esc(from)} to ${esc(to)}." data-from="${esc(from)}" data-to="${esc(to)}" data-leg-from="${esc(legFrom)}" data-leg-to="${esc(legTo)}"></canvas><div class="legend"><span>Planned route</span><span>Selected segment</span></div><small>Corridor schematic · illustrative distances</small></div>`;
}
function draw(){document.querySelectorAll("canvas").forEach(drawRoute);}
function title(text,sub=""){return `<div class="sectionhead row"><div><h2>${text}</h2>${sub?`<p>${sub}</p>`:""}</div></div>`;}
function field(name,label,type,value,attrs=""){
 if(type==="datetime-local")return datetimeControl(name,label,value,attrs.includes("disabled"));
 return `<label>${label}<input name="${name}" type="${type}" value="${esc(value)}" ${attrs}></label>`;
}
function selectPlace(name,label,value){
 return `<label>${label}<input name="${name}" list="${name}Places" required autocomplete="off" placeholder="Type a Kerala place or PIN" value="${esc(value)}"><datalist id="${name}Places">${placeOptions("")}</datalist></label>`;
}
let editingPost=null;
function planner(){
 const d=driver(), day=s.day;
 return `<form class="box" id="planner"><div class="row"><h2>${tab==="edit"?"Edit post #"+editingPost.id:d?"Publish an empty leg":"Plan your pickup"}</h2><div class="tabs" aria-label="Journey options">${action(d?"Returning after a drop-off":"Schedule","mode",d?"return":"schedule","on")}${action(d?"On my way to a booked pickup":"Ready now","mode",d?"outbound":"now")}</div></div>
 <p id="modeHelp" class="mode-help"></p><div class="fields">${selectPlace("origin","Pickup point","Kochi Airport")}${selectPlace("destination","Destination",d?"Nilambur":"Thrissur")}${field("early",d?"Earliest departure · IST":"Ready from · IST","datetime-local",day+"T14:00","required")}${field("late",d?"Latest departure · IST":"Latest pickup · IST","datetime-local",day+"T14:30","required")}</div>
 <p id="placeHelp" class="muted"></p>
 <details id="capacity"><summary>${d?"Capacity and detour limits":"Passengers and bags"}</summary><div class="fields spaced">${field("seats",d?"Seats available":"Passengers","number",d?4:2,'min="1" max="8" required')}${field("bags",d?"Bag capacity":"Bags","number",2,'min="0" max="10" required')}${d?field("detour","Maximum detour (minutes)","number",20,'min="0" max="180" required'):""}</div></details>
 ${d?`<input type="hidden" name="leg_type" value="return"><div class="fields two" id="deadline" hidden>${field("deadline","Next booked pickup · IST","datetime-local","","disabled")}${field("buffer","Arrive early by (minutes)","number",15,'min="0" max="180" disabled')}<output id="arriveBy"></output></div>`:""}
 <div><button class="primary" type="submit">${tab==="edit"?"Save changes":d?"Publish leg & find passengers":"Post request & find taxis"} →</button> ${tab==="edit"?action("Discard changes","nav","posts"):""}</div></form>`;
}
function comparison(fare,reference){
 if(!reference)return "";
 const diff=reference-fare;
 if(!diff)return "Same as the sample regular fare";
 return money(Math.abs(diff))+" ("+Number((100*Math.abs(diff)/reference).toFixed(1))+"%) "+(diff>0?"below":"above")+" the sample regular fare";
}
function cutoff(q){
 return q.latest_pickup?`<p class="cutoff">Board by <b>${when(q.latest_pickup)} IST</b> · Estimated${driver()&&q.wait_minutes?" · "+q.wait_minutes+" min waiting":""}</p>`:"";
}
function meetingCard(m){
 return `<article class="spaced"><small>Optional pickup change · Demo stop</small><h3>${route(m)}</h3>
 <p>Meet in ${esc(m.origin)} instead of ${esc(m.previous)} to fit the driver's detour limit. Arrange your own transfer and confirm the exact meeting point after booking.</p>
 <p>Pickup ${when(m.pickup)} IST · Base ${money(m.fare)} before any supplement</p>${cutoff(m)}
 ${action("Use "+m.origin+" pickup","meet",m.rider+","+m.leg,"secondary")}</article>`;
}
function matchCard(m){
 const pending=s.offers.some(o=>o.leg===m.leg&&o.rider===m.rider&&o.status==="pending"),d=driver();
 return `<article class="ticket"><div class="ticketBody"><small>${d?"Passenger":"Driver"} · ${esc(m.name)}</small>${d?"":reviewSummary(m.ratings)}<h3>${route(m)}</h3><div class="facts"><span>${when(m.pickup)} IST</span><span>${d?m.seats:m.capacity} ${d?"passengers":"seats"}</span><span>${d?m.bags:m.bag_capacity} bags</span></div>
 ${cutoff(m)}${d?"":taxiDetails(m.taxi)}
 ${d?`<p>Extra driving <b>${m.extra_minutes} min · ${m.extra_km} km</b></p>`:`<p><b>${comparison(m.fare,m.reference)}</b></p>`}
 ${m.margin!=null?`<p class="muted">Driver arrives ${when(m.arrival)} IST · ${m.margin} min before the next pickup.</p>`:""}
 <details class="spaced"><summary>Compare routes</summary>${diagram(m.origin,m.destination,m.planned_from,m.planned_to)}<small>Driver travels from ${esc(m.planned_from)} to ${esc(m.planned_to)}. This pickup adds ${m.extra_minutes} min and ${m.extra_km} km.</small></details></div>
 <div class="stub"><small>${d?"You receive":"Passenger total"}</small><strong class="price">${money(d?m.payout:m.fare)}</strong><small>${d?"Pilot commission ₹0":"Regular "+money(m.reference)}</small><small>After agreement, you and the other traveller can see each other’s phone number.</small>${pending?action("View offer","trips","","secondary"):d?fareEditor(m,false):action("Request taxi","offer",m.leg+","+m.rider,"primary")}</div></article>`;
}
function results(){
 const own=driver()?"leg":"rider";
 const list=s.matches.filter(m=>!focusPost||m[own]===focusPost).sort((a,b)=>driver()?a.extra_minutes-b.extra_minutes:a.fare-b.fare);
 const meeting=(s.meetings||[]).find(m=>!focusPost||m.rider===focusPost);
 const later=s.alternatives.filter(m=>!focusPost||m.rider===focusPost).sort((a,b)=>a.pickup.localeCompare(b.pickup))[0];
 return `<section id="results">${title(driver()?"Passengers on your route":"Available taxis",focusPost?"For post #"+focusPost:"Across your published journeys")}${focusPost?action("Show all my matches","all"):""}<div class="cards spaced">${list.map(matchCard).join("")||empty("No journeys fit these stops, times and capacity yet.")}</div>${!list.length&&meeting?meetingCard(meeting):""}${!list.length&&later?`<article class="spaced"><h3>A later taxi fits</h3><p>${route(later)} · Pickup ${when(later.pickup)} IST · ${esc(later.name)}</p>${reviewSummary(later.ratings)}${taxiDetails(later.taxi)}${action("Extend my pickup window","extend",later.rider+","+later.leg,"primary")}</article>`:""}</section>`;
}
function home(){
 const active=s.offers.find(o=>["confirmed","started"].includes(o.status));
 const activeCard=active?`<section class="active row"><div><b>${route(active)}</b> · ${active.status==="started"?"On the road":"Awaiting pickup"}<br><small>Pickup ${when(active.pickup)} IST · ${money(active.fare)}</small></div>${action("Open my trip","trips")}</section>`:"";
 if(driver()&&!s.approved){
  return activeCard+`<section class="box"><h2>Driver approval required</h2><p>Your account needs admin approval before you can publish a trip or match with clients.</p><div class="actions">${action("Check approval status","refreshApproval","","primary")}${action("View profile","nav","profile")}</div></section>`;
 }
 return `${activeCard}
 <section class="hero"><div class="heroText"><h1>${driver()?"Where is your taxi already going?":"Where do you need to go?"}</h1><p>${driver()?"Find passengers on your way home or before your next booked pickup.":"Book a private taxi already travelling your way."}</p></div>${diagram("Kochi Airport",driver()?"Nilambur":"Thrissur","Kochi Airport","Nilambur")}</section>${planner()}${results()}`;
}
function trip(o){
 const d=driver(),own=o.proposer===s.person,signals=o.signals||{};
 const progression=["pending","confirmed","started","completed"];
 const index=progression.indexOf(o.status),actions=[];
 if(!admin()){
  if(o.status==="pending"&&!own)actions.push(action("Agree to "+money(o.fare),"accept",o.id+","+o.revision,"primary"),action("Decline","decline",o.id+","+o.revision));
  if(o.status==="confirmed"){
   if(!d&&!signals.bags)actions.push(action("Waiting for bags","bags",o.id));
   if(!d&&!signals.walking)actions.push(action("Walking to pickup","walking",o.id));
   const mark=d?"arrived":"ready";
   if(!signals[mark])actions.push(action(d?"I’ve arrived":"I’m ready",mark,o.id,"primary"));
   if(d)actions.push(action("Start trip","start",o.id,"secondary"));
  }
  if(o.status==="started"&&d)actions.push(action("Complete trip","complete",o.id,"primary"));
  if(o.status==="confirmed")actions.push(action("Cancel booking","cancelBooking",o.id,"withdraw"));
  if(o.status==="pending"&&own)actions.push(action("Cancel offer","cancel",o.id+","+o.revision));
 }
 const pending=o.status==="pending";
 const recipientName=o.awaiting_role==="driver"?o.driver:o.passenger;
 const nextStep=pending?(admin()||own?`Waiting for ${esc(recipientName)} (${o.awaiting_role}) to review the fare.`:"Review the fare and accept or decline this offer."):"";
 return `<article><div class="row"><small>${pending?"Offer":"Trip"} #${o.id} · Driver: ${esc(o.driver)} · Client: ${esc(o.passenger)}</small><span class="tag">${esc(admin()&&o.status==="started"?"ONGOING":o.status.toUpperCase())}</span></div><h3>${route(o)}</h3><div class="facts"><span>Pickup ${when(o.pickup)} IST</span><span>Base ${money(o.minimum)} + supplement ${money(o.fare-o.minimum)} = <b>${money(o.fare)}</b></span></div>
 ${pending||o.status==="confirmed"?cutoff(o)+"<p>"+comparison(o.fare,o.reference)+"</p>":""}
 ${o.status==="pending"&&d?`<details><summary>Edit fare before agreement</summary>${fareEditor(o,true)}</details>`:""}
 ${!admin()?taxiDetails(o.taxi):""}
 ${nextStep?`<p>${nextStep}</p>`:""}
 ${pending&&!admin()?"<small>Confirming shares your phone number with the other traveller during the trip.</small>":""}
 ${"contact_phone" in o?`<p>${o.contact_phone?`<a href="tel:${esc(o.contact_phone)}">Call ${d?"client":"driver"} · ${esc(o.contact_phone)}</a>`:"The other traveller has no saved phone number."}</p>`:""}
 ${!admin()&&["confirmed","started"].includes(o.status)?directionsLink(o.origin,o.destination):""}
 ${admin()?staffTripDetails(o):""}
 ${index>=0?`<ol class="steps">${["Offer sent","Confirmed","On the road","Completed"].map((v,i)=>`<li class="${i<=index?"done":""}">${v}</li>`).join("")}</ol>`:""}
 ${o.status==="pending"?`<small>Offer expires ${esc(new Date(o.expires).toLocaleString("en-IN",{day:"numeric",month:"short",timeZone:"Asia/Kolkata",hour12:true,hour:"numeric",minute:"2-digit"}))} IST</small>`:""}
 ${signals.bags?"<p>Passenger is waiting for bags</p>":signals.walking?"<p>Passenger is walking to pickup</p>":""}
 ${signals.ready?"<p>✓ Passenger ready at pickup</p>":""}${signals.arrived?"<p>✓ Driver at pickup point</p>":""}
 ${o.status==="completed"?`<p>Trip receipt · Agreed fare <b>${money(o.fare)}</b> · Tip <b>${money(o.tip||0)}</b> · Total <b>${money(o.fare+(o.tip||0))}</b></p>`:""}${o.status==="completed"&&s.role==="client"&&o.tip===null?`<form class="tipform" data-tip="${o.id}"><label>Optional tip for ${esc(o.driver)} (₹)<input type="number" name="amount" min="1" max="99999999" step="1" placeholder="Whole rupees" required></label><small>Records a tip on the receipt. Pay the driver directly.</small><button>Record tip</button></form>`:""}${tripReview(o)}<div class="actions">${actions.join("")}</div></article>`;
}
function render(){
 $("otherPortal").innerHTML=admin()?"":`<a href="/${driver()?"client":"driver"}" target="_blank" rel="noopener">Open ${driver()?"client":"driver"} portal in a new tab ↗</a>`;
 const firstName=s.name.trim().split(/\s+/)[0];
 $("accountMenu").innerHTML=admin()?`<span>${esc(s.name)} · ${roleNames[s.role]}</span>${action("Sign out","logout")}`:`<button class="profile-link" data-act="nav" data-args="profile" aria-label="My profile, ${esc(s.name)}"><span class="avatar">${profile?.photo?`<img src="data:image/jpeg;base64,${profile.photo}" alt="">`:esc(firstName.charAt(0).toUpperCase())}</span><span>${esc(firstName)}</span></button>`;
 const nav=admin()?{home:"Trip monitor",clients:"Clients",drivers:"Drivers"}:{home:driver()?"My route":"Find a ride",trips:"My trips",posts:"My posts"};
 if(!admin())nav.history="History";
 if(driver())nav.earnings="Earnings";
 if(s.role==="client")nav.payments="Payments";
 nav.alerts=s.unread?"Notifications ("+s.unread+")":"Notifications";
 $("nav").innerHTML=Object.entries(nav).map(([k,v])=>action(v,"nav",k,k===tab?"on":"")).join("");
 if(tab==="alerts")$("page").innerHTML=notificationPage();
 else if(tab==="driverRecord"&&admin())$("page").innerHTML=driverRecord();
 else if((tab==="earnings"&&driver())||(tab==="payments"&&s.role==="client"))$("page").innerHTML=earningsPage();
 else if(admin())$("page").innerHTML=tab==="clients"||tab==="drivers"?accountDirectory():tripBoard();
 else if(tab==="profile"&&!admin())$("page").innerHTML=profilePage();
 else if(tab==="trips")$("page").innerHTML=title("Trip activity")+ '<div class="cards">'+(s.offers.map(trip).join("")||empty("Offers and confirmed journeys will appear here."))+"</div>";
 else if(tab==="edit")$("page").innerHTML=planner();
 else if(tab==="posts"||tab==="history")$("page").innerHTML=postPage(tab==="history");
 else $("page").innerHTML=home();
 if($("planner")?.elements)updatePlannerInfo($("planner"));
 draw();
}
function setMode(mode){
 const form=$("planner");
 form.querySelectorAll('[data-act="mode"]').forEach(b=>b.classList.toggle("on",b.dataset.args===mode));
 if(driver()){
  form.elements.leg_type.value=mode;
  const outbound=mode==="outbound";
  $("deadline").hidden=!outbound;
  form.querySelector('[data-clock="deadline"]').disabled=!outbound;
  form.elements.buffer.disabled=!outbound;
  updatePlannerInfo(form);
 }else{
  writeClock("early",mode==="now"?localTime(Date.now()):s.day+"T14:00");
  writeClock("late",mode==="now"?localTime(Date.now()+30*60000):s.day+"T14:30");
 }
 updatePlannerInfo(form);
}
async function perform(work){
 if(busy)return;
 busy=true;notify();$("page").ariaBusy="true";
 try {await work();} catch(error){if(error.status===401&&s)loginPage(loginRole);notify(error.message);if(error.retryLoad&&error.status!==401)$("notice").insertAdjacentHTML("beforeend"," "+action("Retry","reloadPage"));}
 finally {busy=false;$("page").ariaBusy="false";}
}
document.addEventListener("click",ev=>{
 const b=ev.target.closest("[data-act]");if(!b)return;
 const k=b.dataset.act,v=b.dataset.args;
 perform(async()=>{
  if(k==="reloadPage"){await load();return;}
  if(k==="dismissCancel"){$("cancelDialog").close();return;}
  if(k==="cancelBooking"){
   const o=s.offers.find(o=>o.id===Number(v));
   $("cancelForm").reset();$("cancelForm").dataset.offer=v;
   $("cancelRoute").textContent=o.origin+" → "+o.destination+" · "+money(o.fare);
   $("cancelDialog").showModal();return;
  }
  if(k==="driverDetails"){selectedDriver=v;tab="driverRecord";await load();return;}
  if(k==="readAlert"){await api("alerts/"+v+"/read","PUT");await load();return;}
  if(k==="period"){earningPeriod=v;render();return;}
  if(k==="editPost"){
   if(!placeDirectory.length)placeDirectory=await api("places");
   editingPost=s.mine.find(p=>p.id===Number(v));tab="edit";render();
   const form=$("planner");
   for(const key of ["origin","destination","seats","bags","detour","buffer"])if(form.elements[key])form.elements[key].value=editingPost[key];
   for(const key of ["early","late","deadline"])if(editingPost[key])writeClock(key,editingPost[key]);
   if(driver())setMode(editingPost.leg_type);
   updatePlannerInfo(form);window.scrollTo(0,0);return;
  }
  if(k==="withdrawPost"){
   if(!window.confirm("Withdraw this post and close its pending offers? You can still see it in History."))return;
   await api("posts/"+v,"DELETE");await load();notify("Post withdrawn.");return;
  }
  if(k==="tripGroup"||k==="refreshOps"){if(k==="tripGroup")tripFilter=v;await load();return;}
  if(k==="refreshApproval"){await load();return;}
  if(k==="signup"){signingUp=!signingUp;loginPage(loginRole);return;}
  if(k==="logout"){const r=s.role;await api("auth/logout","POST");signingUp=false;loginPage(r);return;}
  if(k==="mode"){setMode(v);return;}
  if(k==="filter"||k==="all"){focusPost=k==="filter"?Number(v):null;tab="home";await load();$("results")?.scrollIntoView();return;}
  if(k==="nav"||k==="trips"){if(v==="profile"&&tab==="profile")return;if(v==="home")focusPost=null;tab=k==="trips"?"trips":v;await load();window.scrollTo(0,0);return;}
  if(k==="offer"){const [leg,rider]=v.split(",").map(Number);await api("offers","POST",{leg,rider});tab="trips";}
  else if(k==="meet"){
   if(!window.confirm("Replace this request and close its pending offers? You must reach the new stop yourself. No ride is booked yet."))return;
   const [r,l]=v.split(",");
   focusPost=(await api("requests/"+r+"/meet/"+l,"POST")).id;
  }
  else if(k==="extend"){const [r,l]=v.split(",");await api("requests/"+r+"/extend/"+l,"POST");focusPost=Number(r);}
  else if(k==="accept"){const [id,rev]=v.split(",");await api("offers/"+id+"/accept?revision="+rev,"POST");}
  else if(k==="approval"){const [id,yes]=v.split("/");await api("drivers/"+id+"/approval/"+yes,"POST");}
  else if(k==="decline"||k==="cancel"){
   const [id,rev]=v.split(",");
   await api("offers/"+id+"/"+k+"?expected_status=pending&revision="+rev,"POST");
  }else await api("offers/"+v+"/"+k,"POST");
  await load();if(k==="extend"||k==="meet")$("results")?.scrollIntoView();
 });
});
document.addEventListener("submit",ev=>{
 ev.preventDefault();
 const form=ev.target,data=Object.fromEntries(new FormData(form));
 if(form.id==="cancelForm"){
  perform(async()=>{await api("offers/"+form.dataset.offer+"/cancel?expected_status=confirmed&post_action="+data.choice,"POST");await load();notify("Booking cancelled. The other traveller has been notified.");}).finally(()=>$("cancelDialog").close());return;
 }
 if(form.dataset.collection){
  perform(async()=>{await api("offers/"+form.dataset.collection+"/collection","PUT",{total:Number(form.dataset.total),method:data.method,received:Number(form.dataset.received),amount:Number(data.amount)});await load();notify("Payment recorded.");});return;
 }
 if(form.id==="login"){
  perform(async()=>{data.role=loginRole;if(signingUp)await api("auth/register","POST",data);await api(portal==="admin"?"auth/staff-login":"auth/login","POST",{role:portal,username:data.username,password:data.password});signingUp=false;await load();});return;
 }
 if(form.id==="profileForm"){
  perform(async()=>{const file=form.elements.photoFile.files[0];delete data.photoFile;
   if(file)data.photo=await readPhoto(file);
   await api("profile","PUT",data);profile=null;tab="home";await load();notify("Profile saved.");});return;
 }
 if(form.dataset.fare){
  const f=form.dataset, amount=Number(f.base)+(data.supplement==="yes"?Number(data.extra):0);
  perform(async()=>{if(f.fare==="new")await api("offers","POST",{leg:Number(f.leg),rider:Number(f.rider),fare:amount});
   else await api("offers/"+f.offer+"/fare","PUT",{amount,revision:Number(f.rev)});
   tab="trips";await load();notify("Fare sent for client approval.");});return;
 }
 if(form.dataset.review){
  data.driver_stars=Number(data.driver_stars);
  if(data.taxi_stars)data.taxi_stars=Number(data.taxi_stars);
  perform(async()=>{await api("offers/"+form.dataset.review+"/review","PUT",data);await load();notify("Your review is saved.");});return;
 }
 if(form.dataset.tip){perform(async()=>{await api("offers/"+form.dataset.tip+"/tip","PUT",{amount:Number(data.amount)});await load();notify("Tip recorded on the trip receipt.");});return;}
 if(form.id!=="planner")return;
 for(const key of ["origin","destination"]){
  data[key]=resolvePlace(data[key]);if(!data[key]){notify("Select a Kerala place with its district or PIN from the suggestions.");return;}
 }
 if(!driver()&&form.querySelector('[data-args="now"].on'))setMode("now");
 for(const g of form.querySelectorAll("[data-clock]"))if(!g.disabled)data[g.dataset.clock]=readClock(g);
 for(const k of ["seats","bags","buffer","detour"])if(k in data)data[k]=Number(data[k]);
 perform(async()=>{if(tab==="edit"){
   if(!window.confirm("Save the revised post? Any pending offers on the original will close."))return;
   await api("posts/"+editingPost.id,"PUT",data);editingPost=null;tab="posts";await load();notify("Post updated.");return;
  }
  focusPost=(await api("posts","POST",data)).id;await load();notify("Journey published.");$("results")?.scrollIntoView();});
});
document.addEventListener("change",ev=>{
 if(ev.target.name==="photoFile"){
  const f=ev.target.files[0];
  if(f)readPhoto(f).then(value=>{const img=$("portrait");if(img&&ev.target.files[0]===f){img.src="data:"+f.type+";base64,"+value;img.hidden=false;}}).catch(e=>notify(e.message));
 }
 const form=$("planner");
 if(form&&form.contains(ev.target)){
  if(!driver() && ev.target.closest("[data-clock]")){
   form.querySelectorAll('[data-act="mode"]').forEach(b=>b.classList.toggle("on",b.dataset.args==="schedule"));
  }
  updatePlannerInfo(form);
 }
});
document.addEventListener("input",ev=>{
 const planner=$("planner");
 if(planner&&planner.contains(ev.target)){
  if(["origin","destination"].includes(ev.target.name))$(ev.target.name+"Places").innerHTML=placeOptions(ev.target.value);
  updatePlannerInfo(planner);
 }
 const form=ev.target.closest("[data-fare]");if(!form)return;
 const on=form.elements.supplement.value==="yes",extra=form.elements.extra;
 extra.disabled=!on;extra.required=on;form.querySelector("[data-extra]").hidden=!on;
 const total=Number(form.dataset.base)+(on?Number(extra.value):0);
 form.querySelector("[data-total]").textContent="Client total "+money(total);
 form.querySelector("[data-compare]").textContent=comparison(total,Number(form.dataset.reference));
});
document.querySelector(".brand").onclick=ev=>{ev.preventDefault();if(s)perform(async()=>{tab="home";await load();});};
window.addEventListener("resize",draw);
document.addEventListener("toggle",draw,true);
document.addEventListener("input",event=>{
 const form=event.target.closest("#page form");
 if(form)form.dataset.dirty="true";
});
setInterval(()=>{if(!s||document.hidden||busy||$("cancelDialog").open)return;
 if(tab==="home"&&(admin()||(driver()&&!s.approved))){perform(load);return;}
 if(["alerts","posts","history","trips","earnings","payments"].includes(tab)&&!document.activeElement.closest("#page form")&&!document.querySelector("#page details[open],#page form[data-dirty]")){perform(load);return;}
 {
  const user=s.person;
  api("alerts/count").then(result=>{
   if(s?.person!==user)return;
   s.unread=result.unread;
   const button=document.querySelector('#nav [data-args="alerts"]');
   if(button)button.textContent=result.unread?"Notifications ("+result.unread+")":"Notifications";
  }).catch(e=>{if(e.status===401&&s?.person===user&&!busy){loginPage();notify(e.message);}});
 }},15000);
perform(async()=>{try{await load();}catch(e){if(e.status!==401)throw e;loginPage(new URLSearchParams(location.search).get("role"));}});
