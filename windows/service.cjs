// A project exports a Node request listener or an Express application, not a bound server.
const fs = require("node:fs")
const http = require("node:http")
const path = require("node:path")
const {pathToFileURL} = require("node:url")
const key = process.env.EASYPACK_SESSION
delete process.env.EASYPACK_SESSION
process.stdin.on("end", () => process.exit(0)).resume()

function initializeSQLite() {
  const target = process.env.EASYPACK_DB_PATH
  if (!target) throw Error("Missing EASYPACK_DB_PATH")
  if (!fs.existsSync(target)) {
    // Publish a complete snapshot atomically, even if two windows start together.
    const temp = fs.mkdtempSync(path.join(path.dirname(target), ".seed-"))
    const copy = path.join(temp, "seed.sqlite3")
    try {
      fs.copyFileSync(path.join(__dirname, "..", "Database", "seed.sqlite3"), copy)
      try {
        fs.linkSync(copy, target)
      } catch (error) {
        if (error.code !== "EEXIST") throw error
      }
    } finally {
      fs.rmSync(copy, {force: true})
      fs.rmdirSync(temp)
    }
  }
  process.env.DATABASE_URL = "sqlite:///" + target.replaceAll("\\", "/")
}

async function start() {
  const [file, db] = fs.readFileSync(path.join(__dirname, "entry.txt"), "utf8").split(/\r?\n/)
  if (db === "sqlite") initializeSQLite()
  const mod = await import(pathToFileURL(path.join(__dirname, "app", file)).href)
  const app = mod.app ?? mod.default?.app ?? mod.default
  if (typeof app !== "function") throw Error("Export a request handler or Express app")
  const server = http.createServer((req, res) => {
    if (!key || req.headers["x-easypack-session"] !== key) {
      res.writeHead(403).end()
      return
    }
    delete req.headers["x-easypack-session"]
    app(req, res)
  })
  server.listen(0, "127.0.0.1", () => {
    console.log("EASYPACK_READY " + server.address().port)
  })
}
start().catch(error => { console.error(error.message); process.exit(1) })
