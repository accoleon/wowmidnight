#!/bin/bash
# Initialize the four TrinityCore (master / 12.x) databases.
# Base schemas and TDB content are loaded automatically by worldserver's
# DB auto-updater, so here we only create the databases and grants.
set -euo pipefail

mysql --protocol=socket -uroot -p"${MYSQL_ROOT_PASSWORD}" <<'EOSQL'
CREATE DATABASE IF NOT EXISTS `auth`       DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS `characters` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS `world`      DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS `hotfixes`   DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'trinity'@'%' IDENTIFIED BY 'trinity';
GRANT ALL PRIVILEGES ON `auth`.*       TO 'trinity'@'%' WITH GRANT OPTION;
GRANT ALL PRIVILEGES ON `characters`.* TO 'trinity'@'%' WITH GRANT OPTION;
GRANT ALL PRIVILEGES ON `world`.*      TO 'trinity'@'%' WITH GRANT OPTION;
GRANT ALL PRIVILEGES ON `hotfixes`.*   TO 'trinity'@'%' WITH GRANT OPTION;
FLUSH PRIVILEGES;
EOSQL

echo "[initdb] TrinityCore databases and trinity user ready."
