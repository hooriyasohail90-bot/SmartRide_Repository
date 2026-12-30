// SmartRide mobile app. This file only shows data and sends taps to the API.
// All the rules (login, seats, fares, matching, one ride at a time) live in the backend.

const $ = (id) => document.getElementById(id);

let me = null;          // the logged-in user
let status = null;      // my active ride, trip or place in the queue
let places = [];         // every place on our map, from data/map_data.py
let distances = {};     // km from my pickup to every other place
let preview = null;     // the route on the map while filling in a form
let clockGap = 0;       // server clock minus this device's clock, in seconds
let found = null;       // the last search and its results
let finished = null;    // a trip that just ended, shown once
const chosen = { pickup: null, dropoff: null, start: null, end: null };

// The login is kept per browser tab, so every tab can be a different person.
// demo.html opens three phones in one tab (?phone=1, 2, 3), so each phone gets its own key.
const phoneNumber = Number(new URLSearchParams(location.search).get("phone"));
const TOKEN = `token${phoneNumber || ""}`;
const getToken = () => sessionStorage.getItem(TOKEN);
const setToken = (token) => token ? sessionStorage.setItem(TOKEN, token) : sessionStorage.removeItem(TOKEN);

// ---------- talking to the API ----------

async function api(method, path, body) {
  let response;
  try {
    response = await fetch(path, {
      method,
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken() ?? ""}` },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Can't reach the server. Check that it is still running.");
  }
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && me) {
    leaveApp();
    throw new Error("Please log in again.");
  }
  if (!response.ok) {
    // FastAPI sends a list when a form value has the wrong type or range
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d) => `${d.loc.at(-1)}: ${d.msg}`).join(". ")
      : data.detail;
    const error = new Error(detail || "Something went wrong.");
    error.fields = data.errors ?? {};
    throw error;
  }
  return data;
}

let messageTimer;
function showMessage(text, isError = false) {
  $("message").textContent = text;
  $("message").className = isError ? "error" : "";
  $("message").hidden = false;
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => ($("message").hidden = true), isError ? 5000 : 3000);
}

// runs an action with its button switched off, so a double tap can't send it twice
async function run(button, action) {
  if (button) button.disabled = true;
  try {
    await action();
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

// ---------- small helpers ----------

// names come from users, so always escape them before putting them in HTML
const safe = (value) => String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const rupees = (fare) => `Rs ${Math.round(fare)}`;
const seatText = (n) => `${n} ${n === 1 ? "seat" : "seats"}`;
const formData = (form) => Object.fromEntries(new FormData(form));
const face = (name, kind = "") => `<div class="face ${kind}" aria-hidden="true">${safe(name.trim()[0].toUpperCase())}</div>`;
const firstName = (name) => name.split(" ")[0];
const icon = (name, kind = "") => `<svg class="icon ${kind}" aria-hidden="true"><use href="vendor/icons.svg#${name}" /></svg>`;
const km = (distance) => `${distance.toFixed(1)} km`;

// the backend says what type a place is, this only picks a drawing for it
const TYPE_ICONS = {
  university: "graduation-cap", airport: "plane", station: "train-front", mosque: "moon-star",
  landmark: "landmark", stadium: "trophy", park: "trees", shopping: "shopping-bag",
};
const placeIcon = (name) => TYPE_ICONS[places.find((p) => p.name === name)?.type] ?? "map-pin";
const placeRow = (name, action, distance) => `
  <button type="button" data-${action}="${safe(name)}"><span>${icon(placeIcon(name))}</span>${safe(name)}<small>${distance === undefined ? "" : km(distance)}</small></button>`;
const stops = (from, to) => `<ul class="stops"><li>${safe(from)}</li><li>${safe(to)}</li></ul>`;
const tag = ([text, color]) => `<span class="tag ${color}">${text}</span>`;
const driverLine = (ride, kind = "") => `
  <div class="person">${face(ride.driver_name, kind)}
    <div><h3>${safe(ride.driver_name)}</h3><p>${safe(ride.vehicle)} <span class="plate">${safe(ride.license_plate)}</span></p></div>
  </div>`;

// ---------- map ----------

const map = L.map("map", { zoomControl: false, zoomSnap: 0.25 }).setView([31.52, 74.33], 11);
map.attributionControl.setPrefix(false).setPosition("topright");
const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 18, attribution: "&copy; OpenStreetMap",
}).addTo(map);
const roadLayer = L.layerGroup().addTo(map);
const routeLayer = L.layerGroup().addTo(map);
const placeLayer = L.layerGroup().addTo(map);

// no internet: draw our own graph's roads instead of the street tiles
tiles.once("tileerror", async () => {
  const at = Object.fromEntries((await api("GET", "/locations")).map((p) => [p.name, [p.lat, p.lon]]));
  (await api("GET", "/roads")).forEach(([a, b]) =>
    L.polyline([at[a], at[b]], { color: "#fff", weight: 7, interactive: false }).addTo(roadLayer));
});

const visibleSheet = () => document.querySelector(".screen:not([hidden]) .sheet");
// keeps things in the part of the map that the sheet doesn't cover
const fit = (points, side, top, bottom) => map.fitBounds(points, {
  paddingTopLeft: [side, top], paddingBottomRight: [side, (visibleSheet()?.offsetHeight ?? 0) + bottom], maxZoom: 14,
});

let pins = [];
function drawPlaces() {
  placeLayer.clearLayers();
  pins = places.map((p) => L.marker([p.lat, p.lon], {
    icon: L.divIcon({ className: "pin", html: icon(placeIcon(p.name)), iconSize: [24, 24] }),
    title: p.name, alt: p.name,
  }).on("click", () => {
    if (!$("screen-home").hidden && !$("search-bar").hidden) goTo(p.name);
  }).addTo(placeLayer));
  labelPlaces();
}

// writes the names next to the pins, but skips a name that would cover another one
let labels = [];
function labelPlaces() {
  labels.forEach((label) => label.remove());
  labels = [];
  const points = places.map((p) => map.latLngToContainerPoint([p.lat, p.lon]));
  // where pins are too close together the later ones shrink to a dot, until you zoom in
  const taken = [];
  const big = points.map(({ x, y }, i) => {
    const room = !taken.some((t) => Math.abs(x - t[0] - 13) < 26 && Math.abs(y - t[1] - 13) < 26);
    if (room) taken.push([x - 13, y - 13, x + 13, y + 13]);
    pins[i]?.getElement()?.classList.toggle("dot", !room);
    return room;
  });
  places.forEach((p, i) => {
    if (!big[i]) return;
    const short = p.name.replace(/ \(.*/, "").replace("Allama Iqbal International ", "").replace("Lahore Junction ", "");
    const width = short.length * 6.7 + 16;
    const { x, y } = points[i];
    for (const [direction, box] of [["right", [x + 15, y - 12, x + 15 + width, y + 12]], ["left", [x - 15 - width, y - 12, x - 15, y + 12]]]) {
      if (box[0] < 0 || box[2] > map.getSize().x) continue;
      if (taken.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue;
      taken.push(box);
      labels.push(L.tooltip({ permanent: true, direction, offset: [direction === "right" ? 12 : -12, 0], className: "place-label", interactive: false })
        .setLatLng([p.lat, p.lon]).setContent(safe(short)).addTo(map));
      break;
    }
  });
}
map.on("zoomend resize", labelPlaces);

// route: { key, stops } or null for the whole city
let drawn = "";
function drawRoute(route) {
  const key = `${Boolean(me)} ${route?.key} ${visibleSheet()?.offsetHeight} ${map.getSize()}`;
  if (key === drawn) return;
  drawn = key;
  routeLayer.clearLayers();
  $("map").classList.toggle("on-route", Boolean(route));
  $("map").classList.toggle("plain", !me); // no pins behind the login form
  if (!route) {
    // show the middle of the city: the closest 70% of the places. The rest are a swipe away
    if (!places.length) return;
    const middle = [31.53, 74.33];
    const city = places.map((p) => [p.lat, p.lon]).sort((a, b) => map.distance(a, middle) - map.distance(b, middle));
    fit(city.slice(0, Math.ceil(city.length * 0.7)), 30, 100, 26);
    return;
  }
  const points = route.stops.map((stop) => [stop.lat, stop.lon]);
  L.polyline(points, { color: "#fff", weight: 11, interactive: false }).addTo(routeLayer);
  L.polyline(points, { color: "#161a10", weight: 6, interactive: false }).addTo(routeLayer);
  points.forEach((point, i) => {
    const end = i === 0 || i === points.length - 1;
    const dot = L.circleMarker(point, { radius: end ? 9 : 5, color: "#161a10", weight: 3, fillColor: i === 0 ? "#c4f53a" : "#fff", fillOpacity: 1 }).addTo(routeLayer);
    dot.bindTooltip(safe(route.stops[i].name), { permanent: end, direction: i === 0 || !end ? "top" : "bottom", offset: [0, i === 0 || !end ? -8 : 8] });
  });
  fit(points, 56, 104, 46);
}

// ---------- the moving car ----------
// There is no GPS, so the drive is simulated. The server sends a timeline: the second when
// the car reaches and leaves every stop. It waits where someone gets in or out.

const car = L.marker([0, 0], {
  interactive: false, zIndexOffset: 1000,
  icon: L.divIcon({ className: "car", iconSize: [34, 34], html: `<svg viewBox="0 0 34 34"><rect x="9" y="3" width="16" height="28" rx="6" fill="#c4f53a" stroke="#161a10" stroke-width="2.5"/><path d="M12 12h10l-1.5-3.5h-7zM12.5 23h9l-1 3h-7z" fill="#161a10"/></svg>` }),
});

const secondsDriven = (ride) => Date.now() / 1000 + clockGap - ride.drive.started;
const stopTimes = (ride, name) => ride.drive.timeline.find((stop) => stop.name === name);

// where one passenger is: "coming" (car on its way), "here" (car at the pickup), "riding" or "arrived"
function stageOf(ride, passenger) {
  const now = secondsDriven(ride);
  const pickup = stopTimes(ride, passenger.pickup);
  if (now < pickup.arrive) return "coming";
  if (now < pickup.leave) return "here";
  return now < stopTimes(ride, passenger.dropoff).arrive ? "riding" : "arrived";
}
const lastStopReached = (ride) => secondsDriven(ride) >= ride.drive.timeline.at(-1).arrive;

// changes when someone gets in or out, which is when the sheet has to be drawn again
const stagesNow = (ride) => status.trip
  ? stageOf(ride, status.trip)
  : ride.passengers.map((p) => stageOf(ride, p)).join() + lastStopReached(ride);

let shownStages = "";
function moveCar() {
  const ride = status?.ride ?? status?.trip?.ride;
  if (!ride?.drive || $("screen-home").hidden) return car.remove();
  if (stagesNow(ride) !== shownStages) return showHome();

  const now = secondsDriven(ride);
  const { timeline } = ride.drive;
  let i = timeline.findIndex((stop) => now < stop.leave); // the stop the car is at or driving to
  if (i < 0) i = timeline.length - 1;
  const leg = Math.max(i, 1);
  const [a, b] = [ride.stops[leg - 1], ride.stops[leg]];
  const [left, reached] = [timeline[leg - 1].leave, timeline[leg].arrive];
  const part = Math.min(Math.max((now - left) / (reached - left), 0), 1);
  car.setLatLng([a.lat + (b.lat - a.lat) * part, a.lon + (b.lon - a.lon) * part]).addTo(map);
  const [from, to] = [map.project([a.lat, a.lon]), map.project([b.lat, b.lon])];
  car.getElement().firstChild.style.transform = `rotate(${Math.atan2(to.x - from.x, from.y - to.y)}rad)`;

  // the bar: a rider sees the way to their pickup first, then the way to their dropoff
  let [begin, end] = [0, timeline.at(-1).arrive];
  if (status.trip) {
    const pickup = stopTimes(ride, status.trip.pickup);
    [begin, end] = now < pickup.leave ? [0, pickup.arrive] : [pickup.leave, stopTimes(ride, status.trip.dropoff).arrive];
  }
  $("drive-bar").style.width = `${end > begin ? Math.min((now - begin) / (end - begin), 1) * 100 : 100}%`;

  const next = $("next-stop");
  const text = now >= timeline[i].arrive ? `At ${timeline[i].name}` : `Next stop: ${timeline[i].name}`;
  if (next && next.textContent !== text) next.textContent = text;
}
setInterval(moveCar, 60);

const driveBar = '<div class="bar"><i id="drive-bar"></i></div>';

// ---------- moving between screens ----------
// The screen name is in the address (#find), so the phone's Back button works.

const go = (screen) => {
  if (location.hash === `#${screen}`) show();
  else location.hash = screen;
};
window.addEventListener("hashchange", () => {
  if ($("message").className === "error") $("message").hidden = true;
  show();
});

function show() {
  let screen = location.hash.slice(1) || "home";
  if (!me) screen = screen === "signup" ? "signup" : "login";
  else if (["login", "signup"].includes(screen)) screen = "home";
  if (screen === "post" && !me?.driver) screen = "driver";
  if (screen === "rides" && !found) screen = "find";
  const busy = status && (status.ride || status.trip || status.waiting);
  if (busy && ["find", "rides", "post"].includes(screen)) {
    screen = "home";
    history.replaceState(null, "", "#home");
  }
  // a driver whose ride hasn't started sees the requests instead of the map
  if (screen === "home" && status?.ride && status.ride.status !== "IN_PROGRESS") screen = "requests";
  if (!$(`screen-${screen}`)) screen = "home";

  document.querySelectorAll('.screen[id^="screen-"]').forEach((s) => (s.hidden = s.id !== `screen-${screen}`));
  $("menu").hidden = true;
  $("picker").hidden = true;
  map.invalidateSize();
  if (screen === "login") drawRoute(null);
  if (screen === "home") showHome();
  if (screen === "requests") showRequests();
  if (screen === "driver") run(null, showDriver);
  if (screen === "rides") showRides();
  if (screen === "trips") run(null, showTrips);
  if (screen === "find") showPlaces();
  if (screen === "post") {
    $("post-seats").dataset.max = me.driver.capacity;
    setStepper($("post-seats"), Math.min(Number($("post-seats").dataset.value), me.driver.capacity));
    showPlaces();
  }
}

// ---------- home and active trip ----------

function showHome() {
  const { ride, trip, waiting } = status ?? {};
  const shown = ride ?? trip?.ride;
  shownStages = shown?.drive ? stagesNow(shown) : "";
  $("search-bar").hidden = Boolean(ride || trip || waiting || finished);
  if (ride) $("sheet").innerHTML = journeySheet(ride);
  else if (trip) $("sheet").innerHTML = tripSheet(trip);
  else if (finished) $("sheet").innerHTML = finishedSheet(finished);
  else if (waiting) $("sheet").innerHTML = waitingSheet(waiting);
  else $("sheet").innerHTML = homeSheet();
  drawRoute(shown ? { key: `ride ${shown.ride_id}`, stops: shown.stops } : null);
  moveCar();
}

// every place on our map, nearest to the pickup first
function homeSheet() {
  const from = chosen.pickup ?? places[0].name;
  const near = places.filter((p) => p.name !== from).sort((a, b) => distances[a.name] - distances[b.name]);
  return `
    <div><h2>Where to, ${safe(firstName(me.name))}?</h2><p>All ${places.length} places, nearest to ${safe(from)} first</p></div>
    <div class="places">${near.map((p) => placeRow(p.name, "to", distances[p.name])).join("")}</div>
    ${me.driver ? `<button type="button" class="main dark" data-go="post">${icon("car")}Make a ride</button>` : ""}`;
}

function goTo(name) {
  chosen.dropoff = name;
  if (chosen.pickup === name) chosen.pickup = null;
  go("find");
}

function tripSheet(trip) {
  const { ride } = trip;
  const driver = firstName(ride.driver_name);
  const stage = ride.drive ? stageOf(ride, trip) : trip.status === "ACCEPTED" ? "accepted" : "requested";
  const [step, title] = {
    requested: [1, `Waiting for ${driver} to accept`],
    accepted: [2, `You're in. ${driver} will start soon`],
    coming: [3, `${driver} is on the way to you`],
    here: [3, `${driver} is at your pickup`],
    riding: [4, `On your way to ${trip.dropoff}`],
    arrived: [4, `You've reached ${trip.dropoff}`],
  }[stage];
  const steps = ["Requested", "Accepted", "Driver coming", "On the way"]
    .map((name, i) => `<li class="${i < step ? "done" : ""}">${name}</li>`).join("");
  const saved = Math.round(trip.max_fare - trip.fare);
  const note = step === 1 ? "Less if others share the ride" : saved > 0 ? `<span class="save">You save Rs ${saved} by sharing</span>` : seatText(trip.seats_needed);
  return `
    <h2>${safe(title)}</h2>
    <ol class="steps">${steps}</ol>
    ${ride.drive ? driveBar : ""}
    ${stage === "riding" ? '<p id="next-stop">&nbsp;</p>' : ""}
    ${driverLine(ride, step === 1 || stage === "coming" ? "pulse" : "")}
    ${stops(trip.pickup, trip.dropoff)}
    <div class="pay"><div>Fare<br><small>${note}</small></div>
      <span class="price">${step === 1 ? `Up to ${rupees(trip.max_fare)}` : rupees(trip.fare)}</span></div>
    ${step < 4 ? `<button type="button" class="quiet danger" data-action="cancel" data-ride="${trip.ride_id}" data-request="${trip.request_id}">Cancel ${step === 1 ? "request" : "my seat"}</button>` : ""}`;
}

const waitingSheet = (waiting) => `
  <h2>Waiting for a driver</h2>
  <p>We'll send your request as soon as a driver posts a ride on this route.</p>
  ${stops(waiting.pickup, waiting.dropoff)}
  <button type="button" class="second" data-action="leave-queue">Stop waiting</button>`;

function finishedSheet(trip) {
  const label = tripLabel(trip)[0];
  const text = {
    Completed: "You've arrived",
    "Driver cancelled": "The driver cancelled this ride",
    "Not accepted": "This ride left or filled up without you",
  }[label] ?? "This ride has ended";
  return `
    <h2>${text}</h2>
    ${stops(trip.pickup, trip.dropoff)}
    ${label === "Completed" ? `<div class="pay"><span>Pay ${safe(trip.driver_name)}</span><span class="price">${rupees(trip.fare)}</span></div>` : ""}
    <button type="button" class="main" data-action="done">${label === "Completed" ? "Done" : "Find another ride"}</button>`;
}

const personRow = (p, note = "") => `
  <div class="person">${face(p.rider_name, "rider")}
    <div><h3>${safe(p.rider_name)}</h3><p>${safe(p.pickup)} to ${safe(p.dropoff)}, ${seatText(p.seats_needed)}</p></div>
    ${p.status === "ACCEPTED" ? `<div class="fare"><b>${rupees(p.fare)}</b>${note}</div>` : ""}
  </div>`;

const total = (ride) => ride.passengers.reduce((sum, p) => sum + p.fare, 0);

const STAGE_TAGS = { coming: ["Waiting", ""], here: ["Getting in", "good"], riding: ["In the car", "good"], arrived: ["Dropped off", ""] };

function journeyTitle(ride) {
  const names = (stage) => ride.passengers.filter((p) => stageOf(ride, p) === stage).map((p) => firstName(p.rider_name)).join(" and ");
  if (!ride.passengers.length) return "Everyone cancelled";
  if (lastStopReached(ride)) return `You've reached ${ride.end}`;
  if (names("here")) return `Picking up ${names("here")}`;
  return `On the way to ${ride.end}`;
}

// a driver can't cancel a ride that has started, or end it before the last stop
function journeySheet(ride) {
  const canEnd = lastStopReached(ride) || !ride.passengers.length;
  return `
    <div><h2>${safe(journeyTitle(ride))}</h2><p id="next-stop">&nbsp;</p></div>
    ${driveBar}
    ${ride.passengers.map((p) => personRow(p, tag(STAGE_TAGS[stageOf(ride, p)]))).join("")}
    <div class="pay"><span>You collect</span><span class="price">${rupees(total(ride))}</span></div>
    <button type="button" class="main" data-action="complete" data-ride="${ride.ride_id}" ${canEnd ? "" : "disabled"}>${canEnd ? "End ride" : "You can end the ride at the last stop"}</button>`;
}

// ---------- driver's requests ----------

function showRequests() {
  const ride = status.ride;
  const seatsTaken = ride.passengers.reduce((sum, p) => sum + p.seats_needed, 0);
  const seatsWanted = ride.requests.reduce((sum, r) => sum + r.seats_needed, 0);
  $("requests-body").innerHTML = `
    <div class="card dark">
      ${stops(ride.start, ride.end)}
      <div class="pay">
        <div><div class="seats">${icon("armchair", "taken").repeat(seatsTaken)}${icon("armchair").repeat(ride.seats_available)}</div>
          <small>${ride.seats_available ? `${seatText(ride.seats_available)} left` : "Full"}</small></div>
        <div style="text-align:right"><span class="price">${rupees(total(ride))}</span><br><small>you collect, ${km(ride.total_dist_km)}</small></div>
      </div>
    </div>
    ${ride.requests.map((r) => `
      <div class="card">
        ${personRow(r)}
        <div class="pair">
          <button type="button" class="main small" data-action="accept" data-ride="${ride.ride_id}" data-request="${r.request_id}">Accept</button>
          <button type="button" class="second small" data-action="reject" data-ride="${ride.ride_id}" data-request="${r.request_id}">Decline</button>
        </div>
      </div>`).join("")}
    ${ride.requests.length > 1 && seatsWanted <= ride.seats_available
      ? `<button type="button" class="second" data-action="accept-all" data-ride="${ride.ride_id}">Accept all ${ride.requests.length}</button>` : ""}
    ${!ride.requests.length && ride.seats_available ? "<p>No new requests. They show up here on their own.</p>" : ""}
    ${ride.passengers.length ? `<h3>Passengers</h3>${ride.passengers.map((p) => `<div class="card">${personRow(p)}</div>`).join("")}` : ""}`;
  $("requests-foot").innerHTML = `
    <button type="button" class="main" data-action="start" data-ride="${ride.ride_id}" ${ride.passengers.length ? "" : "disabled"}>
      ${ride.passengers.length ? "Start journey" : "Accept someone to start"}</button>
    ${ride.status === "OPEN" ? `<button type="button" class="quiet danger" data-action="close" data-ride="${ride.ride_id}">Cancel ride</button>` : ""}`;
}

// ---------- search results ----------

function showRides() {
  const { search, rides, max_fare } = found;
  $("rides-list").innerHTML = `
    <div class="card">${stops(search.pickup, search.dropoff)}</div>
    ${rides.map((ride, i) => `
      <div class="card ${i === 0 && rides.length > 1 ? "best" : ""}">
        <div class="head">${driverLine(ride)}${i === 0 && rides.length > 1 ? tag(["Best match", "good"]) : ""}</div>
        <p>${safe(ride.start)} to ${safe(ride.end)}<br>${seatText(ride.seats_available)} left${ride.riders ? `, sharing with ${ride.riders} ${ride.riders === 1 ? "rider" : "riders"}` : ""}</p>
        <div class="pay"><div><span class="price">${rupees(ride.fare)}</span><br><small>${max_fare - ride.fare >= 1
          ? `<span class="save">${rupees(max_fare - ride.fare)} less than alone</span>` : "Drops when others join"}</small></div>
          <button type="button" class="main small" data-action="request" data-ride="${ride.ride_id}">Request</button></div>
      </div>`).join("")}
    ${rides.length ? "" : `
      <h3>No driver is going this way yet</h3>
      <p>Join the waiting list and your request goes to the next driver on this route.</p>
      <button type="button" class="main" data-action="join-queue">Join waiting list</button>`}`;
}

// ---------- driver profile and trips ----------

let cars = null;
async function showDriver() {
  $("driver-form").hidden = Boolean(me.driver);
  $("driver-card").innerHTML = me.driver ? `
    <div class="card">
      ${driverLine({ driver_name: me.name, ...me.driver })}
      <p>${seatText(me.driver.capacity)} for passengers</p>
    </div>` : "";
  if (me.driver || cars) return;
  cars = await api("GET", "/cars");
  $("car-make").innerHTML = '<option value="">Choose</option>' + Object.keys(cars).map((make) => `<option>${safe(make)}</option>`).join("");
  showModels();
}

function showModels() {
  const make = $("car-make").value;
  $("car-model").disabled = !make;
  $("car-model").innerHTML = '<option value="">Choose</option>' + Object.keys(cars[make] ?? {})
    .map((model) => `<option value="${safe(`${make} ${model}`)}">${safe(model)}</option>`).join("");
}
$("car-make").addEventListener("change", showModels);
$("car-model").addEventListener("change", () => {
  const make = $("car-make").value;
  const seats = cars[make]?.[$("car-model").value.slice(make.length + 1)];
  if (!seats) return;
  $("car-seats").dataset.max = seats;
  setStepper($("car-seats"), seats);
});

function rideLabel(rideStatus, seatsLeft) {
  if (rideStatus === "OPEN") return ["Open", "good"];
  if (rideStatus === "IN_PROGRESS") return ["On the way", "good"];
  if (rideStatus === "COMPLETED") return ["Completed", ""];
  // CLOSED means full (0 seats left) or cancelled by the driver
  return seatsLeft === 0 ? ["Full", "good"] : ["Driver cancelled", "bad"];
}

function tripLabel(trip) {
  if (trip.request_status === "ACCEPTED") {
    const label = rideLabel(trip.ride_status, trip.ride_seats_available);
    return ["Open", "Full"].includes(label[0]) ? ["Accepted", "good"] : label;
  }
  return {
    PENDING: ["Waiting", ""], REJECTED: ["Declined", "bad"],
    NOT_ACCEPTED: ["Not accepted", "bad"], CANCELLED: ["Cancelled", ""],
  }[trip.request_status];
}

async function showTrips() {
  const { taken, driven, decisions } = await api("GET", "/me/history");
  const card = (from, to, label, line) => `
    <div class="card"><div class="head">${stops(from, to)}${tag(label)}</div><p>${line}</p></div>`;
  $("trips-body").innerHTML = `
    ${driven.length ? `<h3>As driver</h3>${driven.map((r) => card(r.start_node, r.end_node, rideLabel(r.status, r.seats_available),
      `${r.passengers} ${r.passengers === 1 ? "passenger" : "passengers"}, ${rupees(r.total_fare)}`)).join("")}` : ""}
    ${decisions.length ? `<h3>Your latest decisions</h3><div class="card">${decisions.map((d) =>
      `<div class="pay"><span>${safe(d.rider_name)}</span>${tag(d.decision === "ACCEPTED" ? ["Accepted", "good"] : ["Declined", "bad"])}</div>`).join("")}</div>` : ""}
    ${taken.length ? `<h3>As rider</h3>${taken.map((t) => card(t.pickup, t.dropoff, tripLabel(t),
      `With ${safe(t.driver_name)}${t.request_status === "ACCEPTED" ? `, ${rupees(t.fare)}` : ""}`)).join("")}` : ""}
    ${driven.length || taken.length ? "" : "<p>Your rides will be listed here.</p>"}`;
}

// ---------- live status: asks the server every 3 seconds ----------

let checkNumber = 0;
async function checkStatus() {
  if (!me) return;
  const number = ++checkNumber;
  const { now, ...fresh } = await api("GET", "/me/status");
  clockGap = now - Date.now() / 1000;
  if (number !== checkNumber || !me) return; // a newer check is already on its way
  const old = status;
  if (JSON.stringify(fresh) === JSON.stringify(old)) return;

  // my trip ended or moved, and I wasn't the one who did it
  if (old?.trip && fresh.trip?.request_id !== old.trip.request_id && !leaving) {
    if (fresh.trip) showMessage(`${old.trip.ride.driver_name} declined. We asked ${fresh.trip.ride.driver_name} instead.`);
    else if (fresh.waiting) showMessage(`${old.trip.ride.driver_name} declined. You're on the waiting list.`);
    else finished = (await api("GET", "/me/history")).taken.find((t) => t.request_id === old.trip.request_id) ?? null;
  }
  if (old?.waiting && fresh.trip) showMessage(`We found ${fresh.trip.ride.driver_name} for you.`);
  if (old?.ride && fresh.ride && fresh.ride.requests.some((r) => !old.ride.requests.some((o) => o.request_id === r.request_id)))
    showMessage("New request");
  const gone = old?.ride && fresh.ride && old.ride.passengers.find((p) => !fresh.ride.passengers.some((f) => f.request_id === p.request_id));
  if (gone) showMessage(`${gone.rider_name} cancelled.`);

  status = fresh;
  show();
}

setInterval(() => {
  if (me && !document.hidden) checkStatus().catch((error) => showMessage(error.message, true));
}, 3000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) checkStatus().catch(() => {}); });

// ---------- buttons ----------

let leaving = false; // true while I cancel or decline something myself
async function change(method, path, body, text) {
  leaving = true;
  try {
    const result = await api(method, path, body);
    await checkStatus();
    if (text) showMessage(typeof text === "function" ? text(result) : text);
  } finally {
    leaving = false;
  }
}

const tripUrl = (d) => `/rides/${d.ride}/requests/${d.request}`;
const actions = {
  request: async (d) => { await change("POST", `/rides/${d.ride}/requests`, found.search); go("home"); },
  "join-queue": async () => { await change("POST", "/queue", found.search); go("home"); },
  "leave-queue": () => change("DELETE", "/queue"),
  cancel: (d) => change("POST", `${tripUrl(d)}/cancel`, null, "Cancelled."),
  accept: (d) => change("POST", `${tripUrl(d)}/accept`, null, (r) => `${r.rider_name} is in.`),
  "accept-all": (d) => change("POST", `/rides/${d.ride}/requests/accept-all`, null, "Everyone is in."),
  reject: (d) => change("POST", `${tripUrl(d)}/reject`, null, (r) => `${r.rider_name} declined.`),
  start: (d) => change("POST", `/rides/${d.ride}/start`),
  complete: (d) => change("POST", `/rides/${d.ride}/complete`, null, "Ride completed."),
  close: async (d) => {
    if (confirm("Cancel this ride for everyone?")) await change("POST", `/rides/${d.ride}/close`, null, "Ride cancelled.");
  },
  done: async () => { finished = null; show(); },
};

document.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  const d = button.dataset;
  if (d.action) run(button, () => actions[d.action](d));
  else if (d.go) go(d.go);
  else if (d.to) goTo(d.to);
  else if (d.swap) {
    const other = OTHER_PLACE[d.swap];
    [chosen[d.swap], chosen[other]] = [chosen[other], chosen[d.swap]];
    showPlaces();
  }
  else if (d.demo) fillDemo(Number(d.demo));
  else if (d.place) openPicker(d.place);
  else if (d.pick) pick(d.pick);
  else if (d.step) {
    const stepper = button.closest(".stepper");
    setStepper(stepper, Number(stepper.dataset.value) + Number(d.step));
  }
});

// ---------- seat steppers ----------

function setStepper(stepper, value) {
  const max = Number(stepper.dataset.max);
  stepper.dataset.value = Math.min(Math.max(value, 1), max);
  stepper.querySelector("output").textContent = stepper.dataset.value;
  stepper.querySelector('[data-step="-1"]').disabled = stepper.dataset.value === "1";
  stepper.querySelector('[data-step="1"]').disabled = Number(stepper.dataset.value) === max;
}
document.querySelectorAll(".stepper").forEach((stepper) => {
  stepper.innerHTML = '<button type="button" data-step="-1" aria-label="Fewer">−</button><output></output><button type="button" data-step="1" aria-label="More">+</button>';
  setStepper(stepper, Number(stepper.dataset.value));
});
const stepperValue = (form) => Number(form.querySelector(".stepper").dataset.value);

// ---------- choosing a place ----------

const PLACE_NAMES = { pickup: "Pickup", dropoff: "Dropoff", start: "Start", end: "End" };
const OTHER_PLACE = { pickup: "dropoff", dropoff: "pickup", start: "end", end: "start" };
let picking = null;

function showPlaces() {
  document.querySelectorAll(".place").forEach((button) => {
    const name = chosen[button.dataset.place];
    button.innerHTML = `<small>${PLACE_NAMES[button.dataset.place]}</small><b>${name ? safe(name) : "Choose a place"}</b>`;
  });
  run(null, showPreview);
}

// draws the route and its distance as soon as both places are chosen
async function showPreview() {
  const form = $("screen-post").hidden ? $("find-form") : $("post-form");
  const [from, to] = form.id === "post-form" ? [chosen.start, chosen.end] : [chosen.pickup, chosen.dropoff];
  const facts = form.querySelector(".facts");
  if (!from || !to) {
    preview = null;
    facts.hidden = true;
    return drawRoute(null);
  }
  const key = `${from} to ${to}`;
  if (preview?.key !== key) {
    const route = await api("GET", `/route?${new URLSearchParams({ start: from, end: to })}`);
    preview = { key, ...route };
  }
  facts.innerHTML = `
    <div><b>${km(preview.distance_km)}</b>shortest route</div>
    <div><b>${preview.stops.length}</b>stops</div>
    <div><b>${rupees(preview.max_fare)}</b>whole fare</div>`;
  facts.hidden = false;
  if (!form.closest(".screen").hidden) drawRoute(preview);
}

async function openPicker(field) {
  picking = field;
  $("picker-title").textContent = PLACE_NAMES[field];
  $("picker-search").value = "";
  $("picker").hidden = false;
  $("picker-search").focus();
  const other = chosen[OTHER_PLACE[field]];
  pickerDistances = {};
  listPlaces();
  if (other) {
    pickerDistances = await api("GET", `/distances?${new URLSearchParams({ start: other })}`);
    listPlaces();
  }
}

let pickerDistances = {};
function listPlaces() {
  const text = $("picker-search").value.trim().toLowerCase();
  const matches = [...places].sort((a, b) => a.name.localeCompare(b.name)).filter((p) => p.name.toLowerCase().includes(text) && p.name !== chosen[OTHER_PLACE[picking]]);
  $("picker-list").innerHTML = matches.map((p) => placeRow(p.name, "pick", pickerDistances[p.name])).join("")
    || "<p>No place with that name.</p>";
}

function closePicker() {
  $("picker").hidden = true;
  document.querySelector(`[data-place="${picking}"]`).focus();
}
function pick(name) {
  chosen[picking] = name;
  closePicker();
  showPlaces();
  if (picking === "pickup") run(null, loadDistances);
}
$("picker-search").addEventListener("input", listPlaces);
$("close-picker").addEventListener("click", closePicker);

// ---------- menu ----------

function openMenu() {
  $("menu-user").innerHTML = `<div class="person">${face(me.name, me.driver ? "" : "rider")}<div><h3>${safe(me.name)}</h3><p>${safe(me.phone)}</p></div></div>`;
  $("menu-driver").innerHTML = `${icon("car")}${me.driver ? "Driver profile" : "Make driver profile"}`;
  $("menu").hidden = false;
  document.querySelector("#menu nav button").focus();
}
document.querySelectorAll("[data-open-menu]").forEach((button) => button.addEventListener("click", openMenu));
$("close-menu").addEventListener("click", () => ($("menu").hidden = true));
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (!$("picker").hidden) closePicker();
  $("menu").hidden = true;
});

// ---------- forms ----------

function onSubmit(id, action) {
  $(id).addEventListener("submit", (event) => {
    event.preventDefault();
    showFieldErrors(event.target, {});
    $("message").hidden = true;
    run(event.submitter, async () => {
      try {
        await action(event.target);
      } catch (error) {
        if (!showFieldErrors(event.target, error.fields ?? {})) throw error;
      }
    });
  });
  $(id).addEventListener("input", (event) => clearFieldError(event.target));
}

function clearFieldError(field) {
  field.removeAttribute("aria-invalid");
  field.closest("label")?.querySelector(".field-error")?.remove();
}

function showFieldErrors(form, errors) {
  form.querySelectorAll("[name]").forEach(clearFieldError);
  const wrong = Object.keys(errors).filter((name) => form.elements[name]);
  wrong.forEach((name) => {
    const field = form.elements[name];
    field.setAttribute("aria-invalid", "true");
    field.closest("label").insertAdjacentHTML("beforeend", `<span class="field-error" role="alert">${safe(errors[name])}</span>`);
  });
  if (wrong.length) form.querySelector("[aria-invalid]").focus();
  return wrong.length > 0;
}

async function enterApp(login, screen) {
  setToken(login.token);
  me = login.user;
  await checkStatus();
  go(screen);
}

function leaveApp() {
  setToken(null);
  me = status = found = finished = preview = null;
  setStartPlaces();
  document.querySelectorAll("form").forEach((form) => { form.reset(); showFieldErrors(form, {}); });
  if (cars) showModels();
  go("login");
  run(null, loadDemoAccounts);
}

// ---------- login ----------

let demoAccounts = [];
async function loadDemoAccounts() {
  demoAccounts = await api("GET", "/demo-accounts");
  $("demo-box").hidden = !demoAccounts.length;
  $("demo-accounts").innerHTML = demoAccounts.map((account, i) => `
    <button type="button" data-demo="${i}" aria-pressed="false">${face(account.name, account.is_driver ? "" : "rider")}
      ${safe(firstName(account.name))}<small>${account.is_driver ? "Driver" : "Rider"}</small></button>`).join("");
  // in demo.html every phone starts with a different person filled in: a driver, then riders
  const people = [demoAccounts.find((a) => a.is_driver), ...demoAccounts.filter((a) => !a.is_driver)];
  const start = demoAccounts.indexOf(people[phoneNumber - 1]);
  if (start >= 0) fillDemo(start);
  if (!$("screen-login").hidden) drawRoute(null);
}

function fillDemo(i) {
  const form = $("login-form");
  form.elements.cnic.value = demoAccounts[i].cnic;
  form.elements.password.value = demoAccounts[i].password;
  document.querySelectorAll("[data-demo]").forEach((button) => button.setAttribute("aria-pressed", button.dataset.demo === String(i)));
}

// adds the dashes while typing: 35202-1234567-1
document.querySelectorAll(".cnic").forEach((input) => input.addEventListener("input", () => {
  if (input.selectionStart !== input.value.length) return; // don't move the cursor while fixing a digit
  const digits = input.value.replace(/\D/g, "").slice(0, 13);
  input.value = [digits.slice(0, 5), digits.slice(5, 12), digits.slice(12)].filter(Boolean).join("-");
}));

onSubmit("login-form", async (form) => {
  await enterApp(await api("POST", "/login", formData(form)), "home");
  form.reset();
});

onSubmit("signup-form", async (form) => {
  await enterApp(await api("POST", "/signup", formData(form)), "driver");
  form.reset();
});

onSubmit("driver-form", async (form) => {
  me = await api("POST", "/me/driver-profile", { ...formData(form), vehicle: $("car-model").value, capacity: stepperValue(form) });
  form.reset();
  showModels();
  go("home");
  showMessage("Saved. You can make rides now.");
});

onSubmit("find-form", async (form) => {
  const search = { pickup: chosen.pickup, dropoff: chosen.dropoff, seats: stepperValue(form) };
  if (!search.pickup || !search.dropoff) throw new Error("Choose a pickup and a dropoff.");
  found = { search, ...(await api("GET", `/find?${new URLSearchParams(search)}`)) };
  go("rides");
});

onSubmit("post-form", async (form) => {
  if (!chosen.start || !chosen.end) throw new Error("Choose a start and an end.");
  await change("POST", "/rides", { start: chosen.start, end: chosen.end, seats: stepperValue(form) }, "Ride posted.");
  go("home");
});

$("log-out").addEventListener("click", (event) => run(event.target, async () => {
  await api("POST", "/logout");
  leaveApp();
}));

// ---------- start ----------

// forms start with the first place in map_data.py
function setStartPlaces() {
  Object.assign(chosen, { pickup: places[0].name, dropoff: null, start: places[0].name, end: null });
}

async function loadDistances() {
  distances = await api("GET", `/distances?${new URLSearchParams({ start: chosen.pickup ?? places[0].name })}`);
}

document.querySelectorAll(".swap").forEach((button) => (button.innerHTML = icon("arrow-up-down")));

run(null, async () => {
  places = await api("GET", "/locations");
  setStartPlaces();
  await loadDistances();
  if (getToken()) {
    try {
      me = await api("GET", "/me");
      await checkStatus();
    } catch {
      setToken(null); // the server restarted, so log in again
      me = null;
    }
  }
  if (!me) await loadDemoAccounts();
  show();
  drawPlaces();
});