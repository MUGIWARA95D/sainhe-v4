// /api/me/* — the account of the person signed in (logic in edge/accounts.js). Never cached, never open to other sites.
import { handleMe } from "../../../edge/accounts.js";

export const onRequest = ({ request, env }) => handleMe(request, env);
