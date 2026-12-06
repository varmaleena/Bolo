const { AsyncLocalStorage } = require("async_hooks");
const crypto = require("crypto");
const tenantContext = new AsyncLocalStorage();
const fs = require("fs");
const path = require("path");
const initSqlJs = require("sql.js");
const {snapshotStore} = require('./snapshot-store');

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

async function openDb(tenantOverride) {
  const Sql = await getSql();
  fs.mkdirSync(DATA_DIR, { recursive: true });
  const tenant = tenantOverride || tenantContext.getStore();
  const dbPath = tenant ? path.join(DATA_DIR,"tenants",crypto.createHash("sha256").update(tenant).digest("hex")+".db") : DB_PATH;
  fs.mkdirSync(path.dirname(dbPath),{recursive:true});
  const durable = snapshotStore();
  const snapshot = durable && tenant ? await durable.load(tenant) : null;
  const data = snapshot ? snapshot.data : fs.existsSync(dbPath) ? fs.readFileSync(dbPath) : null;
  const db = data ? new Sql.Database(data) : new Sql.Database();
  const columns = queryAll(db,"PRAGMA table_info(goods_receipts)").map(row=>row.name);
  if (columns.length) for (const name of ['accepted_qty','held_qty','rejected_qty','disposition_revision']) if (!columns.includes(name)) db.run(`ALTER TABLE goods_receipts ADD COLUMN ${name} INTEGER`);
  db._boloPath = dbPath;
  db._tenant = tenant;
  db._generation = snapshot?.generation || '0';
  if (!data) { initializeSchema(db); if (!durable) await saveDb(db); }
  return db;
}

async function saveDb(db) {
  fs.mkdirSync(DATA_DIR, { recursive: true });
  const data = db.export();
  const durable = snapshotStore();
  if (durable && db._tenant) db._generation = await durable.save(db._tenant, Buffer.from(data), db._generation);
  const destination = db._boloPath || DB_PATH;
  const temporary = destination + '.' + crypto.randomBytes(8).toString('hex') + '.tmp';
  fs.writeFileSync(temporary, Buffer.from(data));
  fs.renameSync(temporary, destination);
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

function initializeSchema(db) { db.run(`
    CREATE TABLE suppliers (
      id TEXT PRIMARY KEY,
      code TEXT NOT NULL,
      name TEXT NOT NULL,
      email TEXT NOT NULL,
      city TEXT NOT NULL
    );
    CREATE TABLE purchase_orders (
      po_ref TEXT PRIMARY KEY,
      supplier_id TEXT NOT NULL,
      item_name TEXT NOT NULL,
      ordered_qty INTEGER NOT NULL,
      unit_price REAL NOT NULL,
      status TEXT NOT NULL
    );
    CREATE TABLE goods_receipts (
      gr_number TEXT PRIMARY KEY,
      supplier_id TEXT NOT NULL,
      supplier_name TEXT NOT NULL,
      po_ref TEXT NOT NULL,
      cartons_received INTEGER NOT NULL,
      cartons_damaged INTEGER NOT NULL,
      unit_price REAL NOT NULL,
      attachment_name TEXT,
      remarks TEXT,
      status TEXT NOT NULL,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
    CREATE TABLE inventory (
      sku TEXT PRIMARY KEY,
      item_name TEXT NOT NULL,
      on_hand_qty INTEGER NOT NULL,
      last_updated TEXT NOT NULL
    );
  `); }
module.exports.tenantContext = tenantContext;
module.exports.initializeSchema = initializeSchema;
