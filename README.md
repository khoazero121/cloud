# ☁️ MyMiniCloud — Hệ thống MiniCloud Mô Phỏng

> 9 containers · 1 Docker network · Docker Compose · Mô phỏng AWS/Azure/GCP

---

## 📁 Cấu trúc thư mục

```
hotenSVminiclouddemo/
├── docker-compose.yml
├── README.md
├── web-frontend-server/          # 1. Nginx static site
│   ├── Dockerfile
│   ├── conf.default
│   └── html/
│       ├── index.html
│       └── blog/
│           ├── index.html
│           ├── blog1.html
│           ├── blog2.html
│           └── blog3.html
├── web-frontend-server2/         # Ext.10 Load Balancer target
├── application-backend-server/   # 2. Flask REST API
│   ├── Dockerfile
│   ├── app.py
│   └── students.json
├── relational-database-server/   # 3. MariaDB
│   └── init/
│       └── 001_init.sql
├── authentication-identity-server/  # 4. Keycloak (no files needed)
├── object-storage-server/        # 5. MinIO
│   └── data/
├── internal-dns-server/          # 6. Bind9
│   ├── named.conf.options
│   ├── named.conf.local
│   └── db.cloud.local
├── monitoring-prometheus-server/ # 7. Prometheus
│   └── prometheus.yml
├── monitoring-grafana-dashboard-server/  # 8. Grafana (no files needed)
└── api-gateway-proxy-server/     # 9. Nginx Reverse Proxy + LB
    └── nginx.conf
```

---

## 🚀 Khởi động hệ thống

```bash
# 1. Vào thư mục dự án
cd hotenSVminiclouddemo

# 2. Xoá container cũ (nếu cần)
docker rm -f $(docker ps -aq)

# 3. Build và khởi động tất cả
docker compose build --no-cache
docker compose up -d

# 4. Kiểm tra trạng thái
docker compose ps
```

---

## 🧪 Kiểm thử từng Server

### 1️⃣ Web Frontend Server (port 8080)
```bash
curl -I http://localhost:8080/
curl -I http://localhost:8080/blog/
# Mở trình duyệt: http://localhost:8080
```

### 2️⃣ Application Backend Server (port 8085)
```bash
curl http://localhost:8085/hello
curl http://localhost/api/hello
```

### 3️⃣ Relational Database Server (port 3306)
```bash
docker run -it --rm --network cloud-net mysql:8 \
  sh -lc 'mysql -h relational-database-server -uroot -proot \
  -e "USE minicloud; SHOW TABLES; SELECT * FROM notes;"'
```

### 4️⃣ Authentication Identity Server — Keycloak (port 8081)
```
Mở trình duyệt: http://localhost:8081
Username: admin / Password: admin
```

### 5️⃣ Object Storage Server — MinIO (port 9001)
```
Mở trình duyệt: http://localhost:9001
Username: minioadmin / Password: minioadmin
```

### 6️⃣ Internal DNS Server (port 1053)
```bash
dig @127.0.0.1 -p 1053 web-frontend-server.cloud.local +short
# Kỳ vọng: 10.10.10.10
```

### 7️⃣ Monitoring — Prometheus (port 9090)
```
Mở trình duyệt: http://localhost:9090
Vào: Status → Targets → xem monitoring-node-exporter-server:9100 UP
```

### 8️⃣ Monitoring — Grafana (port 3000)
```
Mở trình duyệt: http://localhost:3000
Username: admin / Password: admin
Add datasource → Prometheus → URL: http://monitoring-prometheus-server:9090
Import dashboard ID: 1860 (Node Exporter Full)
```

### 9️⃣ API Gateway / Reverse Proxy (port 80)
```bash
curl -I http://localhost/
curl -s  http://localhost/api/hello
curl -I  http://localhost/auth/
```

### 🔟 Ping kiểm tra mạng nội bộ
```bash
docker exec -it api-gateway-proxy-server sh -c "
  ping -c 3 web-frontend-server &&
  ping -c 3 application-backend-server &&
  ping -c 3 relational-database-server &&
  ping -c 3 authentication-identity-server &&
  ping -c 3 object-storage-server &&
  ping -c 3 internal-dns-server &&
  ping -c 3 monitoring-prometheus-server &&
  ping -c 3 monitoring-grafana-dashboard-server
"
```

---

## 🔧 Phần Mở Rộng (Extension)

| # | Server | Yêu cầu | Kiểm thử |
|---|--------|---------|---------|
| 1 | Web | Blog 3 bài HTML | http://localhost:8080/blog/ |
| 2 | App | API /student JSON | http://localhost/api/student |
| 3 | DB | CSDL studentdb + bảng students | docker exec db query |
| 4 | Keycloak | Realm + client + user | http://localhost:8081 |
| 5 | MinIO | Upload avatar + PDF | http://localhost:9001 |
| 6 | DNS | Thêm bản ghi + test dig | dig @127.0.0.1 -p 1053 |
| 7 | Prometheus | Scrape target web + app | http://localhost:9090/targets |
| 8 | Grafana | Dashboard 3 biểu đồ | http://localhost:3000 |
| 9 | Proxy | Route /student/ → backend | curl http://localhost/student/ |
| 10 | Load Balancer | Round Robin web1 + web2 | curl http://localhost/ (nhiều lần) |

### Extension 2 — API /student
```bash
curl http://localhost/api/student
curl http://localhost:8085/student
```

### Extension 3 — DB studentdb
```bash
docker run -it --rm --network cloud-net mysql:8 \
  sh -lc 'mysql -h relational-database-server -uroot -proot \
  -e "USE studentdb; SELECT * FROM students;"'
```
Hoặc qua Flask:
```bash
curl http://localhost/api/students-db
```

### Extension 6 — DNS bản ghi mở rộng
```bash
dig @127.0.0.1 -p 1053 app-backend.cloud.local +short
dig @127.0.0.1 -p 1053 minio.cloud.local +short
dig @127.0.0.1 -p 1053 keycloak.cloud.local +short
```

### Extension 9 — Route /student/
```bash
curl http://localhost/student/
```

### Extension 10 — Load Balancer Round Robin
```bash
# Chạy nhiều lần, sẽ thấy luân phiên giữa Server 1 và Server 2
for i in $(seq 1 6); do curl -s http://localhost/ | grep -o 'Node 2\|MiniCloud — Home' ; done
```

---

## 🌐 Port Map

| Port | Service |
|------|---------|
| 80   | Reverse Proxy / Load Balancer |
| 3000 | Grafana Dashboard |
| 3306 | MariaDB |
| 8080 | Web Frontend Server 1 |
| 8081 | Keycloak Auth |
| 8082 | Web Frontend Server 2 |
| 8085 | Flask App Backend |
| 9000 | MinIO S3 API |
| 9001 | MinIO Console |
| 9090 | Prometheus |
| 9100 | Node Exporter |
| 1053 | DNS (UDP) |

---

## 📦 Push lên Docker Hub

```bash
docker login
docker tag hotensv/web:dev  <your_dockerhub>/myminicloud-web:latest
docker push <your_dockerhub>/myminicloud-web:latest

docker tag hotensv/app:dev  <your_dockerhub>/myminicloud-app:latest
docker push <your_dockerhub>/myminicloud-app:latest
```

## ☁️ Deploy lên AWS EC2

```bash
# Trên EC2 Ubuntu
sudo apt update && sudo apt install -y docker.io docker-compose-plugin
sudo usermod -aG docker ubuntu
# Clone/upload project rồi:
docker compose up -d
# Truy cập qua: http://<EC2_PUBLIC_IP>:8080
```
