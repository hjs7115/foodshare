USE foodshare_lab;
CREATE TABLE users (id INT PRIMARY KEY, nickname VARCHAR(50) NOT NULL) ENGINE=InnoDB;
CREATE TABLE posts (id INT PRIMARY KEY, user_id INT NOT NULL, title VARCHAR(100), quantity INT NOT NULL, FOREIGN KEY (user_id) REFERENCES users(id)) ENGINE=InnoDB;
INSERT INTO users VALUES (1,'lab-user-a'),(2,'lab-user-b'),(3,'lab-user-c');
INSERT INTO posts VALUES (1,1,'apple',10),(2,2,'rice',20),(3,3,'carrot',30),(4,1,'potato',40);
CREATE USER 'backup'@'localhost' IDENTIFIED BY 'lab-only-backup-password';
GRANT SELECT, SHOW VIEW, TRIGGER ON foodshare_lab.* TO 'backup'@'localhost';
