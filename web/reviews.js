function taxiDetails(taxi = {}) {
  return `<dl class="taxi-id"><div><dt>Vehicle</dt><dd>${esc(taxi.vehicle || "Not recorded")}</dd></div>
    <div><dt>Vehicle number</dt><dd class="plate">${esc(taxi.plate || "Not recorded")}</dd></div>
    <div><dt>Pickup remarks</dt><dd>${esc(taxi.remarks || "None provided")}</dd></div></dl>`;
}

function reviewSummary(ratings) {
  if (!ratings) return "";
  const subjects = [["Driver",ratings.driver],["Taxi",ratings.taxi]];
  const chips = subjects.map(([label,r]) => {
    const score = r.count ? `★ ${Number(r.average).toFixed(1)}/5 · ${r.count} review${r.count===1?"":"s"}` : "No reviews yet";
    return `<span><b>${label}</b> ${score}</span>`;
  }).join("");
  const comments = subjects.map(([label,r]) => r.comments.length ?
    `<h4>${label}</h4>${r.comments.map(text => `<blockquote>${esc(text)}</blockquote>`).join("")}` : "").join("");
  return `<div class="ratings">${chips}</div>${comments?`<details class="review-notes"><summary>Recent passenger comments</summary>${comments}</details>`:""}`;
}

function tripReview(o) {
  if (o.status!=="completed" || admin()) return "";
  if (o.review) {
    const r=o.review;
    return `<section class="review-result"><h4>${driver()?"Passenger review":"Your review"}</h4>
      <p>Driver ★ ${r.driver_stars}/5${r.driver_comment?" · "+esc(r.driver_comment):""}</p>
      ${r.taxi_stars?`<p>Taxi ★ ${r.taxi_stars}/5${r.taxi_comment?" · "+esc(r.taxi_comment):""}</p>`:""}</section>`;
  }
  if (driver()) return "";
  function rating(key, title) {
    return `<label>${title}<select name="${key}_stars" required><option value="">Choose a rating</option>
      ${[5,4,3,2,1].map(n=>`<option value="${n}">${n} / 5</option>`).join("")}</select></label>
      <label>${key==="driver"?"Driver":"Taxi"} comment (optional)<textarea name="${key}_comment" rows="2" maxlength="300"></textarea></label>`;
  }
  return `<details class="review-entry"><summary>Review this trip</summary><form data-review="${o.id}">
    <div class="fields two">${rating("driver","Rate "+esc(o.driver))}</div>
    ${o.taxi?.plate?`<div class="fields two">${rating("taxi","Rate the taxi · "+esc(o.taxi.plate))}</div>`
      :"<small>Only the driver can be rated because this trip has no saved taxi number.</small>"}
    <small>Ratings and comments appear on future matching listings. Leave out contact details.</small>
    <button class="primary">Submit review</button></form></details>`;
}
