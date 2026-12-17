function makeKey(value) {
  return value.trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
}
function modelsFor(make) {
  const key = Object.keys(carModels).find(k => makeKey(k) === makeKey(make));
  return key ? carModels[key] : [];
}
function vehicleOptionTags(values) {
  return values.map(v => `<option value="${esc(v)}"></option>`).join("");
}
function identificationFields(p = {}) {
  return `<div class="fields two">${field("plate","Vehicle registration number","text",p.plate,
    'required maxlength="24" placeholder="KL 07 AB 1234" autocapitalize="characters"')}
    <label>Pickup remarks (optional)<textarea name="remarks" maxlength="240" rows="2" placeholder="White taxi with a blue roof rack">${esc(p.remarks)}</textarea><small>Visible to matching clients.</small></label></div>`;
}
function vehicleFields(p) {
  // Older profiles kept one free-text description. Keep it visible until a driver chooses a make.
  const old = p.vehicle || "";
  const make = p.make || Object.keys(carModels).sort((a,b) => b.length-a.length)
    .find(k => old.toLowerCase().startsWith(k.toLowerCase()+" ")) || "";
  const model = p.model || (make ? old.slice(make.length).trim() : old);
  return `<div class="fields two">
    ${field("make","Car make","text",make,'required maxlength="60" list="make-list" placeholder="Choose or type a manufacturer"')}
    <datalist id="make-list">${vehicleOptionTags(Object.keys(carModels).sort())}</datalist>
    ${field("model","Car model","text",model,'required maxlength="80" list="model-list" placeholder="Choose or type a model"')}
    <datalist id="model-list">${vehicleOptionTags(modelsFor(make))}</datalist></div>
    ${identificationFields(p)}`;
}
document.addEventListener("input", e => {
  if (e.target.name === "make") $("model-list").innerHTML = vehicleOptionTags(modelsFor(e.target.value));
});

document.addEventListener("change", e => {
  const input=e.target;
  if(input.name!=="make")return;
  const old=input.dataset.previous ?? input.defaultValue;
  if(old && makeKey(old)!==makeKey(input.value))input.form.elements.model.value="";
  input.dataset.previous=input.value;
});
