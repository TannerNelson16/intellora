CREATE DATABASE IF NOT EXISTS intellora CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'intellora_user'@'localhost' IDENTIFIED BY 'change-this-password';
GRANT ALL PRIVILEGES ON intellora.* TO 'intellora_user'@'localhost';
FLUSH PRIVILEGES;
