const fs = require("fs");
const path = require("path");
const { DATA_DIR, DB_PATH, getSql, saveDb } = require("./db");

const SUPPLIERS = [
  ["sup-001", "SUP-101", "Sharma Traders", "claims@sharmatraders.example", "Hyderabad"],
  ["sup-002", "SUP-102", "Sharma Textiles", "sales@sharmatextiles.example", "Surat"],
  ["sup-003", "SUP-103", "Patel Packaging", "billing@patelpack.example", "Ahmedabad"],
  ["sup-004", "SUP-104", "Deccan Steel Works", "dispatch@deccansteel.example", "Secunderabad"],
  ["sup-005", "SUP-105", "Kaveri Agro Supplies", "orders@kaveriagro.example", "Bengaluru"],
  ["sup-006", "SUP-106", "Vindhya Plastics", "support@vindhyaplastics.example", "Pune"],
  ["sup-007", "SUP-107", "Mehta Hardware Co", "accounts@mehtahardware.example", "Mumbai"],
  ["sup-008", "SUP-108", "Narmada Logistics", "ops@narmadalogistics.example", "Indore"],
  ["sup-009", "SUP-109", "Krishna Fasteners", "sales@krishnafasteners.example", "Chennai"],
  ["sup-010", "SUP-110", "Bharat Industrial Tape", "info@bharattape.example", "Delhi"],
  ["sup-011", "SUP-111", "Godavari Paper Mills", "dispatch@godavaripaper.example", "Rajahmundry"],
  ["sup-012", "SUP-112", "Surya Electricals", "claims@suryaelectricals.example", "Hyderabad"],
];

const PURCHASE_ORDERS = [
  ["PO-2026-001", "sup-001", "Corrugated Boxes (Grade A)", 30, 4200, "OPEN"],
  ["PO-2026-002", "sup-002", "Cotton Packing Rolls", 40, 2800, "OPEN"],
  ["PO-2026-003", "sup-003", "Stretch Wrap Film 500mm", 50, 1500, "OPEN"],
  ["PO-2026-004", "sup-004", "Steel Strapping Coils", 20, 5500, "OPEN"],
  ["PO-2026-005", "sup-005", "Jute Sacks (50kg)", 100, 650, "OPEN"],
  ["PO-2026-006", "sup-006", "HDPE Crates 40L", 60, 1900, "OPEN"],
  ["PO-2026-007", "sup-007", "Heavy Duty Hinges", 25, 3200, "OPEN"],
  ["PO-2026-008", "sup-008", "Wooden Pallets Euro", 35, 2400, "OPEN"],
  ["PO-2026-009", "sup-009", "M10 Anchor Bolts Box", 45, 1800, "OPEN"],
  ["PO-2026-010", "sup-010", "BOPP Carton Tape 48mm", 80, 950, "OPEN"],
];

const INVENTORY = [
  ["SKU-1001", "Corrugated Boxes (Grade A)", 142, "2026-11-26T09:00:00Z"],
  ["SKU-1002", "Cotton Packing Rolls", 88, "2026-11-26T09:00:00Z"],
  ["SKU-1003", "Stretch Wrap Film 500mm", 210, "2026-11-26T09:00:00Z"],
  ["SKU-1004", "HDPE Crates 40L", 64, "2026-11-26T09:00:00Z"],
];

async function seed() {
  const Sql = await getSql();
  fs.mkdirSync(DATA_DIR, { recursive: true });
  const uploadsDir = path.join(DATA_DIR, "uploads");
  if (fs.existsSync(uploadsDir)) {
    fs.rmSync(uploadsDir, { recursive: true, force: true });
  }
  fs.mkdirSync(uploadsDir, { recursive: true });
  if (fs.existsSync(DB_PATH)) {
    fs.unlinkSync(DB_PATH);
  }

  const db = new Sql.Database();
  db.run(`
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
  `);

  for (const row of SUPPLIERS) {
    db.run("INSERT INTO suppliers (id, code, name, email, city) VALUES (?, ?, ?, ?, ?)", row);
  }
  for (const row of PURCHASE_ORDERS) {
    db.run(
      "INSERT INTO purchase_orders (po_ref, supplier_id, item_name, ordered_qty, unit_price, status) VALUES (?, ?, ?, ?, ?, ?)",
      row
    );
  }
  for (const row of INVENTORY) {
    db.run("INSERT INTO inventory (sku, item_name, on_hand_qty, last_updated) VALUES (?, ?, ?, ?)", row);
  }

  // One prior receipt for duplicate-detection demo; next receipt will be GR-1042
  const nowIso = new Date().toISOString();
  db.run(
    `INSERT INTO goods_receipts (
      gr_number, supplier_id, supplier_name, po_ref,
      cartons_received, cartons_damaged, unit_price,
      attachment_name, remarks, status, created_at, updated_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
    [
      "GR-1041",
      "sup-001",
      "Sharma Traders",
      "PO-2026-001",
      28,
      3,
      4200,
      "prior_challan.jpg",
      "Prior seeded receipt for duplicate check",
      "SUBMITTED",
      nowIso,
      nowIso,
    ]
  );

  await saveDb(db);
  db.close();
}

if (require.main === module) {
  seed()
    .then(() => {
      console.log("Seeded Demo ERP database at", DB_PATH);
    })
    .catch((err) => {
      console.error("Failed to seed Demo ERP:", err);
      process.exit(1);
    });
}

module.exports = { seed };
