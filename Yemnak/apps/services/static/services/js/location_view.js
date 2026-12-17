(function () {
  "use strict";

  // Free OpenStreetMap tiles. Can be overridden with data-tile-url.
  var DEFAULT_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
  var ATTRIBUTION =
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
  var EARTH_RADIUS_KM = 6371.0088;

  function toRad(deg) {
    return (deg * Math.PI) / 180;
  }

  // Straight-line (great-circle) distance in km. Not a road distance.
  function haversine(lat1, lng1, lat2, lng2) {
    var dLat = toRad(lat2 - lat1);
    var dLng = toRad(lng2 - lng1);
    var a =
      Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) *
        Math.sin(dLng / 2) * Math.sin(dLng / 2);
    return 2 * EARTH_RADIUS_KM * Math.asin(Math.min(1, Math.sqrt(a)));
  }

  function formatDistance(km, unitKm, unitM) {
    if (km < 1) {
      return Math.max(10, Math.round((km * 1000) / 10) * 10) + " " + unitM;
    }
    return (km < 10 ? km.toFixed(1) : Math.round(km).toString()) + " " + unitKm;
  }

  document.addEventListener("DOMContentLoaded", function () {
    var box = document.querySelector("[data-service-map]");
    if (!box) {
      return;
    }
    var lat = parseFloat(box.dataset.lat);
    var lng = parseFloat(box.dataset.lng);
    var hasLeaflet = typeof L !== "undefined" && isFinite(lat) && isFinite(lng);

    // No Leaflet (offline / blocked CDN): hide the empty box, the
    // "open in Google Maps" button keeps working and so does the distance.
    var map = null;
    if (hasLeaflet) {
      map = L.map(box, { scrollWheelZoom: false }).setView([lat, lng], 15);
      L.tileLayer(box.dataset.tileUrl || DEFAULT_TILE_URL, {
        maxZoom: 19,
        attribution: ATTRIBUTION,
        // OSM tile policy needs a Referer; Django sends same-origin by default.
        referrerPolicy: "strict-origin-when-cross-origin",
      }).addTo(map);
      L.marker([lat, lng]).addTo(map);
      setTimeout(function () { map.invalidateSize(); }, 0);
    } else {
      box.hidden = true;
    }

    var button = document.querySelector("[data-my-location]");
    var output = document.querySelector("[data-distance]");
    if (!button || !output || !isFinite(lat) || !isFinite(lng)) {
      return;
    }
    var userLayer = null;

    function say(text) {
      output.textContent = text;
    }

    button.addEventListener("click", function () {
      if (!navigator.geolocation) {
        say(button.dataset.msgUnsupported);
        return;
      }
      button.disabled = true;
      say(button.dataset.msgLoading);
      // The position is used only in this page to draw the line and compute
      // the distance. It is never sent to the server or stored.
      navigator.geolocation.getCurrentPosition(
        function (position) {
          button.disabled = false;
          var uLat = position.coords.latitude;
          var uLng = position.coords.longitude;
          var km = haversine(uLat, uLng, lat, lng);
          say(
            button.dataset.msgResult.replace(
              "{d}",
              formatDistance(km, button.dataset.unitKm, button.dataset.unitM)
            )
          );
          if (map) {
            if (userLayer) {
              map.removeLayer(userLayer);
            }
            userLayer = L.layerGroup([
              L.circleMarker([uLat, uLng], { radius: 8 }),
              L.polyline([[uLat, uLng], [lat, lng]], { dashArray: "6 8", weight: 3 }),
            ]).addTo(map);
            map.fitBounds([[uLat, uLng], [lat, lng]], { padding: [30, 30], maxZoom: 15 });
          }
        },
        function (error) {
          button.disabled = false;
          say(error && error.code === 1 ? button.dataset.msgDenied : button.dataset.msgError);
        },
        { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
      );
    });
  });
})();
