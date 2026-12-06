const crypto = require("crypto");
const fs = require("fs");
const path = require("path");
const cookieParser = require("cookie-parser");
const express = require("express");
const multer = require("multer");

const { DATA_DIR, openDb, queryAll, queryOne, saveDb, tenantContext } = require("./db");
const { seed } = require("./seed");

const PORT = Number(process.env.PORT || 3001);
const DEMO_USER = process.env.ERP_DEMO_USER || "supervisor";
const DEMO_PASS = process.env.ERP_DEMO_PASS || "bolo-erp-demo";

const activeSessions = new Set();

const uploadDir = path.join(DATA_DIR, "uploads");
fs.mkdirSync(uploadDir, { recursive: true });
const upload = multer({ dest: uploadDir });

function escapeHtml(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function isV2(req) {
  return req.query.ui === "v2" || req.body?.ui_version === "v2";
}

function uiQuery(v2) {
  return v2 ? "?ui=v2" : "";
}

function requireAuth(req, res, next) {
  const token = req.cookies?.erp_session;
  if (!token || !activeSessions.has(token)) {
    const suffix = req.query.ui === "v2" ? "?ui=v2" : "";
    return res.redirect(`/login${suffix}`);
  }
  return next();
}

// A classic on-premise ERP look (dense, grey-blue, menu bar, transaction code, status bar). Element ids and button
// labels are unchanged: Bolo's recorded skills and Gemini computer use read the same form.
const ERP_CSS = `
    * { box-sizing: border-box; }
    html, body { height: 100%; }
    body { margin: 0; font-family: Tahoma, "Segoe UI", Verdana, sans-serif; font-size: 12px; color: #1b1b1b; background: #d6dbe3; display: flex; flex-direction: column; }
    .titlebar { background: linear-gradient(#2b4a78, #1d3559); color: #fff; padding: 5px 10px; display: flex; justify-content: space-between; align-items: center; font-weight: bold; }
    .titlebar .brand { display: flex; align-items: center; gap: 8px; letter-spacing: .2px; }
    .titlebar .logo { width: 18px; height: 18px; background: linear-gradient(135deg, #f0a830, #d9661f); display: inline-grid; place-items: center; font-size: 11px; color: #fff; }
    .titlebar .meta { font-weight: normal; font-size: 11px; color: #c9d6ea; display: flex; gap: 14px; align-items: center; }
    .titlebar .btn-secondary { padding: 1px 10px; font-size: 11px; }
    .menubar { background: #eef1f5; border-bottom: 1px solid #a9b4c4; display: flex; gap: 2px; padding: 2px 6px; }
    .menubar span { padding: 3px 8px; cursor: default; }
    .menubar span:hover { background: #cfdcef; }
    .toolbar { background: linear-gradient(#f7f8fa, #e3e7ed); border-bottom: 1px solid #a9b4c4; display: flex; align-items: center; gap: 4px; padding: 4px 8px; }
    .toolbar .tcode input { width: 150px; height: 20px; padding: 1px 4px; border: 1px solid #8a97aa; background: #fff; margin-right: 8px; }
    .toolbar .tbtn { width: 24px; height: 22px; border: 1px solid transparent; display: inline-grid; place-items: center; color: #34507a; font-size: 13px; }
    .toolbar .tbtn:hover { border-color: #8a97aa; background: #fff; }
    .toolbar .sep { width: 1px; height: 18px; background: #a9b4c4; margin: 0 4px; }
    .shell { display: flex; flex: 1; min-height: 0; }
    nav.sidebar { width: 210px; background: #f4f6f9; border-right: 1px solid #a9b4c4; padding: 6px 0; flex-shrink: 0; overflow: auto; }
    nav.sidebar .tree-head { padding: 4px 10px; font-weight: bold; color: #1d3559; }
    nav.sidebar .tree-group { padding: 3px 10px 3px 16px; color: #555; }
    nav.sidebar a { display: block; padding: 3px 10px 3px 30px; color: #1b1b1b; text-decoration: none; border: 1px dotted transparent; }
    nav.sidebar a.active { background: #c9daf3; border-color: #5b7fb5; font-weight: bold; }
    nav.sidebar a:hover { background: #e3ebf7; }
    main { flex: 1; padding: 10px 14px; overflow: auto; }
    .screen-title { font-size: 14px; font-weight: bold; color: #1d3559; padding: 2px 0 8px; border-bottom: 1px solid #a9b4c4; margin-bottom: 10px; }
    .card { background: #f9fafc; border: 1px solid #9aa7ba; padding: 12px 14px; margin-bottom: 12px; }
    h1 { margin: 0 0 10px; font-size: 13px; color: #1d3559; }
    h2 { margin: 0 0 8px; font-size: 12px; color: #1d3559; }
    .card > h1, .card > h2 { margin: -12px -14px 10px; padding: 5px 10px; background: linear-gradient(#e8edf4, #d5dde8); border-bottom: 1px solid #9aa7ba; }
    .form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 24px; max-width: 860px; }
    .form-row { display: grid; grid-template-columns: 130px 1fr; align-items: center; gap: 2px 8px; }
    .form-row.full { grid-column: 1 / -1; }
    .form-row .field-error { grid-column: 2; }
    label { font-size: 12px; color: #1b1b1b; }
    input[type="text"], input[type="number"], input[type="password"], select, textarea {
      padding: 2px 4px; border: 1px solid #8a97aa; font: 12px Tahoma, "Segoe UI", sans-serif; background: #fffef0; width: 100%; height: 22px;
    }
    textarea { height: auto; }
    input:focus, select:focus, textarea:focus { outline: 1px solid #f0a830; background: #fff; }
    input[readonly] { background: #e9ecf1; color: #555; }
    .field-error { color: #b00000; font-size: 11px; }
    .error-banner { background: #fff4d6; border: 1px solid #d9a400; color: #6b4f00; padding: 5px 8px; margin-bottom: 8px; }
    .btn-primary-v1, .btn-primary-v2, .btn-secondary, .btn-danger { font: 12px Tahoma, "Segoe UI", sans-serif; padding: 3px 14px; border: 1px solid #6c7d96; background: linear-gradient(#fdfdfe, #dfe5ee); color: #1b1b1b; cursor: pointer; }
    .btn-primary-v1 { font-weight: bold; border-color: #2b4a78; }
    .btn-primary-v2 { font-weight: bold; border-color: #2e6b2e; background: linear-gradient(#f4fbf2, #cfe6c8); }
    .btn-danger { color: #8a0000; }
    .btn-primary-v1:hover, .btn-primary-v2:hover, .btn-secondary:hover, .btn-danger:hover { background: linear-gradient(#fff, #cfdcef); }
    table { width: 100%; border-collapse: collapse; background: #fff; }
    th, td { border: 1px solid #b9c3d1; padding: 3px 6px; text-align: left; font-size: 12px; }
    th { background: linear-gradient(#eef1f5, #dbe2eb); font-weight: bold; color: #1d3559; }
    tbody tr:nth-child(even) td { background: #f3f6fa; }
    tbody tr:hover td { background: #fdf3d8; }
    a { color: #1f4e9c; }
    .status-badge { display: inline-block; padding: 0 6px; font-size: 11px; font-weight: bold; border: 1px solid; }
    .status-SUBMITTED { background: #e3f1e0; color: #2e6b2e; border-color: #8cbf84; }
    .status-AMENDED { background: #fff4d6; color: #8a5a00; border-color: #d9a400; }
    .status-VOIDED { background: #fbe3e3; color: #8a0000; border-color: #d48a8a; }
    .statusbar { background: #e3e7ed; border-top: 1px solid #a9b4c4; padding: 3px 10px; display: flex; justify-content: space-between; font-size: 11px; color: #3c4a5e; }
    .statusbar .cells span { padding: 0 10px; border-left: 1px solid #a9b4c4; }
`;

const TCODES = { purchasing: "ME2N", suppliers: "XK03", "goods-receipt": "MB01", inventory: "MMBE" };

function renderLayout({ title, activeNav, bodyHtml, v2 = false }) {
  const q = uiQuery(v2);
  const navItems = [
    { key: "purchasing", label: "Purchasing", href: `/purchasing${q}`, group: "Procurement" },
    { key: "suppliers", label: "Suppliers", href: `/suppliers${q}`, group: "Procurement" },
    { key: "goods-receipt", label: "Goods Receipt", href: `/goods-receipt${q}`, group: "Inventory Management" },
    { key: "inventory", label: "Inventory", href: `/inventory${q}`, group: "Inventory Management" },
  ];
  let lastGroup = "";
  const nav = navItems
    .map((item) => {
      const head = item.group !== lastGroup ? `<div class="tree-group">&#9662; ${escapeHtml(item.group)}</div>` : "";
      lastGroup = item.group;
      return `${head}<a href="${item.href}" class="${activeNav === item.key ? "active" : ""}">&#9656; ${escapeHtml(item.label)}</a>`;
    })
    .join("");
  const today = new Date().toLocaleDateString("en-GB");

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>${escapeHtml(title)} - LegacyERP v4.2</title>
  <style>${ERP_CSS}</style>
</head>
<body>
  <header class="titlebar">
    <div class="brand"><span class="logo">L</span>LegacyERP v4.2 &mdash; Warehouse Operations</div>
    <div class="meta">
      <span>Client 100 &middot; Plant HYD1</span>
      <span>User: ${escapeHtml(DEMO_USER.toUpperCase())}</span>
      <form method="POST" action="/logout" style="display:inline;">
        <button type="submit" class="btn-secondary">Sign Out</button>
      </form>
    </div>
  </header>
  <div class="menubar" aria-hidden="true"><span>Menu</span><span>Edit</span><span>Goto</span><span>Extras</span><span>Environment</span><span>System</span><span>Help</span></div>
  <div class="toolbar" aria-hidden="true">
    <span class="tcode"><input type="text" value="${TCODES[activeNav] || ""}" readonly tabindex="-1" aria-label="Transaction code" /></span>
    <span class="tbtn">&#10003;</span><span class="sep"></span>
    <span class="tbtn">&#128190;</span><span class="tbtn">&#8617;</span><span class="tbtn">&#10006;</span><span class="sep"></span>
    <span class="tbtn">&#128424;</span><span class="tbtn">&#128269;</span><span class="sep"></span><span class="tbtn">?</span>
  </div>
  <div class="shell">
    <nav class="sidebar">
      <div class="tree-head">&#128193; Easy Access</div>
      ${nav}
    </nav>
    <main>
      <div class="screen-title">${escapeHtml(title)}</div>
      ${bodyHtml}
    </main>
  </div>
  <footer class="statusbar">
    <span>Ready</span>
    <span class="cells"><span>PRD (1) 100</span><span>${escapeHtml(DEMO_USER)}</span><span>erp-hyd-01</span><span>${today}</span><span>INS</span></span>
  </footer>
</body>
</html>`;
}

function renderGoodsReceiptForm({ suppliers, pos, receipts, values = {}, errors = {}, v2 = false }) {
  const q = uiQuery(v2);
  const poOptions = pos
    .map((po) => {
      const selected = values.po_ref === po.po_ref ? "selected" : "";
      return `<option value="${escapeHtml(po.po_ref)}" data-unit-price="${po.unit_price}" ${selected}>${escapeHtml(po.po_ref)} - ${escapeHtml(po.item_name)} (₹${po.unit_price})</option>`;
    })
    .join("");

  const supplierOptions = suppliers
    .map((s) => `<option value="${escapeHtml(s.name)}"></option>`)
    .join("");

  const receivedFieldHtml = v2
    ? `<div class="form-row">
         <label for="qty_received">Qty received</label>
         <input type="number" id="qty_received" name="qty_received" min="1" value="${escapeHtml(values.received || "")}" />
         ${errors.received ? `<div class="field-error">${escapeHtml(errors.received)}</div>` : ""}
       </div>`
    : `<div class="form-row">
         <label for="cartons_received">Cartons received</label>
         <input type="number" id="cartons_received" name="cartons_received" min="1" value="${escapeHtml(values.received || "")}" />
         ${errors.received ? `<div class="field-error">${escapeHtml(errors.received)}</div>` : ""}
       </div>`;

  const damagedFieldHtml = `
    <div class="form-row">
      <label for="cartons_damaged">Damaged</label>
      <input type="number" id="cartons_damaged" name="cartons_damaged" min="0" value="${escapeHtml(values.cartons_damaged ?? "0")}" />
      ${errors.cartons_damaged ? `<div class="field-error">${escapeHtml(errors.cartons_damaged)}</div>` : ""}
    </div>`;

  // In v2, Qty received moves after Damaged (field order changes)
  const quantityFieldsHtml = v2
    ? `${damagedFieldHtml}${receivedFieldHtml}`
    : `${receivedFieldHtml}${damagedFieldHtml}`;

  const submitBtnHtml = v2
    ? `<button type="submit" id="submit-receipt-v2" class="btn-primary-v2">Record Receipt</button>`
    : `<button type="submit" id="submit-gr-btn" class="btn-primary-v1">Submit Goods Receipt</button>`;

  const errorBanner =
    Object.keys(errors).length > 0
      ? `<div class="error-banner">Please fix the validation errors below before submitting.</div>`
      : "";

  const receiptRows = receipts
    .map(
      (r) => `<tr>
        <td><a href="/goods-receipt/${escapeHtml(r.gr_number)}${q}">${escapeHtml(r.gr_number)}</a></td>
        <td>${escapeHtml(r.supplier_name)}</td>
        <td>${escapeHtml(r.po_ref)}</td>
        <td>${r.cartons_received}</td>
        <td>${r.cartons_damaged}</td>
        <td>₹${Number(r.unit_price).toFixed(2)}</td>
        <td><span class="status-badge status-${escapeHtml(r.status)}">${escapeHtml(r.status)}</span></td>
      </tr>`
    )
    .join("");

  const bodyHtml = `
    <div class="card">
      <h1>New Goods Receipt</h1>
      ${errorBanner}
      <form method="POST" action="/goods-receipt${q}" enctype="multipart/form-data">
        <input type="hidden" name="ui_version" value="${v2 ? "v2" : "v1"}" />
        <div class="form-grid">
          <div class="form-row">
            <label for="supplier">Supplier</label>
            <input type="text" id="supplier" name="supplier" list="suppliers-list" autocomplete="off" placeholder="Start typing supplier name..." value="${escapeHtml(values.supplier || "")}" />
            <datalist id="suppliers-list">${supplierOptions}</datalist>
            ${errors.supplier ? `<div class="field-error">${escapeHtml(errors.supplier)}</div>` : ""}
          </div>

          <div class="form-row">
            <label for="po_ref">PO reference</label>
            <select id="po_ref" name="po_ref">
              <option value="">-- Select Open PO --</option>
              ${poOptions}
            </select>
            ${errors.po_ref ? `<div class="field-error">${escapeHtml(errors.po_ref)}</div>` : ""}
          </div>

          ${quantityFieldsHtml}

          <div class="form-row">
            <label for="unit_price">Unit price (INR)</label>
            <input type="number" id="unit_price" name="unit_price" step="0.01" readonly value="${escapeHtml(values.unit_price || "")}" />
          </div>

          <div class="form-row">
            <label for="attachment">Attachment</label>
            <input type="file" id="attachment" name="attachment" />
          </div>

          <div class="form-row full">
            <label for="remarks">Remarks</label>
            <textarea id="remarks" name="remarks" rows="2">${escapeHtml(values.remarks || "")}</textarea>
          </div>

          <div class="form-row full" style="align-items:flex-start;">
            ${submitBtnHtml}
          </div>
        </div>
      </form>
    </div>

    <div class="card">
      <h2>Recent Goods Receipts</h2>
      <table>
        <thead>
          <tr>
            <th>GR Number</th>
            <th>Supplier</th>
            <th>PO Reference</th>
            <th>Received</th>
            <th>Damaged</th>
            <th>Unit Price</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>${receiptRows}</tbody>
      </table>
    </div>

    <script>
      (function () {
        var poSelect = document.getElementById("po_ref");
        var unitPriceInput = document.getElementById("unit_price");
        function syncPrice() {
          var opt = poSelect.options[poSelect.selectedIndex];
          var price = opt ? opt.getAttribute("data-unit-price") : "";
          unitPriceInput.value = price || "";
        }
        poSelect.addEventListener("change", syncPrice);
        if (!unitPriceInput.value) syncPrice();
      })();
    </script>
  `;

  return renderLayout({ title: "Goods Receipt", activeNav: "goods-receipt", bodyHtml, v2 });
}

function createApp() {
  const app = express();
  // Express 4 does not forward rejected async route handlers by itself.
  for (const method of ['get','post']) {
    const register=app[method].bind(app);
    app[method]=(route,...handlers)=>register(route,...handlers.map(handler=>handler.constructor.name==='AsyncFunction' ? (req,res,next)=>Promise.resolve(handler(req,res,next)).catch(next) : handler));
  }
  app.use(express.urlencoded({ extended: true }));
  app.use(express.json());
  app.use(cookieParser());
  // The private ERP has an empty, independent database for each authenticated Bolo organization.
  app.use((req,res,next)=>{
    const match = /^\/tenant\/([a-zA-Z0-9_-]{1,100})(\/.*|$)/.exec(req.url);
    if (!match) return process.env.BOLO_INTERNAL_ERP_ONLY === "1" && req.path !== "/healthz" ? res.status(404).send("Private ERP. Open it through Bolo.") : next();
    const tenant = match[1];
    const prefix = `/tenant/${tenant}`;
    req.erpTenant = tenant;
    req.url = match[2] || "/";
    const send = res.send.bind(res);
    res.send = body => send(typeof body === "string" ? body.replace(/(href|src|action)="\/(?!\/|tenant\/)/g, `$1="${prefix}/`) : body);
    const redirect = res.redirect.bind(res);
    res.redirect = (...args) => { const i=args.length-1; if(typeof args[i]==="string" && args[i].startsWith("/") && !args[i].startsWith(prefix+"/")) args[i]=prefix+args[i]; return redirect(...args); };
    return tenantContext.run(tenant,next);
  });
  // Serialize read/modify/write requests per organization in this instance.
  const queues=new Map();
  app.use((req,res,next)=>{
    if (!req.erpTenant || ['GET','HEAD'].includes(req.method)) return next();
    const previous=queues.get(req.erpTenant) || Promise.resolve();
    let release;
    const current=new Promise(resolve=>{release=resolve;});
    queues.set(req.erpTenant,current);
    let finished=false;
    const finish=()=>{if(finished)return;finished=true;release();if(queues.get(req.erpTenant)===current)queues.delete(req.erpTenant);};
    res.once('finish',finish);res.once('close',finish);
    previous.then(()=>{if(!finished)next();});
  });
  app.post("/internal/disposition", async (req,res)=>{
    const expected=process.env.BOLO_INTERNAL_ERP_KEY || "";
    const supplied=String(req.headers["x-bolo-internal-key"] || "");
    if(!req.erpTenant || !expected || supplied.length!==expected.length || !crypto.timingSafeEqual(Buffer.from(expected),Buffer.from(supplied))) return res.status(403).json({error:"Private service only"});
    const db=await openDb(req.erpTenant);
    try {
      const receipt=queryOne(db,"SELECT * FROM goods_receipts WHERE gr_number=?",[String(req.body.gr_number||"")]);
      if(!receipt || receipt.status==='VOIDED')return res.status(409).json({error:"Active receipt required"});
      const values=['accepted','held','rejected'].map(key=>req.body[key]);
      const revision=req.body.revision;
      if(!Number.isInteger(revision)||revision<1)return res.status(422).json({error:"Disposition revision required"});
      if(revision<(receipt.disposition_revision||0) || revision===receipt.disposition_revision && values.some((n,i)=>n!==[receipt.accepted_qty,receipt.held_qty,receipt.rejected_qty][i]))return res.status(409).json({error:"Newer stock disposition already recorded"});
      if(values.some(n=>!Number.isInteger(n)||n<0)||values.reduce((a,b)=>a+b,0)!==receipt.cartons_received)return res.status(422).json({error:"Disposition must equal received quantity"});
      db.run("UPDATE goods_receipts SET accepted_qty=?,held_qty=?,rejected_qty=?,disposition_revision=?,updated_at=? WHERE gr_number=?",[...values,revision,new Date().toISOString(),receipt.gr_number]);
      await saveDb(db);
      return res.json({accepted:values[0],held:values[1],rejected:values[2],gr_number:receipt.gr_number});
    } finally {db.close();}
  });
  app.post("/internal/void", async (req,res)=>{
    const expected=process.env.BOLO_INTERNAL_ERP_KEY || "";
    const supplied=String(req.headers["x-bolo-internal-key"] || "");
    if(!req.erpTenant || !expected || supplied.length!==expected.length || !crypto.timingSafeEqual(Buffer.from(expected),Buffer.from(supplied))) return res.status(403).json({error:"Private service only"});
    const db=await openDb(req.erpTenant);
    const receipt=queryOne(db,"SELECT * FROM goods_receipts WHERE gr_number=?",[String(req.body.gr_number||"")]);
    if(!receipt) {db.close();return res.status(404).json({error:"Receipt not found"});}
    db.run("UPDATE goods_receipts SET status='VOIDED',updated_at=? WHERE gr_number=?",[new Date().toISOString(),receipt.gr_number]);
    await saveDb(db);db.close();return res.json({gr_number:receipt.gr_number,status:"VOIDED"});
  });
  app.post("/internal/catalog", async (req,res)=>{
    const expected=process.env.BOLO_INTERNAL_ERP_KEY || "";
    const supplied=String(req.headers["x-bolo-internal-key"] || "");
    if (!req.erpTenant || !expected || expected.length!==supplied.length || !crypto.timingSafeEqual(Buffer.from(expected),Buffer.from(supplied))) return res.status(403).json({error:"Private service only"});
    const data=req.body || {};
    if (!data.supplier || !data.po_ref || !Number.isFinite(Number(data.unit_price)) || Number(data.unit_price)<0) return res.status(422).json({error:"Readable supplier, PO and price are required"});
    const id="sup-"+crypto.createHash("sha256").update(String(data.supplier).toLowerCase()).digest("hex").slice(0,20);
    const db=await openDb(req.erpTenant);
    db.run("INSERT OR IGNORE INTO suppliers (id,code,name,email,city) VALUES (?,?,?,?,?)",[id,id,String(data.supplier),"",""]);
    const existing=queryOne(db,"SELECT * FROM purchase_orders WHERE po_ref=?",[String(data.po_ref)]);
    if(existing && (existing.supplier_id !== id || Number(existing.unit_price) !== Number(data.unit_price))) { db.close();return res.status(409).json({error:"The PO supplier or price conflicts with the existing source record"}); }
    db.run("INSERT OR IGNORE INTO purchase_orders (po_ref,supplier_id,item_name,ordered_qty,unit_price,status) VALUES (?,?,?,?,?,?)",[String(data.po_ref),id,String(data.description||"Uploaded delivery"),Number(data.quantity||0),Number(data.unit_price),"OPEN"]);
    await saveDb(db);db.close();return res.json({ok:true});
  });

  app.get("/healthz", (_req, res) => {
    res.json({ status: "ok", service: "erp-demo", tenant_isolation: true, durable_storage: Boolean(process.env.ERP_GCS_BUCKET) });
  });

  app.get("/login", (req, res) => {
    const v2 = isV2(req);
    const err = req.query.error ? `<div class="error-banner">Invalid username or password.</div>` : "";
    res.send(`<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Sign In - LegacyERP v4.2</title>
  <style>${ERP_CSS}
    body { justify-content: center; align-items: center; background: linear-gradient(#3a5d91, #1d3559); }
    .login-box { width: 380px; background: #f9fafc; border: 1px solid #0e1f38; box-shadow: 0 8px 30px rgba(0,0,0,.35); }
    .login-body { padding: 16px 18px 18px; }
    .row { display: grid; grid-template-columns: 90px 1fr; align-items: center; gap: 8px; margin-bottom: 8px; }
    .login-foot { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; font-size: 11px; color: #555; }
    #login-submit { padding: 3px 22px; border: 1px solid #2b4a78; background: linear-gradient(#fdfdfe, #dfe5ee); font: bold 12px Tahoma, sans-serif; cursor: pointer; }
  </style>
</head>
<body>
  <div class="login-box">
    <div class="titlebar"><div class="brand"><span class="logo">L</span>LegacyERP v4.2 Sign In</div></div>
    <div class="login-body">
      ${err}
      <form method="POST" action="/login${uiQuery(v2)}">
        <div class="row"><label for="client">Client</label><input type="text" id="client" value="100" readonly tabindex="-1" /></div>
        <div class="row">
          <label for="username">Username</label>
          <input type="text" id="username" name="username" required />
        </div>
        <div class="row">
          <label for="password">Password</label>
          <input type="password" id="password" name="password" required />
        </div>
        <div class="row"><label for="lang">Language</label><input type="text" id="lang" value="EN" readonly tabindex="-1" /></div>
        <div class="login-foot"><span>Server erp-hyd-01 &middot; PRD</span><button type="submit" id="login-submit">Sign In</button></div>
      </form>
    </div>
  </div>
</body>
</html>`);
  });

  app.post("/login", (req, res) => {
    const v2 = isV2(req);
    const { username, password } = req.body || {};
    if (username === DEMO_USER && password === DEMO_PASS) {
      const token = crypto.randomBytes(24).toString("hex");
      activeSessions.add(token);
      res.cookie("erp_session", token, { httpOnly: true, sameSite: "lax" });
      return res.redirect(`/goods-receipt${uiQuery(v2)}`);
    }
    return res.redirect(`/login?error=1${v2 ? "&ui=v2" : ""}`);
  });

  app.post("/logout", (req, res) => {
    const token = req.cookies?.erp_session;
    if (token) activeSessions.delete(token);
    res.clearCookie("erp_session");
    res.redirect("/login");
  });

  app.get("/", requireAuth, (req, res) => {
    res.redirect(`/goods-receipt${uiQuery(isV2(req))}`);
  });

  app.get("/purchasing", requireAuth, async (req, res) => {
    const v2 = isV2(req);
    const db = await openDb(req.erpTenant);
    const pos = queryAll(
      db,
      `SELECT p.*, s.name AS supplier_name FROM purchase_orders p
       JOIN suppliers s ON p.supplier_id = s.id ORDER BY p.po_ref`
    );
    db.close();
    const rows = pos
      .map(
        (p) => `<tr>
          <td>${escapeHtml(p.po_ref)}</td>
          <td>${escapeHtml(p.supplier_name)}</td>
          <td>${escapeHtml(p.item_name)}</td>
          <td>${p.ordered_qty}</td>
          <td>₹${Number(p.unit_price).toFixed(2)}</td>
          <td>${escapeHtml(p.status)}</td>
        </tr>`
      )
      .join("");
    res.send(
      renderLayout({
        title: "Purchasing",
        activeNav: "purchasing",
        v2,
        bodyHtml: `<div class="card"><h1>Open Purchase Orders</h1><table><thead><tr><th>PO Ref</th><th>Supplier</th><th>Item</th><th>Ordered Qty</th><th>Unit Price</th><th>Status</th></tr></thead><tbody>${rows}</tbody></table></div>`,
      })
    );
  });

  app.get("/inventory", requireAuth, async (req, res) => {
    const v2 = isV2(req);
    const db = await openDb(req.erpTenant);
    const items = req.erpTenant ? queryAll(db, "SELECT g.po_ref AS sku, COALESCE(p.item_name,g.po_ref) AS item_name, SUM(COALESCE(g.accepted_qty,0)) AS on_hand_qty, SUM(COALESCE(g.held_qty,g.cartons_received)) AS held_qty, SUM(COALESCE(g.rejected_qty,0)) AS rejected_qty, MAX(g.updated_at) AS last_updated FROM goods_receipts g LEFT JOIN purchase_orders p ON p.po_ref=g.po_ref WHERE g.status != 'VOIDED' GROUP BY g.po_ref ORDER BY g.po_ref") : queryAll(db, "SELECT * FROM inventory ORDER BY sku");
    db.close();
    const rows = items
      .map(
        (i) => `<tr><td>${escapeHtml(i.sku)}</td><td>${escapeHtml(i.item_name)}</td><td>${i.on_hand_qty}</td><td>${i.held_qty ?? 0}</td><td>${i.rejected_qty ?? 0}</td><td>${escapeHtml(i.last_updated)}</td></tr>`
      )
      .join("");
    res.send(
      renderLayout({
        title: "Inventory",
        activeNav: "inventory",
        v2,
        bodyHtml: `<div class="card"><h1>Warehouse Inventory</h1><table><thead><tr><th>SKU</th><th>Item</th><th>Available</th><th>Inspection Hold</th><th>Rejected</th><th>Last Updated</th></tr></thead><tbody>${rows}</tbody></table></div>`,
      })
    );
  });

  app.get("/suppliers", requireAuth, async (req, res) => {
    const v2 = isV2(req);
    const db = await openDb(req.erpTenant);
    const suppliers = queryAll(db, "SELECT * FROM suppliers ORDER BY code");
    db.close();
    const rows = suppliers
      .map(
        (s) => `<tr><td>${escapeHtml(s.code)}</td><td>${escapeHtml(s.name)}</td><td>${escapeHtml(s.email)}</td><td>${escapeHtml(s.city)}</td></tr>`
      )
      .join("");
    res.send(
      renderLayout({
        title: "Suppliers",
        activeNav: "suppliers",
        v2,
        bodyHtml: `<div class="card"><h1>Supplier Master</h1><table><thead><tr><th>Code</th><th>Name</th><th>Email</th><th>City</th></tr></thead><tbody>${rows}</tbody></table></div>`,
      })
    );
  });

  app.get("/goods-receipt", requireAuth, async (req, res) => {
    const v2 = isV2(req);
    const db = await openDb(req.erpTenant);
    const suppliers = queryAll(db, "SELECT * FROM suppliers ORDER BY name");
    const pos = queryAll(db, "SELECT * FROM purchase_orders WHERE status = 'OPEN' ORDER BY po_ref");
    const receipts = queryAll(db, "SELECT * FROM goods_receipts ORDER BY gr_number DESC");
    db.close();
    res.send(renderGoodsReceiptForm({ suppliers, pos, receipts, v2 }));
  });

  app.post("/goods-receipt", requireAuth, upload.single("attachment"), async (req, res) => {
    const v2 = isV2(req);
    const body = req.body || {};
    const supplierInput = String(body.supplier || "").trim();
    const poRef = String(body.po_ref || "").trim();
    const rawReceived = v2 ? body.qty_received : body.cartons_received;
    const received = Number(rawReceived);
    const damaged = Number(body.cartons_damaged ?? 0);
    const remarks = String(body.remarks || "").trim();

    const db = await openDb(req.erpTenant);
    const suppliers = queryAll(db, "SELECT * FROM suppliers ORDER BY name");
    const pos = queryAll(db, "SELECT * FROM purchase_orders WHERE status = 'OPEN' ORDER BY po_ref");
    const receipts = queryAll(db, "SELECT * FROM goods_receipts ORDER BY gr_number DESC");

    const errors = {};
    const matchedSupplier = suppliers.find(
      (s) => s.name.toLowerCase() === supplierInput.toLowerCase()
    );
    if (!supplierInput) {
      errors.supplier = "Supplier is required.";
    } else if (!matchedSupplier) {
      errors.supplier = "Supplier not found in supplier master.";
    }

    const matchedPo = pos.find((p) => p.po_ref === poRef);
    if (!poRef) {
      errors.po_ref = "PO reference is required.";
    } else if (!matchedPo) {
      errors.po_ref = "PO reference not found.";
    }

    if (!Number.isInteger(received) || received <= 0) {
      errors.received = "Received quantity must be a positive whole number.";
    }
    if (!Number.isInteger(damaged) || damaged < 0) {
      errors.cartons_damaged = "Damaged count must be 0 or greater.";
    } else if (Number.isInteger(received) && damaged > received) {
      errors.cartons_damaged = "Damaged count cannot exceed received quantity.";
    }

    if (Object.keys(errors).length > 0) {
      db.close();
      return res.status(400).send(
        renderGoodsReceiptForm({
          suppliers,
          pos,
          receipts,
          values: {
            supplier: supplierInput,
            po_ref: poRef,
            received: rawReceived,
            cartons_damaged: body.cartons_damaged,
            unit_price: matchedPo ? matchedPo.unit_price : "",
            remarks,
          },
          errors,
          v2,
        })
      );
    }

    const latest = queryOne(
      db,
      "SELECT gr_number FROM goods_receipts ORDER BY gr_number DESC LIMIT 1"
    );
    const nextNum = latest ? Number(latest.gr_number.replace("GR-", "")) + 1 : (req.erpTenant ? 1 : 1042);
    const grNumber = `GR-${req.erpTenant ? String(nextNum).padStart(6,"0") : nextNum}`;
    const nowIso = new Date().toISOString();
    const attachmentName = req.file ? req.file.originalname : null;

    db.run(
      `INSERT INTO goods_receipts (
        gr_number, supplier_id, supplier_name, po_ref,
        cartons_received, cartons_damaged, unit_price,
        attachment_name, remarks, status, created_at, updated_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      [
        grNumber,
        matchedSupplier.id,
        matchedSupplier.name,
        matchedPo.po_ref,
        received,
        damaged,
        matchedPo.unit_price,
        attachmentName,
        remarks,
        "SUBMITTED",
        nowIso,
        nowIso,
      ]
    );
    await saveDb(db);
    db.close();
    return res.redirect(`/goods-receipt/${grNumber}${uiQuery(v2)}`);
  });

  app.get("/goods-receipt/:grNumber", requireAuth, async (req, res) => {
    const v2 = isV2(req);
    const q = uiQuery(v2);
    const db = await openDb(req.erpTenant);
    const receipt = queryOne(db, "SELECT * FROM goods_receipts WHERE gr_number = ?", [
      req.params.grNumber,
    ]);
    db.close();
    if (!receipt) {
      return res.status(404).send("Goods receipt not found.");
    }

    const claimEst = (Number(receipt.cartons_damaged) * Number(receipt.unit_price)).toFixed(2);
    const bodyHtml = `
      <div class="card">
        <h1>Goods Receipt ${escapeHtml(receipt.gr_number)}
          <span class="status-badge status-${escapeHtml(receipt.status)}" id="receipt-status">${escapeHtml(receipt.status)}</span>
        </h1>
        <table>
          <tbody>
            <tr><th>Receipt Number</th><td id="detail-gr-number">${escapeHtml(receipt.gr_number)}</td></tr>
            <tr><th>Supplier</th><td id="detail-supplier">${escapeHtml(receipt.supplier_name)}</td></tr>
            <tr><th>PO Reference</th><td id="detail-po">${escapeHtml(receipt.po_ref)}</td></tr>
            <tr><th>${v2 ? "Qty received" : "Cartons received"}</th><td id="detail-received">${receipt.cartons_received}</td></tr>
            <tr><th>Damaged</th><td id="detail-damaged">${receipt.cartons_damaged}</td></tr>
            <tr><th>Stock disposition</th><td>${receipt.accepted_qty == null ? "Awaiting manager disposition; not available stock" : `Accepted ${receipt.accepted_qty} · held ${receipt.held_qty} · rejected ${receipt.rejected_qty}`}</td></tr>
            <tr><th>Unit Price</th><td>₹${Number(receipt.unit_price).toFixed(2)}</td></tr>
            <tr><th>Estimated Claim Value</th><td>₹${claimEst}</td></tr>
            <tr><th>Attachment</th><td>${escapeHtml(receipt.attachment_name || "None")}</td></tr>
            <tr><th>Remarks</th><td id="detail-remarks">${escapeHtml(receipt.remarks || "")}</td></tr>
          </tbody>
        </table>
      </div>

      ${
        receipt.status !== "VOIDED"
          ? `<div class="card">
               <h2>Amend Receipt</h2>
               <form method="POST" action="/goods-receipt/${escapeHtml(receipt.gr_number)}/amend${q}">
                 <div class="form-grid">
                   <div class="form-row">
                     <label for="amend_received">New ${v2 ? "Qty received" : "Cartons received"}</label>
                     <input type="number" id="amend_received" name="cartons_received" min="1" value="${receipt.cartons_received}" required />
                   </div>
                   <div class="form-row">
                     <label for="amend_damaged">New Damaged</label>
                     <input type="number" id="amend_damaged" name="cartons_damaged" min="0" value="${receipt.cartons_damaged}" required />
                   </div>
                   <div class="form-row full">
                     <label for="amend_remarks">Amend Remarks</label>
                     <input type="text" id="amend_remarks" name="remarks" value="${escapeHtml(receipt.remarks || "")}" />
                   </div>
                   <div class="form-row full" style="align-items:flex-start;">
                     <button type="submit" id="amend-submit-btn" class="btn-secondary">Amend Receipt</button>
                   </div>
                 </div>
               </form>
             </div>

             <div class="card">
               <h2>Void Receipt</h2>
               <form method="POST" action="/goods-receipt/${escapeHtml(receipt.gr_number)}/void${q}">
                 <button type="submit" id="void-receipt-btn" class="btn-danger">Void Receipt</button>
               </form>
             </div>`
          : ""
      }
    `;
    res.send(renderLayout({ title: receipt.gr_number, activeNav: "goods-receipt", bodyHtml, v2 }));
  });

  app.post("/goods-receipt/:grNumber/amend", requireAuth, async (req, res) => {
    const v2 = isV2(req);
    const received = Number(req.body?.cartons_received);
    const damaged = Number(req.body?.cartons_damaged);
    const remarks = String(req.body?.remarks || "").trim();
    if (!Number.isInteger(received) || received <= 0 || !Number.isInteger(damaged) || damaged < 0 || damaged > received) {
      return res.status(400).send("Invalid amendment values.");
    }
    const db = await openDb(req.erpTenant);
    const receipt = queryOne(db, "SELECT * FROM goods_receipts WHERE gr_number = ?", [
      req.params.grNumber,
    ]);
    if (!receipt || receipt.status === "VOIDED") {
      db.close();
      return res.status(400).send("Receipt cannot be amended.");
    }
    db.run(
      "UPDATE goods_receipts SET cartons_received = ?, cartons_damaged = ?, remarks = ?, status = 'AMENDED', updated_at = ? WHERE gr_number = ?",
      [received, damaged, remarks, new Date().toISOString(), req.params.grNumber]
    );
    await saveDb(db);
    db.close();
    return res.redirect(`/goods-receipt/${req.params.grNumber}${uiQuery(v2)}`);
  });

  app.post("/goods-receipt/:grNumber/void", requireAuth, async (req, res) => {
    const v2 = isV2(req);
    const db = await openDb(req.erpTenant);
    const receipt = queryOne(db, "SELECT * FROM goods_receipts WHERE gr_number = ?", [
      req.params.grNumber,
    ]);
    if (!receipt) {
      db.close();
      return res.status(404).send("Receipt not found.");
    }
    db.run(
      "UPDATE goods_receipts SET status = 'VOIDED', updated_at = ? WHERE gr_number = ?",
      [new Date().toISOString(), req.params.grNumber]
    );
    await saveDb(db);
    db.close();
    return res.redirect(`/goods-receipt/${req.params.grNumber}${uiQuery(v2)}`);
  });

  // Internal read-only endpoint for Verifier cross-check only (not a public agent API)
  app.get("/internal/receipts/:grNumber", async (req, res) => {
    const db = await openDb(req.erpTenant);
    const receipt = queryOne(db, "SELECT * FROM goods_receipts WHERE gr_number = ?", [
      req.params.grNumber,
    ]);
    db.close();
    if (!receipt) {
      return res.status(404).json({ error: "Not found" });
    }
    return res.json(receipt);
  });

  app.use((error,req,res,next)=>{
    console.error('ERP request failed:',error.status || error.code || 'internal');
    if (res.headersSent) return next(error);
    res.status(error.status || 503).send('ERP storage is unavailable or changed. Reload and retry; completion has not been confirmed.');
  });
  return app;
}

if (require.main === module) {
  (async () => {
    const { DB_PATH } = require("./db");
    if (!fs.existsSync(DB_PATH) && process.env.BOLO_ALLOW_DEMO_DATA === "1") await seed();
    else if (!fs.existsSync(DB_PATH)) { const db=await openDb(); await saveDb(db); db.close(); }
    const app = createApp();
    app.listen(PORT, "127.0.0.1", () => {
      console.log(`Demo ERP listening on http://127.0.0.1:${PORT}`);
    });
  })();
}

module.exports = { createApp };
