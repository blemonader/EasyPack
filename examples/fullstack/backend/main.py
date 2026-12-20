import os
import sqlite3
from contextlib import closing
from fastapi import FastAPI

app = FastAPI()
mysql = os.environ.get("DATABASE_URL", "").startswith("mysql+pymysql://")


def connect():
    if mysql:
        import pymysql
        return pymysql.connect(host=os.environ["DB_HOST"], port=int(os.environ["DB_PORT"]),
                               user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
                               database=os.environ["DB_NAME"])
    return sqlite3.connect(os.environ["EASYPACK_DB_PATH"])


@app.post("/api/count")
def count():
    with closing(connect()) as db, closing(db.cursor()) as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS counter (n INTEGER NOT NULL)")
        cur.execute("INSERT INTO counter VALUES (1)")
        cur.execute("SELECT COUNT(*) FROM counter")
        total = cur.fetchone()[0]
        db.commit()
        return {"count": total, "engine": "MySQL" if mysql else "SQLite"}
