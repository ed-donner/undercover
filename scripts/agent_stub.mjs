import { createServer } from "node:http";
import { generateKeyPairSync, sign } from "node:crypto";

const backend = "http://127.0.0.1:8000";
const apiKey = "e2e-undercover-api-key-32-characters-long";
let lastCall = null;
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
    response.end(JSON.stringify(lastCall));
    return;
  }
  if (
    request.method === "POST" &&
    (request.url === "/dispatch" || request.url === "/evaluations")
  ) {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    lastCall = {
      path: request.url,
      body: JSON.parse(Buffer.concat(chunks).toString("utf8")),
    };
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ accepted: true }));
    return;
  }
  if (request.method === "POST" && request.url?.endsWith("/resume")) {
    const claimId = request.url.split("/")[2];
    const claimResponse = await fetch(`${backend}/api/claims/${claimId}`, {
      headers: { "X-API-Key": apiKey },
    });
    const claim = await claimResponse.json();
    const payment = await fetch(`${backend}/api/claims/${claimId}/pay`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-API-Key": apiKey,
      },
      body: JSON.stringify({ amount: claim.decision.payout }),
    });
    response.writeHead(payment.ok ? 200 : 409, {
      "Content-Type": "application/json",
    });
    response.end(JSON.stringify({ resumed: payment.ok }));
    return;
  }
  response.writeHead(200, { "Content-Type": "application/json" });
  response.end(JSON.stringify({ accepted: true }));
});

server.listen(8003, "127.0.0.1");
