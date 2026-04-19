-- Database 1: minicloud
CREATE DATABASE IF NOT EXISTS minicloud;
USE minicloud;

CREATE TABLE IF NOT EXISTS notes (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    title      VARCHAR(200) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO notes (title) VALUES
    ('Hello from MariaDB!'),
    ('MyMiniCloud database is running'),
    ('Docker containers connected via cloud-net');

-- Database 2: studentdb
CREATE DATABASE IF NOT EXISTS studentdb;
USE studentdb;

CREATE TABLE IF NOT EXISTS students (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    student_id VARCHAR(10)  NOT NULL,
    fullname   VARCHAR(100) NOT NULL,
    dob        DATE,
    major      VARCHAR(50)
);

INSERT INTO students (student_id, fullname, dob, major) VALUES
    ('52400000', 'Nguyen Van Luan', '2006-03-15', 'Computer Science'),
    ('52400001', 'Tran Thi B',      '2001-11-02', 'Data Science'),
    ('52400196', 'Bui Duc Huy',     '2006-07-20', 'Computer Science'),
    ('52400192', 'Nguyen Thien Tri','2006-01-08', 'Software Engineering'),
    ('52402102', 'Hoang Van Son',   '2001-09-30', 'Information Systems');