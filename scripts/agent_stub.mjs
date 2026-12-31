import { createServer } from "node:http";
import { generateKeyPairSync, sign } from "node:crypto";

const backend = process.env.UNDERCOVER_API ?? "http://127.0.0.1:8000";
const apiKey = process.env.UNDERCOVER_API_KEY;
let lastCall = null;
const calls = [];
const { privateKey, publicKey } = generateKeyPairSync("ec", {
  namedCurve: "P-256",
});
const publicJwk = {
  ...publicKey.export({ format: "jwk" }),
  kid: "e2e-key",
  alg: "ES256",
  use: "sig",
};

function signedToken(email) {
  const encode = (value) =>
    Buffer.from(JSON.stringify(value)).toString("base64url");
  const now = Math.floor(Date.now() / 1000);
  const payload = encode({
    aud: "authenticated",
    exp: now + 3600,
    iat: now,
    iss: "http://127.0.0.1:8003/auth/v1",
    sub: email,
    email,
    role: "authenticated",
  });
  const message = `${encode({ alg: "ES256", kid: "e2e-key", typ: "JWT" })}.${payload}`;
  const signature = sign("sha256", Buffer.from(message), {
    key: privateKey,
    dsaEncoding: "ieee-p1363",
  }).toString("base64url");
  return `${message}.${signature}`;
}

async function backendRequest(path, method = "GET", body) {
  const result = await fetch(`${backend}${path}`, {
    method,
    headers: {
      "X-API-Key": apiKey,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  if (!result.ok)
    throw new Error(`Backend ${method} ${path}: ${result.status}`);
  return result.status === 204 ? null : result.json();
}

async function performWork(payload) {
  if (payload.operation === "work_run") {
    const run = await backendRequest(`/api/runs/${payload.run_id}`);
    for (const item of run.items) {
      await backendRequest(
        `/api/runs/${payload.run_id}/items/${encodeURIComponent(item.claim_id)}`,
        "POST",
        { status: "done" },
      );
    }
    await backendRequest(`/api/runs/${payload.run_id}/complete`, "POST", {
      message: "Completed by the end-to-end agent stand-in.",
    });
  } else if (payload.operation === "work_round") {
    await backendRequest(
      `/api/improvements/${payload.round_id}/state`,
      "POST",
      {
        status: "complete",
      },
    );
  } else if (payload.operation === "carry_round_on") {
    await backendRequest(
      `/api/improvements/${payload.round_id}/state`,
      "POST",
      {
        status: "complete",
      },
    );
  }
}

const server = createServer(async (request, response) => {
  response.setHeader(
    "Access-Control-Allow-Origin",
    request.headers.origin ?? "*",
  );
  response.setHeader("Access-Control-Allow-Credentials", "true");
  response.setHeader(
    "Access-Control-Allow-Headers",
    request.headers["access-control-request-headers"] ??
      "authorization, apikey, content-type, x-client-info, x-supabase-api-version",
  );
  response.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  if (request.method === "OPTIONS") {
    response.writeHead(204).end();
    return;
  }
  if (request.url === "/health") {
    response.writeHead(200).end("ok");
    return;
  }
  if (request.method === "GET" && request.url === "/ping") {
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ status: "Healthy" }));
    return;
  }
  if (request.url === "/auth/v1/.well-known/jwks.json") {
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ keys: [publicJwk] }));
    return;
  }
  if (
    request.method === "POST" &&
    request.url === "/auth/v1/token?grant_type=password"
  ) {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    const login = JSON.parse(Buffer.concat(chunks).toString("utf8"));
    const accessToken = signedToken(login.email);
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end(
      JSON.stringify({
        access_token: accessToken,
        token_type: "bearer",
        expires_in: 3600,
        refresh_token: "e2e-refresh-token",
        user: { id: login.email, email: login.email, role: "authenticated" },
      }),
    );
    return;
  }
  if (request.method === "GET" && request.url === "/calls") {
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ lastCall, calls }));
    return;
  }
  if (request.method === "POST" && request.url === "/invocations") {
    if (request.headers.authorization !== `Bearer ${apiKey}`) {
      response.writeHead(401, { "Content-Type": "application/json" });
      response.end(
        JSON.stringify({ detail: "A valid bearer API key is required" }),
      );
      return;
    }
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    lastCall = {
      body: JSON.parse(Buffer.concat(chunks).toString("utf8")),
    };
    calls.push(lastCall);
    try {
      await performWork(lastCall.body);
    } catch (error) {
      response.writeHead(502, { "Content-Type": "application/json" });
      response.end(JSON.stringify({ detail: String(error) }));
      return;
    }
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ accepted: true }));
    return;
  }
  response.writeHead(200, { "Content-Type": "application/json" });
  response.end(JSON.stringify({ accepted: true }));
});

server.listen(8003, "127.0.0.1");
