// PM2 process config for NaukriSaathi backend.
//
// ⚠️  DO NOT run in cluster mode / instances > 1.
// The webhook guard layer keeps critical state IN-PROCESS MEMORY:
//   - message dedup   (utils/request_guard.py :: _seen_messages)
//   - rate limiting   (_rate_tracker)
//   - per-phone locks  (_phone_locks — serialises a user's messages)
//   - daily LLM budget (_llm_budget)
//
// With multiple instances, WhatsApp's duplicate webhooks and a user's
// concurrent messages arrive on DIFFERENT workers, each with its own
// copy of these maps. Result: silent data corruption.
//
// Memory: the sentence-transformers model (MiniLM-L12-v2) occupies ~450-500 MB
// at startup (EMBEDDING_LOAD_MODE=startup in both dev and prod).  With Python
// itself and all deps, the baseline is ~600 MB, rising to ~2 GB if the local
// Whisper fallback ever loads (Groq outage).  Hence max_memory_restart = 2G.
//
// One process is far more than enough for the target load (thousands of
// DAU is trivial for a single async event loop). If you ever truly
// outgrow it, the fix is to move dedup/rate/lock/budget into Redis
// FIRST — not to bump this number.

const path = require("path");

const APP_DIR = path.resolve(__dirname, "naukrisaathi");
const VENV_PYTHON = process.platform === "win32"
  ? path.join(__dirname, ".venv", "Scripts", "python.exe")
  : path.join(__dirname, ".venv", "bin", "python");
const LOG_DIR = path.resolve(__dirname, "logs");

module.exports = {
  apps: [
    {
      name: "naukrisaathi-backend",
      cwd: APP_DIR,
      script: VENV_PYTHON,
      args: "-m uvicorn main:app --host 0.0.0.0 --port 8000",
      interpreter: "none",
      instances: 1,
      exec_mode: "fork",
      max_memory_restart: "2G",
      max_restarts: 10,
      restart_delay: 3000,
      exp_backoff_restart_delay: 5000,
      listen_timeout: 15000,
      kill_timeout: 10000,
      error_file: path.join(LOG_DIR, "pm2-error.log"),
      out_file: path.join(LOG_DIR, "pm2-out.log"),
      combine_logs: true,
      merge_logs: true,
      env: {
        APP_ENV: "development",
      },
      env_production: {
        APP_ENV: "production",
      },
    },
  ],
};
