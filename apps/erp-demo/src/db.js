const fs = require("fs");
const path = require("path");
const initSqlJs = require("sql.js");

// ERP_DATA_DIR lets tests (and parallel runs) use their own database instead of the shared demo one.
const DATA_DIR = process.env.ERP_DATA_DIR || path.join(__dirname, "..", "data");
const DB_PATH = path.join(DATA_DIR, "erp.db");

let SQL = null;

async function getSql() {
  if (!SQL) {
    SQL = await initSqlJs();
  }
  return SQL;
}

async function openDb() {
  const Sql = await getSql();
  fs.mkdirSync(DATA_DIR, { recursive: true });
  if (fs.existsSync(DB_PATH)) {
    const fileBuffer = fs.readFileSync(DB_PATH);
    return new Sql.Database(fileBuffer);
  }
  return new Sql.Database();
}

function saveDb(db) {
  fs.mkdirSync(DATA_DIR, { recursive: true });
  const data = db.export();
  fs.writeFileSync(DB_PATH, Buffer.from(data));
}

function queryAll(db, sql, params = []) {
  const stmt = db.prepare(sql);
  stmt.bind(params);
  const rows = [];
  while (stmt.step()) {
    rows.push(stmt.getAsObject());
  }
  stmt.free();
  return rows;
}

function queryOne(db, sql, params = []) {
  const rows = queryAll(db, sql, params);
  return rows.length > 0 ? rows[0] : null;
}

module.exports = {
  DB_PATH,
  DATA_DIR,
  openDb,
  saveDb,
  queryAll,
  queryOne,
  getSql,
};
