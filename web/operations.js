let tripFilter="started", registry=[], suggestions=[];
const tripGroups=[
 ["started","Ongoing"],["confirmed","Awaiting pickup"],["pending","Pending offers"],
 ["suggested","Suggested matches"],["completed","Completed"],["closed","Closed"]
];
const closedStates=new Set(["cancelled","expired","declined","superseded"]);
function accountDirectory(){
 const drivers=tab==="drivers";
 const cards=registry.map(p=>{
  const details=[p.town,p.vehicle,p.plate].filter(Boolean).map(esc).join(" · ");
  const metadata=p.complete===null?"Existing account":p.complete?"Profile complete":"Profile incomplete";
  return `<article><div class="row"><div><h3>${esc(p.name)}</h3><small>@${esc(p.id)}</small></div><span class="tag">${drivers?(p.approved?"Approved":"Approval required"):metadata}</span></div>${details?`<p>${details}</p>`:""}${drivers?`<small>${metadata}</small><div class="actions">${action("View details","driverDetails",p.id)}${action(p.approved?"Pause approval":"Approve driver","approval",p.id+"/"+!p.approved)}</div>`:""}</article>`;
 });
 return title((drivers?"Registered drivers":"Registered clients")+" ("+registry.length+")",drivers?"Approved drivers can publish trips that match automatically.":"")+
  '<div class="cards">'+(cards.join("")||empty("No registered accounts in this list."))+"</div>";
}
function tripBoard(){
 const selected=tripGroups.find(([key])=>key===tripFilter);
 const controls=tripGroups.map(([key,label])=>{
  const count=s.offers.filter(o=>key==="closed"?closedStates.has(o.status):o.status===key).length;
  const suffix=key==="suggested"?(tripFilter===key?" ("+suggestions.length+")":""):" ("+count+")";
  return action(label+suffix,"tripGroup",key,key===tripFilter?"on":"");
 }).join("");
 const list=tripFilter==="suggested"?suggestions.map(m=>`<article><small>Leg #${m.leg} · Request #${m.rider}</small><h3>${route(m)}</h3><p>Driver: ${esc(m.driver)} · Client: ${esc(m.client)}</p><p>Pickup ${when(m.pickup)} IST · Estimated base ${money(m.fare)}</p></article>`):
  s.offers.filter(o=>tripFilter==="closed"?closedStates.has(o.status):o.status===tripFilter).map(trip);
 return title("Trip monitor","Trip status refreshes every 15 seconds while this page is open.")+
  `<div class="tabs ops-tabs" aria-label="Trip status">${controls}</div><div class="sectionhead row"><h3>${selected[1]}</h3>${action("Refresh","refreshOps")}</div><div class="cards">${list.join("")||empty("No trips in this view.")}</div>`;
}
function staffTripDetails(o){
 const timestamps=["confirmed","started","completed","cancelled"].filter(k=>o.events[k]).map(k=>{
  const labels={confirmed:"Confirmed",started:"Started",completed:"Completed",cancelled:"Cancelled"};
  const time=new Date(o.events[k]).toLocaleString("en-IN",{timeZone:"Asia/Kolkata",day:"numeric",month:"short",hour:"numeric",minute:"2-digit",hour12:true});
  return labels[k]+" "+esc(time)+" IST";
 });
 return `<small>Driver @${esc(o.driver_id)} · Client @${esc(o.client_id)} · ${o.seats} passenger(s) · ${o.bags} bag(s)</small>${timestamps.length?`<p class="muted">${timestamps.join(" · ")}</p>`:""}`;
}
