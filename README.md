# BuiDucHuy_NguyenThienTri_NguyenAnhKhoa — MiniCloud

> 9 containers · 1 Docker network · Docker Compose · Mô phỏng AWS/Azure/GCP

---

## Cấu trúc thư mục

```
BuiDucHuy_NguyenThienTri_NguyenAnhKhoa_miniclouddemo/
├── docker-compose.yml
├── README.md
├── web-frontend-server/              # 1. Nginx static site
│   ├── Dockerfile
│   ├── conf.default
│   └── html/
│       ├── index.html
│       └── blog/
│           ├── index.html
│           ├── blog1.html
│           ├── blog2.html
│           └── blog3.html
├── web-frontend-server2/             # Ext.10 Load Balancer Node 2
├── application-backend-server/       # 2. Flask REST API
│   ├── Dockerfile
│   ├── app.py
│   └── students.json
├── relational-database-server/       # 3. MariaDB
│   └── init/001_init.sql
├── authentication-identity-server/   # 4. Keycloak
├── object-storage-server/data/       # 5. MinIO
├── internal-dns-server/              # 6. Bind9
│   ├── named.conf.options
│   ├── named.conf.local
│   └── db.cloud.local
├── monitoring-prometheus-server/     # 7. Prometheus
│   └── prometheus.yml
├── monitoring-grafana-dashboard-server/  # 8. Grafana
└── api-gateway-proxy-server/         # 9. Nginx Reverse Proxy + LB
    └── nginx.conf
```

---
## Kiểm thử từng Server

### Web Frontend Server — port 8080
```powershell
Invoke-WebRequest -Method Head -Uri http://localhost:8080/
Invoke-WebRequest -Method Head -Uri http://localhost:8080/blog/
# Mở trình duyệt: http://localhost:8080
```

### Application Backend Server — port 8085
```powershell
Invoke-RestMethod http://localhost:8085/hello
Invoke-RestMethod http://localhost/api/hello
```

### Relational Database Server — port 3306
```powershell
docker exec -it relational-database-server mariadb -uroot -proot -e "USE minicloud; SHOW TABLES; SELECT * FROM notes;"
```

### Authentication Identity Server — Keycloak port 8081
```powershell
# Kiểm tra bằng lệnh
Invoke-WebRequest -Uri http://localhost:8081/ -UseBasicParsing
# Mở trình duyệt: http://localhost:8081
# Username: admin / Password: admin
```

### Object Storage Server — MinIO port 9001
```
Mở trình duyệt: http://localhost:9001
Username: minioadmin
Password: minioadmin
```

### Internal DNS Server — port 1053
```
Chạy CMD (không dùng PowerShell):
sudo docker exec internal-dns-server sh -c "echo 'include \"/etc/bind/named.conf.local\";' >> /etc/bind/named.conf"
sudo docker restart internal-dns-server
sudo docker run --rm --network cloud-net alpine nslookup web-frontend-server.cloud.local internal-dns-server
```

### Monitoring — Prometheus port 9090
```
Mở trình duyệt: http://localhost:9090
Vào: Status → Targets
Kiểm tra: monitoring-node-exporter-server:9100 → UP
```

### Monitoring — Grafana port 3000
```
Mở trình duyệt: http://localhost:3000
Username: admin / Password: admin
Add datasource → Prometheus → URL: http://monitoring-prometheus-server:9090
Import dashboard ID: 1860 (Node Exporter Full)
```

### API Gateway / Reverse Proxy — port 80
```powershell
Invoke-WebRequest -Method Head -Uri http://localhost/
Invoke-RestMethod http://localhost/api/hello
# Keycloak trực tiếp:
Invoke-WebRequest -Uri http://localhost:8081/ -UseBasicParsing
```

### Ping kiểm tra mạng nội bộ
```powershell
# Cài ping rồi test tất cả server trong 1 lệnh
docker exec -it api-gateway-proxy-server sh -c "apt-get update -qq && apt-get install -y iputils-ping -qq && ping -c 3 web-frontend-server && ping -c 3 application-backend-server && ping -c 3 relational-database-server && ping -c 3 authentication-identity-server && ping -c 3 object-storage-server && ping -c 3 internal-dns-server && ping -c 3 monitoring-prometheus-server && ping -c 3 monitoring-grafana-dashboard-server"
```

---

## Phần Mở Rộng (Extension)

| # | Server | Yêu cầu | Kiểm thử |
|---|--------|---------|---------|
| 1 | Web | Blog 3 bài HTML | http://localhost:8080/blog/ |
| 2 | App | API /student JSON | http://localhost/api/student |
| 3 | DB | CSDL studentdb + bảng students | PowerShell bên dưới |
| 4 | Keycloak | Realm + client + 2 user | http://localhost:8081 |
| 5 | MinIO | Upload avatar + PDF | http://localhost:9001 |
| 6 | DNS | Thêm bản ghi + test | CMD bên dưới |
| 7 | Prometheus | Scrape target web + app | http://localhost:9090/targets |
| 8 | Grafana | Dashboard 3 biểu đồ | http://localhost:3000 |
| 9 | Proxy | Route /student/ → backend | PowerShell bên dưới |
| 10 | Load Balancer | Round Robin web1 + web2 | PowerShell bên dưới |

### Extension 2 — API /student
```powershell
Invoke-RestMethod http://localhost/api/student
Invoke-RestMethod http://localhost:8085/student
```

### Extension 3 — DB studentdb
```powershell
docker exec -it relational-database-server mariadb -uroot -proot -e "USE studentdb; SELECT * FROM students;"

# Hoặc qua Flask API:
Invoke-RestMethod http://localhost/api/students-db
```

### Extension 6 — DNS bản ghi mở rộng (chạy CMD)
```cmd
sudo docker run --rm --network cloud-net alpine nslookup application-backend-server.cloud.local internal-dns-server
sudo docker run --rm --network cloud-net alpine nslookup relational-database-server.cloud.local internal-dns-server
sudo docker run --rm --network cloud-net alpine nslookup authentication-identity-server.cloud.local internal-dns-server
sudo docker run --rm --network cloud-net alpine nslookup object-storage-server.cloud.local internal-dns-server
sudo docker run --rm --network cloud-net alpine nslookup monitoring-prometheus-server.cloud.local internal-dns-server
sudo docker run --rm --network cloud-net alpine nslookup monitoring-grafana-dashboard-server.cloud.local internal-dns-server
sudo docker run --rm --network cloud-net alpine nslookup api-gateway-proxy-server.cloud.local internal-dns-server
```

### Extension 9 — Route /student/
```powershell
Invoke-RestMethod http://localhost/student/
```

### Extension 10 — Load Balancer Round Robin
```powershell
1..6 | ForEach-Object {
    $r = Invoke-WebRequest http://localhost/
    if ($r.Content -match "Node 2") { "Request $_ → Server 2" } else { "Request $_ → Server 1" }
}
```

---

## Port Map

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

## Push lên Docker Hub (PowerShell)

```powershell
docker login

docker tag buiduchuy_nguyenthientri_nguyenanhkhoa_miniclouddemo/web:dev genzi2006/myminicloud-web:latest
docker push genzi2006/myminicloud-web:latest

docker tag buiduchuy_nguyenthientri_nguyenanhkhoa_miniclouddemo/web2:dev genzi2006/myminicloud-web2:latest
docker push genzi2006/myminicloud-web2:latest

docker tag buiduchuy_nguyenthientri_nguyenanhkhoa_miniclouddemo/app:dev genzi2006/myminicloud-app:latest
docker push genzi2006/myminicloud-app:latest
```

**Link Docker Hub:**
- https://hub.docker.com/r/genzi2006/myminicloud-web
- https://hub.docker.com/r/genzi2006/myminicloud-web2
- https://hub.docker.com/r/genzi2006/myminicloud-app

---

## ☁️ Deploy lên AWS EC2

```powershell
# SSH vào EC2 từ PowerShell
ssh -i "key.pem" ubuntu@<EC2_PUBLIC_IP>

# Trên EC2 chạy:
# sudo apt update && sudo apt install -y docker.io docker-compose-plugin
# sudo usermod -aG docker ubuntu
# docker compose up -d

# Truy cập: http://<EC2_PUBLIC_IP>:8080
```
