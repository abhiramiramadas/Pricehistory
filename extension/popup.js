// MV3 blocks inline <script>, so the popup logic lives here.
const RAW_CSV_URL = "https://raw.githubusercontent.com/abhiramiramadas/Pricehistory/main/prices.csv";

function parseCSV(txt) {
  const rows = []; let row = [], f = "", q = false;
  for (let i = 0; i < txt.length; i++) {
    const c = txt[i];
    if (q) { if (c == '"') { if (txt[i + 1] == '"') { f += '"'; i++; } else q = false; } else f += c; }
    else if (c == '"') q = true;
    else if (c == ",") { row.push(f); f = ""; }
    else if (c == "\n") { row.push(f); rows.push(row); row = []; f = ""; }
    else if (c != "\r") f += c;
  }
  if (f || row.length) { row.push(f); rows.push(row); }
  return rows;
}

async function load() {
  const list = document.getElementById("list");
  try {
    const r = await fetch(RAW_CSV_URL, { cache: "no-store" });
    const rows = parseCSV((await r.text()).trim()).slice(1).filter(x => x.length >= 5);
    const map = {};
    for (const [url, , name, price, at] of rows) map[url] = { name, price: +price, at };
    list.textContent = "";
    for (const [url, it] of Object.entries(map)) {
      const div = document.createElement("div"); div.className = "item";
      const b = document.createElement("b"); b.textContent = it.name;
      const p = document.createElement("span"); p.className = "p"; p.textContent = "₹" + it.price.toLocaleString("en-IN") + " ";
      const a = document.createElement("a"); a.href = url; a.target = "_blank"; a.textContent = "open";
      div.append(b, p, a); list.append(div);
    }
    if (!list.children.length) list.textContent = "No data";
  } catch (e) { list.textContent = "Error loading"; }
}
load();
