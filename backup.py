"""Backup of everything that matters: the database AND the attached files.

    python backup.py

Writes backups/medical_center_YYYYMMDD-HHMM.zip containing
    database.sql   full dump (tables, data, views, triggers, procedures)
    uploads/       the attachment files the database rows point at

Restore:
    1. unzip the archive
    2. mysql -u root -p -e "CREATE DATABASE medical_center CHARACTER SET utf8mb4"
    3. mysql -u root -p medical_center < database.sql
    4. copy the uploads/ folder back into the project

The two parts belong together: an attachment row without its file (or the
other way round) is a broken record, so they are always saved as one archive.
Needs the mysqldump program that is installed with MySQL.
"""
import os
import subprocess
import sys
import zipfile
from datetime import datetime

from app.config import BASE_DIR, Config


def main():
    os.makedirs(os.path.join(BASE_DIR, "backups"), exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    target = os.path.join(BASE_DIR, "backups", "%s_%s.zip" % (Config.DB_NAME, stamp))
    command = ["mysqldump", "--host", Config.DB_HOST, "--port", str(Config.DB_PORT),
               "--user", Config.DB_USER, "--single-transaction", "--routines", "--triggers",
               "--no-tablespaces", Config.DB_NAME]
    # the password goes through the environment, not the command line
    environment = dict(os.environ, MYSQL_PWD=Config.DB_PASSWORD)
    try:
        dump = subprocess.run(command, env=environment, capture_output=True, check=True).stdout
    except FileNotFoundError:
        sys.exit("mysqldump was not found. Add the MySQL bin folder to your PATH.")
    except subprocess.CalledProcessError as error:
        sys.exit("mysqldump failed: %s" % error.stderr.decode(errors="replace"))

    files = 0
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("database.sql", dump)
        for name in sorted(os.listdir(Config.UPLOAD_DIR)):
            path = os.path.join(Config.UPLOAD_DIR, name)
            if os.path.isfile(path) and not name.startswith("."):
                archive.write(path, "uploads/" + name)
                files += 1
    print("Backup written: %s (%d KB of SQL, %d attachment files)"
          % (target, len(dump) // 1024, files))


if __name__ == "__main__":
    main()
