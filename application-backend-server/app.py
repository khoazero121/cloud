from flask import Flask, jsonify, request, render_template_string
import time, requests, os, json, threading, socket
from io import BytesIO
from jose import jwt

ISSUER   = os.getenv("OIDC_ISSUER",   "http://authentication-identity-server:8080/realms/master")
AUDIENCE = os.getenv("OIDC_AUDIENCE", "myapp")
JWKS_URL = f"{ISSUER}/protocol/openid-connect/certs"
DB_HOST  = os.getenv("DB_HOST", "relational-database-server")
DB_USER  = os.getenv("DB_USER", "root")
DB_PASS  = os.getenv("DB_PASS", "root")
DNS_HOST = os.getenv("DNS_HOST", "internal-dns-server")
DNS_PORT = int(os.getenv("DNS_PORT", "53"))
MINIO_ENDPOINT   = os.getenv("MINIO_ENDPOINT",   "object-storage-server:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin")

STUDENTS_JSON_PATH = os.getenv("STUDENTS_JSON", "students.json")
_JSON_LOCK = threading.Lock()

_JWKS = None
_TS   = 0

SERVICES = [
    {"name": "Web Frontend 1",  "host": "web-frontend-server",                 "port": 80},
    {"name": "Web Frontend 2",  "host": "web-frontend-server2",                "port": 80},
    {"name": "App Backend",     "host": "application-backend-server",          "port": 8081},
    {"name": "MariaDB",         "host": "relational-database-server",          "port": 3306},
    {"name": "Keycloak",        "host": "authentication-identity-server",      "port": 8080},
    {"name": "MinIO API",       "host": "object-storage-server",               "port": 9000},
    {"name": "MinIO Console",   "host": "object-storage-server",               "port": 9001},
    {"name": "DNS",             "host": "internal-dns-server",                 "port": 53},
    {"name": "Prometheus",      "host": "monitoring-prometheus-server",        "port": 9090},
    {"name": "Node Exporter",   "host": "monitoring-node-exporter-server",     "port": 9100},
    {"name": "Grafana",         "host": "monitoring-grafana-dashboard-server", "port": 3000},
    {"name": "API Gateway",     "host": "api-gateway-proxy-server",            "port": 80},
]


def get_jwks():
    global _JWKS, _TS
    now = time.time()
    if not _JWKS or now - _TS > 600:
        try:
            _JWKS = requests.get(JWKS_URL, timeout=5).json()
            _TS   = now
        except Exception:
            pass
    return _JWKS


def _read_json_students():
    with open(STUDENTS_JSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_json_students(data):
    tmp = STUDENTS_JSON_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STUDENTS_JSON_PATH)


def _next_json_id(data):
    return (max((int(s.get("id", 0)) for s in data), default=0) + 1) if data else 1


def _db_conn(database="studentdb"):
    import pymysql
    return pymysql.connect(
        host=DB_HOST, user=DB_USER, password=DB_PASS,
        database=database, charset="utf8mb4", connect_timeout=5,
        autocommit=True,
    )


def _db_conn_no_db():
    import pymysql
    return pymysql.connect(
        host=DB_HOST, user=DB_USER, password=DB_PASS,
        charset="utf8mb4", connect_timeout=5, autocommit=True,
    )


def _minio_client():
    from minio import Minio
    return Minio(MINIO_ENDPOINT, access_key=MINIO_ACCESS_KEY,
                 secret_key=MINIO_SECRET_KEY, secure=False)


app = Flask(__name__)


INDEX_HTML = r"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>MyMiniCloud — Backend Admin</title>
<script src="https://cdn.tailwindcss.com"></script>
<style>
  body { font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  .badge { padding: 2px 8px; border-radius: 9999px; font-size: 11px; font-weight: 600; }
  .dot { width: 10px; height: 10px; border-radius: 9999px; display: inline-block; }
  .dot-up  { background: #10b981; box-shadow: 0 0 6px #10b98188; }
  .dot-down{ background: #ef4444; box-shadow: 0 0 6px #ef444488; }
  .dot-idle{ background: #cbd5e1; }
  .modal-backdrop { background: rgba(15,23,42,0.5); }
</style>
</head>
<body class="bg-slate-50 min-h-screen text-slate-800">

<header class="bg-gradient-to-r from-indigo-600 to-purple-600 text-white shadow-lg">
  <div class="max-w-7xl mx-auto px-6 py-5 flex items-center justify-between">
    <div>
      <h1 class="text-2xl font-bold">☁️ MyMiniCloud — Backend Admin</h1>
      <p class="text-indigo-100 text-sm">Flask API · CRUD · Database · DNS · Network · Storage</p>
    </div>
    <div class="flex gap-2 text-xs">
      <span class="badge bg-white/20">All-in-one Dashboard</span>
    </div>
  </div>
</header>

<main class="max-w-7xl mx-auto px-6 py-8 space-y-8">

  <div class="flex gap-1 border-b border-slate-200 overflow-x-auto whitespace-nowrap">
    <button data-tab="db"       class="tab px-4 py-2 font-semibold border-b-2">📊 Students DB</button>
    <button data-tab="json"     class="tab px-4 py-2 font-semibold border-b-2">📄 Students JSON</button>
    <button data-tab="sql"      class="tab px-4 py-2 font-semibold border-b-2">💾 Database Console</button>
    <button data-tab="network"  class="tab px-4 py-2 font-semibold border-b-2">🌐 Network & DNS</button>
    <button data-tab="storage"  class="tab px-4 py-2 font-semibold border-b-2">📦 Object Storage</button>
    <button data-tab="api"      class="tab px-4 py-2 font-semibold border-b-2">🔧 API Test</button>
  </div>

  <section data-panel="db">
    <div class="bg-white rounded-xl shadow-md p-6 mb-6">
      <h2 class="text-lg font-bold mb-4">Thêm sinh viên vào Database</h2>
      <form id="form-db" class="grid grid-cols-1 md:grid-cols-5 gap-3">
        <input name="student_id" placeholder="Student ID (VD: 52400001)" required
          class="border border-slate-300 rounded px-3 py-2 focus:ring-2 focus:ring-indigo-500 focus:outline-none"/>
        <input name="fullname" placeholder="Họ tên" required
          class="border border-slate-300 rounded px-3 py-2 focus:ring-2 focus:ring-indigo-500 focus:outline-none"/>
        <input name="dob" type="date" required
          class="border border-slate-300 rounded px-3 py-2 focus:ring-2 focus:ring-indigo-500 focus:outline-none"/>
        <input name="major" placeholder="Ngành" required
          class="border border-slate-300 rounded px-3 py-2 focus:ring-2 focus:ring-indigo-500 focus:outline-none"/>
        <button type="submit" class="bg-indigo-600 hover:bg-indigo-700 text-white rounded px-4 py-2 font-semibold">➕ Thêm</button>
      </form>
    </div>
    <div class="bg-white rounded-xl shadow-md overflow-hidden">
      <div class="flex items-center justify-between p-4 border-b border-slate-200">
        <h2 class="text-lg font-bold">Danh sách sinh viên (MariaDB)</h2>
        <button onclick="loadDB()" class="bg-slate-100 hover:bg-slate-200 rounded px-3 py-1 text-sm">🔄 Tải lại</button>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="bg-slate-100 text-slate-600 text-left">
            <tr>
              <th class="px-4 py-3">#</th><th class="px-4 py-3">Student ID</th>
              <th class="px-4 py-3">Full Name</th><th class="px-4 py-3">DOB</th>
              <th class="px-4 py-3">Major</th><th class="px-4 py-3 text-right">Hành động</th>
            </tr>
          </thead>
          <tbody id="tbody-db" class="divide-y divide-slate-100"></tbody>
        </table>
      </div>
    </div>
  </section>

  <section data-panel="json" class="hidden">
    <div class="bg-white rounded-xl shadow-md p-6 mb-6">
      <h2 class="text-lg font-bold mb-4">Thêm sinh viên vào JSON file</h2>
      <form id="form-json" class="grid grid-cols-1 md:grid-cols-4 gap-3">
        <input name="name" placeholder="Tên" required
          class="border border-slate-300 rounded px-3 py-2 focus:ring-2 focus:ring-emerald-500 focus:outline-none"/>
        <input name="major" placeholder="Ngành" required
          class="border border-slate-300 rounded px-3 py-2 focus:ring-2 focus:ring-emerald-500 focus:outline-none"/>
        <input name="gpa" type="number" step="0.01" min="0" max="4" placeholder="GPA" required
          class="border border-slate-300 rounded px-3 py-2 focus:ring-2 focus:ring-emerald-500 focus:outline-none"/>
        <button type="submit" class="bg-emerald-600 hover:bg-emerald-700 text-white rounded px-4 py-2 font-semibold">➕ Thêm</button>
      </form>
    </div>
    <div class="bg-white rounded-xl shadow-md overflow-hidden">
      <div class="flex items-center justify-between p-4 border-b border-slate-200">
        <h2 class="text-lg font-bold">Danh sách sinh viên (JSON)</h2>
        <button onclick="loadJSON()" class="bg-slate-100 hover:bg-slate-200 rounded px-3 py-1 text-sm">🔄 Tải lại</button>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="bg-slate-100 text-slate-600 text-left">
            <tr>
              <th class="px-4 py-3">ID</th><th class="px-4 py-3">Name</th>
              <th class="px-4 py-3">Major</th><th class="px-4 py-3">GPA</th>
              <th class="px-4 py-3 text-right">Hành động</th>
            </tr>
          </thead>
          <tbody id="tbody-json" class="divide-y divide-slate-100"></tbody>
        </table>
      </div>
    </div>
  </section>

  <section data-panel="sql" class="hidden">
    <div class="bg-white rounded-xl shadow-md p-6 mb-6">
      <div class="flex items-center justify-between mb-4">
        <h2 class="text-lg font-bold">SQL Console — MariaDB</h2>
        <button onclick="loadDatabases()" class="bg-slate-100 hover:bg-slate-200 rounded px-3 py-1 text-sm">🔄 Tải DB</button>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-4 gap-3 mb-4">
        <select id="sql-db" class="border border-slate-300 rounded px-3 py-2">
          <option value="">(không chọn DB)</option>
        </select>
        <button onclick="runSQL('SHOW DATABASES')" class="bg-slate-100 hover:bg-slate-200 rounded px-3 py-2 text-sm">SHOW DATABASES</button>
        <button onclick="runSQL('SHOW TABLES')" class="bg-slate-100 hover:bg-slate-200 rounded px-3 py-2 text-sm">SHOW TABLES</button>
        <button onclick="runSQL('SELECT * FROM notes')" class="bg-slate-100 hover:bg-slate-200 rounded px-3 py-2 text-sm">SELECT notes</button>
      </div>
      <textarea id="sql-input" rows="4" placeholder="SELECT * FROM students;"
        class="w-full border border-slate-300 rounded px-3 py-2 font-mono text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"></textarea>
      <div class="flex gap-2 mt-3">
        <button onclick="runSQL()" class="bg-indigo-600 hover:bg-indigo-700 text-white rounded px-5 py-2 font-semibold">▶️ Run</button>
        <button onclick="document.getElementById('sql-input').value=''" class="bg-slate-100 hover:bg-slate-200 rounded px-4 py-2 text-sm">Clear</button>
      </div>
    </div>
    <div class="bg-white rounded-xl shadow-md overflow-hidden">
      <div class="p-4 border-b border-slate-200 flex items-center justify-between">
        <h2 class="text-lg font-bold">Kết quả</h2>
        <span id="sql-meta" class="text-xs text-slate-500"></span>
      </div>
      <div id="sql-result" class="p-4 overflow-x-auto">
        <p class="text-slate-400 text-sm">Chưa có kết quả.</p>
      </div>
    </div>
  </section>

  <section data-panel="network" class="hidden">
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div class="bg-white rounded-xl shadow-md p-6">
        <div class="flex items-center justify-between mb-4">
          <h2 class="text-lg font-bold">🔗 Container Connectivity</h2>
          <button onclick="checkAllServices()" class="bg-indigo-600 hover:bg-indigo-700 text-white rounded px-4 py-1.5 text-sm font-semibold">Check All</button>
        </div>
        <div id="services-list" class="space-y-2"></div>
      </div>
      <div class="bg-white rounded-xl shadow-md p-6">
        <h2 class="text-lg font-bold mb-4">🔎 Internal DNS Lookup</h2>
        <form id="form-dns" class="space-y-3">
          <input id="dns-name" name="name" placeholder="VD: web-frontend-server.cloud.local" required
            class="w-full border border-slate-300 rounded px-3 py-2 focus:ring-2 focus:ring-indigo-500 focus:outline-none"/>
          <div class="flex gap-2">
            <select id="dns-type" class="border border-slate-300 rounded px-3 py-2">
              <option value="A">A</option>
              <option value="CNAME">CNAME</option>
              <option value="NS">NS</option>
              <option value="SOA">SOA</option>
              <option value="MX">MX</option>
              <option value="TXT">TXT</option>
            </select>
            <button type="submit" class="flex-1 bg-indigo-600 hover:bg-indigo-700 text-white rounded px-4 py-2 font-semibold">Lookup</button>
          </div>
        </form>
        <div class="mt-3 flex gap-2 flex-wrap text-xs">
          <button class="bg-slate-100 hover:bg-slate-200 rounded px-2 py-1" onclick="quickDns('web-frontend-server.cloud.local')">web-frontend-server.cloud.local</button>
          <button class="bg-slate-100 hover:bg-slate-200 rounded px-2 py-1" onclick="quickDns('app-backend.cloud.local')">app-backend.cloud.local</button>
          <button class="bg-slate-100 hover:bg-slate-200 rounded px-2 py-1" onclick="quickDns('ns.cloud.local')">ns.cloud.local</button>
        </div>
        <pre id="dns-result" class="mt-4 bg-slate-900 text-emerald-300 rounded-lg p-4 text-xs overflow-auto max-h-64">Kết quả DNS...</pre>
      </div>
    </div>
  </section>

  <section data-panel="storage" class="hidden">
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <div class="bg-white rounded-xl shadow-md p-6 lg:col-span-1">
        <div class="flex items-center justify-between mb-4">
          <h2 class="text-lg font-bold">📦 Buckets</h2>
          <button onclick="loadBuckets()" class="bg-slate-100 hover:bg-slate-200 rounded px-3 py-1 text-sm">🔄</button>
        </div>
        <form id="form-bucket" class="flex gap-2 mb-4">
          <input name="name" placeholder="Tên bucket mới" required pattern="[a-z0-9\-]{3,63}"
            class="flex-1 border border-slate-300 rounded px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"/>
          <button type="submit" class="bg-indigo-600 hover:bg-indigo-700 text-white rounded px-3 py-2 text-sm">Tạo</button>
        </form>
        <div id="buckets-list" class="space-y-1"></div>
      </div>
      <div class="bg-white rounded-xl shadow-md p-6 lg:col-span-2">
        <div class="flex items-center justify-between mb-4">
          <h2 class="text-lg font-bold">Objects: <span id="current-bucket" class="text-indigo-600 font-mono">—</span></h2>
          <button onclick="loadObjects()" class="bg-slate-100 hover:bg-slate-200 rounded px-3 py-1 text-sm">🔄</button>
        </div>
        <form id="form-upload" class="flex gap-2 mb-4">
          <input type="file" name="file" required
            class="flex-1 border border-slate-300 rounded px-3 py-2 text-sm"/>
          <button type="submit" class="bg-emerald-600 hover:bg-emerald-700 text-white rounded px-4 py-2 text-sm font-semibold">⬆️ Upload</button>
        </form>
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="bg-slate-100 text-slate-600 text-left">
              <tr>
                <th class="px-3 py-2">Name</th><th class="px-3 py-2">Size</th>
                <th class="px-3 py-2">Modified</th><th class="px-3 py-2 text-right"></th>
              </tr>
            </thead>
            <tbody id="objects-list" class="divide-y divide-slate-100"></tbody>
          </table>
        </div>
      </div>
    </div>
  </section>

  <section data-panel="api" class="hidden">
    <div class="bg-white rounded-xl shadow-md p-6">
      <h2 class="text-lg font-bold mb-4">API Endpoints</h2>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
        <button onclick="testAPI('hello')" class="border border-slate-300 rounded-lg p-3 text-left hover:bg-slate-50">
          <div class="font-mono text-sm text-indigo-600 font-semibold">GET /hello</div>
          <div class="text-xs text-slate-500">Kiểm tra backend</div>
        </button>
        <button onclick="testAPI('health')" class="border border-slate-300 rounded-lg p-3 text-left hover:bg-slate-50">
          <div class="font-mono text-sm text-indigo-600 font-semibold">GET /health</div>
          <div class="text-xs text-slate-500">Health check</div>
        </button>
        <button onclick="testAPI('student')" class="border border-slate-300 rounded-lg p-3 text-left hover:bg-slate-50">
          <div class="font-mono text-sm text-indigo-600 font-semibold">GET /student</div>
          <div class="text-xs text-slate-500">JSON students</div>
        </button>
        <button onclick="testAPI('students-db')" class="border border-slate-300 rounded-lg p-3 text-left hover:bg-slate-50">
          <div class="font-mono text-sm text-indigo-600 font-semibold">GET /students-db</div>
          <div class="text-xs text-slate-500">MariaDB students</div>
        </button>
      </div>
      <pre id="api-output" class="mt-4 bg-slate-900 text-emerald-300 rounded-lg p-4 text-xs overflow-auto max-h-96">Response ở đây...</pre>
    </div>
  </section>

</main>

<div id="modal" class="fixed inset-0 hidden items-center justify-center z-50">
  <div class="modal-backdrop absolute inset-0" onclick="closeModal()"></div>
  <div class="relative bg-white rounded-xl shadow-2xl w-full max-w-lg mx-4 p-6">
    <h3 id="modal-title" class="text-lg font-bold mb-4">Chỉnh sửa</h3>
    <div id="modal-body" class="space-y-3"></div>
    <div class="flex justify-end gap-2 mt-6">
      <button onclick="closeModal()" class="bg-slate-100 hover:bg-slate-200 rounded px-4 py-2 text-sm">Hủy</button>
      <button id="modal-save" class="bg-indigo-600 hover:bg-indigo-700 text-white rounded px-4 py-2 text-sm font-semibold">Lưu</button>
    </div>
  </div>
</div>

<div id="toast" class="fixed bottom-6 right-6 hidden px-4 py-3 rounded-lg shadow-lg text-white"></div>

<script>
const BASE = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
const api = (path, opts) => fetch(BASE + path.replace(/^\//, ''), opts);

function toast(msg, ok=true) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = "fixed bottom-6 right-6 px-4 py-3 rounded-lg shadow-lg text-white " + (ok ? "bg-emerald-600" : "bg-rose-600");
  t.classList.remove('hidden');
  setTimeout(() => t.classList.add('hidden'), 2800);
}

const activeTabClass   = "tab px-4 py-2 font-semibold border-b-2 border-indigo-600 text-indigo-600";
const inactiveTabClass = "tab px-4 py-2 font-semibold border-b-2 border-transparent text-slate-500 hover:text-slate-700";

function switchTab(which) {
  document.querySelectorAll('[data-panel]').forEach(el => el.classList.toggle('hidden', el.dataset.panel !== which));
  document.querySelectorAll('.tab').forEach(btn => btn.className = (btn.dataset.tab === which ? activeTabClass : inactiveTabClass));
}
document.querySelectorAll('.tab').forEach(btn => btn.addEventListener('click', () => switchTab(btn.dataset.tab)));
switchTab('db');

function esc(str) {
  return String(str ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

let modalResolve = null;
function openModal(title, fields) {
  return new Promise(resolve => {
    modalResolve = resolve;
    document.getElementById('modal-title').textContent = title;
    document.getElementById('modal-body').innerHTML = fields.map(f => `
      <div>
        <label class="block text-sm text-slate-600 mb-1">${esc(f.label)}</label>
        <input data-key="${esc(f.key)}" type="${f.type || 'text'}" value="${esc(f.value ?? '')}"
          class="w-full border border-slate-300 rounded px-3 py-2 focus:ring-2 focus:ring-indigo-500 focus:outline-none"/>
      </div>`).join('');
    document.getElementById('modal').classList.remove('hidden');
    document.getElementById('modal').classList.add('flex');
    document.getElementById('modal-save').onclick = () => {
      const out = {};
      document.querySelectorAll('#modal-body input').forEach(i => { out[i.dataset.key] = i.value; });
      closeModal();
      modalResolve(out);
    };
  });
}
function closeModal() {
  document.getElementById('modal').classList.add('hidden');
  document.getElementById('modal').classList.remove('flex');
  if (modalResolve) { modalResolve(null); modalResolve = null; }
}

async function loadDB() {
  const tbody = document.getElementById('tbody-db');
  tbody.innerHTML = '<tr><td colspan="6" class="text-center py-6 text-slate-400">Đang tải...</td></tr>';
  try {
    const r = await api('students-db');
    const rows = await r.json();
    if (!Array.isArray(rows)) throw new Error(rows.error || 'Lỗi DB');
    if (!rows.length) { tbody.innerHTML = '<tr><td colspan="6" class="text-center py-6 text-slate-400">Chưa có dữ liệu</td></tr>'; return; }
    tbody.innerHTML = rows.map(s => `
      <tr class="hover:bg-slate-50">
        <td class="px-4 py-3 font-mono text-xs text-slate-500">${s.id}</td>
        <td class="px-4 py-3 font-semibold">${esc(s.student_id)}</td>
        <td class="px-4 py-3">${esc(s.fullname)}</td>
        <td class="px-4 py-3 text-slate-600">${s.dob || ''}</td>
        <td class="px-4 py-3"><span class="badge bg-indigo-100 text-indigo-700">${esc(s.major || '')}</span></td>
        <td class="px-4 py-3 text-right">
          <button onclick='editDB(${JSON.stringify(s)})' class="text-amber-600 hover:text-amber-700 mr-3">✏️ Sửa</button>
          <button onclick="deleteDB(${s.id})" class="text-rose-600 hover:text-rose-700">🗑️ Xoá</button>
        </td>
      </tr>`).join('');
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="6" class="text-center py-6 text-rose-500">${esc(e.message)}</td></tr>`;
  }
}

document.getElementById('form-db').addEventListener('submit', async (e) => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target).entries());
  const r = await api('students-db', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) });
  const j = await r.json();
  if (r.ok) { toast('Đã thêm ✅'); e.target.reset(); loadDB(); } else { toast('Lỗi: ' + (j.error || r.status), false); }
});

async function deleteDB(id) {
  if (!confirm('Xác nhận xoá ID ' + id + '?')) return;
  const r = await api('students-db/' + id, { method: 'DELETE' });
  if (r.ok) { toast('Đã xoá ✅'); loadDB(); } else { toast('Không xoá được', false); }
}

async function editDB(s) {
  const result = await openModal('Sửa sinh viên (DB)', [
    { key: 'student_id', label: 'Student ID', value: s.student_id },
    { key: 'fullname',   label: 'Fullname',   value: s.fullname },
    { key: 'dob',        label: 'DOB',        value: s.dob, type: 'date' },
    { key: 'major',      label: 'Major',      value: s.major },
  ]);
  if (!result) return;
  const r = await api('students-db/' + s.id, { method: 'PUT', headers: {'Content-Type':'application/json'}, body: JSON.stringify(result) });
  if (r.ok) { toast('Cập nhật thành công ✅'); loadDB(); } else { const j = await r.json(); toast('Lỗi: ' + (j.error || r.status), false); }
}

async function loadJSON() {
  const tbody = document.getElementById('tbody-json');
  tbody.innerHTML = '<tr><td colspan="5" class="text-center py-6 text-slate-400">Đang tải...</td></tr>';
  try {
    const r = await api('student');
    const rows = await r.json();
    if (!rows.length) { tbody.innerHTML = '<tr><td colspan="5" class="text-center py-6 text-slate-400">Chưa có dữ liệu</td></tr>'; return; }
    tbody.innerHTML = rows.map(s => `
      <tr class="hover:bg-slate-50">
        <td class="px-4 py-3 font-mono text-xs text-slate-500">${s.id}</td>
        <td class="px-4 py-3 font-semibold">${esc(s.name)}</td>
        <td class="px-4 py-3"><span class="badge bg-emerald-100 text-emerald-700">${esc(s.major)}</span></td>
        <td class="px-4 py-3 text-slate-600">${s.gpa}</td>
        <td class="px-4 py-3 text-right">
          <button onclick='editJSON(${JSON.stringify(s)})' class="text-amber-600 hover:text-amber-700 mr-3">✏️ Sửa</button>
          <button onclick="deleteJSON(${s.id})" class="text-rose-600 hover:text-rose-700">🗑️ Xoá</button>
        </td>
      </tr>`).join('');
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="5" class="text-center py-6 text-rose-500">${esc(e.message)}</td></tr>`;
  }
}

document.getElementById('form-json').addEventListener('submit', async (e) => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target).entries());
  body.gpa = parseFloat(body.gpa);
  const r = await api('student', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) });
  const j = await r.json();
  if (r.ok) { toast('Đã thêm ✅'); e.target.reset(); loadJSON(); } else { toast('Lỗi: ' + (j.error || r.status), false); }
});

async function deleteJSON(id) {
  if (!confirm('Xác nhận xoá ID ' + id + '?')) return;
  const r = await api('student/' + id, { method: 'DELETE' });
  if (r.ok) { toast('Đã xoá ✅'); loadJSON(); } else { toast('Không xoá được', false); }
}

async function editJSON(s) {
  const result = await openModal('Sửa sinh viên (JSON)', [
    { key: 'name',  label: 'Name',  value: s.name },
    { key: 'major', label: 'Major', value: s.major },
    { key: 'gpa',   label: 'GPA',   value: s.gpa, type: 'number' },
  ]);
  if (!result) return;
  result.gpa = parseFloat(result.gpa);
  const r = await api('student/' + s.id, { method: 'PUT', headers: {'Content-Type':'application/json'}, body: JSON.stringify(result) });
  if (r.ok) { toast('Cập nhật thành công ✅'); loadJSON(); } else { const j = await r.json(); toast('Lỗi: ' + (j.error || r.status), false); }
}

async function loadDatabases() {
  try {
    const r = await api('db/databases');
    const j = await r.json();
    const sel = document.getElementById('sql-db');
    const cur = sel.value;
    sel.innerHTML = '<option value="">(không chọn DB)</option>' + (j.databases || []).map(d => `<option value="${esc(d)}">${esc(d)}</option>`).join('');
    if (cur) sel.value = cur;
  } catch (e) { toast('Lỗi: ' + e.message, false); }
}

async function runSQL(overrideSql) {
  const sql = (overrideSql || document.getElementById('sql-input').value).trim();
  const db  = document.getElementById('sql-db').value;
  if (!sql) return toast('Nhập câu SQL', false);
  const t0 = Date.now();
  const r = await api('db/query', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({ sql, database: db }) });
  const j = await r.json();
  const ms = Date.now() - t0;
  const meta = document.getElementById('sql-meta');
  const box  = document.getElementById('sql-result');
  if (!r.ok) {
    meta.textContent = `Lỗi · ${ms}ms`;
    box.innerHTML = `<pre class="bg-rose-50 text-rose-700 rounded p-3 text-sm whitespace-pre-wrap">${esc(j.error || 'Unknown error')}</pre>`;
    return;
  }
  meta.textContent = `${j.rows?.length ?? 0} rows · affected=${j.affected_rows} · ${ms}ms · db=${j.database || '(none)'}`;
  if (!j.rows || j.rows.length === 0) {
    box.innerHTML = `<p class="text-slate-500 text-sm">Không có rows trả về. (affected_rows=${j.affected_rows})</p>`;
    return;
  }
  const cols = Object.keys(j.rows[0]);
  box.innerHTML = `
    <table class="w-full text-sm">
      <thead class="bg-slate-100 text-slate-600 text-left">
        <tr>${cols.map(c => `<th class="px-3 py-2 font-semibold">${esc(c)}</th>`).join('')}</tr>
      </thead>
      <tbody class="divide-y divide-slate-100">
        ${j.rows.map(row => `<tr class="hover:bg-slate-50">${cols.map(c => `<td class="px-3 py-2 font-mono text-xs">${esc(row[c])}</td>`).join('')}</tr>`).join('')}
      </tbody>
    </table>`;
}

async function loadServices() {
  const r = await api('net/services');
  const j = await r.json();
  const box = document.getElementById('services-list');
  box.innerHTML = j.map((s, i) => `
    <div class="flex items-center justify-between border border-slate-200 rounded px-3 py-2">
      <div class="flex items-center gap-3">
        <span class="dot dot-idle" id="dot-${i}"></span>
        <div>
          <div class="font-semibold text-sm">${esc(s.name)}</div>
          <div class="text-xs text-slate-500 font-mono">${esc(s.host)}:${s.port}</div>
        </div>
      </div>
      <button onclick="checkService(${i}, '${esc(s.host)}', ${s.port})" class="bg-slate-100 hover:bg-slate-200 rounded px-3 py-1 text-xs">Check</button>
    </div>`).join('');
  return j;
}

async function checkService(idx, host, port) {
  const dot = document.getElementById('dot-' + idx);
  dot.className = 'dot dot-idle';
  const r = await api(`net/check?host=${encodeURIComponent(host)}&port=${port}`);
  const j = await r.json();
  dot.className = 'dot ' + (j.reachable ? 'dot-up' : 'dot-down');
  dot.title = j.reachable ? `OK (${j.latency_ms}ms, ${j.resolved})` : (j.error || 'down');
}

async function checkAllServices() {
  const services = await loadServices();
  for (let i = 0; i < services.length; i++) {
    await checkService(i, services[i].host, services[i].port);
  }
  toast('Đã check xong tất cả services ✅');
}

document.getElementById('form-dns').addEventListener('submit', async (e) => {
  e.preventDefault();
  const name = document.getElementById('dns-name').value.trim();
  const type = document.getElementById('dns-type').value;
  const box  = document.getElementById('dns-result');
  box.textContent = `DNS ${type} ${name} ...`;
  const r = await api(`dns/lookup?name=${encodeURIComponent(name)}&type=${type}`);
  const j = await r.json();
  box.textContent = JSON.stringify(j, null, 2);
});

function quickDns(name) {
  document.getElementById('dns-name').value = name;
  document.getElementById('form-dns').dispatchEvent(new Event('submit', { cancelable: true }));
}

let currentBucket = null;

async function loadBuckets() {
  const r = await api('storage/buckets');
  const j = await r.json();
  const box = document.getElementById('buckets-list');
  if (j.error) { box.innerHTML = `<p class="text-rose-500 text-sm">${esc(j.error)}</p>`; return; }
  if (!j.buckets?.length) { box.innerHTML = '<p class="text-slate-400 text-sm">Chưa có bucket nào.</p>'; return; }
  box.innerHTML = j.buckets.map(b => `
    <button onclick="selectBucket('${esc(b.name)}')" class="w-full flex items-center justify-between border border-slate-200 rounded px-3 py-2 text-sm hover:bg-slate-50 ${currentBucket === b.name ? 'bg-indigo-50 border-indigo-400' : ''}">
      <span class="font-mono">${esc(b.name)}</span>
      <span class="text-xs text-slate-400">${esc(b.created?.slice(0,10) || '')}</span>
    </button>`).join('');
}

function selectBucket(name) {
  currentBucket = name;
  document.getElementById('current-bucket').textContent = name;
  loadBuckets();
  loadObjects();
}

async function loadObjects() {
  const tbody = document.getElementById('objects-list');
  if (!currentBucket) { tbody.innerHTML = '<tr><td colspan="4" class="text-center py-6 text-slate-400">Chọn 1 bucket ở bên trái</td></tr>'; return; }
  const r = await api(`storage/buckets/${encodeURIComponent(currentBucket)}/objects`);
  const j = await r.json();
  if (j.error) { tbody.innerHTML = `<tr><td colspan="4" class="text-center py-6 text-rose-500">${esc(j.error)}</td></tr>`; return; }
  if (!j.objects?.length) { tbody.innerHTML = '<tr><td colspan="4" class="text-center py-6 text-slate-400">Bucket rỗng</td></tr>'; return; }
  tbody.innerHTML = j.objects.map(o => `
    <tr class="hover:bg-slate-50">
      <td class="px-3 py-2 font-mono text-xs">${esc(o.name)}</td>
      <td class="px-3 py-2 text-slate-600">${formatBytes(o.size)}</td>
      <td class="px-3 py-2 text-slate-500 text-xs">${esc(o.last_modified?.slice(0,19) || '')}</td>
      <td class="px-3 py-2 text-right">
        <button onclick="deleteObject('${esc(o.name)}')" class="text-rose-600 hover:text-rose-700 text-xs">🗑️ Xoá</button>
      </td>
    </tr>`).join('');
}

async function deleteObject(name) {
  if (!confirm('Xoá object ' + name + '?')) return;
  const r = await api(`storage/buckets/${encodeURIComponent(currentBucket)}/objects/${encodeURIComponent(name)}`, { method: 'DELETE' });
  if (r.ok) { toast('Đã xoá ✅'); loadObjects(); } else { toast('Lỗi khi xoá', false); }
}

document.getElementById('form-bucket').addEventListener('submit', async (e) => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target).entries());
  const r = await api('storage/buckets', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) });
  const j = await r.json();
  if (r.ok) { toast('Đã tạo bucket ✅'); e.target.reset(); loadBuckets(); } else { toast('Lỗi: ' + (j.error || r.status), false); }
});

document.getElementById('form-upload').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!currentBucket) return toast('Chọn bucket trước', false);
  const fd = new FormData(e.target);
  const r = await fetch(BASE + `storage/buckets/${encodeURIComponent(currentBucket)}/upload`, { method: 'POST', body: fd });
  const j = await r.json();
  if (r.ok) { toast('Upload thành công ✅'); e.target.reset(); loadObjects(); } else { toast('Lỗi: ' + (j.error || r.status), false); }
});

function formatBytes(n) {
  if (n < 1024) return n + ' B';
  if (n < 1024*1024) return (n/1024).toFixed(1) + ' KB';
  if (n < 1024*1024*1024) return (n/1048576).toFixed(1) + ' MB';
  return (n/1073741824).toFixed(2) + ' GB';
}

async function testAPI(path) {
  const out = document.getElementById('api-output');
  out.textContent = 'GET /' + path + ' ...';
  try {
    const r = await api(path);
    const j = await r.json();
    out.textContent = `GET /${path} → ${r.status}\n\n` + JSON.stringify(j, null, 2);
  } catch (e) { out.textContent = 'Lỗi: ' + e.message; }
}

loadDB();
loadJSON();
loadDatabases();
loadServices();
loadBuckets();
</script>
</body>
</html>
"""


@app.get("/")
def index():
    return render_template_string(INDEX_HTML)


@app.get("/hello")
def hello():
    return jsonify(message="Hello from App Server!", status="ok")


@app.get("/health")
def health():
    return jsonify(status="ok", service="application-backend-server",
                   timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


@app.get("/student")
def student_list():
    try:
        return jsonify(_read_json_students())
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.post("/student")
def student_create():
    body = request.get_json(silent=True) or {}
    name  = (body.get("name")  or "").strip()
    major = (body.get("major") or "").strip()
    try:
        gpa = float(body.get("gpa"))
    except (TypeError, ValueError):
        return jsonify(error="gpa phải là số"), 400
    if not name or not major:
        return jsonify(error="name và major bắt buộc"), 400
    with _JSON_LOCK:
        data = _read_json_students()
        new = {"id": _next_json_id(data), "name": name, "major": major, "gpa": gpa}
        data.append(new)
        _write_json_students(data)
    return jsonify(new), 201


@app.put("/student/<int:sid>")
def student_update(sid):
    body = request.get_json(silent=True) or {}
    with _JSON_LOCK:
        data = _read_json_students()
        for s in data:
            if int(s.get("id")) == sid:
                if "name"  in body: s["name"]  = str(body["name"]).strip()
                if "major" in body: s["major"] = str(body["major"]).strip()
                if "gpa"   in body:
                    try: s["gpa"] = float(body["gpa"])
                    except (TypeError, ValueError):
                        return jsonify(error="gpa phải là số"), 400
                _write_json_students(data)
                return jsonify(s)
    return jsonify(error="Không tìm thấy id"), 404


@app.delete("/student/<int:sid>")
def student_delete(sid):
    with _JSON_LOCK:
        data = _read_json_students()
        new_data = [s for s in data if int(s.get("id")) != sid]
        if len(new_data) == len(data):
            return jsonify(error="Không tìm thấy id"), 404
        _write_json_students(new_data)
    return jsonify(deleted=sid), 200


@app.get("/students-db")
def students_db_list():
    try:
        import pymysql
        conn = _db_conn()
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute("SELECT id, student_id, fullname, DATE_FORMAT(dob,'%Y-%m-%d') AS dob, major FROM students ORDER BY id")
            rows = cur.fetchall()
        conn.close()
        return jsonify(rows)
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.post("/students-db")
def students_db_create():
    body = request.get_json(silent=True) or {}
    student_id = (body.get("student_id") or "").strip()
    fullname   = (body.get("fullname")   or "").strip()
    dob        = (body.get("dob")        or "").strip() or None
    major      = (body.get("major")      or "").strip()
    if not student_id or not fullname:
        return jsonify(error="student_id và fullname bắt buộc"), 400
    try:
        conn = _db_conn()
        with conn.cursor() as cur:
            cur.execute("INSERT INTO students (student_id, fullname, dob, major) VALUES (%s, %s, %s, %s)",
                        (student_id, fullname, dob, major))
            new_id = cur.lastrowid
        conn.close()
        return jsonify(id=new_id, student_id=student_id, fullname=fullname, dob=dob, major=major), 201
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.put("/students-db/<int:sid>")
def students_db_update(sid):
    body = request.get_json(silent=True) or {}
    fields, values = [], []
    for k in ("student_id", "fullname", "dob", "major"):
        if k in body:
            fields.append(f"{k}=%s")
            values.append((body[k] or None) if k == "dob" else body[k])
    if not fields:
        return jsonify(error="Không có trường nào để cập nhật"), 400
    values.append(sid)
    try:
        conn = _db_conn()
        with conn.cursor() as cur:
            cur.execute(f"UPDATE students SET {', '.join(fields)} WHERE id=%s", values)
            if cur.rowcount == 0:
                conn.close()
                return jsonify(error="Không tìm thấy id"), 404
        conn.close()
        return jsonify(updated=sid)
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.delete("/students-db/<int:sid>")
def students_db_delete(sid):
    try:
        conn = _db_conn()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM students WHERE id=%s", (sid,))
            if cur.rowcount == 0:
                conn.close()
                return jsonify(error="Không tìm thấy id"), 404
        conn.close()
        return jsonify(deleted=sid)
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.get("/db/databases")
def db_databases():
    try:
        conn = _db_conn_no_db()
        with conn.cursor() as cur:
            cur.execute("SHOW DATABASES")
            rows = [r[0] for r in cur.fetchall()]
        conn.close()
        return jsonify(databases=rows)
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.get("/db/tables")
def db_tables():
    db = request.args.get("db", "").strip()
    if not db:
        return jsonify(error="Missing db"), 400
    try:
        conn = _db_conn(db)
        with conn.cursor() as cur:
            cur.execute("SHOW TABLES")
            rows = [r[0] for r in cur.fetchall()]
        conn.close()
        return jsonify(database=db, tables=rows)
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.post("/db/query")
def db_query():
    body = request.get_json(silent=True) or {}
    sql  = (body.get("sql") or "").strip().rstrip(";")
    database = body.get("database") or None
    if not sql:
        return jsonify(error="Empty SQL"), 400
    try:
        import pymysql
        conn = _db_conn(database) if database else _db_conn_no_db()
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            affected = cur.execute(sql)
            try:
                rows = cur.fetchall()
            except Exception:
                rows = []
        conn.close()
        safe_rows = []
        for r in rows:
            safe_rows.append({k: (str(v) if hasattr(v, "isoformat") else v) for k, v in r.items()})
        return jsonify(sql=sql, database=database, affected_rows=affected, rows=safe_rows)
    except Exception as e:
        return jsonify(sql=sql, database=database, error=str(e)), 500


@app.get("/dns/lookup")
def dns_lookup():
    import dns.resolver, dns.exception
    name  = request.args.get("name", "").strip()
    rtype = request.args.get("type", "A").upper()
    if not name:
        return jsonify(error="Missing name"), 400
    try:
        dns_ip = socket.gethostbyname(DNS_HOST)
    except Exception as e:
        return jsonify(error=f"Không resolve được DNS server {DNS_HOST}: {e}"), 500
    try:
        resolver = dns.resolver.Resolver(configure=False)
        resolver.nameservers = [dns_ip]
        resolver.port = DNS_PORT
        resolver.timeout = 3
        resolver.lifetime = 5
        answers = resolver.resolve(name, rtype)
        records = [str(a) for a in answers]
        return jsonify(name=name, type=rtype, server=DNS_HOST, dns_ip=dns_ip, records=records)
    except dns.resolver.NXDOMAIN:
        return jsonify(name=name, type=rtype, server=DNS_HOST, error="NXDOMAIN"), 404
    except dns.resolver.NoAnswer:
        return jsonify(name=name, type=rtype, server=DNS_HOST, error="No answer"), 404
    except Exception as e:
        return jsonify(name=name, type=rtype, error=str(e)), 500


@app.get("/net/services")
def net_services():
    return jsonify(SERVICES)


@app.get("/net/check")
def net_check():
    host = request.args.get("host", "").strip()
    try:
        port = int(request.args.get("port", "80"))
    except ValueError:
        return jsonify(error="Invalid port"), 400
    if not host:
        return jsonify(error="Missing host"), 400
    try:
        resolved = socket.gethostbyname(host)
    except Exception as e:
        return jsonify(host=host, port=port, reachable=False, error=f"DNS fail: {e}")
    t0 = time.time()
    try:
        s = socket.create_connection((host, port), timeout=3)
        s.close()
        ms = int((time.time() - t0) * 1000)
        return jsonify(host=host, port=port, reachable=True, resolved=resolved, latency_ms=ms)
    except Exception as e:
        ms = int((time.time() - t0) * 1000)
        return jsonify(host=host, port=port, reachable=False, resolved=resolved, error=str(e), latency_ms=ms)


@app.get("/storage/buckets")
def storage_buckets():
    try:
        client = _minio_client()
        buckets = client.list_buckets()
        return jsonify(buckets=[{"name": b.name, "created": str(b.creation_date)} for b in buckets])
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.post("/storage/buckets")
def storage_create_bucket():
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return jsonify(error="Missing name"), 400
    try:
        client = _minio_client()
        if client.bucket_exists(name):
            return jsonify(error="Bucket đã tồn tại"), 409
        client.make_bucket(name)
        return jsonify(ok=True, name=name), 201
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.get("/storage/buckets/<bucket>/objects")
def storage_list_objects(bucket):
    try:
        client = _minio_client()
        objs = list(client.list_objects(bucket, recursive=True))
        return jsonify(bucket=bucket, objects=[
            {"name": o.object_name, "size": o.size, "last_modified": str(o.last_modified)}
            for o in objs
        ])
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.post("/storage/buckets/<bucket>/upload")
def storage_upload(bucket):
    if "file" not in request.files:
        return jsonify(error="No file uploaded"), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify(error="No filename"), 400
    try:
        client = _minio_client()
        data = f.read()
        client.put_object(bucket, f.filename, BytesIO(data), len(data),
                          content_type=f.content_type or "application/octet-stream")
        return jsonify(ok=True, bucket=bucket, filename=f.filename, size=len(data)), 201
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.delete("/storage/buckets/<bucket>/objects/<path:objname>")
def storage_delete_object(bucket, objname):
    try:
        client = _minio_client()
        client.remove_object(bucket, objname)
        return jsonify(ok=True, bucket=bucket, object=objname)
    except Exception as e:
        return jsonify(error=str(e)), 500


@app.get("/secure")
def secure():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return jsonify(error="Missing Bearer token"), 401
    token = auth.split(" ", 1)[1]
    try:
        jwks = get_jwks()
        if not jwks:
            return jsonify(error="JWKS not available"), 503
        payload = jwt.decode(token, jwks, algorithms=["RS256"], audience=AUDIENCE, issuer=ISSUER)
        return jsonify(message="Secure resource OK", preferred_username=payload.get("preferred_username"))
    except Exception as e:
        return jsonify(error=str(e)), 401


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8081, debug=False)
