// GET /api — index of the read-only facts API (logic in edge/core.js)
import { cachedApi } from "../../edge/cached.js";

export const onRequest = (ctx) => cachedApi(ctx);
