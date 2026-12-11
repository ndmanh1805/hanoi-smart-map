const HANOI_CENTER = [21.0285, 105.8542];
const HANOI_ZOOM = 12;

// Các cột kỹ thuật ẩn hoàn toàn trên popup bản đồ
const HIDDEN_FIELDS = new Set([
  "id",
  "osm_id",
  "ward_id",
  "tinh_id",
  "hanoi_id",
  "code",
  "ma_dinh_danh",
  "path_seq",
  "subtype",
  "segment_m",
  "total_m",
  "source",
  "target",
  "cost",
  "reverse_cost",
  "oneway",
  "is_bridge",
  "is_tunnel",
  "geom",
  "centroid_geom",
  "geojson",
]);

// Ánh xạ tên cột (kể cả alias do AI đặt) sang tiếng Việt thân thiện
const EXACT_LABELS = {
  name: "Tên",
  ward_name: "Phường / Xã",
  phuong_name: "Phường / Xã",
  tinh_name: "Tỉnh / Thành phố",
  hospital_name: "Bệnh viện",
  school_name: "Trường học",
  poi_name: "Tiện ích",
  building_name: "Công trình",
  lake_name: "Hồ",
  water_name: "Mặt nước",
  landuse_name: "Khu vực",
  road_name: "Tuyến đường",
  street_name: "Tuyến đường",
  traffic_name: "Tuyến đường",
  type: "Loại hình",
  amenity: "Tiện ích",
  distance_m: "Khoảng cách",
  distance: "Khoảng cách",
  area_m2: "Diện tích",
  perimeter_m: "Chu vi",
  length_m: "Chiều dài",
  addr_housenumber: "Số nhà",
  width: "Chiều rộng",
  surface: "Mặt đường",
  count: "Số lượng",
  so_luong: "Số lượng",
};

// Thứ tự ưu tiên lấy làm tiêu đề lớn của Popup
const TITLE_KEY_PRIORITY = [
  "name",
  "poi_name",
  "hospital_name",
  "school_name",
  "building_name",
  "lake_name",
  "water_name",
  "landuse_name",
  "road_name",
  "street_name",
  "traffic_name",
  "ward_name",
];

// Ánh xạ giá trị phân loại sang tiếng Việt
const TYPE_LABELS = {
  atm: "Cây ATM",
  restaurant: "Nhà hàng / Quán ăn",
  school: "Trường học",
  hospital: "Bệnh viện",
  bus_stop: "Trạm xe buýt",
  bus_station: "Bến xe",
  station: "Nhà ga",
  hotel: "Khách sạn",
  bank: "Ngân hàng",
  marketplace: "Chợ",
  lake: "Hồ",
  river: "Sông",
  reservoir: "Hồ chứa",
  water: "Mặt nước",
  pond: "Ao / Hồ nhỏ",
  canal: "Kênh / Mương",
  stream: "Suối",
  park: "Công viên",
  forest: "Rừng / Mảng xanh",
  residential: "Khu dân cư",
  industrial: "Khu công nghiệp",
  commercial: "Khu thương mại",
  grass: "Thảm cỏ / Mảng xanh",
  farmland: "Đất nông nghiệp",
  asphalt: "Đường nhựa",
  concrete: "Đường bê tông",
  paved: "Đường rải nhựa",
  unpaved: "Đường đất",
  highway: "Đường bộ",
  railway: "Đường sắt",
};

const THINKING_PHRASES = [
  "Đang suy nghĩ...",
  "Đang tìm thông tin trên bản đồ Hà Nội...",
  "Đang tổng hợp kết quả cho bạn...",
];

// Khởi tạo bản đồ nền
const osmLayer = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "&copy; OpenStreetMap contributors",
});

const lightLayer = L.tileLayer(
  "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png",
  {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap &copy; CARTO",
  }
);

const map = L.map("map", {
  center: HANOI_CENTER,
  zoom: HANOI_ZOOM,
  layers: [osmLayer],
});

L.control
  .layers(
    { "Bản đồ chuẩn": osmLayer, "Bản đồ nền sáng": lightLayer },
    null,
    { position: "topright" }
  )
  .addTo(map);

const resultLayerGroup = L.featureGroup().addTo(map);

const chatHistory = document.getElementById("chatHistory");
const askForm = document.getElementById("askForm");
const questionInput = document.getElementById("questionInput");
const sendBtn = document.getElementById("sendBtn");
const mapCounter = document.getElementById("mapCounter");

// Thu gọn / mở rộng chú thích
document.getElementById("legendToggle").addEventListener("click", () => {
  const body = document.getElementById("legendBody");
  const arrow = document.getElementById("legendArrow");
  body.classList.toggle("collapsed");
  arrow.textContent = body.classList.contains("collapsed") ? "▲" : "▼";
});

document.getElementById("btnResetView").addEventListener("click", () => {
  map.setView(HANOI_CENTER, HANOI_ZOOM);
});

document.getElementById("btnClearMap").addEventListener("click", () => {
  resultLayerGroup.clearLayers();
  mapCounter.textContent = "Sẵn sàng • Bản đồ Hà Nội";
});

// 3 gợi ý dưới lời chào
document.querySelectorAll(".suggest-card").forEach((btn) => {
  btn.addEventListener("click", () => {
    questionInput.value = btn.dataset.q;
    askForm.dispatchEvent(new Event("submit"));
  });
});

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatAnswerHtml(text) {
  let clean = String(text ?? "")
    .replace(/^>\s?/gm, "")
    .replace(/`/g, "");
  let safe = escapeHtml(clean);
  safe = safe.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  safe = safe.replace(/\*(.+?)\*/g, "<em>$1</em>");
  safe = safe.replace(/\n/g, "<br>");
  return safe;
}

function formatDistance(meters) {
  const n = Number(meters);
  if (Number.isNaN(n)) return String(meters);
  if (n >= 1000) return `${(n / 1000).toFixed(2).replace(".", ",")} km`;
  return `${Math.round(n)} m`;
}

function formatArea(m2) {
  const n = Number(m2);
  if (Number.isNaN(n)) return String(m2);
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2).replace(".", ",")} km²`;
  if (n >= 10_000) return `${(n / 10_000).toFixed(1).replace(".", ",")} ha`;
  return `${Math.round(n).toLocaleString("vi-VN")} m²`;
}

function translateType(val) {
  if (!val) return "";
  const key = String(val).toLowerCase().trim();
  return TYPE_LABELS[key] || String(val);
}

// Dịch động nhãn trường sang tiếng Việt; trả về null nếu là trường kỹ thuật để ẩn khỏi người dùng
function getFriendlyLabel(key) {
  const k = key.toLowerCase();
  if (k.startsWith("_") || HIDDEN_FIELDS.has(k) || k.endsWith("_id") || k.includes("geojson")) {
    return null;
  }
  if (EXACT_LABELS[k]) return EXACT_LABELS[k];
  if (k.includes("ward") || k.includes("phuong")) return "Phường / Xã";
  if (k.includes("dist")) return "Khoảng cách";
  if (k.includes("area")) return "Diện tích";
  if (k.includes("len") || k.includes("dai")) return "Chiều dài";
  if (k.includes("perim") || k.includes("chu_vi")) return "Chu vi";
  if (k.includes("count") || k.includes("so_luong") || k.includes("total")) return "Số lượng";
  if (k.includes("type") || k.includes("loai")) return "Loại hình";
  if (k.includes("surface")) return "Mặt đường";
  if (k.includes("width")) return "Chiều rộng";
  if (k.endsWith("_name")) return "Địa điểm liên quan";
  return null;
}

function formatFieldValue(key, val) {
  if (val === null || val === undefined || String(val).trim() === "") return "";
  const k = key.toLowerCase();
  if (k.includes("type") || k === "amenity" || k === "surface") return translateType(val);
  if (k.includes("dist") || k.includes("len") || k.includes("perim")) return formatDistance(val);
  if (k.includes("area")) return formatArea(val);
  return String(val);
}

function pickPopupTitle(props) {
  for (const key of TITLE_KEY_PRIORITY) {
    if (key in props && props[key] !== null && String(props[key]).trim() !== "") {
      return { titleKey: key, titleText: String(props[key]).trim() };
    }
  }
  // Dự phòng: tìm cột *_name bất kỳ có giá trị
  for (const [k, v] of Object.entries(props)) {
    if (k.toLowerCase().endsWith("_name") && v !== null && String(v).trim() !== "") {
      return { titleKey: k, titleText: String(v).trim() };
    }
  }
  // Nếu đối tượng không có tên trong OSM -> đặt theo loại hình tiếng Việt
  const typeText = translateType(props.type || props.amenity);
  return {
    titleKey: "name",
    titleText: typeText ? `${typeText} (chưa rõ tên)` : "Địa điểm tại Hà Nội",
  };
}

// Popup gọn đẹp, 100% tiếng Việt, không lộ trường kỹ thuật
function buildPopupHtml(props, isRoute) {
  if (isRoute) {
    const roadName = (props.name || "").trim() || "Đoạn đường nội bộ";
    const segLen = props.segment_m !== undefined ? formatDistance(props.segment_m) : "";
    return `
      <div class="user-popup">
        <div class="user-popup-title">${escapeHtml(roadName)}</div>
        ${
          segLen
            ? `<div class="user-popup-row"><span class="user-popup-label">Chiều dài đoạn</span><span class="user-popup-val">${escapeHtml(segLen)}</span></div>`
            : ""
        }
      </div>
    `;
  }

  const { titleKey, titleText } = pickPopupTitle(props);
  const detailRows = [];

  for (const [k, v] of Object.entries(props)) {
    if (k === titleKey) continue;
    const label = getFriendlyLabel(k);
    if (!label) continue;
    const formatted = formatFieldValue(k, v);
    if (!formatted) continue;
    detailRows.push(`
      <div class="user-popup-row">
        <span class="user-popup-label">${escapeHtml(label)}</span>
        <span class="user-popup-val">${escapeHtml(formatted)}</span>
      </div>
    `);
  }

  return `
    <div class="user-popup">
      <div class="user-popup-title">${escapeHtml(titleText)}</div>
      ${detailRows.join("")}
    </div>
  `;
}

function detectPolygonStyle(props) {
  const typeVal = String(props.type || "").toLowerCase();
  if (
    "area_m2" in props ||
    "perimeter_m" in props ||
    "lake_name" in props ||
    ["lake", "river", "reservoir", "water", "pond", "canal"].includes(typeVal)
  ) {
    return { color: "#0284c7", weight: 2, fillColor: "#0ea5e9", fillOpacity: 0.35 };
  }
  if (["park", "forest", "grass", "farmland", "meadow"].includes(typeVal)) {
    return { color: "#15803d", weight: 2, fillColor: "#22c55e", fillOpacity: 0.3 };
  }
  return { color: "#7c3aed", weight: 2, fillColor: "#8b5cf6", fillOpacity: 0.22 };
}

function makeRoutePin(label, color) {
  return L.divIcon({
    className: "",
    html: `<div class="route-marker-label" style="background:${color};">${label}</div>`,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
  });
}

function renderGeoJSONOnMap(geojson, isRoute) {
  resultLayerGroup.clearLayers();

  if (!geojson || !Array.isArray(geojson.features) || geojson.features.length === 0) {
    mapCounter.textContent = "Sẵn sàng • Bản đồ Hà Nội";
    return;
  }

  const geoLayer = L.geoJSON(geojson, {
    pointToLayer: (feature, latlng) =>
      L.circleMarker(latlng, {
        radius: 7,
        fillColor: "#f97316",
        color: "#ffffff",
        weight: 2,
        opacity: 1,
        fillOpacity: 0.95,
      }),
    style: (feature) => {
      const gType = feature.geometry?.type || "";
      if (gType.includes("LineString")) {
        return isRoute
          ? { color: "#2563eb", weight: 6, opacity: 0.92 }
          : { color: "#0284c7", weight: 3.5, opacity: 0.85 };
      }
      if (gType.includes("Polygon")) {
        return detectPolygonStyle(feature.properties || {});
      }
      return {};
    },
    onEachFeature: (feature, layer) => {
      layer.bindPopup(buildPopupHtml(feature.properties || {}, isRoute));
    },
  });

  geoLayer.addTo(resultLayerGroup);

  if (isRoute) {
    const lineCoords = [];
    geojson.features.forEach((f) => {
      const g = f.geometry;
      if (!g) return;
      if (g.type === "LineString" && g.coordinates.length) {
        lineCoords.push(...g.coordinates);
      } else if (g.type === "MultiLineString") {
        g.coordinates.forEach((seg) => lineCoords.push(...seg));
      }
    });

    if (lineCoords.length >= 2) {
      const first = lineCoords[0];
      const last = lineCoords[lineCoords.length - 1];
      L.marker([first[1], first[0]], { icon: makeRoutePin("A", "#16a34a") })
        .bindPopup('<div class="user-popup"><div class="user-popup-title">Điểm xuất phát</div></div>')
        .addTo(resultLayerGroup);
      L.marker([last[1], last[0]], { icon: makeRoutePin("B", "#dc2626") })
        .bindPopup('<div class="user-popup"><div class="user-popup-title">Điểm đích đến</div></div>')
        .addTo(resultLayerGroup);
    }
  }

  const bounds = resultLayerGroup.getBounds();
  if (bounds.isValid()) {
    map.fitBounds(bounds, { padding: [45, 45], maxZoom: 16 });
  }

  const count = geojson.features.length;
  mapCounter.textContent = isRoute
    ? "Đang hiển thị tuyến đường ngắn nhất"
    : `Đang hiển thị ${count} đối tượng trên bản đồ`;
}

function appendUserMessage(text) {
  const div = document.createElement("div");
  div.className = "msg msg-user";
  div.textContent = text;
  chatHistory.appendChild(div);
  chatHistory.scrollTop = chatHistory.scrollHeight;
}

function appendThinkingMessage() {
  const div = document.createElement("div");
  div.className = "msg msg-ai";
  div.innerHTML = `
    <div class="ai-thinking">
      <div class="thinking-dots"><span></span><span></span><span></span></div>
      <span class="thinking-text">${THINKING_PHRASES[0]}</span>
    </div>
  `;
  chatHistory.appendChild(div);
  chatHistory.scrollTop = chatHistory.scrollHeight;

  let step = 0;
  const textEl = div.querySelector(".thinking-text");
  const timer = setInterval(() => {
    step = (step + 1) % THINKING_PHRASES.length;
    if (textEl) textEl.textContent = THINKING_PHRASES[step];
  }, 2200);

  return { el: div, stop: () => clearInterval(timer) };
}

askForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = questionInput.value.trim();
  if (!question) return;

  appendUserMessage(question);
  questionInput.value = "";
  sendBtn.disabled = true;

  const thinking = appendThinkingMessage();

  try {
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });

    const data = await res.json();
    thinking.stop();

    if (!res.ok) {
      thinking.el.className = "msg msg-error";
      thinking.el.textContent = data.detail || "Không thể kết nối máy chủ lúc này.";
      return;
    }

    if (data.status === "sql_error") {
      thinking.el.className = "msg msg-error";
      thinking.el.textContent = data.error;
      return;
    }

    // Chỉ hiển thị câu trả lời tự nhiên (không chèn bảng thô vào khung chat)
    thinking.el.innerHTML = `<div>${formatAnswerHtml(data.answer)}</div>`;

    renderGeoJSONOnMap(data.geojson, data.is_route);
  } catch (err) {
    thinking.stop();
    thinking.el.className = "msg msg-error";
    thinking.el.textContent = "Mất kết nối tới máy chủ. Bạn thử gửi lại câu hỏi nhé.";
  } finally {
    sendBtn.disabled = false;
    chatHistory.scrollTop = chatHistory.scrollHeight;
    questionInput.focus();
  }
});