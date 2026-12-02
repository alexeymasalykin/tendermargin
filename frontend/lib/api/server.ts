export const INTERNAL_API_URL = (
  process.env.INTERNAL_API_URL || "http://localhost:8000"
).replace(/\/+$/, "")
