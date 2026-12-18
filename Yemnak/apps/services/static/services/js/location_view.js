(function () {
  "use strict";

  // Free OpenStreetMap tiles. Can be overridden with data-tile-url.
  var DEFAULT_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
  var ATTRIBUTION =
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';

  document.addEventListener("DOMContentLoaded", function () {
    var box = document.querySelector("[data-service-map]");
    if (!box) {
      return;
    }
    var lat = parseFloat(box.dataset.lat);
    var lng = parseFloat(box.dataset.lng);
    // No Leaflet (offline / blocked CDN): hide the empty box, the
    // "open in Google Maps" button below it keeps working.
    if (typeof L === "undefined" || !isFinite(lat) || !isFinite(lng)) {
      box.hidden = true;
      return;
    }
    var map = L.map(box, { scrollWheelZoom: false }).setView([lat, lng], 15);
    L.tileLayer(box.dataset.tileUrl || DEFAULT_TILE_URL, {
      maxZoom: 19,
      attribution: ATTRIBUTION,
      // OSM tile policy needs a Referer; Django sends same-origin by default.
      referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(map);
    L.marker([lat, lng]).addTo(map);
    setTimeout(function () { map.invalidateSize(); }, 0);
  });
})();
