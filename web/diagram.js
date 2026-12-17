// A corridor schematic with evenly spaced stops. The branch is the Thrissur East detour.
const points = {
  "Kochi Airport":[36,102], Angamaly:[86,100], Chalakudy:[127,75],
  Thrissur:[176,75], Perinthalmanna:[234,46], Nilambur:[286,46], "Thrissur East":[193,105]
};
const spine=Object.keys(points).slice(0,6);
function drawRoute(canvas) {
  const ctx=canvas.getContext("2d"), width=canvas.clientWidth, height=canvas.clientHeight;
  if (!width || !height) return;
  const scale=Math.min(width/320,height/140), pixel=window.devicePixelRatio||1;
  canvas.width=width*pixel; canvas.height=height*pixel;
  ctx.scale(pixel,pixel);ctx.translate((width-320*scale)/2,(height-140*scale)/2);ctx.scale(scale,scale);
  ctx.lineCap="round"; ctx.lineJoin="round";
  function line(names,color,weight){
    ctx.beginPath();names.forEach((n,i)=>ctx[i?"lineTo":"moveTo"](...points[n]));ctx.strokeStyle=color;ctx.lineWidth=weight;ctx.stroke();
  }
  function path(from,to){
    const base=n=>n==="Thrissur East"?"Thrissur":n;
    const a=spine.indexOf(base(from)),b=spine.indexOf(base(to));
    const list=spine.slice(Math.min(a,b),Math.max(a,b)+1);
    if(a>b)list.reverse();
    if(from!==base(from))list.unshift(from);
    if(to!==base(to))list.push(to);
    return list;
  }
  const {from,to,legFrom,legTo}=canvas.dataset;
  line(spine,"#b2bfab",4);line(["Thrissur","Thrissur East"],"#b2bfab",3);
  line(path(legFrom,legTo),"#20644b",7);line(path(from,to),"#e9ac26",3);
  const labels=new Set([from,to,legFrom,legTo]);
  Object.entries(points).forEach(([name,[x,y]])=>{
    ctx.beginPath();ctx.arc(x,y,labels.has(name)?4.8:2.8,0,2*Math.PI);ctx.fillStyle="#fffcdf";ctx.fill();ctx.strokeStyle="#254e3d";ctx.lineWidth=2;ctx.stroke();
    if(labels.has(name)){ctx.fillStyle="#173d31";ctx.font="bold 10px Arial";ctx.textAlign="center";
      ctx.fillText(name,x,y+(name==="Thrissur East"||name==="Kochi Airport"||name==="Chalakudy"?17:-12));}
  });
}
