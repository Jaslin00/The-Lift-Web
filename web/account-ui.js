const path=location.pathname.replace(/\/$/,"");
const legacyRole=new URLSearchParams(location.search).get("role");
const portal=path==="/operations"?"admin":path==="/driver"||(path===""&&legacyRole==="driver")?"driver":"client";
const roleNames={client:"Client",driver:"Driver",admin:"Admin"};
let loginRole=portal, signingUp=false, profile=null;

function loginPage(){
 s=null;tab="home";focusPost=null;profile=null;
 $("otherPortal").innerHTML="";$("nav").innerHTML="";$("accountMenu").textContent="";
 const staff=portal==="admin";
 const choices=staff?"":`<div class="tabs portal-links" aria-label="Account type"><a href="/client" ${portal==="client"?'aria-current="page"':""}>Client</a><a href="/driver" ${portal==="driver"?'aria-current="page"':""}>Driver</a></div>`;
 const contacts=signingUp?field("phone","Phone number","tel","","required maxlength=30 autocomplete=tel")+field("email","Email address","email","","required maxlength=254 autocomplete=email"):"";
 $("page").innerHTML=`<section class="login-layout"><div class="login-intro"><div class="eyebrow">Fair Taxi · Kerala</div><h1>${{client:"Find your ride.",driver:"Drive your route.",admin:"Pilot operations."}[portal]}</h1><p>${{client:"Book a private taxi already heading your way.",driver:"Publish an empty leg and find a client along your route.",admin:"Sign in to review driver approvals and trips."}[portal]}</p></div><form class="box" id="login">${choices}<h2>${roleNames[portal]} ${signingUp?"registration":"login"}</h2>${field("username","Username","text","","required minlength=2 maxlength=60 autocomplete=username autocapitalize=none")}${field("password","Password","password","",signingUp?"required minlength=10 maxlength=128 autocomplete=new-password":"required maxlength=128 autocomplete=current-password")}${contacts}${signingUp&&portal==="driver"?identificationFields():""}<button class="primary">${signingUp?"Create account":"Sign in"}</button>${staff?"":action(signingUp?"Already registered? Sign in":"Create an account","signup")}</form></section>`;
}

function profilePage(){
 const p=profile;
 const avatar=p.photo?`<img id="portrait" class="portrait" src="data:image/jpeg;base64,${p.photo}" alt="Your profile photo">`:'<img id="portrait" class="portrait" alt="Selected profile photo" hidden>';
 return `<section class="sectionhead"><h2>${p.complete?"My profile":"Complete your profile"}</h2><p>${roleNames[s.role]} · @${esc(s.person)}</p></section>
 ${driver()?reviewSummary(p.ratings):""}
 <form id="profileForm" class="box"><div class="profile-photo">${avatar}<label>Profile photo<input name="photoFile" type="file" accept="image/jpeg,image/png,image/webp" ${p.photo?"":"required"}><small>JPEG, PNG or WebP · up to 2 MB.</small></label></div>
 <div class="fields two">${field("name","Full name","text",s.name===s.person&&!p.complete?"":s.name,"required maxlength=70 autocomplete=name")}${field("town",driver()?"Home base / town":"Town or city","text",p.town,"required maxlength=80")}${field("phone","Phone number","tel",p.phone,"required maxlength=30 autocomplete=tel")}${field("email","Email address","email",p.email,"required maxlength=254 autocomplete=email")}</div>
 ${driver()?vehicleFields(p):""}
 <div class="row"><button class="primary">Save profile</button>${action("Sign out","logout")}</div></form>`;
}
async function readPhoto(file){
 if(file.size>2*1024*1024)throw Error("Choose a photo up to 2 MB.");
 return await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(",")[1]);r.onerror=()=>reject(Error("The photo could not be read."));r.readAsDataURL(file);});
}
function datetimeControl(name,label,value,disabled){
 const [day,clock]=(value||s.day+"T16:00").split("T"),[h,m]=clock.split(":").map(Number);
 const off=disabled?"disabled":"";
 function options(values,chosen){return values.map(v=>`<option ${v===chosen?"selected":""}>${v}</option>`).join("");}
 return `<fieldset data-clock="${name}" ${off}><legend>${label}</legend><input type="date" aria-label="${label} date" data-date required value="${day}"><div class="clock"><select data-hour aria-label="${label} hour">${options(Array.from({length:12},(_,i)=>i+1),h%12||12)}</select><select data-minute aria-label="${label} minute">${options(Array.from({length:60},(_,i)=>String(i).padStart(2,"0")),String(m).padStart(2,"0"))}</select><select data-period aria-label="${label} AM or PM">${options(["AM","PM"],h<12?"AM":"PM")}</select></div></fieldset>`;
}
function readClock(group){
 const hour=Number(group.querySelector("[data-hour]").value)%12+(group.querySelector("[data-period]").value==="PM"?12:0);
 return group.querySelector("[data-date]").value+"T"+String(hour).padStart(2,"0")+":"+group.querySelector("[data-minute]").value;
}
function writeClock(name,value){
 const g=document.querySelector('[data-clock="'+name+'"]'),[date,t]=value.split("T"),[h,m]=t.split(":");
 g.querySelector("[data-date]").value=date;g.querySelector("[data-hour]").value=Number(h)%12||12;
 g.querySelector("[data-minute]").value=m;g.querySelector("[data-period]").value=Number(h)<12?"AM":"PM";
}
function fareEditor(q,existing){
 const add=q.fare-q.minimum;
 return `<form class="fareform" data-fare="${existing?"revise":"new"}" data-offer="${q.id||0}" data-rev="${q.revision}" data-base="${q.minimum}" data-reference="${q.reference}" data-leg="${q.leg}" data-rider="${q.rider}"><small>One-third base · ${money(q.minimum)}</small><label>Driver supplement<select name="supplement"><option value="no">No supplement</option><option value="yes" ${add?"selected":""}>Add ₹500–₹700</option></select></label><label data-extra ${add?"":"hidden"}>Extra amount (₹)<input name="extra" type="number" min="500" max="700" step="1" value="${add||500}" ${add?"required":"disabled"}></label><b data-total>Client total ${money(q.fare)}</b><small data-compare>${comparison(q.fare,q.reference)}</small><button class="primary">${existing?"Send price for approval":"Send fare offer"}</button></form>`;
}
