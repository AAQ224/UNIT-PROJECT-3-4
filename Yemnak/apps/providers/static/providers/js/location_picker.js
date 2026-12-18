(function () {
  "use strict";

  // Free OpenStreetMap tiles. Can be overridden per map with data-tile-url.
  var DEFAULT_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
  var ATTRIBUTION =
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
  var DEFAULT_CENTER = [24.7136, 46.6753]; // Riyadh
  var DEFAULT_ZOOM = 6;
  var PLACED_ZOOM = 15;

  function parse(value) {
    var n = parseFloat(value);
    return isFinite(n) ? n : null;
  }

  function isValid(lat, lng) {
    return (
      lat !== null && lng !== null &&
      lat >= -90 && lat <= 90 && lng >= -180 && lng <= 180
    );
  }

  function init(root) {
    var latInput = document.getElementById(root.dataset.latInput);
    var lngInput = document.getElementById(root.dataset.lngInput);
    var canvas = root.querySelector("[data-lp-map]");
    var status = root.querySelector("[data-lp-status]");
    var clearButton = root.querySelector("[data-lp-clear]");

    // If Leaflet could not load (offline, blocked CDN), the manual
    // latitude/longitude fields keep working and the map box is hidden.
    if (typeof L === "undefined" || !latInput || !lngInput || !canvas) {
      root.hidden = true;
      return;
    }

    var lat = parse(latInput.value);
    var lng = parse(lngInput.value);
    var hasPoint = isValid(lat, lng);

    var map = L.map(canvas).setView(
      hasPoint ? [lat, lng] : DEFAULT_CENTER,
      hasPoint ? PLACED_ZOOM : DEFAULT_ZOOM
    );
    L.tileLayer(root.dataset.tileUrl || DEFAULT_TILE_URL, {
      maxZoom: 19,
      attribution: ATTRIBUTION,
      // OSM tile policy needs a Referer; Django sends same-origin by default.
      referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(map);

    var marker = null;

    function refreshStatus() {
      status.textContent = marker ? root.dataset.msgSet : root.dataset.msgEmpty;
    }

    function writeInputs(latlng) {
      latInput.value = latlng.lat.toFixed(6);
      lngInput.value = latlng.lng.toFixed(6);
    }

    function place(latlng) {
      if (marker) {
        marker.setLatLng(latlng);
      } else {
        marker = L.marker(latlng, { draggable: true }).addTo(map);
        marker.on("dragend", function () {
          writeInputs(marker.getLatLng().wrap());
        });
      }
      refreshStatus();
    }

    function removeMarker() {
      if (marker) {
        map.removeLayer(marker);
        marker = null;
      }
      refreshStatus();
    }

    map.on("click", function (event) {
      var latlng = event.latlng.wrap();
      place(latlng);
      writeInputs(latlng);
    });

    clearButton.addEventListener("click", function () {
      latInput.value = "";
      lngInput.value = "";
      removeMarker();
    });

    // Typing coordinates by hand moves the marker too.
    function syncFromInputs() {
      var a = parse(latInput.value);
      var b = parse(lngInput.value);
      if (isValid(a, b)) {
        var latlng = L.latLng(a, b);
        place(latlng);
        map.setView(latlng, Math.max(map.getZoom(), PLACED_ZOOM));
      } else if (!latInput.value && !lngInput.value) {
        removeMarker();
      }
    }
    latInput.addEventListener("change", syncFromInputs);
    lngInput.addEventListener("change", syncFromInputs);

    // Pasting a Google Maps link fills the coordinates automatically.
    var linkInput = root.dataset.linkInput
      ? document.getElementById(root.dataset.linkInput)
      : null;
    var resolveUrl = root.dataset.resolveUrl;
    var linkTicket = 0;

    function resolveLink() {
      var link = linkInput.value.trim();
      if (!link) {
        return;
      }
      var token = document.querySelector("[name=csrfmiddlewaretoken]");
      var ticket = ++linkTicket;
      status.textContent = root.dataset.msgLinkWait;
      var body = new URLSearchParams();
      body.set("link", link);
      fetch(resolveUrl, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "X-CSRFToken": token ? token.value : "",
          "X-Requested-With": "XMLHttpRequest",
        },
        body: body,
      })
        .then(function (response) { return response.json(); })
        .then(function (result) {
          if (ticket !== linkTicket) {
            return;
          }
          if (result.ok) {
            var latlng = L.latLng(parseFloat(result.lat), parseFloat(result.lng));
            place(latlng);
            writeInputs(latlng);
            map.setView(latlng, PLACED_ZOOM);
            // The coordinates are now in the form, so the link is no longer
            // needed (and must not override a pin the user drags later).
            linkInput.value = "";
            status.textContent = root.dataset.msgLinkOk;
          } else {
            status.textContent = result.error || "";
          }
        })
        .catch(function () {
          if (ticket === linkTicket) {
            refreshStatus();
          }
        });
    }

    if (linkInput && resolveUrl) {
      linkInput.addEventListener("paste", function () {
        setTimeout(resolveLink, 0);
      });
      linkInput.addEventListener("change", resolveLink);
    }

    if (hasPoint) {
      place(L.latLng(lat, lng));
    } else {
      refreshStatus();
    }

    // The map may be created while its box has no size yet.
    setTimeout(function () { map.invalidateSize(); }, 0);
  }

  document.addEventListener("DOMContentLoaded", function () {
    var roots = document.querySelectorAll("[data-location-picker]");
    for (var i = 0; i < roots.length; i++) {
      init(roots[i]);
    }
  });
})();
